#!/usr/bin/env python3
"""
backfill_dish_tables.py — Backfill dish_classification, dish_flags,
dish_cooking_profile, dish_hidden_derivatives, and data_confidence_snapshots
from existing venues.dishes_json entries marked with _classified=true.

Usage:
    python backfill_dish_tables.py [--db PATH] [--dry-run]
"""

import argparse
import json
import logging
import os
import sqlite3
from pathlib import Path

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _calc_confidence(dish: dict) -> float:
    score = 0.3  # base
    if dish.get("allergens"):
        score += 0.2
    if dish.get("kcal"):
        score += 0.15
    if dish.get("protein_g"):
        score += 0.1
    if dish.get("description"):
        score += 0.1
    entity = dish.get("entity_type")
    if entity and entity != "other":
        score += 0.15
    return min(score, 1.0)


def _risk_flags(dish: dict) -> list:
    flags = []
    cat = (dish.get("category") or "").lower()
    name = (dish.get("name") or "").lower()
    if any(k in cat + name for k in ["суп", "борщ", "бульон", "похлёбк", "солянк"]):
        if not dish.get("restriction_flags", {}).get("contains_meat"):
            flags.append("broth_base_uncertain")
    if not dish.get("allergens"):
        flags.append("ingredient_list_incomplete")
    return flags


def _cooking_profile(dish: dict) -> dict:
    name = (dish.get("name") or "").lower()
    cat = (dish.get("category") or "").lower()
    text = name + " " + cat
    return {
        "fried_flag": any(k in text for k in ["жарен", "жар.", "панир", "в кляре"]),
        "deep_fried_flag": any(k in text for k in ["фри", "фритюр", "во фритюр"]),
        "grilled_flag": any(k in text for k in ["гриль", "на решетк", "барбекю", "bbq"]),
        "smoked_flag": any(k in text for k in ["копч", "смокед"]),
        "raw_flag": any(k in text for k in ["карпаччо", "тартар", "севич", "сашими"]),
    }


def _bool_to_int(val) -> int:
    """Convert truthy value to SQLite INTEGER (0/1)."""
    return 1 if val else 0


# ---------------------------------------------------------------------------
# Migration runner
# ---------------------------------------------------------------------------


def run_migration(conn: sqlite3.Connection, migration_path: str) -> None:
    """Execute the SQL migration file."""
    if not os.path.exists(migration_path):
        raise FileNotFoundError(f"Migration file not found: {migration_path}")
    with open(migration_path, "r", encoding="utf-8") as f:
        sql = f.read()
    conn.executescript(sql)
    log.info("Migration applied: %s", migration_path)


# ---------------------------------------------------------------------------
# Core backfill logic
# ---------------------------------------------------------------------------


def _get_or_create_dish(cur: sqlite3.Cursor, venue_id: int, dish: dict) -> int:
    """
    Return dishes.id for the dish, creating the row if it does not exist.
    Lookup key: (venue_id, name, price).
    """
    name = dish.get("name") or ""
    price = dish.get("price")

    cur.execute(
        "SELECT id FROM dishes WHERE venue_id = ? AND name = ? AND (price = ? OR (price IS NULL AND ? IS NULL))",
        (venue_id, name, price, price),
    )
    row = cur.fetchone()
    if row:
        return row[0]

    # Insert minimal row into dishes
    cur.execute(
        """
        INSERT INTO dishes (venue_id, name, description, category, price,
                            kcal, protein_g, fat_g, carbs_g,
                            allergens, tags, is_available, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, datetime('now'))
        """,
        (
            venue_id,
            name,
            dish.get("description"),
            dish.get("category"),
            price,
            dish.get("kcal"),
            dish.get("protein_g"),
            dish.get("fat_g"),
            dish.get("carbs_g"),
            json.dumps(dish.get("allergens") or [], ensure_ascii=False),
            json.dumps(dish.get("tags") or [], ensure_ascii=False),
        ),
    )
    return cur.lastrowid


def _upsert_classification(cur: sqlite3.Cursor, dish_id: int, dish: dict) -> None:
    flags = dish.get("restriction_flags") or {}
    cur.execute(
        """
        INSERT OR REPLACE INTO dish_classification
          (dish_id, entity_type, course_role, can_be_primary_meal, is_alcoholic,
           meal_time_fit, goal_tags, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, '[]', '[]',
                COALESCE((SELECT created_at FROM dish_classification WHERE dish_id = ?), datetime('now')),
                datetime('now'))
        """,
        (
            dish_id,
            dish.get("entity_type") or "food",
            dish.get("course_role") or "other",
            _bool_to_int(dish.get("can_be_primary_meal")),
            _bool_to_int(dish.get("is_alcoholic")),
            dish_id,
        ),
    )


