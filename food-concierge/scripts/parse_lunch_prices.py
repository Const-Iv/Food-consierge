#!/usr/bin/env python3
"""
parse_lunch_prices.py — Extract real business lunch prices from venue TG/VK channels.

For each active venue that has business_lunch=true in tags_json:
1. Fetches recent posts from venue's TG channel (if any)
2. Extracts lunch price using regex patterns
3. Updates tags_json.business_lunch with {has_lunch, price, time_from, time_to}

Also cleans obviously wrong prices (< 150 or > 3000).

Usage:
    python scripts/parse_lunch_prices.py [--db PATH] [--dry-run] [--clean-only]
"""
import argparse
import json
import os
import re
import sqlite3
import time
from html import unescape as html_unescape

try:
    import requests
except ImportError:
    requests = None

DB_PATH = os.environ.get("DB_PATH", "/root/food-concierge/data/food_concierge.db")
VK_TOKEN = os.environ.get("VK_ACCESS_TOKEN", "")
VK_API_BASE = "https://api.vk.com/method"
VK_VERSION = "5.131"

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept-Language': 'ru-RU,ru;q=0.9',
}

LUNCH_WORDS = [
    'бизнес-ланч', 'бизнес ланч', 'комплексный обед', 'ланч-меню', 'ланч меню',
    'обеденное меню', 'бизнес ланч', 'ланч', 'обед за', 'обед от',
]

# Regex to extract price from text
PRICE_RE = re.compile(
    r'(?:за|от|всего|цена|стоимость|ланч за|ланч от|ланч[-\s]+\d)?\s*'
    r'(\d{2,4})\s*(?:р(?:уб)?\.?|₽)',
    re.IGNORECASE
)

TIME_RE = re.compile(
    r'(?:с\s+)?(\d{1,2})[:\.](\d{2})\s*[-–до]\s*(\d{1,2})[:\.](\d{2})',
    re.IGNORECASE
)


def fetch_tg_posts(username: str) -> list[dict]:
    """Fetch recent posts from t.me/s/{username}."""
    if not requests:
        return []
    url = f'https://t.me/s/{username}'
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code != 200:
            return []
        return _parse_tg_html(r.text)
    except Exception as e:
        print(f'  TG fetch error for {username}: {e}')
        return []


def _parse_tg_html(html_text: str) -> list[dict]:
    posts = []
    sections = re.split(r'data-post="', html_text)
    for section in sections[1:]:
        text_m = re.search(
            r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>',
            section, re.DOTALL
        )
        text = ''
        if text_m:
            raw = text_m.group(1)
            raw = re.sub(r'<br\s*/?>', '\n', raw)
            raw = re.sub(r'<[^>]+>', ' ', raw)
            text = html_unescape(raw).strip()
        date_m = re.search(r'datetime="([^"]+)"', section)
        date_str = date_m.group(1)[:10] if date_m else ''
        if text:
            posts.append({'text': text, 'date': date_str})
    return posts


DESCRIPTION_MAX_LEN = 120


def fetch_vk_posts(vk_domain: str) -> list[dict]:
    """Fetch recent wall posts from VK group by domain/short name."""
    if not requests or not VK_TOKEN:
        return []
    try:
        r = requests.get(
            f"{VK_API_BASE}/wall.get",
            params={
                "domain": vk_domain,
                "count": 50,
                "filter": "owner",
                "access_token": VK_TOKEN,
                "v": VK_VERSION,
            },
            headers=HEADERS,
            timeout=15,
        )
        data = r.json()
        items = data.get("response", {}).get("items", [])
        posts = []
        for item in items:
            text = item.get("text", "")
            if text:
                posts.append({"text": text})
        return posts
    except Exception as e:
        print(f"  VK fetch error for {vk_domain}: {e}")
        return []


def extract_price_from_text(text: str) -> int | None:
    """Extract most likely lunch price from text."""
    t_lower = text.lower()
    if not any(w in t_lower for w in LUNCH_WORDS):
        return None

    prices = []
    for m in PRICE_RE.finditer(text):
        p = int(m.group(1))
        if 150 <= p <= 1500:
            prices.append(p)

    if not prices:
        return None
    if len(prices) == 1:
        return prices[0]
    from collections import Counter
    return Counter(prices).most_common(1)[0][0]


