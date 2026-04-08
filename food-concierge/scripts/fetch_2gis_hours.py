#!/usr/bin/env python3
"""
Fetch working hours from 2GIS venue pages and populate venue_hours table.

Only processes venues that have maps_url (2GIS link) but no hours yet.
Scrapes 2GIS pages directly (no Firecrawl needed — schedule JSON is SSR).

Usage:
    python3 scripts/fetch_2gis_hours.py [--dry-run] [--limit N] [--force]

Env:
    DB_PATH — path to food_concierge.db
"""
import argparse
import json
import logging
import os
import re
import sqlite3
import time

import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

DB_PATH = os.environ.get("DB_PATH", "/root/food-concierge/data/food_concierge.db")

REQUEST_DELAY = 1.5  # seconds between requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ru-RU,ru;q=0.9",
}

# 2GIS day names → weekday int (0=Mon ... 6=Sun)
_DAY_MAP = {
    "Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3,
    "Fri": 4, "Sat": 5, "Sun": 6,
}


def extract_schedule(html: str) -> dict | None:
    """Extract 2GIS schedule JSON from page HTML."""
    idx = html.find('"schedule":{')
    if idx < 0:
        return None
    start = idx + len('"schedule":')
    depth = 0
    end = start
    for i, ch in enumerate(html[start:], start):
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    sched_str = html[start:end]
    try:
        return json.loads(sched_str)
    except json.JSONDecodeError:
        return None


def schedule_to_rows(venue_id: int, schedule: dict) -> list[dict]:
    """Convert 2GIS schedule dict to venue_hours rows."""
    rows = []
    for day_name, day_data in schedule.items():
        weekday = _DAY_MAP.get(day_name)
        if weekday is None:
            continue
        hours = day_data.get("working_hours") or []
        if not hours:
            # Closed day
            rows.append({
                "venue_id": venue_id,
                "weekday": weekday,
                "open_time": None,
                "close_time": None,
                "is_closed": 1,
            })
        else:
            # Use first interval (most venues have one)
            h = hours[0]
            rows.append({
                "venue_id": venue_id,
                "weekday": weekday,
                "open_time": h.get("from"),
                "close_time": h.get("to"),
                "is_closed": 0,
            })
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Don't write to DB")
    parser.add_argument("--limit", type=int, default=0, help="Max venues to process")
    parser.add_argument("--force", action="store_true", help="Re-scrape even if hours exist")
    args = parser.parse_args()

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    # Ensure table exists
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
    con.commit()

    if args.force:
        where_hours = ""
    else:
        where_hours = "AND id NOT IN (SELECT DISTINCT venue_id FROM venue_hours)"

    cur.execute(f"""
        SELECT id, name, maps_url
        FROM venues
        WHERE is_active=1
          AND maps_url IS NOT NULL
          AND maps_url LIKE '%2gis%'
          {where_hours}
        ORDER BY id
    """)
    venues = cur.fetchall()

    if args.limit:
        venues = venues[: args.limit]

    log.info("Venues to process: %d", len(venues))

    ok = 0
    skipped = 0
    failed = 0

    for v in venues:
        vid = v["id"]
        name = v["name"]
        url = v["maps_url"]
        # Use firm page (not reviews tab)
        url = re.sub(r"/tab/.*$", "", url)

        log.info("[%d] %s — %s", vid, name, url)

        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            resp.raise_for_status()
        except Exception as e:
            log.warning("  fetch error: %s", e)
            failed += 1
            time.sleep(REQUEST_DELAY)
            continue

        schedule = extract_schedule(resp.text)
        if not schedule:
            log.warning("  no schedule found in HTML")
            skipped += 1
            time.sleep(REQUEST_DELAY)
            continue

        rows = schedule_to_rows(vid, schedule)
        log.info("  → %d day rows (days: %s)", len(rows),
                 ", ".join(sorted(r["open_time"] or "closed" and d
                                  for r, d in zip(rows, [list(_DAY_MAP.keys())[r["weekday"]] for r in rows]))))

        if not args.dry_run:
            for row in rows:
                cur.execute("""
                    INSERT OR REPLACE INTO venue_hours
                        (venue_id, weekday, open_time, close_time, is_closed)
                    VALUES (?, ?, ?, ?, ?)
                """, (row["venue_id"], row["weekday"],
                      row["open_time"], row["close_time"], row["is_closed"]))
            con.commit()

        ok += 1
        time.sleep(REQUEST_DELAY)

    log.info("Done. ok=%d skipped=%d failed=%d", ok, skipped, failed)
    con.close()


if __name__ == "__main__":
    main()
