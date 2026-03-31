#!/usr/bin/env python3
"""Fetch Chibbis menus directly via httpx (no Firecrawl needed).

Extracts menu data from window.__staticRouterHydrationData embedded in page HTML.
Path: loaderData['0']['clientData'] (double-encoded JSON)
     -> queryData['["fetchEstablishmentMenuRequest","<slug>",...]']
     -> menu (list of categories with products)
"""
import asyncio
import json
import logging
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("chibbis_direct")

DB_PATH = os.environ.get("DB_PATH", "food_concierge.db")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
}

# Measure codes from Chibbis: 1=г, 2=мл, 3=кг, 4=л, 5=шт
MEASURE_MAP = {1: "г", 2: "мл", 3: "кг", 4: "л", 5: "шт"}


def extract_menu_from_html(html: str, slug: str) -> tuple[list[dict], dict]:
    """Extract menu categories and products from Chibbis page HTML.

    Returns (dishes, info) where info contains delivery metadata.
    """
    # Find window.__staticRouterHydrationData
    m = re.search(
        r'window\.__staticRouterHydrationData\s*=\s*JSON\.parse\((\".*?\")\);',
        html,
        re.DOTALL,
    )
    if not m:
        logger.warning("  No __staticRouterHydrationData found for slug=%s", slug)
        return [], {}

    try:
        raw_str = json.loads(m.group(1))  # unescape the outer JSON string
        hydration = json.loads(raw_str)
    except (json.JSONDecodeError, ValueError) as e:
        logger.warning("  Failed to parse hydration JSON for %s: %s", slug, e)
        return [], {}

    loader = hydration.get("loaderData", {})
    root = loader.get("0", {})
    client_data_raw = root.get("clientData", "")

    if not client_data_raw:
        logger.warning("  No clientData for %s", slug)
        return [], {}

    try:
        client_data = json.loads(client_data_raw)
    except (json.JSONDecodeError, ValueError) as e:
        logger.warning("  Failed to parse clientData for %s: %s", slug, e)
        return [], {}

    query_data = client_data.get("queryData", {})

    # Find menu key: ["fetchEstablishmentMenuRequest","<slug>",...]
    menu_key = None
    for k in query_data:
        if "fetchEstablishmentMenuRequest" in k:
            menu_key = k
            break

    if not menu_key:
        logger.warning("  No menu key in queryData for %s", slug)
        return [], {}

    menu_entry = query_data[menu_key]
    if not isinstance(menu_entry, dict):
        logger.warning("  Unexpected menu_entry type %s for %s", type(menu_entry), slug)
        return [], {}

    categories = menu_entry.get("menu", [])
    if not isinstance(categories, list):
        logger.warning("  menu is not a list for %s", slug)
        return [], {}

    # Extract restaurant details for delivery info
    info = {}
    details_key = None
    for k in query_data:
        if "fetchEstablishmentDetailsRequest" in k:
            details_key = k
            break
    if details_key and isinstance(query_data[details_key], dict):
        d = query_data[details_key]
        if d.get("minOrderAmount"):
            info["min_order"] = d["minOrderAmount"]
        if d.get("deliveryTime"):
            info["delivery_time_min"] = d["deliveryTime"]
        rating = d.get("rating", {})
        if isinstance(rating, dict):
            if rating.get("percentLike"):
                info["approval_pct"] = rating["percentLike"]
            if rating.get("reviewsCount"):
                info["review_count"] = rating["reviewsCount"]

    # Parse dishes from categories
    dishes = []
    seen = set()

    for cat in categories:
        cat_name = cat.get("name", "").strip()
        products = cat.get("products", [])

        for p in products:
            name = p.get("name", "").strip()
            if not name or name in seen:
                continue

            price_raw = p.get("price")
            price = None
            if price_raw is not None:
                try:
                    price = int(price_raw)
                except (ValueError, TypeError):
                    pass

            # Skip zero-price items (likely modifiers or unavailable)
            if price is None or price <= 0:
                continue

            description = p.get("description", "") or ""
            description = description.strip()

            # Weight
            weight_obj = p.get("weight")
            weight_g = None
            if isinstance(weight_obj, dict):
                val = weight_obj.get("value")
                measure = weight_obj.get("measure", 1)
                if val:
                    try:
                        wv = float(val)
                        # Convert to grams if kg
                        if measure == 3:  # kg
                            wv *= 1000
                        elif measure in (1, 2):  # г or мл — use as-is
                            pass
                        weight_g = wv
                    except (ValueError, TypeError):
                        pass

            seen.add(name)
            dish: dict = {
                "name": name,
                "price": price,
                "category": cat_name if cat_name else None,
            }
            if description:
                dish["description"] = description[:200]
            if weight_g is not None:
                dish["weight_g"] = weight_g

            dishes.append(dish)

    return dishes, info


