"""
Parse general food news Telegram channels (Testanem, city news, bloggers)
and match posts to venues in our DB.

Unlike parse_tg_channels.py (which only reads venue-specific channels),
this handles channels that cover multiple restaurants.
"""
import sqlite3
import json
import re
import time
import requests
from html import unescape as html_unescape
from datetime import datetime, timedelta

DB_PATH = '/root/food-concierge/data/food_concierge.db'

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept-Language': 'ru-RU,ru;q=0.9',
}

LUNCH_WORDS = [
    'бизнес-ланч', 'бизнес ланч', 'комплексный обед', 'ланч-меню',
    'ланч меню', 'обеденное меню',
]
EVENT_WORDS = [
    'живая музыка', 'концерт', 'dj ', 'dj-сет', 'квиз', 'стендап',
    'stand-up', 'мастер-класс', 'дегустация', 'бранч', 'brunch',
    'вечеринка', 'мероприятие', 'шоу-программа', 'open mic',
    'открылся', 'открылась', 'открытие', 'grand open',
]
PROMO_WORDS = [
    'скидка', 'акция', 'happy hour', 'при заказе', 'бесплатно', 'в подарок',
    'промокод', 'спецпредложение', '-20%', '-30%', '-50%', '% на ', 'розыгрыш',
]

# Min characters in post text to bother processing
MIN_POST_LEN = 40


def fetch_channel_posts(username: str) -> list[dict]:
    """Fetch recent posts from t.me/s/{username} preview."""
    url = f'https://t.me/s/{username}'
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code != 200:
            return []
        return parse_posts_from_html(r.text)
    except Exception as e:
        print(f'  fetch error: {e}')
        return []


def parse_posts_from_html(html_text: str) -> list[dict]:
    posts = []
    sections = re.split(r'data-post="', html_text)
    for section in sections[1:]:
        post_id_m = re.match(r'([^"]+)"', section)
        post_id = post_id_m.group(1) if post_id_m else ''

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
            text = re.sub(r'\s+', ' ', text)

        date_m = re.search(r'datetime="([^"]+)"', section)
        date_str = date_m.group(1) if date_m else ''

        # Extract photo URL from message
        photo_m = re.search(r'background-image:url\(\'([^\']+)\'\)', section)
        photo_url = photo_m.group(1) if photo_m else ''
        if not photo_url:
            photo_m2 = re.search(r'<img[^>]+src="(https://cdn\d*\.telegram[^"]+)"', section)
            photo_url = photo_m2.group(1) if photo_m2 else ''

        if text or photo_url:
            posts.append({
                'id': post_id,
                'text': text,
                'date': date_str[:10] if date_str else '',
                'photo_url': photo_url,
            })
    return posts


# Stop words to skip when building word-level matching index
_STOP_WORDS = {'кафе', 'бар', 'ресторан', 'кофейня', 'паб', 'клуб', 'гриль',
               'хаус', 'house', 'cafe', 'bar', 'food', 'pizza', 'суши', 'инь', 'янь'}


def build_venue_index(conn) -> list[tuple]:
    """Load venues and build name matching index.

    Returns list of (venue_id, venue_name, search_terms).
    search_terms: lowercase variants to match against post text.

    Includes:
    - Full name (lowercase, cleaned)
    - Individual words >= 5 chars that are not stop words
    This handles cases like Testanem writing «Колесо» for «Трактиръ Колесо».
    """
    rows = conn.execute(
        "SELECT id, name FROM venues WHERE is_active=1 ORDER BY id"
    ).fetchall()

    index = []
    for vid, name in rows:
        name_lower = name.lower()
        # Clean punctuation
        clean = re.sub(r'[«»"\'`—–\-&]', ' ', name_lower).strip()
        clean = re.sub(r'\s+', ' ', clean)

        terms = set()
        # Full name variants
        terms.add(clean)
        if clean != name_lower:
            terms.add(name_lower)

        # Individual significant words (min 5 chars, not stop words)
        for word in clean.split():
            word = re.sub(r'[^а-яёa-z0-9]', '', word)
            if len(word) >= 5 and word not in _STOP_WORDS:
                terms.add(word)

        index.append((vid, name, list(terms)))
    return index


