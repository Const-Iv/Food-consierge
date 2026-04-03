#!/usr/bin/env python3
"""
Timepad event parser for Kirov city.
Tries public API first, falls back to HTML scraping.

Usage: python3 parse_timepad.py [--db /path/to/db]
"""

import argparse
import json
import re
import sys
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, '/root/food-concierge/scripts')
from venue_matcher import get_db_connection, insert_event, match_venue

DB_PATH = '/root/food-concierge/data/food_concierge.db'

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'ru-RU,ru;q=0.9,en;q=0.5',
}

# Timepad API
API_URL = 'https://api.timepad.ru/v1/events'

# Category IDs on Timepad
# 452 = entertainment, 453 = food & drink, 370 = concerts, 371 = parties
CATEGORY_IDS = [452, 453, 370, 371, 374]  # 374 = education/masterclasses

CATEGORY_MAP = {
    452: 'other',       # entertainment
    453: 'other',       # food & drink
    370: 'live_music',  # concerts
    371: 'dj',          # parties
    374: 'masterclass', # education
}

# Scrape URLs
SCRAPE_URLS = [
    'https://timepad.ru/events/kirov/',
    'https://timepad.ru/afisha/kirov/',
]


def try_api(db_path: str, conn) -> tuple:
    """Try Timepad public API."""
    print("  Trying Timepad API...")
    inserted = 0
    skipped = 0

    today = datetime.now(timezone.utc).strftime('%Y-%m-%dT00:00:00+0000')

    for cat_id in CATEGORY_IDS:
        params = {
            'limit': 50,
            'skip': 0,
            'city': 'Киров',
            'category_ids': str(cat_id),
            'starts_at_min': today,
            'sort': '+starts_at',
            'fields': 'id,name,description_short,starts_at,ends_at,url,location,min_price,max_price,categories',
        }

        try:
            resp = requests.get(API_URL, params=params, headers=HEADERS, timeout=15)
            print(f"  API category {cat_id}: {resp.status_code}")

            if resp.status_code == 403:
                print("  API requires authentication. Falling back to scraping.")
                return inserted, skipped
            elif resp.status_code != 200:
                continue

            data = resp.json()
            events = data.get('values', [])
            print(f"  Got {len(events)} events from category {cat_id}")

            for ev in events:
                title = ev.get('name', '')
                if not title:
                    continue

                description = ev.get('description_short', '')
                if description:
                    description = re.sub(r'<[^>]+>', '', description)[:500]

                # Parse dates
                event_date = None
                event_time = None
                starts_at = ev.get('starts_at', '')
                if starts_at:
                    try:
                        dt = datetime.fromisoformat(starts_at.replace('Z', '+00:00'))
                        event_date = dt.strftime('%Y-%m-%d')
                        event_time = dt.strftime('%H:%M')
                    except ValueError:
                        pass

                # Location / venue
                location = ev.get('location', {}) or {}
                venue_name = location.get('name')
                if not venue_name:
                    venue_name = location.get('address')

                # Price
                min_price = ev.get('min_price')
                max_price = ev.get('max_price')
                price = None
                if min_price is not None:
                    if min_price == 0:
                        price = 'Бесплатно'
                    elif max_price and max_price != min_price:
                        price = f'{int(min_price)}-{int(max_price)} руб.'
                    else:
                        price = f'{int(min_price)} руб.'

                source_url = ev.get('url', '')
                category = CATEGORY_MAP.get(cat_id, 'other')

                day_of_week = None
                if event_date:
                    try:
                        day_of_week = datetime.strptime(event_date, '%Y-%m-%d').weekday()
                    except ValueError:
                        pass

                was_inserted = insert_event(
                    conn, db_path,
                    title=title,
                    description=description,
                    category=category,
                    event_date=event_date,
                    event_time=event_time,
                    day_of_week=day_of_week,
                    price=price,
                    source='timepad',
                    source_url=source_url,
                    venue_name_raw=venue_name,
                )
                if was_inserted:
                    inserted += 1
                else:
                    skipped += 1

        except Exception as e:
            print(f"  Error with category {cat_id}: {e}")

    return inserted, skipped


