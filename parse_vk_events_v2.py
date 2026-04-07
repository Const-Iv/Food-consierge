"""
VK Events Parser v2 - proper classification into types:
  event    - real events (concerts, DJ, quiz, standup, karaoke, etc.)
  promo    - time-limited offers
  discount - permanent discounts (birthday, loyalty, student)
  lunch    - business lunch specials

Stores full post text + image URLs.
"""
import sqlite3, json, re, time, requests, sys, os
from datetime import datetime, date

DB_PATH = os.environ.get('DB_PATH', '/root/food-concierge/data/food_concierge.db')
VK_TOKEN = os.environ.get('VK_ACCESS_TOKEN', '')
VK_API = 'https://api.vk.com/method'

EVENT_PATTERNS = {
    'live_music': [r'живая музыка', r'\blive\b', r'acoustic', r'акустик', r'джаз\b', r'jazz\b', r'концерт'],
    'dj': [r'\bdj\b', r'ди-?джей', r'диджей', r'танцпол'],
    'quiz': [r'квиз', r'quiz', r'виктори', r'интеллектуальн\w+ игр'],
    'standup': [r'стенд[\s-]?ап', r'stand[\s-]?up', r'comedy'],
    'karaoke': [r'караоке', r'karaoke'],
    'masterclass': [r'мастер[\s-]?класс', r'кулинарн\w+ (урок|школ)'],
    'tasting': [r'дегустаци', r'tasting', r'винный вечер'],
    'brunch': [r'бранч', r'brunch', r'завтрак выходного'],
    'kids': [r'детск\w+ (праздник|программ|шоу)', r'аниматор'],
    'sports': [r'трансляци\w+.{0,20}(матч|футбол|хоккей)', r'смотрим (матч|игру|футбол)'],
    'party': [r'вечеринк', r'party', r'тематическ\w+ вечер'],
}

DISCOUNT_PATTERNS = [
    r'скидк\w+.{0,30}(день рождени|именинник|д[\.\s]?р\b|birthday)',
    r'именинник\w*.{0,20}скидк',
    r'(постоянн|бессрочн)\w+.{0,10}(скидк|акци)',
    r'карт[аеу]\s*(гостя|лояльност|постоянн)',
    r'накопительн\w+ (систем|скидк|программ)',
    r'скидк\w+.{0,20}студент',
    r'пенсионер\w+.{0,10}скидк',
    r'скидк\w+.{0,20}(самовывоз|takeaway)',
    r'скидк\w+.{0,20}(первый заказ|1-й заказ)',
]

PROMO_PATTERNS = [
    r'только (сегодня|до \d|эту неделю)',
    r'промокод',
    r'спец[\s.]?предложени',
    r'happy\s*hour',
    r'счастлив\w+ час',
    r'(2|два|три|3)\s*(по цене|за|в подарок)',
    r'при заказе от \d',
    r'\d+%\s*(скидк|off)',
    r'суперцен',
    r'(бесплатн\w+ доставк|доставка бесплатн)',
    r'подарок при',
    r'успей\w* (заказ|купи)',
]

LUNCH_PATTERNS = [
    r'бизнес[\s-]?ланч',
    r'ланч[\s-]?меню',
    r'комплексн\w+ обед',
    r'обеденн\w+ (меню|предложени)',
]

TIME_RE = re.compile(r'(\d{1,2})[:.](\d{2})\s*[-\u2013]\s*(\d{1,2})[:.](\d{2})')
SINGLE_TIME_RE = re.compile(r'(?:в|начало|старт|с)\s*(\d{1,2})[:.](\d{2})')
PRICE_RE = re.compile(r'(\d{1,2}[\s\u00a0]?\d{3}|\d{2,5})\s*(руб|\u20bd|р\b)')

MONTHS_RU = {
    'январ': 1, 'феврал': 2, 'март': 3, 'апрел': 4, 'мая': 5, 'май': 5,
    'июн': 6, 'июл': 7, 'август': 8, 'сентябр': 9, 'октябр': 10, 'ноябр': 11, 'декабр': 12,
}
DATE_RE = re.compile(
    r'(\d{1,2})\s+(январ\w*|феврал\w*|март\w*|апрел\w*|ма[яй]\w*|июн\w*|июл\w*|август\w*|сентябр\w*|октябр\w*|ноябр\w*|декабр\w*)',
    re.I
)
DOW_MAP = {
    'понедельник': 0, 'вторник': 1, 'сред': 2, 'четверг': 3,
    'пятниц': 4, 'суббот': 5, 'воскресень': 6,
}
DOW_RE = re.compile(
    r'(каждую?\s+|по\s+)(понедельник\w*|вторник\w*|сред\w*|четверг\w*|пятниц\w*|суббот\w*|воскресень\w*)',
    re.I
)


def classify_post(text):
    t = text.lower()
    for pat in LUNCH_PATTERNS:
        if re.search(pat, t):
            return 'lunch', 'lunch'
    for pat in DISCOUNT_PATTERNS:
        if re.search(pat, t):
            return 'discount', 'discount'
    for cat, patterns in EVENT_PATTERNS.items():
        for pat in patterns:
            if re.search(pat, t):
                return 'event', cat
    for pat in PROMO_PATTERNS:
        if re.search(pat, t):
            return 'promo', 'promo'
    return None, None


