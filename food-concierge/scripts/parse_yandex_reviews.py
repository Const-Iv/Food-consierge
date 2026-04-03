#!/usr/bin/env python3
"""
Scrape Yandex.Maps reviews for Food Concierge venues.

Fetches the Yandex Maps page for each venue that has url_yandex set,
attempts to extract reviews from the server-side rendered JSON (window.__PRELOADED_STATE__
or similar blobs embedded in <script> tags).  Yandex is heavily JS-rendered; when no
review JSON is found the venue is logged as "requires JS" and skipped.

Extracted reviews are written to venue_reviews with source='yandex'.
Duplicates are skipped (INSERT OR IGNORE on (venue_id, source, text) uniqueness
checked via the existing table constraint, or by an explicit pre-check).

Usage:
    python3 scripts/parse_yandex_reviews.py [--db /path/to/db] [--limit N]

Env:
    DB_PATH — path to food_concierge.db
              (default: /root/food-concierge/data/food_concierge.db)
"""

import argparse
import json
import logging
import os
import re
import sqlite3
import time
from datetime import datetime
from typing import Optional

import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

DB_PATH = os.environ.get("DB_PATH", "/root/food-concierge/data/food_concierge.db")

REQUEST_DELAY = 2.0  # seconds between venue fetches

# Realistic desktop browser headers to reduce bot-detection blocks
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.5,en;q=0.3",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
}

# Patterns that indicate a reviews JSON blob is present in the page
REVIEW_NEEDLE = re.compile(r'"reviews"\s*:\s*\[', re.IGNORECASE)

# Patterns for the SSR/hydration state blobs Yandex Maps uses
PRELOAD_PATTERNS = [
    # window.__PRELOADED_STATE__ = {...};
    re.compile(
        r'window\.__PRELOADED_STATE__\s*=\s*({.+?})\s*(?:;|</script>)',
        re.DOTALL,
    ),
    # window.__data = {...};
    re.compile(
        r'window\.__data\s*=\s*({.+?})\s*(?:;|</script>)',
        re.DOTALL,
    ),
    # __REACT_QUERY_STATE__ or similar
    re.compile(
        r'window\.__[A-Z_]+STATE__\s*=\s*({.+?})\s*(?:;|</script>)',
        re.DOTALL,
    ),
]

# Yandex date strings come in various formats; we normalise to YYYY-MM-DD
DATE_PATTERNS = [
    # ISO: 2024-03-15T10:23:00.000Z
    re.compile(r'^(\d{4}-\d{2}-\d{2})'),
    # epoch milliseconds (fallback — unlikely in JSON text, but just in case)
]


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

def get_venues(db_path: str) -> list[dict]:
    """Return all active venues that have a Yandex Maps URL."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT id, name, url_yandex FROM venues "
        "WHERE url_yandex IS NOT NULL AND url_yandex != '' AND is_active = 1"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def count_existing_yandex_reviews(db_path: str, venue_id: int) -> int:
    """Count how many Yandex reviews we already have for this venue."""
    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT COUNT(*) FROM venue_reviews WHERE venue_id = ? AND source = 'yandex'",
        (venue_id,),
    ).fetchone()
    conn.close()
    return row[0] or 0


def insert_reviews(
    db_path: str,
    venue_id: int,
    reviews: list[dict],
) -> int:
    """Insert reviews into venue_reviews, skipping duplicates. Returns count inserted."""
    conn = sqlite3.connect(db_path)
    inserted = 0
    for r in reviews:
        # Pre-check: skip if the same text already exists for this venue+source
        exists = conn.execute(
            "SELECT 1 FROM venue_reviews WHERE venue_id = ? AND source = 'yandex' AND text = ?",
            (venue_id, r["text"]),
        ).fetchone()
        if exists:
            continue
        try:
            conn.execute(
                """INSERT INTO venue_reviews
                       (venue_id, source, rating, text, author, date)
                   VALUES (?, 'yandex', ?, ?, ?, ?)""",
                (
                    venue_id,
                    r.get("rating"),
                    r["text"],
                    r.get("author"),
                    r.get("date"),
                ),
            )
            inserted += 1
        except sqlite3.IntegrityError:
            pass
    conn.commit()
    conn.close()
    return inserted


# ---------------------------------------------------------------------------
# HTTP + parsing helpers
# ---------------------------------------------------------------------------

def fetch_page(url: str) -> Optional[str]:
    """Fetch a URL and return the response body text, or None on error."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20, allow_redirects=True)
        if resp.status_code == 200:
            return resp.text
        log.warning("  HTTP %d for %s", resp.status_code, url)
        return None
    except requests.RequestException as exc:
        log.error("  Request error for %s: %s", url, exc)
        return None


