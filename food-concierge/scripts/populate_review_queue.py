"""
Populate review_queue for dishes with low confidence scores.

Usage:
    python scripts/populate_review_queue.py --db food_concierge.db
    python scripts/populate_review_queue.py --db food_concierge.db --dry-run
"""

import argparse
import json
import sqlite3
from datetime import datetime, timezone


REVIEW_RULES = [
    {
        "condition": lambda d: d.get("confidence_score", 1.0) < 0.4,
        "severity": "P1",
        "issue_type": "low_confidence",
        "description": "Dish has very low confidence score (<0.4). Allergen data missing.",
    },
    {
        "condition": lambda d: "broth_base_uncertain" in (d.get("hidden_derivatives") or []),
        "severity": "P2",
        "issue_type": "hidden_derivative_uncertain",
        "description": "Soup/stew — broth base unknown. Risk for no_meat/vegan users.",
    },
    {
        "condition": lambda d: (
            "ingredient_list_incomplete" in (d.get("hidden_derivatives") or [])
            and d.get("entity_type") == "food"
            and d.get("can_be_primary_meal")
        ),
        "severity": "P2",
        "issue_type": "ingredient_list_incomplete",
        "description": "Primary meal dish has no allergen data.",
    },
]


def parse_dishes(dishes_json) -> list[dict]:
    """Safely parse dishes_json field."""
    if not dishes_json:
        return []
    if isinstance(dishes_json, list):
        return dishes_json
    try:
        return json.loads(dishes_json)
    except (json.JSONDecodeError, TypeError):
        return []


def make_dish_hash(venue_id: int, dish_name: str) -> str:
    """Generate a stable pseudo entity_id for a dish."""
    return str(hash(f"{venue_id}:{dish_name}"))


def has_open_record(cur: sqlite3.Cursor, entity_id: str) -> bool:
    """Check if an open (non-resolved) review_queue record exists for this entity."""
    cur.execute(
        """
        SELECT 1 FROM review_queue
        WHERE entity_type = 'dish_candidate'
          AND entity_id = ?
          AND (status IS NULL OR status != 'resolved')
        LIMIT 1
        """,
        (entity_id,),
    )
    return cur.fetchone() is not None


def run(db_path: str, dry_run: bool) -> None:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Fetch active venues that have dishes_json
    cur.execute(
        """
        SELECT id, name, dishes_json
        FROM venues
        WHERE is_active = 1
          AND dishes_json IS NOT NULL
          AND dishes_json != ''
          AND dishes_json != '[]'
        """
    )
    venues = cur.fetchall()

    now = datetime.now(timezone.utc).isoformat()

    stats_total = 0
    stats_by_severity: dict[str, int] = {}
    stats_by_type: dict[str, int] = {}
    skipped_existing = 0

    for venue in venues:
        venue_id = venue["id"]
        dishes = parse_dishes(venue["dishes_json"])

        for dish in dishes:
            # Only process classified dishes
            if not dish.get("_classified"):
                continue

            dish_name = dish.get("name", "")
            if not dish_name:
                continue

            entity_id = make_dish_hash(venue_id, dish_name)

            for rule in REVIEW_RULES:
                try:
                    triggered = rule["condition"](dish)
                except Exception:
                    triggered = False

                if not triggered:
                    continue

                # Check for existing open record
                if has_open_record(cur, entity_id):
                    skipped_existing += 1
                    continue

                severity = rule["severity"]
                issue_type = rule["issue_type"]
                description = rule["description"]

                stats_total += 1
                stats_by_severity[severity] = stats_by_severity.get(severity, 0) + 1
                stats_by_type[issue_type] = stats_by_type.get(issue_type, 0) + 1

                if not dry_run:
                    cur.execute(
                        """
                        INSERT INTO review_queue
                            (entity_type, entity_id, severity, issue_type, status, description, created_at, updated_at)
                        VALUES
                            ('dish_candidate', ?, ?, ?, 'open', ?, ?, ?)
                        """,
                        (entity_id, severity, issue_type, description, now, now),
                    )

    if not dry_run:
        conn.commit()

    conn.close()

    # Print statistics
    mode = "[DRY RUN] " if dry_run else ""
    print(f"\n{mode}review_queue population complete")
    print(f"  New records:       {stats_total}")
    print(f"  Skipped (exists):  {skipped_existing}")
    print()
    print("  By severity:")
    for sev in sorted(stats_by_severity):
        print(f"    {sev}: {stats_by_severity[sev]}")
    print()
    print("  By issue_type:")
    for itype in sorted(stats_by_type):
        print(f"    {itype}: {stats_by_type[itype]}")

    if dry_run:
        print("\n  (No records written — dry-run mode)")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Populate review_queue for dishes with low confidence scores."
    )
    parser.add_argument("--db", required=True, help="Path to SQLite database file")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Preview what would be inserted without writing to DB",
    )
    args = parser.parse_args()
    run(args.db, args.dry_run)


if __name__ == "__main__":
    main()
