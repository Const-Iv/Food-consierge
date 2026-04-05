#!/usr/bin/env python3
"""
classify_dishes.py — Enrich dishes in venues.dishes_json with structured classification fields.

Adds to each dish dict:
  entity_type, course_role, can_be_primary_meal, is_alcoholic,
  restriction_flags, _classified

Usage:
    python classify_dishes.py [--db PATH] [--dry-run]
"""

import argparse
import json
import logging
import os
import sqlite3
import sys
from typing import Any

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
# Classification keyword lists
# ---------------------------------------------------------------------------

_DRINK_KEYWORDS = [
    "напиток", "чай", "кофе", "сок", "лимонад", "вод", "морс", "смузи",
    "бабл", "какао", "компот", "милкшейк", "фреш", "айс",
    "вино", "пиво", "коктейл", "алкоголь", "настойк", "вермут", "шампан",
    "игрист", "джин", "водк", "виски", "текил", "коньяк", "кальвадос",
    "скотч", "бренди", "ликёр", "ликер", "сидр", "эль", "портер",
    "медовух", "ром", "аперит", "аперол", "амаретто", "глинтвейн",
    "безалкогол",
]

_HOOKAH_KEYWORDS = ["кальян"]

_DESSERT_KEYWORDS = ["десерт", "выпечк", "торт", "пирож", "мороженое"]

_ALCOHOLIC_KEYWORDS = [
    "вино", "пиво", "коктейл", "алкоголь", "настойк", "вермут", "шампан",
    "игрист", "джин", "водк", "виски", "текил", "коньяк", "кальвадос",
    "скотч", "бренди", "ликёр", "ликер", "сидр", "эль", "портер",
    "медовух", "ром", "аперит", "аперол", "амаретто", "глинтвейн",
]

# course_role detection — (keywords_in_category, keywords_in_name_for_soup) for soup
_SOUP_CAT_KEYWORDS = ["суп"]
_SOUP_NAME_KEYWORDS = ["суп", "борщ", "солянк", "уха", "похлёбк"]
_STARTER_CAT_KEYWORDS = ["закуск", "салат", "боул", "поке"]
_MAIN_CAT_KEYWORDS = [
    "основн", "горяч", "стейк", "гриль", "бургер", "пицца", "паста",
    "мясн", "вок",
]
_BREAKFAST_CAT_KEYWORDS = ["завтрак"]

# restriction_flags keyword maps  — (flag_name, allergen_keywords)
_RESTRICTION_RULES: list[tuple[str, list[str]]] = [
    ("contains_meat", [
        "говядин", "свинин", "баранин", "телятин", "кролик", "утк", "гусь",
        "индейк", "курин", "chicken", "beef", "pork", "lamb", "meat",
    ]),
    ("contains_fish", [
        "рыб", "лосос", "треск", "судак", "тунец", "форел", "сельд",
        "fish", "salmon",
    ]),
    ("contains_seafood", [
        "морепродукт", "краб", "криветк", "мидий", "устриц", "кальмар",
        "осьминог", "seafood", "shrimp",
    ]),
    ("contains_dairy", [
        "молок", "сыр", "сливк", "творог", "йогурт", "масл",
        "dairy", "milk", "cheese", "cream", "butter",
    ]),
    ("contains_egg", ["яиц", "яйц", "egg"]),
    ("contains_gluten", [
        "глютен", "пшениц", "муки", "мука", "ржан", "ячмен",
        "gluten", "wheat",
    ]),
    ("contains_nuts", [
        "орех", "миндал", "фундук", "кешью", "грецк",
        "nut", "almond", "hazelnut",
    ]),
    ("contains_sesame", ["кунжут", "sesame"]),
]


# ---------------------------------------------------------------------------
# Classification logic
# ---------------------------------------------------------------------------

def _contains_any(text: str, keywords: list[str]) -> bool:
    """Return True if lowercased text contains any keyword."""
    t = text.lower()
    return any(kw in t for kw in keywords)


def _classify_entity_type(category: str) -> str:
    """Determine entity_type from dish category string."""
    cat = (category or "").lower()
    if _contains_any(cat, _DRINK_KEYWORDS):
        return "drink"
    if _contains_any(cat, _HOOKAH_KEYWORDS):
        return "hookah"
    if _contains_any(cat, _DESSERT_KEYWORDS):
        return "dessert"
    return "food"


def _classify_course_role(category: str, name: str, entity_type: str) -> str:
    """Determine course_role."""
    if entity_type == "drink":
        return "drink"
    if entity_type == "dessert":
        return "dessert"

    cat = (category or "").lower()
    nm = (name or "").lower()

    if _contains_any(cat, _SOUP_CAT_KEYWORDS) or _contains_any(nm, _SOUP_NAME_KEYWORDS):
        return "soup"
    if _contains_any(cat, _STARTER_CAT_KEYWORDS):
        return "starter"
    if _contains_any(cat, _MAIN_CAT_KEYWORDS):
        return "main"
    if _contains_any(cat, _BREAKFAST_CAT_KEYWORDS):
        return "breakfast"

    if entity_type == "food":
        return "other"

    # hookah or unknown
    return "other"