def classify_text(text):
    """Classify a short text snippet (sub-event title/description)."""
    for cat, patterns in EVENT_PATTERNS.items():
        for pat in patterns:
            if re.search(pat, text, re.I):
                return 'event', cat
    return 'event', 'other'


# Pattern for multi-event poster lines:
# "☆ 4 апреля 17:00 - [url|Title]: description"
# "☆ 10 апреля 18:00 - Title - description"
# "• 5 апреля — Название"
POSTER_LINE_RE = re.compile(
    r'[☆•✦★▸►]\s*'
    r'(\d{1,2})\s+(январ\w*|феврал\w*|март\w*|апрел\w*|ма[яй]\w*|июн\w*|июл\w*|август\w*|сентябр\w*|октябр\w*|ноябр\w*|декабр\w*)'
    r'(?:\s+(\d{1,2})[:.]\s*(\d{2}))?'  # optional time HH:MM
    r'\s*[-—–:]\s*'
    r'(.+)',
    re.I
)

# VK wiki link: [url|Title] or [id123|Name] or [club123|Name]
VK_LINK_RE = re.compile(r'\[https?://[^\]|]+\|([^\]]+)\]')
VK_REF_RE = re.compile(r'\[(id|club)\d+\|([^\]]+)\]')


def clean_vk_text(text):
    """Remove VK-specific markup from text."""
    text = VK_LINK_RE.sub(r'\1', text)
    text = VK_REF_RE.sub(r'\2', text)
    return text.strip()


def try_split_poster(text, post_date):
    """
    Try to split a multi-event poster post into individual sub-events.
    Returns list of dicts or None if not a poster.
    """
    lines = text.split('\n')
    sub_events = []

    for line in lines:
        line = line.strip()
        if not line:
            continue
        m = POSTER_LINE_RE.match(line)
        if not m:
            continue

        day = int(m.group(1))
        month_str = m.group(2).lower()[:5]
        hour = m.group(3)
        minute = m.group(4)
        rest = m.group(5).strip()

        # Parse month
        month = None
        for k, v in MONTHS_RU.items():
            if month_str.startswith(k[:3]):
                month = v
                break
        if not month:
            continue

        year = datetime.now().year
        try:
            event_date = date(year, month, day).isoformat()
        except ValueError:
            continue

        event_time = '%s:%s' % (hour.zfill(2), minute) if hour and minute else None

        # Extract title from VK wiki link or plain text
        link_match = VK_LINK_RE.search(rest)
        if link_match:
            title = link_match.group(1).strip()
            # Description is everything after the link block
            desc_start = rest.find(']')
            description = rest[desc_start+1:].strip().lstrip(':').strip() if desc_start >= 0 else ''
        else:
            # Plain text: take first sentence as title
            parts = re.split(r'[:.—–]\s+', rest, maxsplit=1)
            title = parts[0].strip()[:120]
            description = parts[1].strip() if len(parts) > 1 else ''

        if not title or len(title) < 3:
            continue

        price = extract_price(rest)
        typ, cat = classify_text(rest)

        sub_events.append({
            'title': title,
            'description': description if description else None,
            'event_date': event_date,
            'event_time': event_time,
            'price': price,
            'type': typ,
            'category': cat,
        })

    # Only treat as poster if we found 3+ sub-events
    if len(sub_events) >= 3:
        return sub_events
    return None


def extract_time(text):
    m = TIME_RE.search(text)
    if m:
        return '%s:%s-%s:%s' % (m.group(1).zfill(2), m.group(2), m.group(3).zfill(2), m.group(4))
    m = SINGLE_TIME_RE.search(text)
    if m:
        return '%s:%s' % (m.group(1).zfill(2), m.group(2))
    return None


def extract_price(text):
    m = PRICE_RE.search(text)
    return m.group(1) if m else None


def extract_date(text, post_date):
    m = DATE_RE.search(text)
    if m:
        day = int(m.group(1))
        month_str = m.group(2).lower()[:5]
        month = None
        for k, v in MONTHS_RU.items():
            if month_str.startswith(k[:3]):
                month = v
                break
        if month:
            year = datetime.now().year
            try:
                return date(year, month, day).isoformat()
            except ValueError:
                pass
    if post_date:
        return datetime.fromtimestamp(post_date).strftime('%Y-%m-%d')
    return None


def extract_recurring_dow(text):
    m = DOW_RE.search(text.lower())
    if m:
        dow_str = m.group(2)[:5].lower()
        for k, v in DOW_MAP.items():
            if dow_str.startswith(k[:5]):
                return v
    return None


def get_photo_url(post):
    for att in post.get('attachments', []):
        if att.get('type') == 'photo':
            sizes = att.get('photo', {}).get('sizes', [])
            best = None
            best_area = 0
            for s in sizes:
                area = s.get('width', 0) * s.get('height', 0)
                if area > best_area:
                    best_area = area
                    best = s.get('url')
            if best:
                return best
    return None