async def fetch_restaurant_menu(
    client: httpx.AsyncClient, slug: str
) -> tuple[list[dict], dict]:
    """Fetch and parse a single Chibbis restaurant menu."""
    url = f"https://chibbis.ru/kirov/restaurant/{slug}/menu"
    logger.info("Fetching: %s", slug)

    try:
        r = await client.get(url, timeout=30)
        r.raise_for_status()
    except httpx.HTTPStatusError as e:
        logger.warning("  HTTP error %s for %s", e.response.status_code, slug)
        return [], {}
    except httpx.RequestError as e:
        logger.warning("  Request error for %s: %s", slug, e)
        return [], {}

    dishes, info = extract_menu_from_html(r.text, slug)
    logger.info("  %s: %d dishes, info=%s", slug, len(dishes), info)
    return dishes, info


async def main() -> None:
    # Resolve DB path relative to script location (food-concierge/)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_dir = os.path.dirname(script_dir)
    db_path = os.path.join(project_dir, DB_PATH) if not os.path.isabs(DB_PATH) else DB_PATH

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("SELECT id, name, tags_json FROM venues WHERE tags_json LIKE '%chibbis%'")
    venues = cur.fetchall()
    logger.info("Found %d Chibbis venues in DB", len(venues))

    total_dishes = 0
    updated = 0
    failed = 0

    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True) as client:
        for venue in venues:
            tags = json.loads(venue["tags_json"]) if venue["tags_json"] else {}
            chibbis_url = tags.get("chibbis_url", "")

            if "/restaurant/" not in chibbis_url:
                logger.warning("No chibbis_url for venue %s (id=%d)", venue["name"], venue["id"])
                failed += 1
                continue

            slug = chibbis_url.split("/restaurant/")[-1].split("/")[0]
            if not slug:
                logger.warning("Empty slug for venue %s", venue["name"])
                failed += 1
                continue

            dishes, info = await fetch_restaurant_menu(client, slug)

            if dishes:
                dishes_json = json.dumps(dishes, ensure_ascii=False)

                # Merge delivery info into tags
                if info.get("delivery_time_min"):
                    tags["delivery_time"] = f"~{info['delivery_time_min']} мин"
                if info.get("min_order"):
                    tags["min_delivery_order"] = info["min_order"]
                if info.get("approval_pct"):
                    tags["chibbis_rating"] = f"{info['approval_pct']}%"
                if info.get("review_count"):
                    tags["chibbis_reviews"] = info["review_count"]
                tags["takeaway"] = True  # all Chibbis venues have takeaway

                now_iso = datetime.now(timezone.utc).isoformat()
                cur.execute(
                    "UPDATE venues SET dishes_json = ?, tags_json = ?, "
                    "menu_source_url = ?, menu_updated_at = ? WHERE id = ?",
                    (
                        dishes_json,
                        json.dumps(tags, ensure_ascii=False),
                        chibbis_url,
                        now_iso,
                        venue["id"],
                    ),
                )
                updated += 1
                total_dishes += len(dishes)
            else:
                logger.warning("  No dishes for venue %s (slug=%s)", venue["name"], slug)
                failed += 1

            # Polite rate limit
            await asyncio.sleep(0.7)

    conn.commit()

    cur.execute(
        "SELECT COUNT(*) FROM venues WHERE dishes_json IS NOT NULL AND dishes_json != '[]'"
    )
    with_menu = cur.fetchone()[0]
    conn.close()

    logger.info("=== DONE ===")
    logger.info("Updated:      %d venues", updated)
    logger.info("Failed/skip:  %d venues", failed)
    logger.info("Total dishes: %d", total_dishes)
    logger.info("Venues with menu in DB: %d", with_menu)


if __name__ == "__main__":
    asyncio.run(main())