def _upsert_flags(cur: sqlite3.Cursor, dish_id: int, dish: dict) -> None:
    rf = dish.get("restriction_flags") or {}
    cur.execute(
        """
        INSERT OR REPLACE INTO dish_flags
          (dish_id,
           contains_meat, contains_poultry, contains_fish, contains_seafood,
           contains_dairy, contains_egg, contains_gluten, contains_nuts,
           contains_sesame, contains_onion, contains_garlic,
           contains_added_sugar, contains_animal_broth, contains_animal_fat,
           contains_gelatin, broth_base_uncertain,
           updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        """,
        (
            dish_id,
            _bool_to_int(rf.get("contains_meat")),
            _bool_to_int(rf.get("contains_poultry")),
            _bool_to_int(rf.get("contains_fish")),
            _bool_to_int(rf.get("contains_seafood")),
            _bool_to_int(rf.get("contains_dairy")),
            _bool_to_int(rf.get("contains_egg")),
            _bool_to_int(rf.get("contains_gluten")),
            _bool_to_int(rf.get("contains_nuts")),
            _bool_to_int(rf.get("contains_sesame")),
            _bool_to_int(rf.get("contains_onion")),
            _bool_to_int(rf.get("contains_garlic")),
            _bool_to_int(rf.get("contains_added_sugar")),
            _bool_to_int(rf.get("contains_animal_broth")),
            _bool_to_int(rf.get("contains_animal_fat")),
            _bool_to_int(rf.get("contains_gelatin")),
            _bool_to_int(rf.get("broth_base_uncertain")),
        ),
    )


def _upsert_cooking_profile(cur: sqlite3.Cursor, dish_id: int, dish: dict) -> None:
    cp = _cooking_profile(dish)
    cur.execute(
        """
        INSERT OR REPLACE INTO dish_cooking_profile
          (dish_id, fried_flag, deep_fried_flag, grilled_flag, smoked_flag, raw_flag,
           updated_at)
        VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
        """,
        (
            dish_id,
            _bool_to_int(cp["fried_flag"]),
            _bool_to_int(cp["deep_fried_flag"]),
            _bool_to_int(cp["grilled_flag"]),
            _bool_to_int(cp["smoked_flag"]),
            _bool_to_int(cp["raw_flag"]),
        ),
    )


def _insert_confidence_snapshot(cur: sqlite3.Cursor, dish_id: int, dish: dict) -> None:
    overall = _calc_confidence(dish)
    flags = _risk_flags(dish)
    allergens = dish.get("allergens")
    allergen_quality = 0.8 if allergens else 0.2
    completeness = overall  # proxy

    cur.execute(
        """
        INSERT INTO data_confidence_snapshots
          (entity_type, entity_id, freshness_score, completeness_score,
           allergen_quality_score, overall_confidence_score, risk_flags, created_at)
        VALUES ('dish', ?, NULL, ?, ?, ?, ?, datetime('now'))
        """,
        (
            dish_id,
            round(completeness, 3),
            round(allergen_quality, 3),
            round(overall, 3),
            json.dumps(flags, ensure_ascii=False),
        ),
    )


def _insert_hidden_derivatives(cur: sqlite3.Cursor, dish_id: int, dish: dict) -> None:
    """Insert meat_broth derivative for uncertain soup dishes."""
    entity_type = dish.get("entity_type") or "food"
    course_role = dish.get("course_role") or "other"
    rf = dish.get("restriction_flags") or {}

    if entity_type == "food" and course_role == "soup" and not rf.get("contains_meat"):
        # Check if already exists (idempotency)
        cur.execute(
            """
            SELECT id FROM dish_hidden_derivatives
            WHERE dish_id = ? AND derivative_type = 'meat_broth'
            """,
            (dish_id,),
        )
        if cur.fetchone() is None:
            cur.execute(
                """
                INSERT INTO dish_hidden_derivatives
                  (dish_id, derivative_type, confidence_score, created_at)
                VALUES (?, 'meat_broth', 0.4, datetime('now'))
                """,
                (dish_id,),
            )


# ---------------------------------------------------------------------------
# Main processing
# ---------------------------------------------------------------------------


