#!/usr/bin/env python3
"""
Extract phone numbers from 2GIS venue pages using httpx (no Firecrawl).
Also extracts avg_check and cuisine when missing.
"""
import asyncio
import logging
import os
import re
import sqlite3

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("enrich_phones")

DB = os.environ.get("DB_PATH", "food_concierge.db")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9",
}

_FIRM_ID_RE = re.compile(r'/firm/(\d+)')
_PHONE_RE = re.compile(r'tel:(\+?[\d][\d\s\-\(\)]{6,18})')
_CHECK_RE = re.compile(r'(?:Средний чек|Чек)[:\s]+(\d[\d\s]*)\s*₽', re.IGNORECASE)
_CUISINE_RE = re.compile(
    r"(Итальянская|Русская|Японская|Европейская|Грузинская|Восточная|"
    r"Средиземноморская|Рыбная|Авторская|Кавказская|Американская|"
    r"Французская|Китайская|Индийская|Мексиканская|Паназиатская|"
    r"Корейская|Тайская|Вьетнамская|Турецкая|Узбекская|Армянская) кухня",
    re.IGNORECASE,
)
_RATING_RE = re.compile(r'"value":([\d.]+),"count":\d+,"type":"2gis"')


def normalize_phone(phone: str) -> str:
    """Normalize phone to +7XXXXXXXXXX format."""
    digits = re.sub(r'[^\d+]', '', phone)
    if digits.startswith('8') and len(digits) == 11:
        digits = '+7' + digits[1:]
    elif digits.startswith('7') and len(digits) == 11:
        digits = '+' + digits
    elif not digits.startswith('+') and len(digits) == 10:
        digits = '+7' + digits
    return digits


async def fetch_page(client: httpx.AsyncClient, url: str) -> str | None:
    try:
        resp = await client.get(url, timeout=20)
        if resp.status_code == 200 and len(resp.text) > 5000:
            return resp.text
    except Exception as e:
        logger.debug("Fetch error %s: %s", url, e)
    return None


def parse_details(html: str) -> dict:
    info = {}

    phones = _PHONE_RE.findall(html)
    if phones:
        info["phone"] = normalize_phone(phones[0])

    check_m = _CHECK_RE.search(html)
    if check_m:
        info["avg_check"] = int(check_m.group(1).replace(" ", ""))

    cuisine_m = _CUISINE_RE.search(html)
    if cuisine_m:
        info["cuisine"] = cuisine_m.group(0).strip()

    rating_m = _RATING_RE.search(html)
    if rating_m:
        info["rating_2gis"] = float(rating_m.group(1))

    return info


async def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("""
        SELECT id, name, maps_url, phone, avg_check, cuisine, rating_2gis, address
        FROM venues
        WHERE is_active = 1
          AND maps_url IS NOT NULL
          AND maps_url LIKE '%2gis%'
          AND (phone IS NULL OR phone = '' OR avg_check IS NULL OR cuisine IS NULL OR rating_2gis IS NULL)
        ORDER BY id
    """)
    venues = [dict(v) for v in cur.fetchall()]
    logger.info("Venues to enrich: %d", len(venues))

    enriched = 0
    counts = {"phone": 0, "avg_check": 0, "cuisine": 0, "rating_2gis": 0}

    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=20) as client:
        for i, v in enumerate(venues, 1):
            maps_url = v["maps_url"] or ""

            # Try direct URL first, then extract firm_id for canonical URL
            firm_m = _FIRM_ID_RE.search(maps_url)
            if firm_m:
                firm_url = f"https://2gis.ru/kirov/firm/{firm_m.group(1)}"
            else:
                firm_url = maps_url

            logger.info("[%d/%d] %s", i, len(venues), v["name"])
            html = await fetch_page(client, firm_url)

            if not html:
                logger.info("  No response, skipping")
                await asyncio.sleep(0.5)
                continue

            info = parse_details(html)

            updates = []
            params = []

            if info.get("phone") and not v["phone"]:
                updates.append("phone = ?")
                params.append(info["phone"])
                counts["phone"] += 1

            if info.get("avg_check") and not v["avg_check"]:
                updates.append("avg_check = ?")
                params.append(info["avg_check"])
                counts["avg_check"] += 1

            if info.get("cuisine") and not v["cuisine"]:
                updates.append("cuisine = ?")
                params.append(info["cuisine"])
                counts["cuisine"] += 1

            if info.get("rating_2gis") and not v["rating_2gis"]:
                updates.append("rating_2gis = ?")
                params.append(info["rating_2gis"])
                counts["rating_2gis"] += 1

            if updates:
                params.append(v["id"])
                cur.execute(f"UPDATE venues SET {', '.join(updates)} WHERE id = ?", params)
                enriched += 1
                logger.info("  Found: %s", {k: info[k] for k in info if info[k]})
            else:
                logger.info("  Nothing new (found: %s)", info)

            if enriched % 10 == 0 and enriched > 0:
                conn.commit()

            await asyncio.sleep(0.4)

    conn.commit()

    cur.execute("SELECT COUNT(*) FROM venues WHERE phone IS NULL OR phone = ''")
    no_phone = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM venues WHERE avg_check IS NULL")
    no_check = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM venues WHERE cuisine IS NULL")
    no_cuisine = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM venues WHERE rating_2gis IS NOT NULL")
    with_rating = cur.fetchone()[0]
    conn.close()

    logger.info("=== DONE ===")
    logger.info("Enriched: %d venues", enriched)
    logger.info("  Phone:    +%d (still missing: %d)", counts["phone"], no_phone)
    logger.info("  Avg check:+%d (still missing: %d)", counts["avg_check"], no_check)
    logger.info("  Cuisine:  +%d (still missing: %d)", counts["cuisine"], no_cuisine)
    logger.info("  Rating:   +%d (with rating: %d)", counts["rating_2gis"], with_rating)


if __name__ == "__main__":
    asyncio.run(main())
