#!/usr/bin/env python3
"""
Fetch Yandex Maps org URLs and aggregate ratings for Food Concierge venues.

Uses Playwright (patchright stealth) to:
  1. Search Yandex Maps for each venue by name + Kirov
  2. Extract org URL and aggregate rating from the first result
  3. Update url_yandex and rating_yandex in the DB

Only processes venues without url_yandex (or --force re-scrapes all).

Usage:
    python3 scripts/fetch_yandex_ratings.py [--dry-run] [--limit N] [--force]

Env:
    DB_PATH — path to food_concierge.db
"""
import argparse
import logging
import os
import re
import sqlite3
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

DB_PATH = os.environ.get("DB_PATH", "/root/food-concierge/data/food_concierge.db")

# Kirov city Yandex Maps search base URL
SEARCH_URL = "https://yandex.ru/maps/43/kirov/search/{query}/"

# How long to wait for search results (ms)
WAIT_TIMEOUT = 20_000
PAGE_DELAY = 3.0  # seconds between venues


def extract_rating_from_text(text: str) -> float | None:
    """Extract aggregate rating like 4.5 or 4,5 from page text."""
    # Pattern: digit.digit near review count
    matches = re.findall(r'\b([1-5][.,]\d)\b', text)
    candidates = []
    for m in matches:
        try:
            val = float(m.replace(',', '.'))
            if 1.0 <= val <= 5.0:
                candidates.append(val)
        except ValueError:
            pass
    # Prefer values in 3.0-5.0 range (restaurant ratings)
    good = [v for v in candidates if v >= 3.0]
    return good[0] if good else (candidates[0] if candidates else None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--force", action="store_true",
                        help="Re-scrape even if url_yandex already set")
    args = parser.parse_args()

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    where_url = "" if args.force else \
        "AND (url_yandex IS NULL OR url_yandex = '')"

    cur.execute(f"""
        SELECT id, name, address, lat, lon, yandex_maps_url
        FROM venues
        WHERE is_active=1
          {where_url}
        ORDER BY id
    """)
    venues = cur.fetchall()
    if args.limit:
        venues = venues[:args.limit]

    log.info("Venues to process: %d", len(venues))

    try:
        from patchright.sync_api import sync_playwright
        log.info("Using patchright (stealth mode)")
    except ImportError:
        from playwright.sync_api import sync_playwright
        log.info("Using standard playwright")

    ok = 0
    skipped = 0
    failed = 0

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(
            locale="ru-RU",
            timezone_id="Europe/Moscow",
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        page = ctx.new_page()

        for v in venues:
            vid = v["id"]
            name = v["name"]
            log.info("[%d] %s", vid, name)

            # Prefer existing yandex_maps_url (has address), fallback to name search
            import urllib.parse
            yandex_maps_url = v["yandex_maps_url"] if v["yandex_maps_url"] else None
            if yandex_maps_url:
                search_url = yandex_maps_url
            else:
                query = name + " Киров"
                search_url = SEARCH_URL.format(query=urllib.parse.quote(query))

            try:
                page.goto(search_url, timeout=WAIT_TIMEOUT, wait_until="domcontentloaded")

                # Wait for search results or org card to appear
                try:
                    page.wait_for_selector(
                        ".search-list-view__item, .business-card-view, .card-title-view",
                        timeout=WAIT_TIMEOUT,
                    )
                except Exception:
                    log.warning("  timeout waiting for results")
                    failed += 1
                    time.sleep(PAGE_DELAY)
                    continue

                time.sleep(1.0)  # let JS settle

                current_url = page.url
                org_url = None
                rating = None

                # If we already landed on an org page
                if "/org/" in current_url:
                    org_url = current_url.split("?")[0]
                else:
                    # Click first search result
                    first = page.query_selector(
                        ".search-list-view__item:first-child, "
                        ".search-snippet-view:first-child"
                    )
                    if first:
                        first.click()
                        try:
                            page.wait_for_url("**/org/**", timeout=8000)
                        except Exception:
                            pass
                        time.sleep(1.0)
                        current_url = page.url
                        if "/org/" in current_url:
                            org_url = current_url.split("?")[0]

                if not org_url:
                    log.warning("  no org URL found (url=%s)", current_url[:80])
                    skipped += 1
                    time.sleep(PAGE_DELAY)
                    continue

                # Extract org ID from URL
                org_id_m = re.search(r"/org/[^/]+/(\d+)", org_url)
                org_id = org_id_m.group(1) if org_id_m else None

                # Extract aggregate rating
                # Try aria-label on rating element
                rating_el = page.query_selector(
                    "[class*='rating'] [aria-label], "
                    "[class*='business-rating'] [aria-label], "
                    ".business-summary-rating-badge-view__rating"
                )
                if rating_el:
                    aria = rating_el.get_attribute("aria-label") or ""
                    text = rating_el.inner_text() or ""
                    combined = aria + " " + text
                    rating = extract_rating_from_text(combined)

                # Fallback: scan visible text of the card header area
                if not rating:
                    card = page.query_selector(
                        ".business-card-view, .orgpage-header-view"
                    )
                    if card:
                        card_text = card.inner_text() or ""
                        rating = extract_rating_from_text(card_text)

                log.info("  org_url=%s rating=%s", org_url, rating)

                if not args.dry_run:
                    updates = []
                    params = []
                    if org_url:
                        updates.append("url_yandex = ?")
                        params.append(org_url)
                    if rating is not None:
                        updates.append("rating_yandex = ?")
                        params.append(rating)
                    if updates:
                        params.append(vid)
                        cur.execute(
                            f"UPDATE venues SET {', '.join(updates)} WHERE id = ?",
                            params,
                        )
                        con.commit()

                ok += 1

            except Exception as exc:
                log.error("  error: %s", exc)
                failed += 1

            time.sleep(PAGE_DELAY)

        browser.close()

    log.info("Done. ok=%d skipped=%d failed=%d", ok, skipped, failed)
    con.close()


if __name__ == "__main__":
    main()
