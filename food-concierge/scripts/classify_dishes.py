#!/usr/bin/env python3
"""
classify_dishes.py — Enrich dishes in venues.dishes_json with structured classification fields.

Adds to each dish dict:
  entity_type, course_role, can_be_primary_meal, is_alcoholic,
  restriction_flags, hidden_derivatives, cooking_profile, confidence_score,
  _classified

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
    "напиток", "напитк",                                  # напиток / напитки
    "чай", "чаи", "чайн",                                 # чай / чаи / чайный
    "кофе", "сок", "лимонад", "вод", "морс", "смузи",
    "бабл", "какао", "компот", "милкшейк", "фреш", "айс",
    "вино", "пиво", "коктейл", "алкоголь", "настойк", "вермут", "шампан",
    "игрист", "джин", "водк", "виски", "текил", "коньяк", "кальвадос",
    "скотч", "бренди", "ликёр", "ликер", "сидр", "эль", "портер",
    "медовух", "ром", "аперит", "аперол", "амаретто", "глинтвейн",
    "бокальн",                                             # бокальные вина
    "соджу",                                               # корейская рисовая водка
    "безалкогол",
]

_HOOKAH_KEYWORDS = ["кальян"]

_DESSERT_KEYWORDS = ["десерт", "выпечк", "торт", "пирож", "мороженое"]

# Маркеры безалкогольного — проверяются ДО _ALCOHOLIC_KEYWORDS.
# Важно: "безалкогольные" содержит подстроку "алкоголь", поэтому без этого
# списка безалкогольные напитки ошибочно получали бы is_alcoholic=True.
_NONALCOHOLIC_MARKERS = ["безалкогол", "б/а", "б\\а", "non-alc", "0%"]

# Dish-name keywords that strongly signal a drink even when category is ambiguous
# (e.g. seasonal category "Гангстеры Осень 2025" with dish "Коктейль Capone").
# Only used as a secondary fallback — category always takes precedence.
_DRINK_NAME_STRONG = ["коктейл", "смузи", "фреш", "бокал вин", "бокал пив"]

# Strong food-category keywords: if category matches these, ignore name-based
# drink hints (avoids "Шейка свиная с соусом тапенада" being called a drink).
_FOOD_CAT_STRONG = [
    "горяч", "холодн", "закуск", "салат", "суп", "гарнир", "основн",
    "блюд", "мясн", "рыбн", "завтрак", "обед", "пицц", "бургер",
    "пирог", "десерт", "выпечк", "паста", "стейк", "гриль",
]

_ALCOHOLIC_KEYWORDS = [
    "вино", "пиво", "коктейл", "алкоголь", "настойк", "вермут", "шампан",
    "игрист", "джин", "водк", "виски", "текил", "коньяк", "кальвадос",
    "скотч", "бренди", "ликёр", "ликер", "сидр", "эль", "портер",
    "медовух", "ром", "аперит", "аперол", "амаретто", "глинтвейн",
    "бокальн",                                             # бокальные вина
    "соджу",                                               # корейская рисовая водка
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


def _classify_entity_type(category: str, name: str = "") -> str:
    """Determine entity_type from dish category (primary) and name (fallback).

    Category always takes precedence.  Name-based hints are used only when
    the category doesn't strongly indicate a food item, to handle seasonal or
    custom category names like "Гангстеры Осень 2025" containing cocktails.
    """
    cat = (category or "").lower()
    nm = (name or "").lower()

    # Primary: category-based detection
    if _contains_any(cat, _DRINK_KEYWORDS):
        return "drink"
    if _contains_any(cat, _HOOKAH_KEYWORDS):
        return "hookah"
    if _contains_any(cat, _DESSERT_KEYWORDS):
        return "dessert"

    # Secondary: name-based fallback for ambiguous/seasonal categories
    # Skip if category is clearly a food section (avoids "свиная" → drink).
    if nm and not _contains_any(cat, _FOOD_CAT_STRONG):
        if _contains_any(nm, _DRINK_NAME_STRONG):
            return "drink"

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


def _detect_hidden_derivatives(dish: dict) -> list[str]:
    """Detect likely hidden animal derivatives based on dish type."""
    derivatives = []
    name = (dish.get("name") or "").lower()
    cat = (dish.get("category") or "").lower()
    text = name + " " + cat

    # Soups — likely have broth, uncertain if plant-based
    soup_keywords = ["суп", "борщ", "бульон", "солянк", "похлёбк", "уха", "рассольник", "окрошка", "харчо"]
    if any(k in text for k in soup_keywords):
        flags = dish.get("restriction_flags", {})
        if not flags.get("contains_meat") and not flags.get("contains_fish"):
            derivatives.append("broth_base_uncertain")
        elif flags.get("contains_meat"):
            derivatives.append("meat_broth")
        elif flags.get("contains_fish"):
            derivatives.append("fish_broth")

    # Sauces — could contain animal fat, dairy
    sauce_keywords = ["соус", "подлив", "майонез", "сметан"]
    if any(k in text for k in sauce_keywords):
        flags = dish.get("restriction_flags", {})
        if not flags.get("contains_dairy"):
            derivatives.append("sauce_uncertain")

    # Pastry / dough — could contain butter, eggs
    pastry_keywords = ["слоен", "тесто", "пирог", "пирожок", "беляш", "чебурек", "пельмен", "манты", "хинкал"]
    if any(k in text for k in pastry_keywords):
        flags = dish.get("restriction_flags", {})
        if not flags.get("contains_egg") and not flags.get("contains_dairy"):
            derivatives.append("animal_derivative_uncertain")

    return derivatives


def _detect_cooking_profile(dish: dict) -> dict:
    """Detect cooking method from dish name and category."""
    name = (dish.get("name") or "").lower()
    cat = (dish.get("category") or "").lower()
    text = name + " " + cat
    return {
        "fried": any(k in text for k in ["жарен", "обжарен", "поджарен", "панир", "в кляре", "во фритюр", "картофель фри"]),
        "deep_fried": any(k in text for k in ["фри", "фритюр", "во фритюр"]),
        "grilled": any(k in text for k in ["гриль", "на решетк", "на углях", "барбекю", "bbq", "мангал"]),
        "smoked": any(k in text for k in ["копч", "смокед", "копчёный", "копченый"]),
        "raw": any(k in text for k in ["карпаччо", "тартар", "севич", "сашими", "строган"]),
        "baked": any(k in text for k in ["печён", "запечён", "в духовк", "в печи", "из духовки"]),
    }


def _calc_confidence(dish: dict) -> float:
    """Calculate classification confidence score."""
    score = 0.30  # base
    if dish.get("allergens"):      score += 0.20  # has allergen data
    if dish.get("kcal"):           score += 0.10  # has nutrition
    if dish.get("protein_g"):      score += 0.05
    if dish.get("description"):    score += 0.10  # has description
    entity = dish.get("entity_type")
    if entity and entity not in ("other", None):
        score += 0.15  # clearly classified
    if dish.get("restriction_flags"):
        score += 0.10  # has flags
    return round(min(score, 1.0), 2)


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

    entity_type = _classify_entity_type(category, name)
    course_role = _classify_course_role(category, name, entity_type)
    can_be_primary_meal = (
        entity_type == "food"
        and course_role in ("main", "soup", "breakfast", "other")
    )
    # Check both category AND name for non-alcoholic markers FIRST.
    # Critical: "безалкогольные" contains the substring "алкоголь", so without
    # this guard, non-alcoholic drinks would be wrongly flagged as alcoholic.
    cat_name = category.lower() + " " + name.lower()
    is_explicitly_nonalcoholic = _contains_any(cat_name, _NONALCOHOLIC_MARKERS)
    is_alcoholic = (
        entity_type == "drink"
        and not is_explicitly_nonalcoholic
        and _contains_any(cat_name, _ALCOHOLIC_KEYWORDS)
    )
    restriction_flags = _classify_restriction_flags(allergens)

    enriched = dict(dish)
    enriched["entity_type"] = entity_type
    enriched["course_role"] = course_role
    enriched["can_be_primary_meal"] = can_be_primary_meal
    enriched["is_alcoholic"] = is_alcoholic
    enriched["restriction_flags"] = restriction_flags
    enriched["hidden_derivatives"] = _detect_hidden_derivatives(
        {**dish, "restriction_flags": restriction_flags}
    )
    enriched["cooking_profile"] = _detect_cooking_profile(dish)
    enriched["confidence_score"] = _calc_confidence(
        {**dish, "entity_type": entity_type, "restriction_flags": restriction_flags}
    )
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

    # Determine which columns exist in this DB schema
    existing_cols = {r[1] for r in cur.execute("PRAGMA table_info(venues)").fetchall()}
    dish_cols = [c for c in ("dishes_json", "delivery_dishes_json") if c in existing_cols]
    log.info("Processing dish columns: %s", dish_cols)

    cur.execute("SELECT id, name FROM venues WHERE is_active = 1")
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
        "broth_base_uncertain": 0,
        "has_hidden_derivatives": 0,
        "confidence_high": 0,   # >= 0.7
        "confidence_low": 0,    # < 0.5
    }

    # Collect updates per column: {col: [(new_json, venue_id), ...]}
    col_updates: dict[str, list[tuple[str, int]]] = {c: [] for c in dish_cols}
    venues_updated_ids: set[int] = set()

    for row in rows:
        venue_id: int = row["id"]
        venue_name: str = row["name"] or f"venue#{venue_id}"

        for dish_col in dish_cols:
            raw_cur = conn.cursor()
            raw_cur.execute(
                f"SELECT {dish_col} FROM venues WHERE id = ?", (venue_id,)
            )
            raw_row = raw_cur.fetchone()
            raw = raw_row[0] if raw_row else None

            if not raw:
                continue

            try:
                dishes: list[dict] = json.loads(raw)
            except (json.JSONDecodeError, TypeError) as exc:
                log.warning("venue %d (%s) %s: invalid JSON — %s", venue_id, venue_name, dish_col, exc)
                continue

            if not isinstance(dishes, list):
                log.warning("venue %d (%s) %s: not a list", venue_id, venue_name, dish_col)
                continue

            enriched_dishes: list[dict] = []
            venue_changed = False

            for dish in dishes:
                if not isinstance(dish, dict):
                    enriched_dishes.append(dish)
                    continue

                stats["dishes_total"] += 1

                # Re-classify if any new fields are missing OR if existing
                # classification looks suspicious (non-alcoholic marked as alcoholic).
                needs_new_fields = (
                    "hidden_derivatives" not in dish
                    or "cooking_profile" not in dish
                    or "confidence_score" not in dish
                )
                # Detect stale mis-classifications:
                # 1. is_alcoholic=True but name/category has a non-alcoholic marker
                #    (e.g. "безалкогольные" contains substring "алкоголь").
                # 2. entity_type=food but category now matches a drink keyword
                #    (e.g. "Бокальные вина" → бокальн now in _DRINK_KEYWORDS).
                cat_name_lower = (
                    (dish.get("category") or "") + " " + (dish.get("name") or "")
                ).lower()
                cat_lower = (dish.get("category") or "").lower()
                stale_nonalc = (
                    dish.get("is_alcoholic")
                    and any(m in cat_name_lower for m in _NONALCOHOLIC_MARKERS)
                )
                name_lower = (dish.get("name") or "").lower()
                stale_entity = (
                    dish.get("entity_type") == "food"
                    and (
                        _contains_any(cat_lower, _DRINK_KEYWORDS)
                        # Seasonal category + strong drink name (e.g. "Коктейль Capone")
                        or (
                            not _contains_any(cat_lower, _FOOD_CAT_STRONG)
                            and _contains_any(name_lower, _DRINK_NAME_STRONG)
                        )
                    )
                )
                if dish.get("_classified") and not needs_new_fields and not stale_nonalc and not stale_entity:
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

                hd = classified.get("hidden_derivatives", [])
                if hd:
                    stats["has_hidden_derivatives"] += 1
                if "broth_base_uncertain" in hd:
                    stats["broth_base_uncertain"] += 1

                cs = classified.get("confidence_score", 0.0)
                if cs >= 0.7:
                    stats["confidence_high"] += 1
                elif cs < 0.5:
                    stats["confidence_low"] += 1

            if venue_changed:
                venues_updated_ids.add(venue_id)
                col_updates[dish_col].append(
                    (json.dumps(enriched_dishes, ensure_ascii=False), venue_id)
                )

    stats["venues_updated"] = len(venues_updated_ids)

    # Write back — one pass per column
    if not dry_run:
        total_written = 0
        for col, col_upd in col_updates.items():
            if col_upd:
                update_cur = conn.cursor()
                update_cur.executemany(
                    f"UPDATE venues SET {col} = ? WHERE id = ?",
                    col_upd,
                )
                conn.commit()
                log.info("Committed %d venue updates for %s", len(col_upd), col)
                total_written += len(col_upd)
        if total_written == 0:
            log.info("Nothing to write (all dishes already up-to-date)")
    else:
        total_would = sum(len(v) for v in col_updates.values())
        log.info("[DRY-RUN] Would update %d entries across %s (no changes written)", total_would, dish_cols)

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
    log.info("")
    log.info("Hidden derivatives:")
    log.info("  broth_base_uncertain : %d", stats["broth_base_uncertain"])
    log.info("  any hidden derivative: %d", stats["has_hidden_derivatives"])
    log.info("Confidence score:")
    log.info("  high (>=0.7) : %d", stats["confidence_high"])
    log.info("  low  (<0.5)  : %d", stats["confidence_low"])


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
