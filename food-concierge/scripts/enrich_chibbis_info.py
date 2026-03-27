#!/usr/bin/env python3
"""
Scrape Chibbis /info pages to get addresses, phone, work hours for venues
that were added from Chibbis without full details.
Then geocode all venues missing coordinates.
"""
import asyncio
import json
import logging
import os
import re
import sys
import time
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.services.parser.firecrawl import scrape
from bot.services.geocoder import geocode_address

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("enrich")

DB_PATH = os.environ.get("DB_PATH", "data/food_concierge.db")

# Address patterns from Chibbis info page
_ADDR_RE = re.compile(r'(?:Адрес|адрес|г\.\s*Киров)[:\s,]*(.+?)(?:\n|$)', re.IGNORECASE)
_PHONE_RE = re.compile(r'(\+7[\s\-\(\)]*\d{3}[\s\-\(\)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2})')
_HOURS_RE = re.compile(r'(\d{1,2}:\d{2})\s*[-–]\s*(\d{1,2}:\d{2})')


async def get_chibbis_address(slug: str) -> dict:
    """Scrape /info page for address and contact details."""
    url = f"https://chibbis.ru/kirov/restaurant/{slug}/info"
    md = await scrape(url)
    if not md:
        return {}

    info = {}

    # Try to find address - look for "Киров" mentions with street
    addr_patterns = [
        re.compile(r'(?:г\.?\s*)?Киров[,\s]+(.+?)(?:\n|\||Режим|Телефон)', re.IGNORECASE),
        re.compile(r'(?:ул(?:\.|ица)?|пр(?:\.|оспект)?|пер(?:\.|еулок)?)\s+[А-Яа-я\s]+,?\s*\d+', re.IGNORECASE),
    ]

    for pat in addr_patterns:
        m = pat.search(md)
        if m:
            addr = m.group(0).strip().rstrip(',').strip()
            if 'Киров' not in addr:
                addr = addr + ', Киров'
            info['address'] = addr
            break

    # Phone
    phone_m = _PHONE_RE.search(md)
    if phone_m:
        info['phone'] = phone_m.group(1).strip()

    # Also try to extract full address from the markdown more aggressively
    if 'address' not in info:
        # Look for lines with street indicators
        for line in md.split('\n'):
            line = line.strip()
            if any(x in line for x in ['ул.', 'улица', 'пр.', 'проспект', 'пер.', 'переулок']) and 'Киров' in line.lower() or 'Киров' in md[:500]:
                if 5 < len(line) < 100 and not line.startswith('[') and not line.startswith('!'):
                    info['address'] = line.strip().rstrip(',') + (', Киров' if 'Киров' not in line else '')
                    break

    return info


async def main():
    import aiosqlite

    db_path = DB_PATH
    conn_sync = __import__('sqlite3').connect(db_path)
    conn_sync.row_factory = __import__('sqlite3').Row

    cur = conn_sync.cursor()

    # 1. Enrich Chibbis venues without proper address
    cur.execute("""
        SELECT id, name, address, tags_json, lat, phone
        FROM venues
        WHERE tags_json LIKE '%chibbis%'
        AND (address = 'Киров' OR address IS NULL OR lat IS NULL)
    """)
    chibbis_venues = cur.fetchall()
    logger.info("Chibbis venues needing address: %d", len(chibbis_venues))

    for v in chibbis_venues:
        tags = json.loads(v['tags_json']) if v['tags_json'] else {}
        chibbis_url = tags.get('chibbis_url', '')
        slug = chibbis_url.split('/restaurant/')[-1].split('/')[0] if '/restaurant/' in chibbis_url else None
        if not slug:
            continue

        info = await get_chibbis_address(slug)
        logger.info("  %s: %s", v['name'], info)

        updates = []
        params = []
        if info.get('address') and (v['address'] == 'Киров' or v['address'] is None):
            updates.append("address = ?")
            params.append(info['address'])
        if info.get('phone') and not v['phone']:
            updates.append("phone = ?")
            params.append(info['phone'])

        if updates:
            params.append(v['id'])
            cur.execute(f"UPDATE venues SET {', '.join(updates)} WHERE id = ?", params)

        await asyncio.sleep(0.5)

    conn_sync.commit()

    # 2. Geocode all venues without coordinates
    cur.execute("SELECT id, name, address FROM venues WHERE lat IS NULL AND address IS NOT NULL AND address != 'Киров'")
    to_geocode = cur.fetchall()
    logger.info("\nGeocoding %d venues...", len(to_geocode))

    geocoded = 0
    for v in to_geocode:
        addr = v['address']
        if not addr or addr == 'Киров':
            continue

        geo = await geocode_address(addr)
        if geo:
            lat, lon = geo[0], geo[1]
            cur.execute("UPDATE venues SET lat = ?, lon = ? WHERE id = ?", (lat, lon, v['id']))
            geocoded += 1
            logger.info("  Geocoded: %s → %.4f, %.4f", v['name'], lat, lon)
        else:
            logger.warning("  Failed: %s (%s)", v['name'], addr)

        # Nominatim rate limit: 1 req/sec
        await asyncio.sleep(1.1)

    conn_sync.commit()

    # 3. Generate yandex_maps_url for venues without it
    cur.execute("SELECT id, name, address FROM venues WHERE yandex_maps_url IS NULL AND address IS NOT NULL")
    no_yandex = cur.fetchall()
    for v in no_yandex:
        yurl = f"https://yandex.ru/maps/?text={quote(v['name'] + ' ' + (v['address'] or 'Киров'))}"
        cur.execute("UPDATE venues SET yandex_maps_url = ? WHERE id = ?", (yurl, v['id']))
    logger.info("Added yandex_maps_url for %d venues", len(no_yandex))

    conn_sync.commit()

    # Stats
    cur.execute("SELECT COUNT(*) FROM venues WHERE lat IS NULL")
    still_no_coords = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM venues WHERE address IS NULL OR address = 'Киров'")
    still_no_addr = cur.fetchone()[0]

    conn_sync.close()

    logger.info("\n=== DONE ===")
    logger.info("Geocoded: %d", geocoded)
    logger.info("Still no coords: %d", still_no_coords)
    logger.info("Still no address: %d", still_no_addr)


if __name__ == "__main__":
    asyncio.run(main())
