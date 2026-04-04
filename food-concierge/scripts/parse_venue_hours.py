#!/usr/bin/env python3
"""
Parse working hours from venue descriptions and save to venue_hours table.

Reads venue.description and venue.description_2gis fields, extracts
working hours using regex patterns for common Russian formats, and
inserts into venue_hours (INSERT OR REPLACE).

Usage:
    python scripts/parse_venue_hours.py              # dry run (shows what would be saved)
    python scripts/parse_venue_hours.py --apply      # write to DB
"""
import asyncio
import logging
import os
import re
import sys

import aiosqlite

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("parse_venue_hours")

DB = os.environ.get("DB_PATH", "food_concierge.db")

# ── Day mapping ────────────────────────────────────────────────────

_DAY_MAP = {
    "пн": 0, "вт": 1, "ср": 2, "чт": 3, "пт": 4, "сб": 5, "вс": 6,
    "понедельник": 0, "вторник": 1, "среда": 2, "четверг": 3,
    "пятница": 4, "суббота": 5, "воскресенье": 6,
}

# ── Time normalization ─────────────────────────────────────────────

def _normalize_time(t: str) -> str:
    """Normalize time string to HH:MM format.
    '10' -> '10:00', '8:30' -> '08:30', '10:00' -> '10:00', '24' -> '00:00'
    """
    t = t.strip().replace(".", ":")
    if ":" in t:
        parts = t.split(":")
        h, m = int(parts[0]), int(parts[1])
    else:
        h, m = int(t), 0
    if h == 24:
        h = 0
    return f"{h:02d}:{m:02d}"


# ── Regex patterns ─────────────────────────────────────────────────

# Day range + time: "Пн-Пт 8:30-23:00" or "Пн–Сб 10:00 – 22:00"
_RANGE_TIME_RE = re.compile(
    r"(пн|вт|ср|чт|пт|сб|вс)\s*[-–—]\s*(пн|вт|ср|чт|пт|сб|вс)"
    r"[:\s.]*(\d{1,2}(?:[:.]\d{2})?)\s*[-–—]\s*(\d{1,2}(?:[:.]\d{2})?)",
    re.IGNORECASE,
)

# Single day + time: "Пн 10:00-22:00" or "Вс: 11:00–23:00"
_SINGLE_DAY_TIME_RE = re.compile(
    r"(пн|вт|ср|чт|пт|сб|вс)[:\s.]+(\d{1,2}(?:[:.]\d{2})?)\s*[-–—]\s*(\d{1,2}(?:[:.]\d{2})?)",
    re.IGNORECASE,
)

# Daily: "Ежедневно 10:00-22:00" or "ежедневно: с 10 до 23"
_DAILY_TIME_RE = re.compile(
    r"(?:ежедневно|каждый\s+день)[:\s]*(?:с\s+)?(\d{1,2}(?:[:.]\d{2})?)\s*(?:[-–—]|до)\s*(\d{1,2}(?:[:.]\d{2})?)",
    re.IGNORECASE,
)

# "круглосуточно" — 24/7
_ROUND_THE_CLOCK_RE = re.compile(r"круглосуточно", re.IGNORECASE)

# "с 10:00 до 23:00" (no day specified → all days)
_FROM_TO_RE = re.compile(
    r"с\s+(\d{1,2}(?:[:.]\d{2})?)\s+до\s+(\d{1,2}(?:[:.]\d{2})?)",
    re.IGNORECASE,
)

# Closed day: "Пн выходной" or "Пн — выходной" or "Пн: закрыто"
_CLOSED_RE = re.compile(
    r"(пн|вт|ср|чт|пт|сб|вс)[:\s–—-]*(?:выходной|закрыто|не\s+работ)",
    re.IGNORECASE,
)


def _day_range(day_from: int, day_to: int) -> list[int]:
    """Generate list of weekday numbers from day_from to day_to (wrapping around)."""
    days = []
    d = day_from
    while True:
        days.append(d)
        if d == day_to:
            break
        d = (d + 1) % 7
    return days