def normalise_date(raw: str) -> Optional[str]:
    """Try to parse a Yandex date string into YYYY-MM-DD, return None on failure."""
    if not raw:
        return None
    for pat in DATE_PATTERNS:
        m = pat.match(raw.strip())
        if m:
            return m.group(1)
    return None


def extract_reviews_from_blob(blob: dict) -> list[dict]:
    """
    Recursively search a deserialized JSON blob for a 'reviews' list and parse
    each entry into our canonical format.

    Yandex Maps buries reviews at varying depths depending on the page variant.
    We do a depth-limited BFS/DFS to find a list whose first element looks like
    a review (has 'text' and either 'rating' or 'author').
    """
    results = []

    def _search(node, depth: int) -> None:
        if depth > 10:
            return
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "reviews" and isinstance(value, list) and value:
                    # Check if the first item looks like a review object
                    first = value[0] if value else {}
                    if isinstance(first, dict) and (
                        "text" in first or "rating" in first or "author" in first
                    ):
                        for raw in value:
                            parsed = _parse_single_review(raw)
                            if parsed:
                                results.append(parsed)
                        return  # stop descending into this subtree
                else:
                    _search(value, depth + 1)
        elif isinstance(node, list):
            for item in node:
                _search(item, depth + 1)

    _search(blob, 0)
    return results


def _parse_single_review(raw: dict) -> Optional[dict]:
    """Convert a raw Yandex review dict to our storage format."""
    if not isinstance(raw, dict):
        return None

    # Text — required; skip if absent or too short
    text = (
        raw.get("text")
        or raw.get("body")
        or raw.get("comment")
        or ""
    )
    if isinstance(text, dict):
        # Sometimes text is {value: "...", ..}
        text = text.get("value") or text.get("text") or ""
    text = str(text).strip()
    if len(text) < 3:
        return None

    # Rating — float 1-5
    rating_raw = (
        raw.get("rating")
        or raw.get("stars")
        or raw.get("grade")
    )
    rating = None
    try:
        if rating_raw is not None:
            rating = float(rating_raw)
            # Yandex sometimes uses 1-10 scale — normalise to 1-5
            if rating > 5:
                rating = round(rating / 2, 1)
    except (TypeError, ValueError):
        pass

    # Author
    author_raw = raw.get("author") or raw.get("user") or {}
    if isinstance(author_raw, dict):
        author = (
            author_raw.get("name")
            or author_raw.get("publicName")
            or author_raw.get("displayName")
        )
    elif isinstance(author_raw, str):
        author = author_raw
    else:
        author = None

    # Date
    date_raw = (
        raw.get("createdTime")
        or raw.get("date")
        or raw.get("dateCreated")
        or raw.get("created")
        or ""
    )
    date = normalise_date(str(date_raw)) if date_raw else None

    return {
        "text": text,
        "rating": rating,
        "author": author,
        "date": date,
    }


def try_extract_from_script_tags(html: str) -> Optional[list[dict]]:
    """
    Attempt to extract reviews from script-tag JSON blobs.

    Returns a list of parsed reviews (possibly empty) if we found relevant JSON,
    or None if the page clearly needs JS to render (SPA shell only).
    """
    # Quick check: does the page even mention reviews JSON?
    has_review_structure = REVIEW_NEEDLE.search(html) is not None

    found_any_state_blob = False

    for pat in PRELOAD_PATTERNS:
        for m in pat.finditer(html):
            found_any_state_blob = True
            raw_json = m.group(1)
            try:
                blob = json.loads(raw_json)
            except json.JSONDecodeError:
                # Blob is truncated or malformed; try a partial parse by
                # trimming at the last complete top-level key boundary — not
                # worth the complexity, just skip.
                continue

            reviews = extract_reviews_from_blob(blob)
            if reviews:
                return reviews

    # Also scan for standalone inline review arrays anywhere in script tags
    # (some Yandex page variants embed partial data as JSON-in-comment or
    # as a named variable assignment).
    inline_pat = re.compile(
        r'(?:reviewsList|allReviews|orgReviews)\s*=\s*(\[.+?\])\s*;',
        re.DOTALL,
    )
    for m in inline_pat.finditer(html):
        try:
            arr = json.loads(m.group(1))
            reviews = []
            for item in arr:
                parsed = _parse_single_review(item)
                if parsed:
                    reviews.append(parsed)
            if reviews:
                return reviews
        except json.JSONDecodeError:
            continue

    # Distinguish: found a preloaded state blob (but without reviews) vs.
    # a pure JS-shell page (no state blob at all).
    if not found_any_state_blob and not has_review_structure:
        return None  # signals "requires JS"

    return []  # state found but no reviews in it


