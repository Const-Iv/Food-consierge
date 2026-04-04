#!/usr/bin/env python3
"""
Scrape individual 2GIS venue pages to enrich: cuisine, phone, avg_check, rating, tags, address.
Only processes venues that have a maps_url (2GIS link) but missing data.
"""
import asyncio
import json
import logging
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot.services.parser.firecrawl import scrape
from bot.services.geocoder import geocode_address

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("enrich_2gis")

DB = os.environ.get("DB_PATH", "data/food_concierge.db")

_CUISINE_RE = re.compile(
    r"(Итальянская|Русская|Японская|Европейская|Грузинская|Восточная|"
    r"Средиземноморская|Рыбная|Авторская|Кавказская|Американская|"
    r"Французская|Китайская|Индийская|Мексиканская|Паназиатская|"
    r"Корейская|Тайская|Вьетнамская|Турецкая|Узбекская|Армянская) кухня",
    re.IGNORECASE,
)
_CHECK_RE = re.compile(r"(?:Средний чек|Чек)[:\s]+(\d[\d\s]*)\s*₽", re.IGNORECASE)
_RATING_RE = re.compile(r"(\d[.,]\d)\s*/\s*5|(?:Рейтинг|Оценка)[:\s]*(\d[.,]\d)")
_PHONE_RE = re.compile(r"tel:(\+?[\d][\d\s\-\(\)]{6,18})")
_WIFI_RE = re.compile(r"\bWi-Fi\b", re.IGNORECASE)
_TAKEAWAY_RE = re.compile(r"\bна\s*вынос\b|\bтейкэвей\b|\bнавынос\b|\bзаказ навынос\b", re.IGNORECASE)
_DELIVERY_RE = re.compile(r"\bДоставка\b", re.IGNORECASE)
_RESERVE_RE = re.compile(r"\bбронирование\b|\bрезерв\b", re.IGNORECASE)
_CATEGORY_RE = re.compile(
    r"\b(Ресторан|Кафе|Бар|Паб|Столовая|Кофейня|Пиццерия|Кондитерская|"
    r"Пекарня|Суши-бар|Фастфуд|Бистро|Шашлычная|Блинная|Пельменная|Чайхана)\b",
    re.IGNORECASE,
)
# Description extraction: "О компании" or similar section
_DESCRIPTION_RE = re.compile(
    r'(?:О компании|О заведении|Описание)\s*\n+([\s\S]{30,500}?)(?:\n\n|\n#|\n\*\*)',
    re.IGNORECASE,
)

# Working hours extraction
_HOURS_SINGLE_RE = re.compile(
    r'(пн|вт|ср|чт|пт|сб|вс)[\s.:]*(\d{1,2}:\d{2})\s*[-–—]\s*(\d{1,2}:\d{2})',
    re.IGNORECASE,
)
_HOURS_RANGE_RE = re.compile(
    r'(пн|вт|ср|чт|пт|сб|вс)\s*[-–—]\s*(пн|вт|ср|чт|пт|сб|вс)[\s.:]*(\d{1,2}:\d{2})\s*[-–—]\s*(\d{1,2}:\d{2})',
    re.IGNORECASE,
)
_HOURS_DAILY_RE = re.compile(
    r'(?:ежедневно|круглосуточно|каждый день)[\s.:]*(\d{1,2}:\d{2})\s*[-–—]\s*(\d{1,2}:\d{2})',
    re.IGNORECASE,
)
_HOURS_CLOSED_RE = re.compile(
    r'(пн|вт|ср|чт|пт|сб|вс)[\s.:]*(?:выходной|закрыто)',
    re.IGNORECASE,
)
_DAY_MAP = {
    'пн': 0, 'вт': 1, 'ср': 2, 'чт': 3, 'пт': 4, 'сб': 5, 'вс': 6,
    'понедельник': 0, 'вторник': 1, 'среда': 2, 'четверг': 3,
    'пятница': 4, 'суббота': 5, 'воскресенье': 6,
}

# Address extraction: 2GIS embeds address as JSON field "addressName"
_ADDR_JSON_RE = re.compile(r'"addressName"\s*:\s*"([^"]{5,80})"')
# Fallback: plain text pattern like "Киров, ул. Ленина, 5" or "ул. Ленина, 5, Киров"
_ADDR_TEXT_RE = re.compile(
    r'(?:г\.?\s*)?Киров,\s*((?:ул\.|пр\.|пл\.|б-р|пер\.|д\.|[А-Я][а-яё]+\.?)\s*[^"<\n]{3,60})',
    re.IGNORECASE,
)
# Placeholder addresses that should be replaced
_PLACEHOLDER_ADDRS = {"Киров", "Киров (доставка)"}


