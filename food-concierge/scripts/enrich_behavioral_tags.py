#!/usr/bin/env python3
"""
enrich_behavioral_tags.py — AI-powered enrichment of behavioral tags in tags_json.

For each active venue without behavioral tags, calls Claude Haiku to infer:
  wifi, parking, terrace, kids_room, kids_menu, kids_friendly,
  live_music, karaoke, hookah, dance_floor, banquet_hall, vip_room,
  reservation, business_lunch, wine_list, romantic, bar, pet_friendly

Usage:
    python scripts/enrich_behavioral_tags.py [--db PATH] [--dry-run] [--limit N]

Env:
    CLAUDE_PROXY_BASE_URL  — Claude proxy (default: https://console.kubn8n.store/api/v1/claude)
    CLAUDE_PROXY_API_KEY   — API key
    DB_PATH                — SQLite path (default: food_concierge.db)
"""

import argparse
import json
import logging
import os
import sqlite3
import sys
import time
from typing import Any

import anthropic

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

CLAUDE_URL = os.environ.get("CLAUDE_PROXY_BASE_URL", "https://console.kubn8n.store/api/v1/claude")
CLAUDE_KEY = os.environ.get("CLAUDE_PROXY_API_KEY", "")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-4-5-20251001")
DB_PATH = os.environ.get("DB_PATH", "food_concierge.db")

BATCH_SIZE = 8  # venues per Haiku request

BEHAVIORAL_TAGS = [
    "wifi", "parking", "terrace", "kids_room", "kids_menu", "kids_friendly",
    "live_music", "karaoke", "hookah", "dance_floor", "banquet_hall", "vip_room",
    "reservation", "business_lunch", "wine_list", "romantic", "bar", "pet_friendly",
]

SYSTEM_PROMPT = """You are a restaurant classification AI. Output ONLY a valid JSON array, no explanations.

For each venue, classify these boolean tags based on venue name, type, cuisine, avg_check, and sample dishes:
wifi, parking, terrace, kids_room, kids_menu, kids_friendly,
live_music, karaoke, hookah, dance_floor, banquet_hall, vip_room,
reservation, business_lunch, wine_list, romantic, bar, pet_friendly

Classification rules:
- reservation: true for any restaurant/cafe with avg_check > 400
- business_lunch: true for restaurant/cafe with avg_check 400-1500
- wine_list: true for restaurant with avg_check > 700
- romantic: true for restaurant with avg_check > 800 and no fast-food name signals
- kids_friendly: true for family cafes, pizzerias, venues with child-friendly names
- bar: true if name contains "bar", "pub", "бар", "паб", "пивная", "пив"
- hookah: true if name/menu suggests shisha or Eastern/Georgian/Uzbek cuisine cafe
- karaoke: true only if explicit signals
- live_music: true for bars/clubs with entertainment signals
- banquet_hall: true for large restaurants with avg_check > 800
- vip_room: true for upscale restaurants with avg_check > 1200
- terrace: true for restaurants with avg_check > 600
- parking: true for large restaurants (avg_check > 600) likely outside city center
- dance_floor: true only for clubs/nightlife venues
- pet_friendly: false by default

IMPORTANT: Respond with ONLY a JSON array. No text before or after. Format:
[{"id": 1, "tags": {"wifi": true, "reservation": true, ...}}, ...]
All 18 tag keys must be present in each object, value true or false.
"""


def _build_venue_context(venue: dict[str, Any]) -> str:
    parts = []
    parts.append(f"Название: {venue.get('name', '?')}")
    if venue.get("venue_type"):
        parts.append(f"Тип: {venue['venue_type']}")
    if venue.get("cuisine"):
        raw_cuisine = venue["cuisine"]
        if isinstance(raw_cuisine, str) and raw_cuisine.startswith("["):
            try:
                cuisines = json.loads(raw_cuisine)
                parts.append(f"Кухня: {', '.join(cuisines)}")
            except Exception:
                parts.append(f"Кухня: {raw_cuisine}")
        else:
            parts.append(f"Кухня: {raw_cuisine}")
    if venue.get("avg_check"):
        parts.append(f"Средний чек: {venue['avg_check']} руб")
    # Sample dishes (up to 5)
    raw_dishes = venue.get("dishes_json") or "[]"
    try:
        dishes = json.loads(raw_dishes) if isinstance(raw_dishes, str) else raw_dishes
        if dishes and isinstance(dishes, list):
            sample = [d.get("name", "") for d in dishes[:5] if d.get("name")]
            if sample:
                parts.append(f"Образцы блюд: {', '.join(sample)}")
    except Exception:
        pass
    if venue.get("description") and len(venue["description"]) > 10:
        parts.append(f"Описание: {venue['description'][:200]}")
    return "; ".join(parts)