def page_requires_js(html: str) -> bool:
    """
    Heuristic: the page is a bare React/JS shell if it has <div id="app">
    or <div id="root"> but no meaningful text content besides the script loader.
    """
    has_app_div = bool(
        re.search(r'<div\s+id=["\'](?:app|root)["\']', html)
    )
    # If a preloaded state blob exists, the page is SSR even if there's an #app div
    has_ssr_data = any(pat.search(html) for pat in PRELOAD_PATTERNS)
    return has_app_div and not has_ssr_data


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def process_venue(venue: dict, db_path: str) -> dict:
    """
    Fetch and parse Yandex reviews for one venue.

    Returns a status dict with keys: status, inserted, message.
    """
    vid = venue["id"]
    name = venue["name"]
    url = venue["url_yandex"].strip()

    # Ensure the URL is absolute
    if not url.startswith("http"):
        url = "https://" + url

    html = fetch_page(url)
    if html is None:
        return {"status": "error", "inserted": 0, "message": "fetch failed"}

    # Quick JS-shell check
    if page_requires_js(html):
        return {"status": "requires_js", "inserted": 0, "message": "page requires JS rendering"}

    reviews = try_extract_from_script_tags(html)

    if reviews is None:
        # No state blob at all — definitely needs JS
        return {"status": "requires_js", "inserted": 0, "message": "no SSR data found"}

    if not reviews:
        return {"status": "no_reviews", "inserted": 0, "message": "state found but no reviews extracted"}

    inserted = insert_reviews(db_path, vid, reviews)
    return {
        "status": "ok",
        "inserted": inserted,
        "message": f"{len(reviews)} parsed, {inserted} inserted",
    }


def main(db_path: str, limit: Optional[int] = None) -> None:
    log.info("=== Yandex Reviews Parser ===")
    log.info("DB: %s", db_path)

    venues = get_venues(db_path)
    if limit:
        venues = venues[:limit]

    log.info("Venues with url_yandex: %d", len(venues))

    totals = {"ok": 0, "requires_js": 0, "no_reviews": 0, "error": 0, "inserted": 0}

    for i, venue in enumerate(venues, 1):
        vid = venue["id"]
        name = venue["name"]
        existing = count_existing_yandex_reviews(db_path, vid)

        log.info("[%d/%d] [%d] %s (existing: %d)", i, len(venues), vid, name, existing)

        result = process_venue(venue, db_path)
        status = result["status"]
        totals[status] = totals.get(status, 0) + 1

        if status == "ok":
            totals["inserted"] += result["inserted"]
            print(f"  [{vid}] {name}: {result['inserted']} reviews inserted ({result['message']})")
        elif status == "requires_js":
            log.info("  [%d] %s: requires JS — skipping", vid, name)
        elif status == "no_reviews":
            log.info("  [%d] %s: %s", vid, name, result["message"])
        else:
            log.warning("  [%d] %s: %s", vid, name, result["message"])

        if i < len(venues):
            time.sleep(REQUEST_DELAY)

    log.info("=" * 60)
    log.info("SUMMARY:")
    log.info("  Venues processed: %d", len(venues))
    log.info("  OK (had data):    %d", totals["ok"])
    log.info("  Requires JS:      %d", totals["requires_js"])
    log.info("  No reviews:       %d", totals["no_reviews"])
    log.info("  Errors:           %d", totals.get("error", 0))
    log.info("  Total inserted:   %d", totals["inserted"])

    # Final DB count
    conn = sqlite3.connect(db_path)
    total_in_db = conn.execute(
        "SELECT COUNT(*) FROM venue_reviews WHERE source = 'yandex'"
    ).fetchone()[0]
    conn.close()
    log.info("  Total Yandex reviews in DB: %d", total_in_db)

    if totals["requires_js"] > 0:
        log.info(
            "NOTE: %d venues need JS rendering. "
            "Consider using Selenium/Playwright or the Yandex Maps mobile API "
            "for full coverage.",
            totals["requires_js"],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Yandex.Maps review scraper")
    parser.add_argument("--db", default=DB_PATH, help="Path to food_concierge.db")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process only the first N venues (useful for testing)",
    )
    args = parser.parse_args()
    main(db_path=args.db, limit=args.limit)
