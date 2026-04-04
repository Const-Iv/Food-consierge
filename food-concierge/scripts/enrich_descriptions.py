#!/usr/bin/env python3
"""
Enrich venues with self-descriptions from VK groups.
Fetches description field via VK API groups.getById for all venues that have a VK link.
Skips venues that already have a description.

Usage:
    python scripts/enrich_descriptions.py              # dry run
    python scripts/enrich_descriptions.py --apply      # write to DB
"""
import asyncio
import logging
import os
import re
import sqlite3
import sys

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("enrich_descriptions")

DB = os.environ.get("DB_PATH", "food_concierge.db")
VK_TOKEN = os.environ.get("VK_ACCESS_TOKEN", "")
VK_API_VERSION = "5.199"

_VK_SCREEN_NAME_RE = re.compile(r'vk\.com/([a-zA-Z0-9_.]+)$')

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


async def vk_group_description(client: httpx.AsyncClient, screen_name: str) -> str | None:
    """Fetch group description via VK API."""
    if not VK_TOKEN:
        return None
    try:
        resp = await client.get(
            "https://api.vk.com/method/groups.getById",
            params={
                "group_id": screen_name,
                "fields": "description",
                "v": VK_API_VERSION,
                "access_token": VK_TOKEN,
            },
            timeout=10,
        )
        data = resp.json()
        if "error" in data:
            logger.warning("  VK API error for %s: %s", screen_name, data["error"].get("error_msg"))
            return None
        groups = data.get("response", {}).get("groups", [])
        if groups:
            desc = groups[0].get("description", "").strip()
            return desc if len(desc) > 20 else None
    except Exception as e:
        logger.warning("  VK request failed for %s: %s", screen_name, e)
    return None


async def vk_description_from_html(client: httpx.AsyncClient, screen_name: str) -> str | None:
    """Fallback: extract description from VK public HTML page."""
    try:
        resp = await client.get(
            f"https://vk.com/{screen_name}",
            headers=HEADERS,
            follow_redirects=True,
            timeout=10,
        )
        if resp.status_code != 200:
            return None
        text = resp.text
        m = re.search(r'"description":"([^"]{20,1000})"', text)
        if m:
            desc = m.group(1).replace("\\n", "\n").replace('\\"', '"').strip()
            return desc if len(desc) > 20 else None
    except Exception as e:
        logger.warning("  HTML fallback failed for %s: %s", screen_name, e)
    return None


async def main():
    apply = "--apply" in sys.argv

    # Ensure columns exist
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    for col in ("description", "description_vk"):
        try:
            conn.execute(f"ALTER TABLE venues ADD COLUMN {col} TEXT")
            conn.commit()
            logger.info("Added '%s' column to venues table", col)
        except sqlite3.OperationalError:
            pass  # Column already exists

    # Get venues with VK link but no VK description
    rows = conn.execute("""
        SELECT id, name, vk
        FROM venues
        WHERE is_active = 1
          AND vk IS NOT NULL AND vk != ''
          AND (description_vk IS NULL OR description_vk = '')
    """).fetchall()

    logger.info("Found %d venues with VK link and no description", len(rows))
    if not rows:
        logger.info("Nothing to do")
        return

    enriched = 0
    async with httpx.AsyncClient() as client:
        for v in rows:
            vk_url = v["vk"].rstrip("/")
            m = _VK_SCREEN_NAME_RE.search(vk_url)
            if not m:
                logger.warning("  [%s] Can't extract screen_name from %s", v["name"], vk_url)
                continue
            screen_name = m.group(1)

            logger.info("[%s] Fetching VK description for %s ...", v["name"], screen_name)

            # Try API first, then HTML fallback
            desc = await vk_group_description(client, screen_name)
            if not desc:
                desc = await vk_description_from_html(client, screen_name)

            if desc:
                logger.info("  Found: %s", desc[:100] + ("..." if len(desc) > 100 else ""))
                if apply:
                    conn.execute("UPDATE venues SET description_vk = ? WHERE id = ?", (desc, v["id"]))
                enriched += 1
            else:
                logger.info("  No description found")

            await asyncio.sleep(0.3)  # Rate limit

    if apply:
        conn.commit()
        logger.info("Committed %d descriptions to DB", enriched)
    else:
        logger.info("Dry run: would update %d venues. Use --apply to write.", enriched)

    conn.close()


if __name__ == "__main__":
    asyncio.run(main())
