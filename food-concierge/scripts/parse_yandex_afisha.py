#!/usr/bin/env python3
"""
Yandex Afisha event parser for Kirov city.
Scrapes https://afisha.yandex.ru/kirov/events

Usage: python3 parse_yandex_afisha.py [--db /path/to/db]
"""

import argparse
import json
import re
import sys
from datetime import datetime

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, '/root/food-concierge/scripts')
from venue_matcher import get_db_connection, insert_event, match_venue

DB_PATH = '/root/food-concierge/data/food_concierge.db'

# Yandex Afisha uses server-side rendering + hydration JSON
# We try both HTML scraping and the internal API

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'ru-RU,ru;q=0.9,en;q=0.5',
}

# Yandex Afisha categories
CATEGORIES_URLS = [
    ('https://afisha.yandex.ru/kirov/concert', 'live_music'),
    ('https://afisha.yandex.ru/kirov/standup', 'standup'),
    ('https://afisha.yandex.ru/kirov/party', 'dj'),
    ('https://afisha.yandex.ru/kirov/masterclass', 'masterclass'),
    ('https://afisha.yandex.ru/kirov/events', 'other'),
]

# Internal API endpoint (may require specific headers)
API_URL = 'https://afisha.yandex.ru/api/events/rubric/main'


def try_api_approach(db_path: str) -> int:
    """Try Yandex Afisha internal API."""
    print("  Trying Yandex Afisha API...")

    params = {
        'city': 'kirov',
        'limit': 20,
        'offset': 0,
        'hasMixed': 0,
    }

    try:
        resp = requests.get(
            API_URL,
            params=params,
            headers=HEADERS,
            timeout=15,
        )
        print(f"  API response: {resp.status_code}")

        if resp.status_code != 200:
            return 0

        data = resp.json()
        events = data.get('data', [])
        print(f"  API returned {len(events)} events")
        return len(events)

    except Exception as e:
        print(f"  API error: {e}")
        return 0


def parse_html_page(url: str, category: str, db_path: str, conn) -> tuple:
    """Parse a single Yandex Afisha page. Returns (inserted, skipped)."""
    inserted = 0
    skipped = 0

    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        print(f"  {url} -> {resp.status_code}")

        if resp.status_code != 200:
            return 0, 0

        soup = BeautifulSoup(resp.text, 'html.parser')

        # Try to find JSON data in script tags (SSR hydration)
        scripts = soup.find_all('script')
        for script in scripts:
            text = script.string or ''
            # Look for __NEXT_DATA__ or similar hydration JSON
            if '__NEXT_DATA__' in text or 'window.__DATA__' in text:
                # Extract JSON
                match = re.search(r'(?:__NEXT_DATA__|__DATA__)\s*=\s*({.+?})\s*;?\s*$', text, re.DOTALL)
                if match:
                    try:
                        data = json.loads(match.group(1))
                        print(f"  Found hydration data, keys: {list(data.keys())[:5]}")
                    except json.JSONDecodeError:
                        pass

        # Try structured data (LD+JSON)
        ld_scripts = soup.find_all('script', type='application/ld+json')
        for ld in ld_scripts:
            try:
                data = json.loads(ld.string)
                if isinstance(data, list):
                    for item in data:
                        if item.get('@type') == 'Event':
                            title = item.get('name', '')
                            description = item.get('description', '')
                            start_date = item.get('startDate', '')
                            location = item.get('location', {})
                            venue_name = location.get('name', '') if isinstance(location, dict) else ''
                            event_url = item.get('url', '')

                            event_date = None
                            event_time = None
                            if start_date:
                                try:
                                    dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
                                    event_date = dt.strftime('%Y-%m-%d')
                                    event_time = dt.strftime('%H:%M')
                                except ValueError:
                                    pass

                            was_inserted = insert_event(
                                conn, db_path,
                                title=title,
                                description=description[:500] if description else None,
                                category=category,
                                event_date=event_date,
                                event_time=event_time,
                                source='yandex_afisha',
                                source_url=event_url or url,
                                venue_name_raw=venue_name,
                            )
                            if was_inserted:
                                inserted += 1
                            else:
                                skipped += 1

                elif isinstance(data, dict) and data.get('@type') == 'Event':
                    title = data.get('name', '')
                    if title:
                        event_url = data.get('url', url)
                        was_inserted = insert_event(
                            conn, db_path,
                            title=title,
                            description=data.get('description', '')[:500] if data.get('description') else None,
                            category=category,
                            source='yandex_afisha',
                            source_url=event_url,
                            venue_name_raw=data.get('location', {}).get('name') if isinstance(data.get('location'), dict) else None,
                        )
                        if was_inserted:
                            inserted += 1
                        else:
                            skipped += 1

            except (json.JSONDecodeError, AttributeError):
                continue

        # Fallback: parse event cards from HTML
        # Yandex Afisha uses various class names, try common patterns
        event_cards = soup.select('[class*="event-card"], [class*="EventCard"], [data-testid*="event"]')
        if not event_cards:
            event_cards = soup.select('a[href*="/kirov/event/"]')

        for card in event_cards:
            try:
                # Get title
                title_el = card.select_one('h2, h3, [class*="title"], [class*="Title"]')
                title = title_el.get_text(strip=True) if title_el else card.get_text(strip=True)[:100]
                if not title or len(title) < 3:
                    continue

                # Get link
                link = card.get('href', '')
                if not link:
                    link_el = card.select_one('a[href]')
                    link = link_el.get('href', '') if link_el else ''
                if link and not link.startswith('http'):
                    link = f'https://afisha.yandex.ru{link}'

                # Get venue
                venue_el = card.select_one('[class*="place"], [class*="Place"], [class*="venue"]')
                venue_name = venue_el.get_text(strip=True) if venue_el else None

                # Get date
                date_el = card.select_one('[class*="date"], [class*="Date"], time')
                date_text = date_el.get_text(strip=True) if date_el else None

                was_inserted = insert_event(
                    conn, db_path,
                    title=title,
                    category=category,
                    source='yandex_afisha',
                    source_url=link or url,
                    venue_name_raw=venue_name,
                )
                if was_inserted:
                    inserted += 1
                else:
                    skipped += 1

            except Exception as e:
                continue

    except requests.RequestException as e:
        print(f"  Request error: {e}")

    return inserted, skipped


def run(db_path: str):
    print("=== Yandex Afisha Parser for Kirov ===")

    conn = get_db_connection(db_path)
    total_inserted = 0
    total_skipped = 0

    # Try API first
    api_count = try_api_approach(db_path)

    # Parse HTML pages
    print("\nParsing HTML pages...")
    for url, category in CATEGORIES_URLS:
        inserted, skipped = parse_html_page(url, category, db_path, conn)
        total_inserted += inserted
        total_skipped += skipped

    conn.commit()

    # Count matched venues
    matched = conn.execute(
        "SELECT COUNT(*) FROM venue_events WHERE source='yandex_afisha' AND venue_id IS NOT NULL"
    ).fetchone()[0]

    conn.close()

    print(f"\n=== Results ===")
    print(f"  Inserted: {total_inserted}")
    print(f"  Skipped (duplicates): {total_skipped}")
    print(f"  Venue-matched: {matched}")
    if total_inserted > 0:
        print(f"  Unmatched: {total_inserted - matched}")
    else:
        print("  NOTE: Yandex Afisha likely uses JS-rendered content.")
        print("  Consider using a headless browser or their mobile API.")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Yandex Afisha parser')
    parser.add_argument('--db', default=DB_PATH, help='Path to SQLite database')
    args = parser.parse_args()
    run(args.db)
