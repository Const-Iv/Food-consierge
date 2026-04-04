#!/usr/bin/env python3
"""
Enrich venues with structured delivery_sources in tags_json.

Builds a delivery_sources array and sets dine_in/takeaway flags
based on existing data (chibbis_url, yandex_eda_url, website, venue_type).

Idempotent — safe to run multiple times.
"""
import argparse
import json
import sqlite3
import sys


# Venue types that imply specific service modes
DINE_IN_TYPES = {"restaurant", "cafe", "bar", "fastfood", "canteen", "bakery"}
DELIVERY_TYPES = {"delivery", "darkstore"}


def has_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    """Check if a column exists in a table."""
    cur = conn.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cur.fetchall())


def build_delivery_sources(tags: dict, row: dict) -> list[dict]:
    """Build delivery_sources array from existing venue data."""
    sources: list[dict] = []

    # Chibbis
    chibbis_url = tags.get("chibbis_url")
    if chibbis_url:
        sources.append({
            "type": "chibbis",
            "url": chibbis_url,
            "note": "~+20% к ценам ресторана",
        })

    # Yandex Eda
    yandex_eda_url = row.get("yandex_eda_url")
    if yandex_eda_url:
        sources.append({
            "type": "yandex_eda",
            "url": yandex_eda_url,
            "note": "~+30% к ценам ресторана",
        })

    # Own delivery via website
    website = row.get("website")
    if website:
        sources.append({
            "type": "own",
            "url": website,
            "note": "цены ресторана",
        })

    return sources


def enrich_venues(db_path: str, dry_run: bool = False):
    """Main enrichment logic."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    has_yandex_eda = has_column(conn, "venues", "yandex_eda_url")
    has_website = has_column(conn, "venues", "website")

    # Build SELECT columns list
    columns = ["id", "name", "venue_type", "tags_json"]
    if has_yandex_eda:
        columns.append("yandex_eda_url")
    if has_website:
        columns.append("website")

    cur.execute(f"SELECT {', '.join(columns)} FROM venues WHERE is_active = 1")
    rows = cur.fetchall()

    stats = {
        "total": len(rows),
        "updated": 0,
        "with_chibbis": 0,
        "with_yandex_eda": 0,
        "with_own": 0,
        "with_delivery": 0,
        "with_dine_in": 0,
        "with_takeaway": 0,
    }

    for row in rows:
        row_dict = dict(row)
        tags = json.loads(row_dict.get("tags_json") or "{}")
        venue_type = (row_dict.get("venue_type") or "").lower().strip()

        # Build delivery_sources
        sources = build_delivery_sources(tags, row_dict)

        # Determine service mode flags
        has_any_delivery = bool(sources) or tags.get("delivery") or venue_type in DELIVERY_TYPES
        dine_in = venue_type in DINE_IN_TYPES
        takeaway = venue_type in DINE_IN_TYPES or venue_type in DELIVERY_TYPES

        # Merge into tags — preserve existing values if already set
        changed = False

        if sources:
            # Replace delivery_sources entirely (idempotent rebuild)
            if tags.get("delivery_sources") != sources:
                tags["delivery_sources"] = sources
                changed = True

        if has_any_delivery and not tags.get("delivery"):
            tags["delivery"] = True
            changed = True

        if dine_in and "dine_in" not in tags:
            tags["dine_in"] = True
            changed = True

        if takeaway and "takeaway" not in tags:
            tags["takeaway"] = True
            changed = True

        if not changed:
            continue

        new_tags_json = json.dumps(tags, ensure_ascii=False)

        if not dry_run:
            cur.execute(
                "UPDATE venues SET tags_json = ? WHERE id = ?",
                (new_tags_json, row_dict["id"]),
            )

        stats["updated"] += 1

        # Count sources
        source_types = {s["type"] for s in tags.get("delivery_sources", [])}
        if "chibbis" in source_types:
            stats["with_chibbis"] += 1
        if "yandex_eda" in source_types:
            stats["with_yandex_eda"] += 1
        if "own" in source_types:
            stats["with_own"] += 1
        if tags.get("delivery"):
            stats["with_delivery"] += 1
        if tags.get("dine_in"):
            stats["with_dine_in"] += 1
        if tags.get("takeaway"):
            stats["with_takeaway"] += 1

    if not dry_run:
        conn.commit()

    conn.close()
    return stats


def main():
    parser = argparse.ArgumentParser(description="Enrich venues with delivery_sources in tags_json")
    parser.add_argument("--db", default="food_concierge.db", help="Path to SQLite database")
    parser.add_argument("--dry-run", action="store_true", help="Show what would change without writing")
    args = parser.parse_args()

    print(f"Database: {args.db}")
    if args.dry_run:
        print("DRY RUN — no changes will be written\n")

    stats = enrich_venues(args.db, dry_run=args.dry_run)

    print(f"\nResults:")
    print(f"  Total active venues:  {stats['total']}")
    print(f"  Updated:              {stats['updated']}")
    print(f"  With Chibbis:         {stats['with_chibbis']}")
    print(f"  With Yandex Eda:      {stats['with_yandex_eda']}")
    print(f"  With own delivery:    {stats['with_own']}")
    print(f"  Delivery flag set:    {stats['with_delivery']}")
    print(f"  Dine-in flag set:     {stats['with_dine_in']}")
    print(f"  Takeaway flag set:    {stats['with_takeaway']}")


if __name__ == "__main__":
    main()
