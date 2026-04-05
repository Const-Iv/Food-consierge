#!/usr/bin/env python3
"""
populate_dish_components.py

Populates dish_components table with category-level ingredient inference
based on dish name/category and restriction_flags from dishes_json.

Usage:
    python scripts/populate_dish_components.py --db path/to/db.sqlite3
    python scripts/populate_dish_components.py --db path/to/db.sqlite3 --dry-run
"""

import argparse
import json
import logging
import sqlite3
import sys
from collections import defaultdict

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# (ingredient_name_normalized, component_role, animal_origin_class, is_primary)
CATEGORY_COMPONENTS: dict[str, list[tuple[str, str, str, bool]]] = {
    "мясн":        [("мясо", "protein", "mammal_meat", True)],
    "бургер":      [("котлета", "protein", "mammal_meat", True), ("булочка", "carb", "none", False)],
    "пицца":       [("тесто", "carb", "none", True), ("соус", "sauce", "none", False)],
    "паст":        [("паста", "carb", "none", True)],
    "суп":         [("бульон", "liquid", "none", True)],
    "салат":       [("овощи", "vegetable", "none", True)],
    "стейк":       [("говядина", "protein", "mammal_meat", True)],
    "гриль":       [("мясо", "protein", "mammal_meat", True)],
    "рыб":         [("рыба", "protein", "fish", True)],
    "морепродукт": [("морепродукты", "protein", "seafood", True)],
    "десерт":      [("сахар", "sweetener", "none", True)],
    "выпечк":      [("тесто", "carb", "none", True), ("масло", "fat", "dairy", False)],
    "торт":        [("бисквит", "carb", "none", True), ("крем", "fat", "dairy", False)],
    "кофе":        [("кофе", "beverage_base", "none", True)],
    "чай":         [("чай", "beverage_base", "none", True)],
    "сок":         [("сок", "beverage_base", "none", True)],
    "вин":         [("вино", "alcohol", "none", True)],
    "пив":         [("пиво", "alcohol", "none", True)],
    "коктейл":     [("алкоголь", "alcohol", "none", True)],
}

# restriction_flags key → (ingredient_name_normalized, component_role, animal_origin_class)
FLAG_COMPONENTS: dict[str, tuple[str, str, str]] = {
    "contains_meat":    ("мясо", "protein", "mammal_meat"),
    "contains_fish":    ("рыба", "protein", "fish"),
    "contains_dairy":   ("молочные продукты", "fat", "dairy"),
    "contains_poultry": ("птица", "protein", "poultry"),
    "contains_seafood": ("морепродукты", "protein", "seafood"),
    "contains_egg":     ("яйцо", "protein", "egg"),
}


def match_category(name: str) -> list[tuple[str, str, str, bool]]:
    """Return component list for first matching category keyword in name."""
    name_lower = name.lower()
    for keyword, components in CATEGORY_COMPONENTS.items():
        if keyword in name_lower:
            return components
    return []


def build_components_for_dish(
    dish_id: int,
    dish_name: str,
    dishes_json: dict,
) -> list[dict]:
    """
    Build a list of component dicts for a single dish.
    Deduplicates by ingredient_name_normalized.
    """
    seen: set[str] = set()
    components: list[dict] = []

    def add(
        ingredient: str,
        role: str,
        animal_class: str,
        is_primary: bool,
        is_hidden: bool = False,
        confidence: float = 0.6,
    ) -> None:
        if ingredient in seen:
            return
        seen.add(ingredient)
        components.append({
            "dish_id": dish_id,
            "component_role": role,
            "ingredient_name_normalized": ingredient,
            "ingredient_group": None,
            "animal_origin_class": animal_class,
            "is_primary_component": 1 if is_primary else 0,
            "is_hidden_component": 1 if is_hidden else 0,
            "confidence_score": confidence,
        })

    # 1. Category-level inference from dish name
    for ingredient, role, animal_class, is_primary in match_category(dish_name):
        add(ingredient, role, animal_class, is_primary, confidence=0.6)

    # 2. Restriction flags override / supplement
    restriction_flags = dishes_json.get("restriction_flags", {})
    if isinstance(restriction_flags, str):
        try:
            restriction_flags = json.loads(restriction_flags)
        except (json.JSONDecodeError, TypeError):
            restriction_flags = {}

    for flag_key, (ingredient, role, animal_class) in FLAG_COMPONENTS.items():
        if restriction_flags.get(flag_key):
            add(ingredient, role, animal_class, is_primary=False, is_hidden=True, confidence=0.8)

    return components


def populate(db_path: str, dry_run: bool) -> None:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Fetch all dishes joined with their dish_flags
    cur.execute("""
        SELECT d.id, d.name, d.category,
               df.contains_meat, df.contains_fish, df.contains_dairy,
               df.contains_egg, df.contains_seafood
        FROM dishes d
        LEFT JOIN dish_flags df ON df.dish_id = d.id
    """)
    rows = cur.fetchall()
    log.info("Fetched %d dishes", len(rows))

    total_inserted = 0
    dishes_with_components = 0
    origin_stats: dict[str, int] = defaultdict(int)

    all_components: list[dict] = []

    for row in rows:
        dish_id = row["id"]
        dish_name = row["name"] or ""
        # Build restriction_flags dict from join columns
        dishes_json = {
            "restriction_flags": {
                "contains_meat": bool(row["contains_meat"]),
                "contains_fish": bool(row["contains_fish"]),
                "contains_dairy": bool(row["contains_dairy"]),
                "contains_egg": bool(row["contains_egg"]),
                "contains_seafood": bool(row["contains_seafood"]),
            }
        }
        # Also try category for matching
        category = row["category"] or ""
        comps = build_components_for_dish(dish_id, dish_name + " " + category, dishes_json)
        if comps:
            dishes_with_components += 1
            all_components.extend(comps)
            for c in comps:
                origin_stats[c["animal_origin_class"]] += 1

    log.info("Built %d components for %d dishes", len(all_components), dishes_with_components)

    if dry_run:
        log.info("[DRY-RUN] No changes written to DB.")
    else:
        insert_sql = """
            INSERT OR IGNORE INTO dish_components
              (dish_id, component_role, ingredient_name_normalized, ingredient_group,
               animal_origin_class, is_primary_component, is_hidden_component, confidence_score)
            VALUES
              (:dish_id, :component_role, :ingredient_name_normalized, :ingredient_group,
               :animal_origin_class, :is_primary_component, :is_hidden_component, :confidence_score)
        """
        for comp in all_components:
            cur.execute(insert_sql, comp)
            total_inserted += cur.rowcount

        conn.commit()
        log.info("Inserted %d new rows into dish_components", total_inserted)

    conn.close()

    # Stats
    print("\n=== populate_dish_components stats ===")
    print(f"Dishes processed      : {len(rows)}")
    print(f"Dishes with components: {dishes_with_components}")
    print(f"Components built      : {len(all_components)}")
    if not dry_run:
        print(f"Rows inserted (new)   : {total_inserted}")
    else:
        print(f"Rows would insert     : {len(all_components)}  [dry-run]")
    print("\nBy animal_origin_class:")
    for cls, count in sorted(origin_stats.items(), key=lambda x: -x[1]):
        print(f"  {cls:<20} {count}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Populate dish_components from dishes_json category inference")
    parser.add_argument("--db", required=True, help="Path to SQLite database file")
    parser.add_argument("--dry-run", action="store_true", help="Print stats without writing to DB")
    args = parser.parse_args()

    try:
        populate(args.db, args.dry_run)
    except sqlite3.OperationalError as exc:
        log.error("DB error: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
