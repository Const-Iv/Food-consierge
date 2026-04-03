#!/usr/bin/env python3
"""
KudaGo event parser for Kirov city.
Uses KudaGo public REST API.

Usage: python3 parse_kudago.py [--db /path/to/db]
"""

import argparse
import json
import sys
import time
from datetime import datetime, timezone

import requests

# Add parent dir to path for imports
sys.path.insert(0, '/root/food-concierge/scripts')
from venue_matcher import get_db_connection, insert_event

DB_PATH = '/root/food-concierge/data/food_concierge.db'
BASE_URL = 'https://kudago.com/public-api/v1.4'
# NOTE: KudaGo only supports: ekb, kzn, msk, nnv, spb
# Kirov is NOT in their location list. We try coordinate-based search as fallback.
LOCATION = 'kirov'
KIROV_LAT = 58.6036
KIROV_LON = 49.6680

# KudaGo category -> our category mapping
CATEGORY_MAP = {
    'concert': 'live_music',
    'theater': 'other',
    'stand-up': 'standup',
    'party': 'dj',
    'education': 'masterclass',
    'exhibition': 'other',
    'festival': 'other',
    'holiday': 'other',
    'kids': 'other',
    'music': 'live_music',
    'cinema': 'other',
    'show': 'other',
    'business-events': 'other',
    'entertainment': 'other',
    'quest': 'other',
    'recreation': 'other',
    'sport': 'sport',
    'yarmarki-razvlecheniya-yarmarki': 'other',
    'social-activity': 'other',
}

HEADERS = {
    'User-Agent': 'FoodConcierge/1.0 (event aggregator)',
    'Accept': 'application/json',
}


def check_location_available() -> bool:
    """Check if Kirov is available as a KudaGo location."""
    try:
        resp = requests.get(f'{BASE_URL}/locations/', headers=HEADERS, timeout=10)
        data = resp.json()
        slugs = [loc['slug'] for loc in data]
        return LOCATION in slugs
    except Exception:
        return False


def fetch_places() -> dict:
    """Fetch places from KudaGo and return {place_id: place_info}."""
    places = {}
    url = f'{BASE_URL}/places/'

    # Try with location first, then without (coordinate filter later)
    params = {
        'fields': 'id,title,address,coords,categories',
        'page_size': 100,
        'location': LOCATION,
    }

    page = 1
    while True:
        params['page'] = page
        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
            if resp.status_code == 400:
                # Location not supported, try without location filter
                if 'location' in params:
                    print("  Location not supported, trying coordinate-based search...")
                    del params['location']
                    params['lat'] = KIROV_LAT
                    params['lon'] = KIROV_LON
                    params['radius'] = 15000  # 15km
                    continue
                break
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            print(f"  Error fetching places page {page}: {e}")
            break

        results = data.get('results', [])
        if not results:
            break

        for p in results:
            places[p['id']] = {
                'title': p.get('title', ''),
                'address': p.get('address', ''),
                'coords': p.get('coords', {}),
                'categories': p.get('categories', []),
            }

        if not data.get('next'):
            break
        page += 1
        time.sleep(0.3)

    return places


def fetch_events() -> list:
    """Fetch current events from KudaGo."""
    all_events = []
    url = f'{BASE_URL}/events/'

    now_ts = int(datetime.now(timezone.utc).timestamp())

    params = {
        'location': LOCATION,
        'actual_since': now_ts,
        'fields': 'id,title,description,short_title,dates,place,price,categories,site_url,body_text',
        'page_size': 50,
        'expand': 'place',
        'order_by': 'date',
    }

    page = 1
    max_pages = 10

    while page <= max_pages:
        params['page'] = page
        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
            if resp.status_code == 400 and 'location' in params:
                # Location not supported, try without
                print("  Location not supported in events API, trying without location filter...")
                del params['location']
                params['lat'] = KIROV_LAT
                params['lon'] = KIROV_LON
                params['radius'] = 15000
                continue
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            print(f"  Error fetching events page {page}: {e}")
            break

        results = data.get('results', [])
        if not results:
            break

        all_events.extend(results)

        if not data.get('next'):
            break
        page += 1
        time.sleep(0.3)

    return all_events


def map_category(categories: list) -> str:
    """Map KudaGo categories to our category."""
    for cat in categories:
        slug = cat if isinstance(cat, str) else cat.get('slug', '')
        if slug in CATEGORY_MAP:
            return CATEGORY_MAP[slug]
    return 'other'


def parse_dates(dates_list: list) -> list:
    """Parse KudaGo dates into (date_str, time_str) tuples."""
    results = []
    for d in dates_list:
        start = d.get('start')
        if not start:
            continue
        dt = datetime.fromtimestamp(start, tz=timezone.utc)
        date_str = dt.strftime('%Y-%m-%d')
        time_str = dt.strftime('%H:%M') if dt.hour != 0 or dt.minute != 0 else None
        results.append((date_str, time_str))
    return results


def extract_place_name(event: dict) -> str:
    """Extract place name from event."""
    place = event.get('place')
    if not place:
        return None
    if isinstance(place, dict):
        return place.get('title')
    return None


def run(db_path: str):
    print("=== KudaGo Parser for Kirov ===")

    # Check if Kirov is a supported location
    if not check_location_available():
        print(f"  WARNING: '{LOCATION}' is not in KudaGo's supported locations.")
        print("  KudaGo only covers: ekb, kzn, msk, nnv, spb")
        print("  Will try coordinate-based search as fallback.\n")

    # Fetch places
    print("\nFetching places...")
    places = fetch_places()
    print(f"  Found {len(places)} places")

    # Fetch events
    print("\nFetching events...")
    events = fetch_events()
    print(f"  Found {len(events)} events")

    if not events:
        print("No events found. Exiting.")
        return

    # Process events
    conn = get_db_connection(db_path)
    inserted = 0
    skipped = 0
    matched = 0

    for ev in events:
        title = ev.get('short_title') or ev.get('title', '')
        if not title:
            continue

        description = ev.get('description', '')
        # Strip HTML tags from description
        if description:
            import re
            description = re.sub(r'<[^>]+>', '', description)
            description = description[:500]  # truncate

        categories = ev.get('categories', [])
        category = map_category(categories)

        price = ev.get('price', '')

        # Source URL
        event_id = ev.get('id')
        source_url = ev.get('site_url') or f'https://kudago.com/kirov/event/{event_id}/'

        # Place name
        venue_name_raw = extract_place_name(ev)

        # Parse dates
        dates = parse_dates(ev.get('dates', []))
        if not dates:
            # Insert with no date
            dates = [(None, None)]

        for event_date, event_time in dates:
            # Calculate day_of_week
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
                source='kudago',
                source_url=f"{source_url}#{event_date}" if event_date else source_url,
                venue_name_raw=venue_name_raw,
            )

            if was_inserted:
                inserted += 1
                # Check if venue was matched
                from venue_matcher import match_venue
                vid, _ = match_venue(venue_name_raw, db_path)
                if vid:
                    matched += 1
            else:
                skipped += 1

    conn.commit()
    conn.close()

    print(f"\n=== Results ===")
    print(f"  Inserted: {inserted}")
    print(f"  Skipped (duplicates): {skipped}")
    print(f"  Venue-matched: {matched}")
    print(f"  Unmatched: {inserted - matched}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='KudaGo event parser')
    parser.add_argument('--db', default=DB_PATH, help='Path to SQLite database')
    args = parser.parse_args()
    run(args.db)