def parse_2gis_venue_page(md: str) -> dict:
    """Extract enrichment data from a 2GIS venue detail page."""
    info = {}

    cuisine_m = _CUISINE_RE.search(md)
    if cuisine_m:
        info["cuisine"] = cuisine_m.group(0).strip()

    check_m = _CHECK_RE.search(md)
    if check_m:
        info["avg_check"] = int(check_m.group(1).replace(" ", ""))

    rating_m = _RATING_RE.search(md)
    if rating_m:
        val = (rating_m.group(1) or rating_m.group(2)).replace(",", ".")
        info["rating_2gis"] = float(val)

    phone_m = _PHONE_RE.search(md)
    if phone_m:
        info["phone"] = phone_m.group(1).strip()

    # Tags
    info["wifi"] = bool(_WIFI_RE.search(md))
    info["takeaway"] = bool(_TAKEAWAY_RE.search(md))
    info["delivery"] = bool(_DELIVERY_RE.search(md))
    info["reservations"] = bool(_RESERVE_RE.search(md))

    # Venue category
    cat_m = _CATEGORY_RE.search(md)
    if cat_m:
        info["category_2gis"] = cat_m.group(1)

    # Address extraction — prefer JSON field, fallback to text pattern
    addr_m = _ADDR_JSON_RE.search(md)
    if addr_m:
        raw_addr = addr_m.group(1).strip()
        # Normalize: ensure city prefix
        if "Киров" not in raw_addr:
            raw_addr = f"Киров, {raw_addr}"
        info["address"] = raw_addr
    else:
        addr_m = _ADDR_TEXT_RE.search(md)
        if addr_m:
            info["address"] = f"Киров, {addr_m.group(1).strip()}"

    # Description extraction
    desc_m = _DESCRIPTION_RE.search(md)
    if desc_m:
        desc_text = desc_m.group(1).strip()
        # Clean up markdown artifacts
        desc_text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', desc_text)  # links
        desc_text = re.sub(r'\*+', '', desc_text)  # bold/italic
        desc_text = desc_text.strip()
        if len(desc_text) >= 30:
            info["description_2gis"] = desc_text

    # Working hours extraction
    hours = []
    seen_days = set()

    # 1) Range patterns like "пн-пт 10:00–22:00"
    for m in _HOURS_RANGE_RE.finditer(md):
        day_from = _DAY_MAP.get(m.group(1).lower())
        day_to = _DAY_MAP.get(m.group(2).lower())
        if day_from is not None and day_to is not None:
            d = day_from
            while True:
                if d not in seen_days:
                    hours.append({"weekday": d, "open_time": m.group(3), "close_time": m.group(4)})
                    seen_days.add(d)
                if d == day_to:
                    break
                d = (d + 1) % 7

    # 2) "ежедневно 10:00–22:00"
    for m in _HOURS_DAILY_RE.finditer(md):
        for d in range(7):
            if d not in seen_days:
                hours.append({"weekday": d, "open_time": m.group(1), "close_time": m.group(2)})
                seen_days.add(d)

    # 3) Single-day patterns "пн 10:00–22:00"
    for m in _HOURS_SINGLE_RE.finditer(md):
        d = _DAY_MAP.get(m.group(1).lower())
        if d is not None and d not in seen_days:
            hours.append({"weekday": d, "open_time": m.group(2), "close_time": m.group(3)})
            seen_days.add(d)

    # 4) Closed days "пн выходной"
    for m in _HOURS_CLOSED_RE.finditer(md):
        d = _DAY_MAP.get(m.group(1).lower())
        if d is not None and d not in seen_days:
            hours.append({"weekday": d, "open_time": None, "close_time": None, "is_closed": True})
            seen_days.add(d)

    if hours:
        info["hours"] = sorted(hours, key=lambda h: h["weekday"])

    return info


