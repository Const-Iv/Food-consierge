#!/usr/bin/env python3
"""
Detect seasonal menu mentions in VK posts of venues.
Scans recent posts (last 30 days) for seasonal keywords,
updates venue tags_json with seasonal info.
"""
import asyncio
import json
import logging
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("detect_seasonal")

VK_TOKEN = os.environ.get(
    "VK_ACCESS_TOKEN",
    "affa0b1baffa0b1baffa0b1bebacc4b90daaffaaffa0b1bc67bfe5e4fa1db43ae51d20d",
)
VK_API_VERSION = "5.199"
VK_API_BASE = "https://api.vk.com/method"

DB_PATH = os.environ.get(
    "DB_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "food_concierge.db"),
)

# Seasonal patterns: (regex, season_type)
SEASONAL_PATTERNS = [
    (re.compile(r"летне[ейгом]\s+меню", re.I), "summer"),
    (re.compile(r"летнее\s+предложени", re.I), "summer"),
    (re.compile(r"зимне[ейгом]\s+меню", re.I), "winter"),
    (re.compile(r"зимнее\s+предложени", re.I), "winter"),
    (re.compile(r"новогодн[ейиое]\s+меню", re.I), "new_year"),
    (re.compile(r"новогодн[ейиое]\s+предложени", re.I), "new_year"),
    (re.compile(r"новогодн[ейиое]\s+банкет", re.I), "new_year"),
    (re.compile(r"рождествен\w*\s+меню", re.I), "new_year"),
    (re.compile(r"масленица", re.I), "maslenitsa"),
    (re.compile(r"масленичн\w+\s+меню", re.I), "maslenitsa"),
    (re.compile(r"блины\s+на\s+масленицу", re.I), "maslenitsa"),
    (re.compile(r"пасхальн\w+\s+меню", re.I), "easter"),
    (re.compile(r"пасхальн\w+\s+предложени", re.I), "easter"),
    (re.compile(r"кулич[иа]?\b", re.I), "easter"),
    (re.compile(r"весенне[ейгом]\s+меню", re.I), "spring"),
    (re.compile(r"весеннее\s+предложени", re.I), "spring"),
    (re.compile(r"осенне[ейгом]\s+меню", re.I), "autumn"),
    (re.compile(r"осеннее\s+предложени", re.I), "autumn"),
    (re.compile(r"сезонн\w+\s+меню", re.I), "seasonal"),
    (re.compile(r"сезонн\w+\s+предложени", re.I), "seasonal"),
    (re.compile(r"сезонн\w+\s+блюд", re.I), "seasonal"),
    (re.compile(r"праздничн\w+\s+меню", re.I), "holiday"),
    (re.compile(r"праздничн\w+\s+предложени", re.I), "holiday"),
    (re.compile(r"банкетн\w+\s+меню", re.I), "holiday"),
    (re.compile(r"8\s+марта.*меню", re.I), "holiday"),
    (re.compile(r"23\s+февраля.*меню", re.I), "holiday"),
    (re.compile(r"день\s+влюблённых.*меню", re.I), "holiday"),
    (re.compile(r"валентин.*меню", re.I), "holiday"),
    (re.compile(r"постн\w+\s+меню", re.I), "lent"),
]

# Map for human-readable season names
SEASON_NAMES = {
    "summer": "летнее",
    "winter": "зимнее",
    "new_year": "новогоднее",
    "maslenitsa": "масленица",
    "easter": "пасхальное",
    "spring": "весеннее",
    "autumn": "осеннее",
    "seasonal": "сезонное",
    "holiday": "праздничное",
    "lent": "постное",
}


def extract_vk_screen_name(vk_url: str) -> str | None:
    """Extract screen_name from VK URL."""
    if not vk_url:
        return None
    m = re.search(r"vk\.com/([a-zA-Z0-9_.]+)", vk_url)
    return m.group(1) if m else None


async def vk_api(client: httpx.AsyncClient, method: str, **params) -> dict:
    """Call VK API method."""
    params.update({"access_token": VK_TOKEN, "v": VK_API_VERSION})
    resp = await client.get(f"{VK_API_BASE}/{method}", params=params)
    resp.raise_for_status()
    data = resp.json()
    if "error" in data:
        logger.debug(f"VK API error in {method}: {data['error'].get('error_msg', '')}")
    return data


def detect_seasonal_in_text(text: str) -> list[dict]:
    """Find all seasonal mentions in text."""
    results = []
    for pattern, season_type in SEASONAL_PATTERNS:
        match = pattern.search(text)
        if match:
            results.append({
                "type": season_type,
                "type_name": SEASON_NAMES.get(season_type, season_type),
                "matched_text": match.group(0),
            })
    # Deduplicate by type
    seen = set()
    unique = []
    for r in results:
        if r["type"] not in seen:
            seen.add(r["type"])
            unique.append(r)
    return unique


async def get_venue_posts(client: httpx.AsyncClient, owner_id: int, days: int = 30) -> list[dict]:
    """Get recent VK wall posts for a venue."""
    cutoff = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
    posts = []

    try:
        data = await vk_api(
            client,
            "wall.get",
            owner_id=owner_id,
            count=50,
        )
        items = data.get("response", {}).get("items", [])
        for post in items:
            if post.get("date", 0) >= cutoff:
                posts.append(post)
    except Exception as e:
        logger.debug(f"Error getting posts for {owner_id}: {e}")

    return posts