def extract_time_from_text(text: str) -> tuple[str | None, str | None]:
    """Extract lunch time range from text. Returns (time_from, time_to) or (None, None)."""
    t_lower = text.lower()
    if not any(w in t_lower for w in LUNCH_WORDS):
        return None, None

    for m in TIME_RE.finditer(text):
        h1, m1, h2, m2 = m.groups()
        # Business lunch: starts 10:30–15:00, ends 14:00–18:00
        if 10 <= int(h1) <= 15 and 13 <= int(h2) <= 18:
            # Exclude breakfast-only times
            if int(h1) == 10 and int(m1) < 30:
                continue
            return f"{int(h1):02d}:{m1}", f"{int(h2):02d}:{m2}"
    return None, None


def extract_description_from_text(text: str) -> str | None:
    """Extract a short lunch description from text (menu highlights or first sentence)."""
    t_lower = text.lower()
    if not any(w in t_lower for w in LUNCH_WORDS):
        return None

    # Find the line(s) that mention lunch
    lines = text.split('\n')
    for i, line in enumerate(lines):
        if any(w in line.lower() for w in LUNCH_WORDS):
            # Grab surrounding context (this line + next 1-2)
            snippet_lines = lines[i:i+3]
            snippet = ' | '.join(l.strip() for l in snippet_lines if l.strip())
            # Strip price patterns to keep it as description
            snippet = re.sub(r'\d{3,4}\s*(?:р(?:уб)?\.?|₽)', '', snippet).strip(' |')
            snippet = re.sub(r'\s{2,}', ' ', snippet)
            if len(snippet) > 10:
                return snippet[:DESCRIPTION_MAX_LEN]
    return None


def is_price_valid(price) -> bool:
    """Check if a lunch price is within a reasonable range."""
    if price is None:
        return True  # null is fine
    try:
        p = int(price)
        return 250 <= p <= 2000
    except (ValueError, TypeError):
        return False


def clean_bad_prices(conn: sqlite3.Connection, dry_run: bool) -> int:
    """Clear obviously wrong prices from business_lunch dict."""
    rows = conn.execute(
        "SELECT id, name, tags_json FROM venues WHERE is_active=1 AND tags_json LIKE '%has_lunch%'"
    ).fetchall()

    cleaned = 0
    for row in rows:
        vid, name, tags_raw = row
        try:
            tags = json.loads(tags_raw) if tags_raw else {}
        except Exception:
            continue

        bl = tags.get('business_lunch', {})
        if not isinstance(bl, dict) or not bl.get('has_lunch'):
            continue

        price = bl.get('price')
        changed = False

        if price is not None and not is_price_valid(price):
            print(f"  CLEAR bad price: {name} — {price}₽")
            bl['price'] = None
            changed = True

        # Clean malformed or breakfast-only times
        tf = bl.get('time_from', '')
        tt = bl.get('time_to', '')
        if tf:
            malformed = len(tf) < 4 or not re.match(r'\d{2}:\d{2}', tf)
            try:
                h = int(tf.split(':')[0])
                mn = int(tf.split(':')[1])
                is_breakfast = h < 10 or (h == 10 and mn < 30)
            except (ValueError, IndexError):
                is_breakfast = False
            if malformed or is_breakfast:
                print(f"  CLEAR bad time: {name} — {tf}")
                bl['time_from'] = None
                bl['time_to'] = None
                changed = True
        if tt and (len(tt) < 4 or not re.match(r'\d{2}:\d{2}', tt)):
            bl['time_to'] = None
            changed = True

        if changed:
            tags['business_lunch'] = bl
            new_tags = json.dumps(tags, ensure_ascii=False)
            if not dry_run:
                conn.execute("UPDATE venues SET tags_json=? WHERE id=?", (new_tags, vid))
            cleaned += 1

    if not dry_run:
        conn.commit()
    return cleaned


def _scan_posts_for_lunch(posts: list[dict]) -> tuple:
    from collections import Counter
    price_candidates = []
    best_time_from = best_time_to = best_description = None
    for post in posts[:80]:
        text = post.get('text', '')
        if not text:
            continue
        price = extract_price_from_text(text)
        if price:
            price_candidates.append(price)
            if best_time_from is None:
                tf, tt = extract_time_from_text(text)
                if tf:
                    best_time_from, best_time_to = tf, tt
            if best_description is None:
                best_description = extract_description_from_text(text)
    best_price = Counter(price_candidates).most_common(1)[0][0] if price_candidates else None
    return best_price, best_time_from, best_time_to, best_description


