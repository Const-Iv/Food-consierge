#!/usr/bin/env python3
"""
Enrich venues that have placeholder addresses ("Киров", "Киров (доставка)")
or no address/coordinates at all, by searching 2GIS and extracting the real address.

Strategy per venue:
  1. Search 2GIS: https://2gis.ru/kirov/search/{name}
  2. Extract first firm_id from results
  3. Fetch /firm/{firm_id} page, extract "addressName" JSON field or text pattern
  4. Update DB address, then geocode via Nominatim
  5. Fallback: geocode by "{name}, Киров" directly via Nominatim
"""
import asyncio
import logging
import os
import re
import sqlite3
import sys
from urllib.parse import quote

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot.services.geocoder import geocode_address

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("enrich_missing_addresses")

DB = os.environ.get("DB_PATH", "data/food_concierge.db")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ru-RU,ru;q=0.9",
}

# Placeholder address values to treat as missing
_PLACEHOLDER_ADDRS = {"Киров", "Киров (доставка)"}

# Regex: firm ID in 2GIS URLs
_FIRM_ID_RE = re.compile(r"/firm/(\d+)")

# Regex: "addressName":"ул. Горького, 5" — embedded JSON in 2GIS HTML
_ADDR_JSON_RE = re.compile(r'"addressName"\s*:\s*"([^"]{5,80})"')

# Regex: plain text "Киров, ул. X, N" style
_ADDR_TEXT_RE = re.compile(
    r'(?:г\.?\s*)?Киров,\s*((?:ул\.|пр\.|пл\.|б-р|пер\.|д\.|[А-Я][а-яё]+\.?)\s*[^"<\n]{3,60})',
    re.IGNORECASE,
)


def extract_address_from_html(html: str) -> str | None:
    """Try to extract a real street address from 2GIS HTML."""
    m = _ADDR_JSON_RE.search(html)
    if m:
        raw = m.group(1).strip()
        if "Киров" not in raw:
            raw = f"Киров, {raw}"
        return raw

    m = _ADDR_TEXT_RE.search(html)
    if m:
        return f"Киров, {m.group(1).strip()}"

    return None


async def fetch_page(client: httpx.AsyncClient, url: str) -> str | None:
    """Fetch URL, return HTML text or None on failure / short response."""
    try:
        resp = await client.get(url, headers=HEADERS, follow_redirects=True, timeout=20)
        if len(resp.text) > 500:
            return resp.text
    except Exception as e:
        logger.debug("HTTP error fetching %s: %s", url, e)
    return None


async def find_address_via_2gis(client: httpx.AsyncClient, name: str) -> tuple[str | None, str | None]:
    """
    Search 2GIS for the venue by name, fetch firm page, extract address.
    Returns (address_str_or_None, firm_url_or_None).
    """
    search_url = f"https://2gis.ru/kirov/search/{quote(name)}"
    html = await fetch_page(client, search_url)
    if not html:
        return None, None

    firm_ids = list(dict.fromkeys(_FIRM_ID_RE.findall(html)))
    if not firm_ids:
        # Try extracting address directly from search results page
        addr = extract_address_from_html(html)
        return addr, None

    firm_url = f"https://2gis.ru/kirov/firm/{firm_ids[0]}"
    await asyncio.sleep(0.5)
    firm_html = await fetch_page(client, firm_url)

    if firm_html:
        addr = extract_address_from_html(firm_html)
        if addr:
            return addr, firm_url
        # Fallback: try address from search page
        addr = extract_address_from_html(html)
        return addr, firm_url

    addr = extract_address_from_html(html)
    return addr, firm_url


async def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("""
        SELECT id, name, address, lat, lon, maps_url
        FROM venues
        WHERE
            address IS NULL
            OR address IN ('Киров', 'Киров (доставка)')
            OR lat IS NULL
        ORDER BY id
    """)
    venues = [dict(r) for r in cur.fetchall()]
    logger.info("Venues with missing address/coords: %d", len(venues))

    fixed_addr = 0
    geocoded = 0
    failed = 0

    async with httpx.AsyncClient(timeout=20) as client:
        for i, v in enumerate(venues, 1):
            vid = v["id"]
            name = v["name"]
            current_addr = v["address"]
            has_placeholder = current_addr in _PLACEHOLDER_ADDRS or current_addr is None
            has_coords = v["lat"] is not None

            logger.info("[%d/%d] %s | addr=%r | coords=%s",
                        i, len(venues), name, current_addr,
                        f"{v['lat']:.4f},{v['lon']:.4f}" if has_coords else "NULL")

            real_addr = None

            # Step 1: Try 2GIS search if address is placeholder/NULL
            if has_placeholder:
                real_addr, firm_url = await find_address_via_2gis(client, name)
                await asyncio.sleep(0.5)

                if real_addr and real_addr not in _PLACEHOLDER_ADDRS:
                    cur.execute("UPDATE venues SET address=? WHERE id=?", (real_addr, vid))
                    conn.commit()
                    fixed_addr += 1
                    logger.info("  address fixed -> %s", real_addr)

                    # Also update maps_url if we found a proper firm link and venue has none
                    if firm_url and not v["maps_url"]:
                        cur.execute("UPDATE venues SET maps_url=? WHERE id=?", (firm_url, vid))
                        conn.commit()
                        logger.info("  maps_url set -> %s", firm_url)
                else:
                    logger.info("  2GIS: no address found")

            # Step 2: Geocode
            addr_for_geo = real_addr or (current_addr if current_addr not in _PLACEHOLDER_ADDRS else None)

            if not has_coords:
                geo = None

                # Try real address first
                if addr_for_geo:
                    await asyncio.sleep(1.1)
                    geo = await geocode_address(addr_for_geo)

                # Fallback: geocode by venue name + city
                if not geo:
                    fallback_query = f"{name}, Киров"
                    logger.info("  Nominatim fallback: '%s'", fallback_query)
                    await asyncio.sleep(1.1)
                    geo = await geocode_address(fallback_query)

                if geo:
                    cur.execute("UPDATE venues SET lat=?, lon=? WHERE id=?", (geo[0], geo[1], vid))
                    conn.commit()
                    geocoded += 1
                    logger.info("  geocoded -> %.4f,%.4f", geo[0], geo[1])
                else:
                    failed += 1
                    logger.warning("  geocode FAILED (no coords)")

    # Final stats
    cur.execute("SELECT COUNT(*) FROM venues WHERE lat IS NULL")
    still_no_coords = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM venues WHERE address IN ('Киров', 'Киров (доставка)') OR address IS NULL")
    still_placeholder = cur.fetchone()[0]
    conn.close()

    logger.info("")
    logger.info("=== DONE ===")
    logger.info("Addresses fixed:    %d", fixed_addr)
    logger.info("Geocoded:           %d", geocoded)
    logger.info("Geocode failed:     %d", failed)
    logger.info("Still no coords:    %d", still_no_coords)
    logger.info("Still placeholder:  %d", still_placeholder)


if __name__ == "__main__":
    asyncio.run(main())