def match_venue(text: str, venue_index: list[tuple]) -> list[int]:
    """Find which venue IDs are mentioned in text. Returns list of venue_ids.

    Strategy:
    - Full venue name match: search in entire text (high confidence)
    - Single-word match: ONLY in quoted fragments «...» (avoids food-word false positives)
    """
    t = text.lower()

    # Extract text inside Russian/standard quotes — venue name likely appears here
    quoted_phrases = re.findall(r'[«"]([\w\s\-\!]{2,50})[»"]', t)
    quoted_text = ' '.join(quoted_phrases).lower() if quoted_phrases else ''

    matched = []
    for vid, name, terms in venue_index:
        hit = False
        for term in terms:
            if len(term) < 4:
                continue
            words_in_term = term.split()
            is_full_name = len(words_in_term) >= 2  # multi-word = full name term

            if is_full_name:
                # Multi-word: match anywhere in full text
                if term in t:
                    hit = True
                    break
            else:
                # Single word: only match within quoted phrases to avoid false positives
                if quoted_text and term in quoted_text:
                    hit = True
                    break

        if hit:
            matched.append(vid)
    return matched


def extract_quoted_names(text: str) -> list[str]:
    """Extract names from Russian/standard quotes that could be venue names."""
    found = re.findall(r'[«"]([\w\s\-\!]{3,40})[»"]', text)
    return [f.strip() for f in found if len(f.strip()) >= 3]


def log_venue_candidate(conn, name: str, source: str, context: str):
    """Log an unknown quoted name as a potential new venue."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS venue_candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            venue_id INTEGER,
            candidate_type TEXT,
            source TEXT,
            data_json TEXT,
            status TEXT DEFAULT 'pending',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(venue_id, candidate_type)
        )
    """)
    # For candidates without venue_id, use name as key — store as JSON
    import json as _json
    data = _json.dumps({"name": name, "context": context[:200]}, ensure_ascii=False)
    # Use negative hash as pseudo venue_id to allow UNIQUE constraint
    pseudo_id = abs(hash(name)) % 1000000 + 1000000
    try:
        conn.execute(
            """INSERT OR IGNORE INTO venue_candidates
               (venue_id, candidate_type, source, data_json) VALUES (?, 'new_venue', ?, ?)""",
            (pseudo_id, source, data)
        )
    except Exception:
        pass


def classify_post(text: str) -> str | None:
    """Classify post into event type. Returns None if not food-related."""
    t = text.lower()
    if any(w in t for w in LUNCH_WORDS):
        return 'lunch'
    if any(w in t for w in EVENT_WORDS):
        return 'event'
    if any(w in t for w in PROMO_WORDS):
        return 'promo'
    return None


def extract_date(post: dict) -> str | None:
    """Extract event date from post date or text."""
    # Use post date as fallback
    post_date = post.get('date', '')
    if not post_date:
        return None

    # Try to find an explicit future date in text
    text = post.get('text', '')
    months = {
        'января': '01', 'февраля': '02', 'марта': '03', 'апреля': '04',
        'мая': '05', 'июня': '06', 'июля': '07', 'августа': '08',
        'сентября': '09', 'октября': '10', 'ноября': '11', 'декабря': '12',
    }
    m = re.search(r'(\d{1,2})\s+(' + '|'.join(months.keys()) + r')', text, re.IGNORECASE)
    if m:
        day = m.group(1).zfill(2)
        month = months[m.group(2).lower()]
        year = post_date[:4] if post_date else datetime.now().strftime('%Y')
        candidate = f'{year}-{month}-{day}'
        # If candidate is in past by more than 30 days, skip
        try:
            cd = datetime.strptime(candidate, '%Y-%m-%d')
            if cd >= datetime.now() - timedelta(days=30):
                return candidate
        except ValueError:
            pass

    # Fall back to post date
    return post_date