def get_venues_with_vk(db_path: str) -> list[dict]:
    """Get all venues that have a VK page."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.execute(
        "SELECT id, name, vk, tags_json FROM venues WHERE vk IS NOT NULL AND length(vk) > 0"
    )
    venues = [dict(row) for row in cur.fetchall()]
    conn.close()
    return venues


def resolve_vk_owner_id(screen_name: str) -> int | None:
    """Try to parse numeric owner_id from screen_name like 'club123' or 'public123'."""
    if not screen_name:
        return None
    for prefix in ("club", "public"):
        if screen_name.startswith(prefix):
            try:
                return -int(screen_name[len(prefix):])
            except ValueError:
                pass
    return None


async def resolve_screen_name(client: httpx.AsyncClient, screen_name: str) -> int | None:
    """Resolve VK screen name to owner_id via API."""
    # First try numeric patterns
    numeric_id = resolve_vk_owner_id(screen_name)
    if numeric_id:
        return numeric_id

    try:
        data = await vk_api(client, "utils.resolveScreenName", screen_name=screen_name)
        resp = data.get("response", {})
        if resp and resp.get("type") in ("group", "page", "event"):
            return -resp["object_id"]
    except Exception:
        pass
    return None


def update_venue_tags(db_path: str, venue_id: int, seasonal_info: list[dict], post_date: str):
    """Update venue tags_json with seasonal data."""
    conn = sqlite3.connect(db_path)
    cur = conn.execute("SELECT tags_json FROM venues WHERE id = ?", (venue_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return

    try:
        tags = json.loads(row[0]) if row[0] else {}
    except (json.JSONDecodeError, TypeError):
        tags = {}

    if not isinstance(tags, dict):
        tags = {}

    # Build seasonal entries
    seasonal_entries = []
    for s in seasonal_info:
        seasonal_entries.append({
            "type": s["type"],
            "type_name": s["type_name"],
            "text": s["matched_text"],
            "date": post_date,
        })

    # Merge with existing seasonal data
    existing = tags.get("seasonal", [])
    if isinstance(existing, dict):
        existing = [existing]
    elif not isinstance(existing, list):
        existing = []

    # Add new entries, avoiding duplicates by type
    existing_types = {e.get("type") for e in existing}
    for entry in seasonal_entries:
        if entry["type"] not in existing_types:
            existing.append(entry)
            existing_types.add(entry["type"])

    tags["seasonal"] = existing if len(existing) > 1 else (existing[0] if existing else {})

    conn.execute(
        "UPDATE venues SET tags_json = ? WHERE id = ?",
        (json.dumps(tags, ensure_ascii=False), venue_id),
    )
    conn.commit()
    conn.close()


async def main():
    """Scan VK posts of all venues for seasonal menu mentions."""
    venues = get_venues_with_vk(DB_PATH)
    logger.info(f"Found {len(venues)} venues with VK pages")

    total_found = 0
    results_summary = []

    async with httpx.AsyncClient(timeout=15) as client:
        for i, venue in enumerate(venues):
            screen_name = extract_vk_screen_name(venue["vk"])
            if not screen_name:
                continue

            owner_id = await resolve_screen_name(client, screen_name)
            if not owner_id:
                logger.debug(f"Could not resolve {screen_name}")
                await asyncio.sleep(0.35)
                continue

            posts = await get_venue_posts(client, owner_id)
            await asyncio.sleep(0.35)

            for post in posts:
                text = post.get("text", "")
                if not text:
                    continue

                seasonal = detect_seasonal_in_text(text)
                if seasonal:
                    post_date = datetime.fromtimestamp(
                        post.get("date", 0), tz=timezone.utc
                    ).strftime("%Y-%m-%d")

                    update_venue_tags(DB_PATH, venue["id"], seasonal, post_date)
                    total_found += 1

                    types_str = ", ".join(s["type_name"] for s in seasonal)
                    logger.info(f"[{venue['name']}] Seasonal: {types_str} (post {post_date})")
                    results_summary.append({
                        "venue": venue["name"],
                        "venue_id": venue["id"],
                        "seasonal": [s["type"] for s in seasonal],
                        "date": post_date,
                        "text_preview": text[:150],
                    })

            if (i + 1) % 20 == 0:
                logger.info(f"Progress: {i + 1}/{len(venues)} venues processed")

    print(f"\n{'='*60}")
    print(f"Seasonal menu scan complete")
    print(f"Venues scanned: {len(venues)}")
    print(f"Seasonal mentions found: {total_found}")
    print(f"{'='*60}")

    for r in results_summary:
        print(f"  {r['venue']}: {', '.join(r['seasonal'])} ({r['date']})")
        print(f"    Preview: {r['text_preview'][:100]}...")
        print()

    # Save summary
    summary_path = os.path.join(
        os.path.dirname(os.path.abspath(DB_PATH)), "seasonal_detections.json"
    )
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(results_summary, f, ensure_ascii=False, indent=2)
    logger.info(f"Summary saved to {summary_path}")


if __name__ == "__main__":
    asyncio.run(main())