def get_group_id(slug):
    r = requests.get(VK_API + '/groups.getById', params={
        'group_id': slug, 'access_token': VK_TOKEN, 'v': '5.199'
    }, timeout=5)
    data = r.json()
    groups = data.get('response', {}).get('groups', data.get('response', []))
    return groups[0]['id'] if isinstance(groups, list) and groups else None


def get_wall_posts(group_id, count=30):
    r = requests.get(VK_API + '/wall.get', params={
        'owner_id': '-%d' % group_id, 'count': count,
        'access_token': VK_TOKEN, 'v': '5.199'
    }, timeout=10)
    return r.json().get('response', {}).get('items', [])


def main():
    c = sqlite3.connect(DB_PATH)
    today = datetime.now().strftime('%Y-%m-%d')
    rows = c.execute("""
        SELECT id, name, vk FROM venues
        WHERE is_active=1 AND vk IS NOT NULL AND vk != ''
        ORDER BY id
    """).fetchall()

    print('Venues with VK: %d' % len(rows))
    total_inserted = 0
    stats = {'event': 0, 'promo': 0, 'discount': 0, 'lunch': 0}

    for vid, name, vk_url in rows:
        slug = vk_url.rstrip('/').split('/')[-1]
        print('\n[%d] %s (@%s)' % (vid, name, slug))

        gid = get_group_id(slug)
        if not gid:
            print('  Group not found')
            time.sleep(0.3)
            continue

        posts = get_wall_posts(gid, 30)
        if not posts:
            print('  No posts')
            time.sleep(0.3)
            continue

        inserted = 0
        for post in posts:
            text = post.get('text', '')
            if not text or len(text) < 20:
                continue

            post_id = '%d_%d' % (post.get('owner_id', 0), post.get('id', 0))
            dup = c.execute('SELECT id FROM venue_events WHERE vk_post_id=?', (post_id,)).fetchone()
            if dup:
                continue

            image_url = get_photo_url(post)
            source_url = 'https://vk.com/wall%s' % post_id

            # Try to split multi-event poster (like monthly event calendar)
            sub_events = try_split_poster(text, post.get('date'))
            if sub_events:
                for se in sub_events:
                    # Dedup by title + date
                    dup2 = c.execute(
                        'SELECT id FROM venue_events WHERE title=? AND event_date=? AND venue_id=?',
                        (se['title'], se['event_date'], vid)
                    ).fetchone()
                    if dup2:
                        continue
                    c.execute("""INSERT INTO venue_events
                        (venue_id, title, description, type, category, event_date, event_time,
                         day_of_week, is_recurring, price, source, source_url, vk_post_id,
                         image_url, is_active)
                        VALUES (?,?,?,?,?,?,?,?,0,?,?,?,?,?,1)""",
                        (vid, se['title'], se['description'] or text, se['type'], se['category'],
                         se['event_date'], se['event_time'], None,
                         se['price'], 'vk', source_url, post_id, image_url))
                    inserted += 1
                    stats['event'] += 1
                    print('  [E/%s] %s (%s)' % (se['category'], se['title'][:50], se['event_date']))
                # Mark original poster post with vk_post_id so we don't re-process
                continue

            typ, cat = classify_post(text)
            if not typ:
                continue

            # Lunch info is stored in tags_json, not as events
            if typ == 'lunch':
                continue

            event_time = extract_time(text)
            price = extract_price(text)
            event_date = extract_date(text, post.get('date'))
            is_recurring = 0
            # Don't mark as recurring if the post starts with "сегодня" — it's time-specific
            first_line = text.strip().split('\n')[0].lower()
            dow = extract_recurring_dow(text)
            if dow is not None and not first_line.startswith('сегодня'):
                is_recurring = 1

            # Skip past non-recurring events
            if event_date and event_date < today and not is_recurring:
                continue

            lines = [l.strip() for l in text.split('\n') if l.strip()]
            title = clean_vk_text(lines[0])[:120] if lines else clean_vk_text(text)[:120]

            c.execute("""INSERT INTO venue_events
                (venue_id, title, description, type, category, event_date, event_time,
                 day_of_week, is_recurring, price, source, source_url, vk_post_id,
                 image_url, is_active)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                (vid, title, text, typ, cat, event_date, event_time,
                 dow, is_recurring, price, 'vk', source_url, post_id, image_url))

            inserted += 1
            stats[typ] += 1
            emoji = {'event': 'E', 'promo': 'P', 'discount': 'D', 'lunch': 'L'}
            print('  [%s/%s] %s' % (emoji.get(typ, '?'), cat, title[:70]))

        if inserted:
            c.commit()
            total_inserted += inserted
            print('  -> %d items' % inserted)

        time.sleep(0.4)

    c.close()
    print('\n=== DONE ===')
    print('Total: %d' % total_inserted)
    for k, v in stats.items():
        print('  %s: %d' % (k, v))


if __name__ == '__main__':
    main()