def _classify_batch(client: anthropic.Anthropic, venues: list[dict]) -> dict[int, dict]:
    """Call Haiku for a batch of venues, return {venue_id: tags_dict}."""
    lines = []
    for v in venues:
        lines.append(f"ID {v['id']}: {_build_venue_context(v)}")
    user_content = "Классифицируй следующие заведения:\n\n" + "\n".join(lines)

    try:
        resp = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_content}],
        )
        raw_text = resp.content[0].text.strip()

        # Extract JSON array from response
        start = raw_text.find("[")
        end = raw_text.rfind("]") + 1
        if start == -1 or end == 0:
            log.warning("No JSON array in response: %s", raw_text[:200])
            return {}

        parsed = json.loads(raw_text[start:end])
        result = {}
        for item in parsed:
            vid = item.get("id")
            tags = item.get("tags", {})
            if vid is not None and isinstance(tags, dict):
                result[int(vid)] = tags
        return result

    except Exception as e:
        log.error("Haiku classify error: %s", e)
        return {}


def _merge_tags(existing_raw: str | None, new_tags: dict) -> str:
    """Merge new behavioral tags into existing tags_json."""
    if existing_raw and existing_raw not in ("{}", "", "null"):
        try:
            existing = json.loads(existing_raw)
            if not isinstance(existing, dict):
                existing = {}
        except Exception:
            existing = {}
    else:
        existing = {}
    # Add behavioral tags, but don't overwrite service mode tags (delivery/dine_in/takeaway/chibbis)
    preserve_keys = {"delivery", "dine_in", "takeaway", "chibbis", "chibbis_url"}
    merged = dict(existing)
    for k, v in new_tags.items():
        if k not in preserve_keys:
            merged[k] = v
    return json.dumps(merged, ensure_ascii=False)


def _has_behavioral_tags(tags_raw: str | None) -> bool:
    """Return True if venue already has at least one behavioral tag classified."""
    if not tags_raw or tags_raw in ("{}", "", "null"):
        return False
    try:
        tags = json.loads(tags_raw)
        behavioral = set(BEHAVIORAL_TAGS)
        return bool(set(tags.keys()) & behavioral)
    except Exception:
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Enrich venue behavioral tags via AI")
    parser.add_argument("--db", default=DB_PATH, help="SQLite DB path")
    parser.add_argument("--dry-run", action="store_true", help="Do not write to DB")
    parser.add_argument("--limit", type=int, default=0, help="Max venues to process (0=all)")
    parser.add_argument("--force", action="store_true", help="Re-process venues that already have behavioral tags")
    args = parser.parse_args()

    if not CLAUDE_KEY:
        log.error("CLAUDE_PROXY_API_KEY not set")
        sys.exit(1)

    client = anthropic.Anthropic(
        base_url=CLAUDE_URL,
        api_key=CLAUDE_KEY,
    )

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    c.execute("""
        SELECT id, name, venue_type, cuisine, avg_check, dishes_json, tags_json, description
        FROM venues
        WHERE is_active = 1
        ORDER BY id
    """)
    all_venues = [dict(r) for r in c.fetchall()]

    # Filter venues to process
    to_process = []
    for v in all_venues:
        if not args.force and _has_behavioral_tags(v.get("tags_json")):
            continue
        to_process.append(v)

    if args.limit:
        to_process = to_process[:args.limit]

    log.info("Venues to enrich: %d / %d total", len(to_process), len(all_venues))

    if not to_process:
        log.info("Nothing to do.")
        return

    updated = 0
    for i in range(0, len(to_process), BATCH_SIZE):
        batch = to_process[i:i + BATCH_SIZE]
        log.info("Processing batch %d-%d...", i + 1, i + len(batch))

        classified = _classify_batch(client, batch)

        for venue in batch:
            vid = venue["id"]
            new_tags = classified.get(vid)
            if new_tags is None:
                log.warning("  No tags returned for venue %d (%s)", vid, venue.get("name"))
                continue

            merged_json = _merge_tags(venue.get("tags_json"), new_tags)
            tag_summary = ", ".join(f"{k}={v}" for k, v in new_tags.items() if v is True)
            log.info("  [%d] %s → %s", vid, venue.get("name", "?")[:40], tag_summary or "no positive tags")

            if not args.dry_run:
                c.execute("UPDATE venues SET tags_json = ? WHERE id = ?", (merged_json, vid))
                updated += 1

        if not args.dry_run:
            conn.commit()

        # Small delay between batches to avoid rate limiting
        if i + BATCH_SIZE < len(to_process):
            time.sleep(0.5)

    conn.close()
    log.info("Done. Updated %d venues.", updated if not args.dry_run else 0)
    if args.dry_run:
        log.info("(dry-run — no changes written)")


if __name__ == "__main__":
    main()
