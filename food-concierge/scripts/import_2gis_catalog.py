#!/usr/bin/env python3
"""
Import restaurants from 2GIS Kirov catalog via httpx (no JS).

Searches across 5 categories, extracts firm_ids from HTML,
fetches each firm page for details, deduplicates by maps_url,
inserts into venues table and geocodes new records.

Usage:
    cd food-concierge/
    python scripts/import_2gis_catalog.py
"""
import asyncio
import logging
import os
import re
import sqlite3
import sys
import time

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.services.geocoder import geocode_address  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("import_2gis")

DB_PATH = os.environ.get("DB_PATH", "food_concierge.db")

SEARCH_URLS = [
    ("restaurant", "https://2gis.ru/kirov/search/ресторан"),
    ("cafe",       "https://2gis.ru/kirov/search/кафе"),
    ("bar",        "https://2gis.ru/kirov/search/бар"),
    ("restaurant", "https://2gis.ru/kirov/search/суши"),
    ("restaurant", "https://2gis.ru/kirov/search/пиццерия"),
    ("fastfood",   "https://2gis.ru/kirov/search/шаурма"),
    ("fastfood",   "https://2gis.ru/kirov/search/бургеры"),
    ("canteen",    "https://2gis.ru/kirov/search/столовая"),
    ("cafe",       "https://2gis.ru/kirov/search/кофейня"),
    ("cafe",       "https://2gis.ru/kirov/search/блины"),
    ("restaurant", "https://2gis.ru/kirov/search/хинкали"),
    ("restaurant", "https://2gis.ru/kirov/search/шашлык"),
    ("restaurant", "https://2gis.ru/kirov/search/роллы"),
    ("restaurant", "https://2gis.ru/kirov/search/доставка еды киров"),
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ru-RU,ru;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

RATE_LIMIT_SEC = 0.5

# Regexes for firm_id extraction from catalog HTML
_FIRM_ID_RE = re.compile(r'/firm/(\d{8,20})')

# Regexes for detail page parsing
# 2GIS embeds venue name in og:title / <title> as "ВенюName, Адрес — 2ГИС"
_OG_TITLE_RE   = re.compile(r'property="og:title"\s+content="([^,<"]{2,80})', re.IGNORECASE)
_TITLE_RE      = re.compile(r'<title>([^,<]{2,80}),')
_ADDR_JSON_RE  = re.compile(r'"addressName"\s*:\s*"([^"]{5,80})"')
_ADDR_ALT_RE   = re.compile(r'"address_name"\s*:\s*"([^"]{5,80})"')
_PHONE_RE      = re.compile(r'tel:(\+?7[\d\s\-\(\)]{9,15})')

_CATEGORY_VENUE_MAP = {
    "ресторан":   "restaurant",
    "кафе":       "cafe",
    "бар":        "bar",
    "паб":        "bar",
    "суши":       "restaurant",
    "пиццерия":   "restaurant",
    "кофейня":    "cafe",
    "столовая":   "canteen",
    "фастфуд":    "fastfood",
    "пекарня":    "bakery",
    "кондитерская": "bakery",
    "бистро":     "cafe",
    "шаурма":     "fastfood",
    "бургер":     "fastfood",
    "блинная":    "cafe",
    "блины":      "cafe",
    "хинкали":    "restaurant",
    "шашлык":     "restaurant",
    "шашлычная":  "restaurant",
    "роллы":      "restaurant",
    "доставка":   "restaurant",
}


def infer_venue_type(search_category: str, name: str, html: str) -> str:
    """Determine venue_type from category hint, name, and page content."""
    combined = (name + " " + html).lower()
    for kw, vtype in _CATEGORY_VENUE_MAP.items():
        if kw in combined:
            return vtype
    return search_category  # fallback to search category hint


def parse_firm_page(html: str, firm_id: str, search_category: str) -> dict | None:
    """Parse key fields from a 2GIS firm detail page."""
    # Name — prefer og:title (most reliable), fallback to <title>
    name = None
    m = _OG_TITLE_RE.search(html)
    if m:
        name = m.group(1).strip()

    if not name:
        m = _TITLE_RE.search(html)
        if m:
            name = m.group(1).strip()

    if not name:
        return None

    # Address
    address = None
    m = _ADDR_JSON_RE.search(html)
    if m:
        address = m.group(1).strip()
    else:
        m = _ADDR_ALT_RE.search(html)
        if m:
            address = m.group(1).strip()

    if address and "Киров" not in address:
        address = f"Киров, {address}"

    # Phone
    phone = None
    m = _PHONE_RE.search(html)
    if m:
        phone = m.group(1).strip()

    maps_url = f"https://2gis.ru/kirov/firm/{firm_id}"
    venue_type = infer_venue_type(search_category, name, html)

    return {
        "name":       name,
        "address":    address or "Киров",
        "phone":      phone,
        "maps_url":   maps_url,
        "venue_type": venue_type,
    }


async def fetch(client: httpx.AsyncClient, url: str) -> str:
    """Fetch URL, return HTML text or empty string on error."""
    try:
        resp = await client.get(url, headers=HEADERS, follow_redirects=True, timeout=15.0)
        resp.raise_for_status()
        return resp.text
    except Exception as e:
        logger.warning("Fetch failed %s: %s", url, e)
        return ""


def get_existing_maps_urls(conn: sqlite3.Connection) -> set[str]:
    cur = conn.execute("SELECT maps_url FROM venues WHERE maps_url IS NOT NULL")
    return {row[0] for row in cur.fetchall()}


def insert_venue(conn: sqlite3.Connection, v: dict) -> int | None:
    """Insert venue, return new rowid or None if already exists."""
    try:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO venues
                (name, address, phone, maps_url, venue_type, is_active)
            VALUES (?, ?, ?, ?, ?, 1)
            """,
            (v["name"], v["address"], v["phone"], v["maps_url"], v["venue_type"]),
        )
        conn.commit()
        if cur.rowcount > 0:
            return cur.lastrowid
        return None
    except sqlite3.IntegrityError:
        return None


async def geocode_and_save(conn: sqlite3.Connection, venue_id: int, address: str):
    """Geocode address and update lat/lon for a venue."""
    geo = await geocode_address(address)
    if geo:
        lat, lon, _ = geo
        conn.execute(
            "UPDATE venues SET lat=?, lon=? WHERE id=?", (lat, lon, venue_id)
        )
        conn.commit()
        logger.info("    geocoded -> %.4f, %.4f", lat, lon)
    else:
        logger.warning("    geocode FAILED for '%s'", address)


async def main():
    conn = sqlite3.connect(DB_PATH)

    # Ensure venues table exists (minimal init without full bot init)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS venues (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL,
            address     TEXT,
            lat         REAL,
            lon         REAL,
            cuisine     TEXT,
            avg_check   INTEGER,
            phone       TEXT,
            maps_url    TEXT,
            venue_type  TEXT,
            dishes_json TEXT,
            tags_json   TEXT DEFAULT '{}',
            is_active   INTEGER DEFAULT 1,
            UNIQUE(name, address)
        )
    """)
    conn.commit()

    existing_urls = get_existing_maps_urls(conn)
    logger.info("Existing venues in DB: %d", conn.execute("SELECT COUNT(*) FROM venues").fetchone()[0])
    logger.info("Existing 2GIS URLs tracked: %d", len(existing_urls))

    # Step 1: Collect firm_ids from catalog search pages
    firm_ids: dict[str, str] = {}  # firm_id -> category hint

    async with httpx.AsyncClient(headers=HEADERS) as client:
        for category, search_url in SEARCH_URLS:
            logger.info("Searching: %s", search_url)
            html = await fetch(client, search_url)
            if not html:
                logger.warning("  Empty response for %s", search_url)
                await asyncio.sleep(RATE_LIMIT_SEC)
                continue

            found = _FIRM_ID_RE.findall(html)
            unique_found = set(found)
            new_count = 0
            for fid in unique_found:
                if fid not in firm_ids:
                    firm_ids[fid] = category
                    new_count += 1

            logger.info("  Found %d firm_ids (%d new total)", len(unique_found), new_count)
            await asyncio.sleep(RATE_LIMIT_SEC)

    logger.info("Total unique firm_ids collected: %d", len(firm_ids))

    # Step 2: Filter out already-known firm_ids
    new_firm_ids = {
        fid: cat
        for fid, cat in firm_ids.items()
        if f"https://2gis.ru/kirov/firm/{fid}" not in existing_urls
    }
    logger.info("New firm_ids to process: %d", len(new_firm_ids))

    if not new_firm_ids:
        logger.info("Nothing new to import.")
        conn.close()
        return

    # Step 3: Fetch each firm page and import
    inserted = 0
    skipped = 0
    failed = 0
    new_venues: list[dict] = []

    async with httpx.AsyncClient(headers=HEADERS) as client:
        for i, (firm_id, category) in enumerate(new_firm_ids.items(), 1):
            url = f"https://2gis.ru/kirov/firm/{firm_id}"
            logger.info("[%d/%d] Fetching %s", i, len(new_firm_ids), url)

            html = await fetch(client, url)
            if not html:
                failed += 1
                await asyncio.sleep(RATE_LIMIT_SEC)
                continue

            venue = parse_firm_page(html, firm_id, category)
            if not venue:
                logger.warning("  Could not parse name from %s", url)
                failed += 1
                await asyncio.sleep(RATE_LIMIT_SEC)
                continue

            logger.info("  %s | %s | %s | %s",
                        venue["name"], venue["address"], venue["phone"], venue["venue_type"])

            venue_id = insert_venue(conn, venue)
            if venue_id:
                inserted += 1
                venue["id"] = venue_id
                new_venues.append(venue)
                logger.info("  -> inserted id=%d", venue_id)
            else:
                skipped += 1
                logger.info("  -> skipped (duplicate name+address)")

            await asyncio.sleep(RATE_LIMIT_SEC)

    logger.info("=== Import done: inserted=%d, skipped=%d, failed=%d ===",
                inserted, skipped, failed)

    # Step 4: Geocode new venues
    if new_venues:
        logger.info("Geocoding %d new venues...", len(new_venues))
        for v in new_venues:
            if v.get("address") and v["address"] != "Киров":
                logger.info("  Geocoding: %s (%s)", v["name"], v["address"])
                await geocode_and_save(conn, v["id"], v["address"])
                await asyncio.sleep(1.1)  # Nominatim rate-limit

    # Step 5: Print summary
    total = conn.execute("SELECT COUNT(*) FROM venues").fetchone()[0]
    logger.info("Total venues in DB now: %d", total)

    print("\n=== SUMMARY ===")
    print(f"New venues inserted: {inserted}")
    print(f"Skipped (duplicates): {skipped}")
    print(f"Failed to parse: {failed}")
    print(f"Total venues in DB: {total}")

    print("\n--- First 20 new venues ---")
    for v in new_venues[:20]:
        print(f"  [{v['id']}] {v['name']} | {v['address']} | {v['venue_type']} | {v.get('phone', '-')}")

    conn.close()


if __name__ == "__main__":
    asyncio.run(main())