def scrape_html(db_path: str, conn) -> tuple:
    """Scrape Timepad event listing pages."""
    print("\n  Scraping Timepad HTML pages...")
    inserted = 0
    skipped = 0

    for url in SCRAPE_URLS:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15, allow_redirects=True)
            print(f"  {url} -> {resp.status_code} (final: {resp.url})")

            if resp.status_code != 200:
                continue

            soup = BeautifulSoup(resp.text, 'html.parser')

            # Try LD+JSON
            ld_scripts = soup.find_all('script', type='application/ld+json')
            for ld in ld_scripts:
                try:
                    data = json.loads(ld.string)
                    items = data if isinstance(data, list) else [data]
                    for item in items:
                        if item.get('@type') != 'Event':
                            continue
                        title = item.get('name', '')
                        if not title:
                            continue

                        event_date = None
                        event_time = None
                        start = item.get('startDate', '')
                        if start:
                            try:
                                dt = datetime.fromisoformat(start.replace('Z', '+00:00'))
                                event_date = dt.strftime('%Y-%m-%d')
                                event_time = dt.strftime('%H:%M')
                            except ValueError:
                                pass

                        location = item.get('location', {})
                        venue_name = location.get('name') if isinstance(location, dict) else None

                        was_inserted = insert_event(
                            conn, db_path,
                            title=title,
                            description=item.get('description', '')[:500] if item.get('description') else None,
                            category='other',
                            event_date=event_date,
                            event_time=event_time,
                            source='timepad',
                            source_url=item.get('url', url),
                            venue_name_raw=venue_name,
                        )
                        if was_inserted:
                            inserted += 1
                        else:
                            skipped += 1

                except (json.JSONDecodeError, AttributeError):
                    continue

            # Try event cards
            cards = soup.select('[class*="event"], a[href*="/event/"]')
            for card in cards:
                try:
                    title_el = card.select_one('h2, h3, [class*="title"], [class*="name"]')
                    title = title_el.get_text(strip=True) if title_el else ''
                    if not title or len(title) < 3:
                        continue

                    link = card.get('href', '')
                    if not link:
                        link_el = card.select_one('a[href]')
                        link = link_el.get('href', '') if link_el else ''
                    if link and not link.startswith('http'):
                        link = f'https://timepad.ru{link}'

                    venue_el = card.select_one('[class*="place"], [class*="location"], [class*="venue"]')
                    venue_name = venue_el.get_text(strip=True) if venue_el else None

                    was_inserted = insert_event(
                        conn, db_path,
                        title=title,
                        category='other',
                        source='timepad',
                        source_url=link or url,
                        venue_name_raw=venue_name,
                    )
                    if was_inserted:
                        inserted += 1
                    else:
                        skipped += 1

                except Exception:
                    continue

        except requests.RequestException as e:
            print(f"  Request error for {url}: {e}")

    return inserted, skipped


def run(db_path: str):
    print("=== Timepad Parser for Kirov ===")

    conn = get_db_connection(db_path)

    # Try API first
    api_inserted, api_skipped = try_api(db_path, conn)
    conn.commit()

    # If API returned nothing, try scraping
    if api_inserted == 0:
        scrape_inserted, scrape_skipped = scrape_html(db_path, conn)
        conn.commit()
        total_inserted = scrape_inserted
        total_skipped = scrape_skipped
    else:
        total_inserted = api_inserted
        total_skipped = api_skipped

    # Count matched
    matched = conn.execute(
        "SELECT COUNT(*) FROM venue_events WHERE source='timepad' AND venue_id IS NOT NULL"
    ).fetchone()[0]

    conn.close()

    print(f"\n=== Results ===")
    print(f"  Inserted: {total_inserted}")
    print(f"  Skipped (duplicates): {total_skipped}")
    print(f"  Venue-matched: {matched}")
    if total_inserted > 0:
        print(f"  Unmatched: {total_inserted - matched}")
    else:
        print("  NOTE: Timepad may require API auth or serves JS-rendered content.")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Timepad event parser')
    parser.add_argument('--db', default=DB_PATH, help='Path to SQLite database')
    args = parser.parse_args()
    run(args.db)
