#!/usr/bin/env python3
"""
Match existing venues with Yandex Eda by checking if their slug exists.
Uses transliteration of venue name to guess the Yandex Eda slug,
then verifies with HTTP HEAD request.

Idempotent — safe to run multiple times.
"""
import argparse
import json
import re
import sqlite3
import time
import urllib.request
import urllib.error
from transliterate import translit


def slugify(name: str) -> str:
    """Convert Russian restaurant name to a Yandex-Eda-style slug."""
    # Transliterate to Latin
    try:
        latin = translit(name, 'ru', reversed=True)
    except Exception:
        latin = name
    # Lowercase, replace non-alphanums with hyphens, collapse
    slug = re.sub(r'[^a-z0-9]+', '-', latin.lower()).strip('-')
    return slug


def check_yandex_eda_url(slug: str) -> str | None:
    """Check if a Yandex Eda restaurant page exists. Returns URL or None."""
    url = f"https://eda.yandex.ru/kirov/restaurant/{slug}"
    req = urllib.request.Request(url, method='HEAD', headers={
        'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36',
    })
    try:
        resp = urllib.request.urlopen(req, timeout=5)
        if resp.status == 200:
            return url
    except (urllib.error.HTTPError, urllib.error.URLError, OSError):
        pass
    return None


# Common slug variations to try
def slug_variants(name: str) -> list[str]:
    """Generate multiple slug candidates for a venue name."""
    base = slugify(name)
    variants = [base]
    # Without common suffixes
    for suffix in ['-kirov', '-bar', '-kafe', '-restoran', '-pizza', '-sushi']:
        if base.endswith(suffix):
            variants.append(base[:-len(suffix)])
    # With -kirov suffix
    if not base.endswith('-kirov'):
        variants.append(base + '-kirov')
    # Strip trailing numbers
    stripped = re.sub(r'-?\d+$', '', base)
    if stripped != base:
        variants.append(stripped)
    return list(dict.fromkeys(variants))  # dedupe preserving order


def main():
    parser = argparse.ArgumentParser(description="Match venues with Yandex Eda by name")
    parser.add_argument("--db", default="data/food_concierge.db", help="Path to DB")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=0, help="Limit venues to check (0=all)")
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row

    # Check if yandex_eda_url column exists
    cols = {r[1] for r in conn.execute("PRAGMA table_info(venues)").fetchall()}
    if "yandex_eda_url" not in cols:
        print("Adding yandex_eda_url column...")
        conn.execute("ALTER TABLE venues ADD COLUMN yandex_eda_url TEXT")
        conn.commit()

    # Get venues without yandex_eda_url
    query = "SELECT id, name, tags_json FROM venues WHERE is_active = 1 AND (yandex_eda_url IS NULL OR yandex_eda_url = '')"
    if args.limit:
        query += f" LIMIT {args.limit}"
    rows = conn.execute(query).fetchall()

    print(f"Checking {len(rows)} venues against Yandex Eda...\n")

    found = 0
    checked = 0

    for row in rows:
        vid = row["id"]
        name = row["name"]
        variants = slug_variants(name)
        checked += 1

        matched_url = None
        for slug in variants:
            url = check_yandex_eda_url(slug)
            if url:
                matched_url = url
                break
            time.sleep(0.3)  # rate limit

        if matched_url:
            found += 1
            print(f"  ✓ {name} → {matched_url}")
            if not args.dry_run:
                # Update yandex_eda_url
                conn.execute("UPDATE venues SET yandex_eda_url = ? WHERE id = ?", (matched_url, vid))
                # Update tags_json
                tags = json.loads(row["tags_json"] or "{}")
                tags["yandex_eda"] = True
                tags["delivery"] = True
                conn.execute("UPDATE venues SET tags_json = ? WHERE id = ?", (json.dumps(tags, ensure_ascii=False), vid))
        else:
            print(f"  ✗ {name} (tried: {', '.join(variants[:3])})")

        if checked % 10 == 0:
            print(f"\n--- Progress: {checked}/{len(rows)}, found: {found} ---\n")
            if not args.dry_run:
                conn.commit()

    if not args.dry_run:
        conn.commit()
    conn.close()

    print(f"\n=== DONE ===")
    print(f"Checked: {checked}")
    print(f"Matched: {found}")
    print(f"Not found: {checked - found}")


if __name__ == "__main__":
    main()