def process_db(db_path: str, dry_run: bool, migration_path: str) -> None:
    if not os.path.exists(db_path):
        log.error("Database not found: %s", db_path)
        raise SystemExit(1)

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")

    try:
        # Step 1: apply migration (always, it's idempotent)
        if dry_run:
            log.info("[DRY-RUN] Would apply migration: %s", migration_path)
        else:
            run_migration(conn, migration_path)

        # Step 2: load active venues with dishes_json
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, dishes_json
            FROM venues
            WHERE is_active = 1
              AND dishes_json IS NOT NULL
              AND dishes_json != '[]'
              AND dishes_json != ''
            """
        )
        venues = cur.fetchall()
        log.info("Active venues with dishes_json: %d", len(venues))

        stats = {
            "venues_processed": 0,
            "dishes_total": 0,
            "dishes_classified": 0,
            "dishes_created": 0,
            "dishes_found_existing": 0,
            "classification_upserted": 0,
            "flags_upserted": 0,
            "cooking_profiles_upserted": 0,
            "confidence_snapshots_inserted": 0,
            "hidden_derivatives_inserted": 0,
            "errors": 0,
        }

        for venue_id, dishes_json_raw in venues:
            try:
                dishes = json.loads(dishes_json_raw)
            except (json.JSONDecodeError, TypeError):
                log.warning("venue %d: invalid dishes_json, skipping", venue_id)
                stats["errors"] += 1
                continue

            if not isinstance(dishes, list):
                continue

            stats["venues_processed"] += 1
            stats["dishes_total"] += len(dishes)
            venue_classified_count = 0

            for dish in dishes:
                if not isinstance(dish, dict):
                    continue
                if not dish.get("_classified"):
                    continue

                stats["dishes_classified"] += 1
                venue_classified_count += 1

                if dry_run:
                    # Just count — don't touch DB
                    continue

                try:
                    # Upsert dish row
                    existing_id = cur.execute(
                        "SELECT id FROM dishes WHERE venue_id = ? AND name = ? "
                        "AND (price = ? OR (price IS NULL AND ? IS NULL))",
                        (venue_id, dish.get("name") or "", dish.get("price"), dish.get("price")),
                    ).fetchone()

                    if existing_id:
                        dish_id = existing_id[0]
                        stats["dishes_found_existing"] += 1
                    else:
                        dish_id = _get_or_create_dish(cur, venue_id, dish)
                        stats["dishes_created"] += 1

                    _upsert_classification(cur, dish_id, dish)
                    stats["classification_upserted"] += 1

                    _upsert_flags(cur, dish_id, dish)
                    stats["flags_upserted"] += 1

                    _upsert_cooking_profile(cur, dish_id, dish)
                    stats["cooking_profiles_upserted"] += 1

                    _insert_confidence_snapshot(cur, dish_id, dish)
                    stats["confidence_snapshots_inserted"] += 1

                    before_deriv = cur.execute(
                        "SELECT COUNT(*) FROM dish_hidden_derivatives WHERE dish_id = ?",
                        (dish_id,),
                    ).fetchone()[0]
                    _insert_hidden_derivatives(cur, dish_id, dish)
                    after_deriv = cur.execute(
                        "SELECT COUNT(*) FROM dish_hidden_derivatives WHERE dish_id = ?",
                        (dish_id,),
                    ).fetchone()[0]
                    stats["hidden_derivatives_inserted"] += after_deriv - before_deriv

                except Exception as exc:
                    log.warning(
                        "venue %d / dish %r: error — %s",
                        venue_id,
                        dish.get("name"),
                        exc,
                    )
                    stats["errors"] += 1

            # Write venue-level confidence snapshot (FR-7)
            if not dry_run and len(dishes) > 0:
                dish_count = len(dishes)
                avg_confidence = round(venue_classified_count / dish_count, 3)
                try:
                    cur.execute(
                        """INSERT INTO data_confidence_snapshots
                           (entity_type, entity_id, completeness_score, overall_confidence_score, risk_flags)
                           VALUES ('venue', ?, ?, ?, ?)""",
                        (
                            venue_id,
                            avg_confidence,
                            avg_confidence,
                            json.dumps({"dish_count": dish_count, "classified_count": venue_classified_count}),
                        ),
                    )
                except Exception as exc:
                    log.warning("venue %d: confidence snapshot failed — %s", venue_id, exc)

        if not dry_run:
            conn.commit()
            log.info("Changes committed.")
        else:
            log.info("[DRY-RUN] No changes written.")

    finally:
        conn.close()

    # ---------------------------------------------------------------------------
    # Summary
    # ---------------------------------------------------------------------------
    log.info("=" * 50)
    log.info("Backfill complete%s", " (DRY-RUN)" if dry_run else "")
    log.info("  Venues processed         : %d", stats["venues_processed"])
    log.info("  Dishes total (in JSON)   : %d", stats["dishes_total"])
    log.info("  Dishes with _classified  : %d", stats["dishes_classified"])
    if not dry_run:
        log.info("  Dishes created in DB     : %d", stats["dishes_created"])
        log.info("  Dishes found existing    : %d", stats["dishes_found_existing"])
        log.info("  dish_classification rows : %d", stats["classification_upserted"])
        log.info("  dish_flags rows          : %d", stats["flags_upserted"])
        log.info("  dish_cooking_profile rows: %d", stats["cooking_profiles_upserted"])
        log.info("  confidence_snapshots     : %d", stats["confidence_snapshots_inserted"])
        log.info("  hidden_derivatives added : %d", stats["hidden_derivatives_inserted"])
    if stats["errors"]:
        log.warning("  Errors / skipped         : %d", stats["errors"])
    log.info("=" * 50)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    script_dir = Path(__file__).resolve().parent

    parser = argparse.ArgumentParser(
        description="Backfill dish classification tables from venues.dishes_json"
    )
    parser.add_argument(
        "--db",
        default=str(script_dir / ".." / ".." / "food_concierge.db"),
        help="Path to SQLite database (default: ../../food_concierge.db from scripts/)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse and count without writing to the database",
    )
    args = parser.parse_args()

    db_path = str(Path(args.db).resolve())
    migration_path = str(script_dir / ".." / "migrations" / "002_dish_classification_tables.sql")

    log.info("Database  : %s", db_path)
    log.info("Migration : %s", migration_path)
    log.info("Dry-run   : %s", args.dry_run)

    process_db(db_path, args.dry_run, migration_path)


if __name__ == "__main__":
    main()