def parse_hours_from_text(text: str) -> list[dict]:
    """Extract working hours entries from a Russian text description.

    Returns list of dicts: {weekday, open_time, close_time, is_closed}
    """
    if not text:
        return []

    hours = []
    seen_days: set[int] = set()

    # 1) Day range patterns: "Пн-Пт 10:00-22:00"
    for m in _RANGE_TIME_RE.finditer(text):
        day_from = _DAY_MAP.get(m.group(1).lower())
        day_to = _DAY_MAP.get(m.group(2).lower())
        if day_from is not None and day_to is not None:
            open_t = _normalize_time(m.group(3))
            close_t = _normalize_time(m.group(4))
            for d in _day_range(day_from, day_to):
                if d not in seen_days:
                    hours.append({
                        "weekday": d, "open_time": open_t,
                        "close_time": close_t, "is_closed": 0,
                    })
                    seen_days.add(d)

    # 2) "Ежедневно 10:00-22:00" / "Каждый день с 10 до 23"
    for m in _DAILY_TIME_RE.finditer(text):
        open_t = _normalize_time(m.group(1))
        close_t = _normalize_time(m.group(2))
        for d in range(7):
            if d not in seen_days:
                hours.append({
                    "weekday": d, "open_time": open_t,
                    "close_time": close_t, "is_closed": 0,
                })
                seen_days.add(d)

    # 3) "круглосуточно"
    if _ROUND_THE_CLOCK_RE.search(text) and not seen_days:
        for d in range(7):
            hours.append({
                "weekday": d, "open_time": "00:00",
                "close_time": "00:00", "is_closed": 0,
            })
            seen_days.add(d)

    # 4) Single-day: "Вс 11:00-23:00"
    for m in _SINGLE_DAY_TIME_RE.finditer(text):
        d = _DAY_MAP.get(m.group(1).lower())
        if d is not None and d not in seen_days:
            open_t = _normalize_time(m.group(2))
            close_t = _normalize_time(m.group(3))
            hours.append({
                "weekday": d, "open_time": open_t,
                "close_time": close_t, "is_closed": 0,
            })
            seen_days.add(d)

    # 5) "с 10:00 до 23:00" — applies to all unfilled days
    for m in _FROM_TO_RE.finditer(text):
        # Only apply if no range/daily patterns were found (avoids overwriting)
        open_t = _normalize_time(m.group(1))
        close_t = _normalize_time(m.group(2))
        for d in range(7):
            if d not in seen_days:
                hours.append({
                    "weekday": d, "open_time": open_t,
                    "close_time": close_t, "is_closed": 0,
                })
                seen_days.add(d)
        break  # only use first "с ... до ..."

    # 6) Closed days: "Пн выходной"
    for m in _CLOSED_RE.finditer(text):
        d = _DAY_MAP.get(m.group(1).lower())
        if d is not None and d not in seen_days:
            hours.append({
                "weekday": d, "open_time": None,
                "close_time": None, "is_closed": 1,
            })
            seen_days.add(d)

    return sorted(hours, key=lambda h: h["weekday"])


async def main():
    apply = "--apply" in sys.argv

    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row

        # Ensure venue_hours table exists (in case migrations haven't run)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS venue_hours (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                venue_id INTEGER NOT NULL REFERENCES venues(id),
                weekday INTEGER NOT NULL,
                open_time TEXT,
                close_time TEXT,
                is_closed INTEGER DEFAULT 0,
                special_rules TEXT,
                UNIQUE(venue_id, weekday)
            )
        """)

        # Ensure description columns exist
        for col in ("description", "description_2gis"):
            try:
                await db.execute(f"ALTER TABLE venues ADD COLUMN {col} TEXT")
            except Exception:
                pass  # already exists
        await db.commit()

        # Read all active venues with their text fields
        async with db.execute(
            "SELECT id, name, description, description_2gis FROM venues WHERE is_active = 1"
        ) as cur:
            venues = [dict(r) for r in await cur.fetchall()]

        logger.info("Total active venues: %d", len(venues))

        total_parsed = 0
        total_entries = 0
        skipped_already = 0

        for v in venues:
            vid = v["id"]
            name = v["name"]

            # Combine description sources (prefer VK description, fallback to 2GIS)
            texts = []
            if v.get("description"):
                texts.append(v["description"])
            if v.get("description_2gis"):
                texts.append(v["description_2gis"])

            if not texts:
                continue

            # Try parsing from each text source
            hours = []
            for text in texts:
                hours = parse_hours_from_text(text)
                if hours:
                    break  # use first source that yields results

            if not hours:
                continue

            # Check if venue already has hours (skip unless --apply overwrites)
            async with db.execute(
                "SELECT COUNT(*) FROM venue_hours WHERE venue_id = ?", (vid,)
            ) as cur:
                existing = (await cur.fetchone())[0]

            if existing and not apply:
                skipped_already += 1
                continue

            total_parsed += 1
            total_entries += len(hours)

            if apply:
                for h in hours:
                    await db.execute(
                        "INSERT OR REPLACE INTO venue_hours "
                        "(venue_id, weekday, open_time, close_time, is_closed) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (vid, h["weekday"], h["open_time"], h["close_time"], h["is_closed"]),
                    )
                logger.info("  %-40s %d entries saved", name, len(hours))
            else:
                days_label = {0: "Пн", 1: "Вт", 2: "Ср", 3: "Чт", 4: "Пт", 5: "Сб", 6: "Вс"}
                parts = []
                for h in hours:
                    dl = days_label[h["weekday"]]
                    if h["is_closed"]:
                        parts.append(f"{dl}: выходной")
                    else:
                        parts.append(f"{dl}: {h['open_time']}-{h['close_time']}")
                logger.info("  %-40s %s", name, " | ".join(parts))

        if apply:
            await db.commit()

        # Stats
        async with db.execute("SELECT COUNT(DISTINCT venue_id) FROM venue_hours") as cur:
            total_with_hours = (await cur.fetchone())[0]

        logger.info("=" * 60)
        logger.info("Venues with descriptions: %d / %d",
                     sum(1 for v in venues if v.get("description") or v.get("description_2gis")),
                     len(venues))
        logger.info("Hours parsed this run: %d venues, %d entries", total_parsed, total_entries)
        if skipped_already:
            logger.info("Skipped (already have hours): %d", skipped_already)
        logger.info("Total venues with hours in DB: %d", total_with_hours)
        if not apply and total_parsed:
            logger.info("DRY RUN — use --apply to write to DB")


if __name__ == "__main__":
    asyncio.run(main())
