#!/usr/bin/env python3
"""
Match Chibbis Kirov restaurants to our venues DB.
For matched venues:
  - Adds chibbis_url to tags_json
  - Sets cover_photo_url from Chibbis banner if missing
Then optionally fetches menus for matched venues with no menu.

Usage: python scripts/match_chibbis_venues.py [--dry-run] [--fetch-menus]
"""
import argparse
import json
import logging
import os
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("match_chibbis")

DB_PATH = os.environ.get("DB_PATH", "data/food_concierge.db")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFKC", s.lower())
    s = re.sub(r"[«»\"'`]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def fetch_chibbis_restaurants() -> list[dict]:
    r = httpx.get("https://chibbis.ru/kirov/", headers=HEADERS, timeout=20, follow_redirects=True)
    r.raise_for_status()
    m = re.search(
        r"window\.__staticRouterHydrationData\s*=\s*JSON\.parse\((\".*?\")\);",
        r.text, re.DOTALL
    )
    if not m:
        raise RuntimeError("No hydration data on Chibbis page")
    raw = json.loads(m.group(1))
    data = json.loads(raw)
    c0 = data["loaderData"]["0"]
    cd = json.loads(c0["clientData"]) if isinstance(c0["clientData"], str) else c0["clientData"]
    qd = cd["queryData"]
    main_key = next(k for k in qd if "fetchMain" in k)
    return qd[main_key].get("restaurants", [])


def match_venues(chibbis_list: list[dict], db_venues: list[dict]) -> list[dict]:
    matches = []
    for cv in db_venues:
        db_norm = normalize(cv["name"])
        best_match = None
        best_score = 0
        for cr in chibbis_list:
            ch_norm = normalize(cr["name"])
            if db_norm == ch_norm:
                best_match = cr
                best_score = 100
                break
            if db_norm in ch_norm or ch_norm in db_norm:
                score = 90
                if score > best_score:
                    best_match = cr
                    best_score = score
                continue
            db_words = set(db_norm.split())
            ch_words = set(ch_norm.split())
            if db_words and ch_words:
                overlap = len(db_words & ch_words) / max(len(db_words), len(ch_words))
                score = int(overlap * 80)
                if score >= 50 and score > best_score:
                    best_match = cr
                    best_score = score
        if best_match and best_score >= 50:
            matches.append({
                "venue_id": cv["id"],
                "venue_name": cv["name"],
                "chibbis_name": best_match["name"],
                "slug": best_match.get("urlName", ""),
                "banner_url": best_match.get("bannerUrl", ""),
                "logo_url": best_match.get("logoUrl", ""),
                "score": best_score,
                "has_cover": bool(cv.get("cover_photo_url")),
                "has_menu": cv.get("has_menu", False),
                "tags_json": cv.get("tags_json") or "{}",
            })
    return matches


def fetch_menu_for_slug(slug: str) -> list[dict]:
    url = f"https://chibbis.ru/kirov/restaurant/{slug}/menu"
    try:
        r = httpx.get(url, headers=HEADERS, timeout=30, follow_redirects=True)
        r.raise_for_status()
    except Exception as e:
        log.warning("  HTTP error for %s: %s", slug, e)
        return []

    m = re.search(
        r"window\.__staticRouterHydrationData\s*=\s*JSON\.parse\((\".*?\")\);",
        r.text, re.DOTALL
    )
    if not m:
        log.warning("  No hydration for %s", slug)
        return []

    try:
        raw = json.loads(m.group(1))
        data = json.loads(raw)
        c0 = data["loaderData"]["0"]
        cd = json.loads(c0["clientData"]) if isinstance(c0["clientData"], str) else c0["clientData"]
        qd = cd.get("queryData", {})
        menu_key = next((k for k in qd if "fetchEstablishmentMenuRequest" in k), None)
        if not menu_key:
            log.warning("  No menu key for %s", slug)
            return []
        menu_entry = qd[menu_key]
        categories = menu_entry.get("menu", []) if isinstance(menu_entry, dict) else menu_entry
    except Exception as e:
        log.warning("  Parse error for %s: %s", slug, e)
        return []

    dishes = []
    for cat in (categories if isinstance(categories, list) else []):
        cat_name = cat.get("name", "")
        for prod in cat.get("products", []):
            dish: dict = {
                "name": prod.get("name", ""),
                "price": prod.get("price", 0),
                "category": cat_name,
            }
            weight_obj = prod.get("weight")
            if isinstance(weight_obj, dict):
                val = weight_obj.get("value")
                measure = weight_obj.get("measure", 1)
                if val:
                    measure_map = {1: "г", 2: "мл", 3: "кг", 4: "л", 5: "шт"}
                    unit = measure_map.get(measure, "г")
                    dish["weight"] = f"{val} {unit}"
            if prod.get("description"):
                dish["description"] = prod["description"]
            if prod.get("image"):
                dish["image_url"] = prod["image"]
            dishes.append(dish)
    return dishes


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--fetch-menus", action="store_true", help="Also fetch menus for no-menu venues")
    args = parser.parse_args()

    log.info("Fetching Chibbis restaurant list...")
    chibbis_list = fetch_chibbis_restaurants()
    log.info("  Got %d restaurants from Chibbis", len(chibbis_list))

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    rows = cur.execute("""
        SELECT id, name, cover_photo_url, tags_json,
            CASE WHEN (dishes_json IS NULL OR dishes_json='[]' OR dishes_json='')
                 AND (delivery_dishes_json IS NULL OR delivery_dishes_json='[]' OR delivery_dishes_json='')
                 THEN 0 ELSE 1 END as has_menu
        FROM venues WHERE is_active=1
    """).fetchall()
    db_venues = [dict(r) for r in rows]
    log.info("  DB venues: %d", len(db_venues))

    matches = match_venues(chibbis_list, db_venues)
    log.info("Matched %d venues", len(matches))

    updated_cover = 0
    updated_tags = 0
    updated_menu = 0

    for match in matches:
        venue_id = match["venue_id"]
        slug = match["slug"]
        chibbis_url = f"https://chibbis.ru/kirov/restaurant/{slug}"

        tags: dict = {}
        try:
            tags = json.loads(match["tags_json"]) if match["tags_json"] else {}
        except Exception:
            pass

        already_has_chibbis = bool(tags.get("chibbis_url"))
        needs_cover = not match["has_cover"] and bool(match["banner_url"])

        if args.dry_run:
            log.info(
                "DRY %d %-35s -> %-30s score=%d cover=%s tags=%s",
                venue_id, match["venue_name"][:35], slug, match["score"],
                "FILL" if needs_cover else "ok",
                "UPDATE" if not already_has_chibbis else "ok",
            )
            continue

        changed = False

        if not already_has_chibbis:
            tags["chibbis_url"] = chibbis_url
            updated_tags += 1
            changed = True

        if needs_cover:
            cur.execute("UPDATE venues SET cover_photo_url=? WHERE id=?", (match["banner_url"], venue_id))
            updated_cover += 1
            changed = True

        if changed:
            cur.execute(
                "UPDATE venues SET tags_json=? WHERE id=?",
                (json.dumps(tags, ensure_ascii=False), venue_id),
            )

        if args.fetch_menus and not match["has_menu"] and slug:
            log.info("  Fetching menu for %s (%s)...", match["venue_name"], slug)
            dishes = fetch_menu_for_slug(slug)
            if dishes:
                now = datetime.now(timezone.utc).isoformat()
                cur.execute(
                    "UPDATE venues SET delivery_dishes_json=?, menu_source_url=?, menu_updated_at=? WHERE id=?",
                    (json.dumps(dishes, ensure_ascii=False), chibbis_url, now, venue_id),
                )
                updated_menu += 1
                log.info("    Saved %d dishes for %s", len(dishes), match["venue_name"])
            else:
                log.warning("    No dishes for %s", slug)

    if not args.dry_run:
        con.commit()
        log.info("Done. Updated covers: %d, tags: %d, menus: %d", updated_cover, updated_tags, updated_menu)

    con.close()


if __name__ == "__main__":
    main()