async def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Migration: add description_2gis column if missing
    try:
        cur.execute("ALTER TABLE venues ADD COLUMN description_2gis TEXT")
        conn.commit()
        logger.info("Added column: venues.description_2gis")
    except sqlite3.OperationalError:
        pass  # column already exists

    # Ensure venue_hours table exists
    cur.execute("""
        CREATE TABLE IF NOT EXISTS venue_hours (
            venue_id INTEGER NOT NULL,
            weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6),
            open_time TEXT,
            close_time TEXT,
            is_closed INTEGER DEFAULT 0,
            PRIMARY KEY (venue_id, weekday),
            FOREIGN KEY (venue_id) REFERENCES venues(id)
        )
    """)
    conn.commit()

    # Get venues with 2GIS URL and missing cuisine OR phone OR avg_check OR placeholder address
    cur.execute("""
        SELECT id, name, maps_url, cuisine, phone, avg_check, tags_json, rating_2gis,
               address, lat, lon, description_2gis
        FROM venues
        WHERE maps_url IS NOT NULL AND maps_url LIKE '%2gis%'
        AND (
            cuisine IS NULL OR phone IS NULL OR avg_check IS NULL OR rating_2gis IS NULL
            OR address IS NULL OR address IN ('Киров', 'Киров (доставка)')
            OR lat IS NULL OR description_2gis IS NULL
        )
        ORDER BY id
    """)
    venues = cur.fetchall()
    logger.info("Venues to enrich from 2GIS: %d", len(venues))

    enriched = 0
    for v in venues:
        url = v["maps_url"]
        if not url:
            continue

        md = await scrape(url)
        if not md:
            logger.warning("Empty: %s", v["name"])
            await asyncio.sleep(0.5)
            continue

        info = parse_2gis_venue_page(md)

        updates = []
        params = []

        if info.get("cuisine") and not v["cuisine"]:
            updates.append("cuisine = ?")
            params.append(info["cuisine"])
        if info.get("avg_check") and not v["avg_check"]:
            updates.append("avg_check = ?")
            params.append(info["avg_check"])
        if info.get("phone") and not v["phone"]:
            updates.append("phone = ?")
            params.append(info["phone"])
        if info.get("rating_2gis") and not v["rating_2gis"]:
            updates.append("rating_2gis = ?")
            params.append(info["rating_2gis"])
        if info.get("description_2gis") and not v["description_2gis"]:
            updates.append("description_2gis = ?")
            params.append(info["description_2gis"])

        # Update address if current one is a placeholder or NULL
        new_address = info.get("address")
        current_addr = v["address"]
        needs_addr_update = (
            new_address
            and new_address not in _PLACEHOLDER_ADDRS
            and (current_addr is None or current_addr in _PLACEHOLDER_ADDRS)
        )
        if needs_addr_update:
            updates.append("address = ?")
            params.append(new_address)
            logger.info("  %s: address -> %s", v["name"], new_address)

        # Update tags
        try:
            tags = json.loads(v["tags_json"]) if v["tags_json"] else {}
        except json.JSONDecodeError:
            tags = {}

        changed_tags = False
        for key in ("wifi", "takeaway", "delivery", "reservations"):
            if info.get(key) and not tags.get(key):
                tags[key] = True
                changed_tags = True
        if info.get("category_2gis"):
            tags["category_2gis"] = info["category_2gis"]
            changed_tags = True

        if changed_tags:
            updates.append("tags_json = ?")
            params.append(json.dumps(tags, ensure_ascii=False))

        if updates:
            params.append(v["id"])
            cur.execute(f"UPDATE venues SET {', '.join(updates)} WHERE id = ?", params)
            enriched += 1
            logger.info("  %s: %s", v["name"], {k: v for k, v in info.items() if v})

        # Geocode if we have/got a real address but still missing coordinates
        addr_for_geo = new_address if needs_addr_update else current_addr
        if addr_for_geo and addr_for_geo not in _PLACEHOLDER_ADDRS and not v["lat"]:
            conn.commit()  # flush address write first
            await asyncio.sleep(1.1)  # Nominatim rate-limit
            geo = await geocode_address(addr_for_geo)
            if geo:
                cur.execute("UPDATE venues SET lat=?, lon=? WHERE id=?", (geo[0], geo[1], v["id"]))
                conn.commit()
                logger.info("  %s: geocoded -> %.4f,%.4f", v["name"], geo[0], geo[1])
            else:
                logger.warning("  %s: geocode FAILED for '%s'", v["name"], addr_for_geo)

        # Save working hours
        if info.get("hours"):
            for h in info["hours"]:
                cur.execute(
                    "INSERT OR REPLACE INTO venue_hours (venue_id, weekday, open_time, close_time, is_closed) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (v["id"], h["weekday"], h.get("open_time"), h.get("close_time"), int(h.get("is_closed", False))),
                )
            logger.info("  %s: saved %d hours entries", v["name"], len(info["hours"]))

        # Commit every 10 venues
        if enriched % 10 == 0 and enriched > 0:
            conn.commit()

        await asyncio.sleep(0.3)

    conn.commit()

    # Final stats
    cur.execute("SELECT COUNT(*) FROM venues WHERE cuisine IS NULL")
    no_cuisine = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM venues WHERE phone IS NULL OR phone = ''")
    no_phone = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM venues WHERE avg_check IS NULL")
    no_check = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM venues WHERE rating_2gis IS NOT NULL")
    with_rating = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM venues WHERE lat IS NULL")
    no_coords = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM venues WHERE address IN ('Киров', 'Киров (доставка)') OR address IS NULL")
    placeholder_addrs = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM venues WHERE description_2gis IS NOT NULL AND description_2gis != ''")
    with_desc = cur.fetchone()[0]
    cur.execute("SELECT COUNT(DISTINCT venue_id) FROM venue_hours")
    with_hours = cur.fetchone()[0]
    conn.close()

    logger.info("=== DONE ===")
    logger.info("Enriched: %d venues", enriched)
    logger.info("Still no cuisine: %d", no_cuisine)
    logger.info("Still no phone: %d", no_phone)
    logger.info("Still no avg_check: %d", no_check)
    logger.info("With 2GIS rating: %d", with_rating)
    logger.info("Still no coordinates: %d", no_coords)
    logger.info("Still placeholder address: %d", placeholder_addrs)
    logger.info("With 2GIS description: %d", with_desc)
    logger.info("With working hours: %d", with_hours)


if __name__ == "__main__":
    asyncio.run(main())