def parse_lunch_from_socials(conn: sqlite3.Connection, dry_run: bool) -> int:
    """Parse TG + VK channels for lunch prices and update DB."""
    rows = conn.execute(
        "SELECT id, name, tags_json, telegram, vk FROM venues WHERE is_active=1 AND tags_json LIKE '%has_lunch%'"
    ).fetchall()

    updated = 0
    for row in rows:
        vid, name, tags_raw, telegram_url, vk_url = row
        if not telegram_url and not vk_url:
            continue
        try:
            tags = json.loads(tags_raw) if tags_raw else {}
        except Exception:
            tags = {}
        bl = tags.get('business_lunch', {})
        if not isinstance(bl, dict):
            bl = {'has_lunch': True}

        all_posts = []
        if telegram_url:
            tg_u = re.sub(r'^https?://t\.me/', '', telegram_url).strip('/@').split('/')[0].split('?')[0]
            tg_posts = fetch_tg_posts(tg_u)
            print(f"  TG @{tg_u}: {len(tg_posts)} posts")
            all_posts.extend(tg_posts)
            time.sleep(0.5)
        if vk_url:
            vk_domain = re.sub(r'^https?://vk\.com/', '', vk_url).strip('/')
            vk_posts = fetch_vk_posts(vk_domain)
            print(f"  VK {vk_domain}: {len(vk_posts)} posts")
            all_posts.extend(vk_posts)
            time.sleep(0.3)

        if not all_posts:
            continue

        best_price, best_time_from, best_time_to, best_description = _scan_posts_for_lunch(all_posts)

        changed = False
        if best_price and (not bl.get('price') or not is_price_valid(bl.get('price'))):
            print(f"  [{name}] → price: {best_price}₽")
            bl['price'] = best_price
            changed = True
        if best_time_from and not bl.get('time_from'):
            print(f"  [{name}] → time: {best_time_from}-{best_time_to}")
            bl['time_from'] = best_time_from
            bl['time_to'] = best_time_to
            changed = True
        if best_description and not bl.get('description'):
            print(f"  [{name}] → desc: {best_description[:60]}...")
            bl['description'] = best_description
            changed = True
        if not best_price and not best_time_from:
            print(f"  [{name}] No lunch data in {len(all_posts)} posts")

        if changed:
            tags['business_lunch'] = bl
            if not dry_run:
                conn.execute("UPDATE venues SET tags_json=? WHERE id=?",
                             (json.dumps(tags, ensure_ascii=False), vid))
            updated += 1

    if not dry_run:
        conn.commit()
    return updated


def show_current_lunch_data(conn: sqlite3.Connection):
    """Print current state of lunch data."""
    rows = conn.execute(
        "SELECT name, avg_check, tags_json FROM venues WHERE is_active=1 AND tags_json LIKE '%has_lunch%' ORDER BY name"
    ).fetchall()

    print(f"\n{'Venue':<35} {'avg_check':>10} {'price':>8} {'time':>12} {'notes'}")
    print("-" * 80)

    issues = 0
    for name, avg_check, tags_raw in rows:
        try:
            tags = json.loads(tags_raw) if tags_raw else {}
        except Exception:
            tags = {}
        bl = tags.get('business_lunch', {})
        if not isinstance(bl, dict) or not bl.get('has_lunch'):
            continue
        price = bl.get('price')
        tf = bl.get('time_from', '')
        tt = bl.get('time_to', '')
        time_str = f"{tf}-{tt}" if tf else "—"
        note = ''
        if price and not is_price_valid(price):
            note = '⚠ BAD PRICE'
            issues += 1
        print(f"  {name:<33} {str(avg_check or '—'):>10} {str(price or '—'):>8} {time_str:>12}  {note}")

    print(f"\nTotal: {len(rows)} venues, {issues} with bad prices")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', default=DB_PATH)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--clean-only', action='store_true', help='Only clean bad prices, no parsing')
    parser.add_argument('--show', action='store_true', help='Show current data and exit')
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)

    if args.show:
        show_current_lunch_data(conn)
        conn.close()
        return

    print("=== Step 1: Clean bad prices ===")
    n = clean_bad_prices(conn, args.dry_run)
    print(f"Cleaned {n} venues")

    if not args.clean_only:
        print("\n=== Step 2: Parse TG + VK channels for lunch prices ===")
        n2 = parse_lunch_from_socials(conn, args.dry_run)
        print(f"Updated {n2} venues from socials")

    print("\n=== Final state ===")
    show_current_lunch_data(conn)

    conn.close()


if __name__ == '__main__':
    main()
