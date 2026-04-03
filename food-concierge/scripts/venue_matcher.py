"""
Shared venue matching helper for event parsers.
Matches external venue names to our venues table using fuzzy logic.
"""

import re
import sqlite3
from typing import Optional, Tuple, List


# Common words to strip for better matching
STOP_WORDS = {
    'ресторан', 'кафе', 'бар', 'паб', 'клуб', 'кальянная', 'пиццерия',
    'столовая', 'пекарня', 'кондитерская', 'кофейня', 'гриль', 'суши',
    'restaurant', 'cafe', 'bar', 'pub', 'club', 'lounge', 'kitchen',
    'г.', 'г', 'киров', 'kirov',
}


def _normalize(name: str) -> str:
    """Normalize venue name for comparison."""
    name = name.lower().strip()
    # Remove quotes, brackets
    name = re.sub(r'[«»""\'`\(\)\[\]]', '', name)
    # Remove stop words
    tokens = name.split()
    tokens = [t for t in tokens if t not in STOP_WORDS]
    return ' '.join(tokens).strip()


def _load_venues(db_path: str) -> List[Tuple[int, str, str]]:
    """Load all venues from DB: (id, name, normalized_name)."""
    conn = sqlite3.connect(db_path)
    cur = conn.execute("SELECT id, name FROM venues")
    venues = []
    for row in cur.fetchall():
        venues.append((row[0], row[1], _normalize(row[1])))
    conn.close()
    return venues


def match_venue(
    name_raw: str,
    db_path: str,
    _cache: dict = {},
) -> Tuple[Optional[int], Optional[str]]:
    """
    Try to match an external venue name to our venues table.

    Returns (venue_id, venue_name) or (None, None).
    """
    if not name_raw:
        return None, None

    # Cache venues list
    if db_path not in _cache:
        _cache[db_path] = _load_venues(db_path)
    venues = _cache[db_path]

    norm = _normalize(name_raw)
    if not norm:
        return None, None

    # 1. Exact match (normalized)
    for vid, vname, vnorm in venues:
        if vnorm == norm:
            return vid, vname

    # 2. One contains the other
    best_match = None
    best_len = 0
    for vid, vname, vnorm in venues:
        if not vnorm:
            continue
        if vnorm in norm or norm in vnorm:
            # Prefer longer match (more specific)
            if len(vnorm) > best_len:
                best_len = len(vnorm)
                best_match = (vid, vname)

    if best_match:
        return best_match

    # 3. Token overlap: if main name token matches
    norm_tokens = set(norm.split())
    for vid, vname, vnorm in venues:
        vnorm_tokens = set(vnorm.split())
        if not vnorm_tokens:
            continue
        # If all venue name tokens appear in the raw name
        if vnorm_tokens and vnorm_tokens.issubset(norm_tokens):
            return vid, vname

    return None, None


def get_db_connection(db_path: str) -> sqlite3.Connection:
    """Get a SQLite connection with WAL mode."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.row_factory = sqlite3.Row
    return conn


def insert_event(
    conn: sqlite3.Connection,
    db_path: str,
    *,
    title: str,
    description: str = None,
    category: str = 'other',
    event_date: str = None,
    event_time: str = None,
    day_of_week: int = None,
    is_recurring: int = 0,
    price: str = None,
    source: str,
    source_url: str = None,
    venue_name_raw: str = None,
) -> bool:
    """
    Insert an event, skipping duplicates.
    Tries to match venue by name.
    Returns True if inserted, False if skipped (duplicate).
    """
    # Check duplicate by source_url (strip query params for comparison)
    if source_url:
        from urllib.parse import urlparse, urlunparse
        parsed = urlparse(source_url)
        base_url = urlunparse((parsed.scheme, parsed.netloc, parsed.path, '', '', ''))
        exists = conn.execute(
            "SELECT 1 FROM venue_events WHERE source_url = ? OR source_url LIKE ?",
            (source_url, base_url + '%')
        ).fetchone()
        if exists:
            return False

    # Check duplicate by title + date + source
    if title and event_date:
        exists = conn.execute(
            "SELECT 1 FROM venue_events WHERE title = ? AND event_date = ? AND source = ?",
            (title, event_date, source)
        ).fetchone()
        if exists:
            return False
    elif title and not event_date:
        # For events without date, dedup by title + source only
        exists = conn.execute(
            "SELECT 1 FROM venue_events WHERE title = ? AND event_date IS NULL AND source = ?",
            (title, source)
        ).fetchone()
        if exists:
            return False

    # Match venue
    venue_id, venue_name = match_venue(venue_name_raw, db_path)

    conn.execute(
        """INSERT INTO venue_events
           (venue_id, title, description, category, event_date, event_time,
            day_of_week, is_recurring, price, source, source_url, venue_name_raw)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (venue_id, title, description, category, event_date, event_time,
         day_of_week, is_recurring, price, source, source_url, venue_name_raw)
    )
    return True