def _classify_restriction_flags(allergens: list[str]) -> dict[str, bool]:
    """Build restriction_flags dict from allergens list."""
    # Combine all allergen strings into one searchable blob
    allergen_text = " ".join(str(a) for a in allergens).lower() if allergens else ""

    flags: dict[str, bool] = {}
    for flag_name, keywords in _RESTRICTION_RULES:
        flags[flag_name] = _contains_any(allergen_text, keywords)
    return flags


def classify_dish(dish: dict) -> dict:
    """
    Return a new dict with classification fields added.
    Existing fields are preserved unchanged.
    """
    category: str = dish.get("category") or ""
    name: str = dish.get("name") or ""
    raw_allergens = dish.get("allergens")
    if isinstance(raw_allergens, list):
        allergens: list[str] = [str(a) for a in raw_allergens]
    else:
        allergens = []

    entity_type = _classify_entity_type(category)
    course_role = _classify_course_role(category, name, entity_type)
    can_be_primary_meal = (
        entity_type == "food"
        and course_role in ("main", "soup", "breakfast", "other")
    )
    is_alcoholic = (
        entity_type == "drink"
        and _contains_any(category.lower(), _ALCOHOLIC_KEYWORDS)
    )
    restriction_flags = _classify_restriction_flags(allergens)

    enriched = dict(dish)
    enriched["entity_type"] = entity_type
    enriched["course_role"] = course_role
    enriched["can_be_primary_meal"] = can_be_primary_meal
    enriched["is_alcoholic"] = is_alcoholic
    enriched["restriction_flags"] = restriction_flags
    enriched["_classified"] = True
    return enriched


# ---------------------------------------------------------------------------
# Main processing
# ---------------------------------------------------------------------------

def process_db(db_path: str, dry_run: bool) -> None:
    """Read venues, classify dishes, optionally write back."""
    if not os.path.exists(db_path):
        log.error("Database not found: %s", db_path)
        sys.exit(1)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("SELECT id, name, dishes_json FROM venues WHERE is_active = 1")
    rows = cur.fetchall()

    log.info("Found %d active venues", len(rows))

    stats: dict[str, Any] = {
        "venues_total": len(rows),
        "venues_updated": 0,
        "dishes_total": 0,
        "dishes_skipped": 0,
        "dishes_classified": 0,
        "by_entity_type": {},
        "by_course_role": {},
    }

    updates: list[tuple[str, int]] = []  # (new_json, venue_id)

    for row in rows:
        venue_id: int = row["id"]
        venue_name: str = row["name"] or f"venue#{venue_id}"
        raw = row["dishes_json"]

        if not raw:
            continue

        try:
            dishes: list[dict] = json.loads(raw)
        except (json.JSONDecodeError, TypeError) as exc:
            log.warning("venue %d (%s): invalid dishes_json — %s", venue_id, venue_name, exc)
            continue

        if not isinstance(dishes, list):
            log.warning("venue %d (%s): dishes_json is not a list", venue_id, venue_name)
            continue

        enriched_dishes: list[dict] = []
        venue_changed = False

        for dish in dishes:
            if not isinstance(dish, dict):
                enriched_dishes.append(dish)
                continue

            stats["dishes_total"] += 1

            if dish.get("_classified"):
                stats["dishes_skipped"] += 1
                enriched_dishes.append(dish)
                continue

            classified = classify_dish(dish)
            enriched_dishes.append(classified)
            venue_changed = True
            stats["dishes_classified"] += 1

            et = classified["entity_type"]
            cr = classified["course_role"]
            stats["by_entity_type"][et] = stats["by_entity_type"].get(et, 0) + 1
            stats["by_course_role"][cr] = stats["by_course_role"].get(cr, 0) + 1

        if venue_changed:
            stats["venues_updated"] += 1
            updates.append((json.dumps(enriched_dishes, ensure_ascii=False), venue_id))

    # Write back
    if not dry_run and updates:
        update_cur = conn.cursor()
        update_cur.executemany(
            "UPDATE venues SET dishes_json = ? WHERE id = ?",
            updates,
        )
        conn.commit()
        log.info("Committed %d venue updates", len(updates))
    elif dry_run:
        log.info("[DRY-RUN] Would update %d venues (no changes written)", len(updates))

    conn.close()

    # Print summary
    log.info("=" * 50)
    log.info("Venues total   : %d", stats["venues_total"])
    log.info("Venues updated : %d", stats["venues_updated"])
    log.info("Dishes total   : %d", stats["dishes_total"])
    log.info("Dishes skipped : %d  (already classified)", stats["dishes_skipped"])
    log.info("Dishes classified: %d", stats["dishes_classified"])
    log.info("")
    log.info("By entity_type:")
    for k, v in sorted(stats["by_entity_type"].items()):
        log.info("  %-12s : %d", k, v)
    log.info("By course_role:")
    for k, v in sorted(stats["by_course_role"].items()):
        log.info("  %-12s : %d", k, v)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def _default_db_path() -> str:
    """Resolve default DB path: ../food_concierge.db relative to scripts/."""
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(scripts_dir, "..", "..", "food_concierge.db"))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Classify dishes in venues.dishes_json and write back enriched data.",
    )
    parser.add_argument(
        "--db",
        default=_default_db_path(),
        metavar="PATH",
        help="Path to food_concierge.db (default: ../../food_concierge.db relative to this script)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute classifications but do not write to the database.",
    )
    args = parser.parse_args()

    log.info("Database : %s", args.db)
    log.info("Dry-run  : %s", args.dry_run)

    process_db(db_path=args.db, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