def extract_time(text: str) -> str | None:
    """Extract event time from text."""
    m = re.search(r'\b(\d{1,2})[:\.](\d{2})\b', text)
    if m:
        h, mn = int(m.group(1)), int(m.group(2))
        if 8 <= h <= 23:
            return '%02d:%02d' % (h, mn)
    m2 = re.search(r'\b(\d{1,2})\s*(?:час|ч\.)\b', text, re.IGNORECASE)
    if m2:
        h = int(m2.group(1))
        if 8 <= h <= 23:
            return '%02d:00' % h
    return None


def upsert_event(conn, venue_id: int, title: str, event_type: str,
                 event_date: str | None, event_time: str | None,
                 photo_url: str | None, source: str) -> bool:
    """Insert event if not duplicate. Returns True if inserted."""
    # Check for duplicate (same venue, same title fragment, within 7 days)
    existing = conn.execute(
        """SELECT id FROM venue_events
           WHERE venue_id=? AND lower(title)=lower(?)
             AND (event_date IS NULL OR event_date >= date('now', '-7 days'))""",
        (venue_id, title[:100])
    ).fetchone()
    if existing:
        return False

    conn.execute(
        """INSERT INTO venue_events
           (venue_id, type, title, event_date, event_time, image_url, source, is_active, is_recurring)
           VALUES (?, ?, ?, ?, ?, ?, ?, 1, 0)""",
        (venue_id, event_type, title[:200], event_date, event_time, photo_url, source)
    )
    return True


def process_channel(conn, username: str, channel_name: str, venue_index: list[tuple]) -> dict:
    stats = {'posts': 0, 'matched': 0, 'created': 0}
    posts = fetch_channel_posts(username)
    if not posts:
        return stats

    stats['posts'] = len(posts)
    cutoff = (datetime.now() - timedelta(days=14)).strftime('%Y-%m-%d')

    for post in posts[-30:]:  # last 30 posts
        text = post.get('text', '')
        if len(text) < MIN_POST_LEN:
            continue

        # Skip posts older than 2 weeks
        if post.get('date', '9999') < cutoff:
            continue

        event_type = classify_post(text)
        if not event_type or event_type == 'lunch':
            continue

        matched_ids = match_venue(text, venue_index)
        if not matched_ids:
            # Detect unknown venue mentions as candidates
            quoted_names = extract_quoted_names(text)
            for qname in quoted_names:
                qname_lower = qname.lower()
                # Skip if matches any known venue
                already_known = any(
                    any(term in qname_lower for term in terms)
                    for _, _, terms in venue_index
                    if any(len(t) >= 5 for t in terms)
                )
                if not already_known and len(qname) >= 4:
                    log_venue_candidate(conn, qname, f"tg_{username}", text)
            continue

        stats['matched'] += 1
        title = text[:100].strip()
        event_date = extract_date(post)
        event_time = extract_time(text)
        photo_url = post.get('photo_url', '') or None

        for vid in matched_ids:
            created = upsert_event(
                conn, vid, title, event_type,
                event_date, event_time, photo_url,
                source=f'tg_{username}'
            )
            if created:
                stats['created'] += 1

    conn.commit()
    return stats


def main():
    conn = sqlite3.connect(DB_PATH)
    venue_index = build_venue_index(conn)
    print(f'Venue index: {len(venue_index)} venues')

    # Load news/blogger channels from content_sources
    channels = conn.execute(
        """SELECT platform, username, name FROM content_sources
           WHERE platform='telegram' AND type IN ('blogger', 'city_news') AND is_active=1"""
    ).fetchall()

    print(f'News channels to parse: {len(channels)}')

    for platform, username, name in channels:
        print(f'\n[{username}] {name} ...', end=' ', flush=True)
        stats = process_channel(conn, username, name, venue_index)
        print(f'{stats["posts"]} posts, {stats["matched"]} matched, {stats["created"]} events created')

        # Update last_parsed
        conn.execute(
            "UPDATE content_sources SET last_parsed=datetime('now') WHERE username=?",
            (username,)
        )
        conn.commit()
        time.sleep(1)

    conn.close()
    print('\nDone.')


if __name__ == '__main__':
    main()
