#!/usr/bin/env python3
"""
Find venues with stale or missing menu and re-scrape from Chibbis.
Run weekly to keep menus fresh.

A menu is considered stale when:
  - dishes_json is NULL or empty ('[]')
  - menu_updated_at IS NULL (never scraped)
  - menu_updated_at < now - 7 days

Only venues that have a chibbis_url in their tags_json are processed.

Usage:
  DB_PATH=data/food_concierge.db python scripts/enrich_menu_stale.py [--dry-run]

Env:
  DB_PATH       — path to FC SQLite (default: data/food_concierge.db)
  FIRECRAWL_KEY — Firecrawl API key (used by scrape_restaurant_menu)
"""
import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone

import sqlite3

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.parse_chibbis_menus import scrape_restaurant_menu

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("stale_menu")

DB_PATH = os.environ.get("DB_PATH", "data/food_concierge.db")
STALE_DAYS = int(os.environ.get("MENU_STALE_DAYS", "7"))


def find_stale_venues(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return venues that need menu refresh: missing or older than STALE_DAYS."""
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, name, tags_json
        FROM venues
        WHERE tags_json LIKE '%chibbis_url%'
          AND (
            dishes_json IS NULL
            OR dishes_json = '[]'
            OR menu_updated_at IS NULL
            OR menu_updated_at < datetime('now', ?)
          )
        ORDER BY menu_updated_at ASC
        """,
        (f"-{STALE_DAYS} days",),
    )
    return cur.fetchall()


async def refresh_venue(
    conn: sqlite3.Connection,
    venue: sqlite3.Row,
    dry_run: bool = False,
) -> bool:
    """Scrape and update a single venue. Returns True on success."""
    tags = {}
    try:
        tags = json.loads(venue["tags_json"]) if venue["tags_json"] else {}
    except json.JSONDecodeError:
        logger.warning("[%d] %s — invalid tags_json, skipping", venue["id"], venue["name"])
        return False

    chibbis_url = tags.get("chibbis_url", "")
    if "/restaurant/" not in chibbis_url:
        logger.warning("[%d] %s — no valid chibbis_url in tags", venue["id"], venue["name"])
        return False

    slug = chibbis_url.split("/restaurant/")[-1].split("/")[0]

    dishes, info = await scrape_restaurant_menu(slug)
    if not dishes:
        logger.warning("[%d] %s — scrape returned 0 dishes", venue["id"], venue["name"])
        return False

    dishes_json = json.dumps(dishes, ensure_ascii=False)
    now_iso = datetime.now(timezone.utc).isoformat()

    # Merge delivery info into tags
    if info.get("delivery_time_min"):
        tags["delivery_time"] = f"~{info['delivery_time_min']} мин"
    if info.get("min_order"):
        tags["min_delivery_order"] = info["min_order"]
    if info.get("approval_pct"):
        tags["chibbis_rating"] = f"{info['approval_pct']}%"
    if info.get("review_count"):
        tags["chibbis_reviews"] = info["review_count"]
    if info.get("cuisine_tags"):
        tags["cuisine_tags"] = info["cuisine_tags"]
    tags["takeaway"] = True

    logger.info(
        "[%d] %s — %d dishes%s",
        venue["id"], venue["name"], len(dishes),
        " (DRY RUN, not saved)" if dry_run else "",
    )

    if not dry_run:
        cur = conn.cursor()
        cur.execute(
            "UPDATE venues SET dishes_json = ?, tags_json = ?, menu_source_url = ?, menu_updated_at = ? WHERE id = ?",
            (
                dishes_json,
                json.dumps(tags, ensure_ascii=False),
                chibbis_url,
                now_iso,
                venue["id"],
            ),
        )
        conn.commit()

    return True


async def main() -> None:
    dry_run = "--dry-run" in sys.argv

    if dry_run:
        logger.info("DRY RUN mode — no DB writes")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    stale = find_stale_venues(conn)
    logger.info("Found %d venues with stale/missing menu (threshold: %d days)", len(stale), STALE_DAYS)

    if not stale:
        logger.info("Nothing to do.")
        conn.close()
        return

    refreshed = 0
    failed = 0

    for venue in stale:
        try:
            ok = await refresh_venue(conn, venue, dry_run=dry_run)
            if ok:
                refreshed += 1
            else:
                failed += 1
        except Exception as exc:
            logger.error("[%d] %s — error: %s", venue["id"], venue["name"], exc)
            failed += 1

        # Rate-limit to be polite to Chibbis / Firecrawl
        await asyncio.sleep(1.0)

    conn.close()

    logger.info("=== DONE ===")
    logger.info("Refreshed: %d  |  Failed/skipped: %d", refreshed, failed)


if __name__ == "__main__":
    asyncio.run(main())
