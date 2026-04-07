"""Requirement expander — Stage 2 of the enriched-query pipeline.

Converts a NormalizedRequest into concrete, actionable dish requirements:
  - which ingredient keywords to exclude (from restrictions)
  - how many course types are needed (for full-meal occasions)
  - minimum count of safe dishes the venue must have

Used as a hard pre-filter BEFORE the 9-component scoring.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bot.services.decision_engine import NormalizedRequest


# ---------------------------------------------------------------------------
# Ingredient exclusion mapping — restriction → dish-name substrings to block
# ---------------------------------------------------------------------------

_RESTRICTION_KEYWORDS: dict[str, list[str]] = {
    "no_meat": [
        "мяс", "говяд", "свинин", "баранин", "телятин", "фарш",
        "стейк", "котлет", "отбивн", "шашлык", "шаурм", "бекон",
    ],
    "no_poultry": [
        "курин", "куриц", "цыплён", "индейк", "утк", "гусь", "перепел",
        "бройлер",
    ],
    "no_fish": [
        "рыб", "лосос", "форел", "сёмг", "сёмга", "тунец", "сельд",
        "скумбр", "треск", "минтай", "судак", "карп", "сом",
    ],
    "no_seafood": [
        "морепродук", "краб", "мидий", "осьминог", "кальмар",
        "устриц", "гребешк", "омар", "рак",
    ],
    "no_dairy": [
        "молок", "сливк", "сыр", "творог", "масл", "сметан",
        "кефир", "йогурт", "ряженк",
    ],
    "no_gluten": [
        "пшениц", "рожь", "ячмен",
    ],
    # vegetarian: excludes meat, poultry, fish, seafood (lacto-ovo — keeps dairy/eggs)
    "vegetarian": [
        "мяс", "говяд", "свинин", "баранин", "телятин", "фарш",
        "стейк", "котлет", "отбивн", "шашлык", "шаурм", "бекон",
        "курин", "куриц", "цыплён", "индейк", "утк",
        "рыб", "лосос", "форел", "сёмг", "тунец", "сельд",
        "морепродук", "краб", "мидий", "кальмар", "устриц",
    ],
    "vegan": [
        "мяс", "говяд", "свинин", "баранин", "телятин", "фарш",
        "курин", "куриц", "цыплён", "индейк", "утк",
        "рыб", "лосос", "форел", "сёмг", "тунец",
        "морепродук", "краб", "мидий", "кальмар",
        "молок", "сливк", "сыр", "творог", "масл", "сметан",
        "яиц", "яйц",
    ],
}

# ---------------------------------------------------------------------------
# Course-type keyword matching
# ---------------------------------------------------------------------------

# Dish name substrings → course category
_COURSE_PATTERNS: dict[str, list[str]] = {
    "soup": [
        "суп", "борщ", "щи", "уха", "солянк", "рассольник", "окрошк",
        "похлебк", "похлёбк", "бульон", "крем-суп",
    ],
    "salad": [
        "салат", "цезарь", "оливье", "нисуаз", "капрез", "греческ",
        "дарьян", "мимоза",
    ],
    "hot_main": [
        "паст", "ризот", "плов", "горяч", "горячее", "основн",
        "котлет", "жарк", "запеч", "гриль", "стейк", "отбивн",
        "лапш", "вок", "карри", "пельмен", "вареник", "хинкал",
        "манты", "шашлык", "рагу", "бифштекс", "антрекот",
        "шницель", "эскалоп", "филе", "кебаб",
    ],
    "appetizer": [
        "закуск", "тарелк", "канапе", "брускетт", "карпаччо",
        "тартар", "паштет", "пате", "рулет", "нарезк",
    ],
    "dessert": [
        "десерт", "торт", "пирог", "тирамис", "чизкейк", "мусс",
        "мороженн", "сорбет", "панна", "брауни", "блинчик",
    ],
}

# Which course-type pairs count as a "valid lunch/dinner" composition
_VALID_LUNCH_COMBOS: list[frozenset[str]] = [
    frozenset({"soup", "hot_main"}),
    frozenset({"salad", "hot_main"}),
    frozenset({"soup", "salad"}),
    frozenset({"appetizer", "hot_main"}),
]


# ---------------------------------------------------------------------------
# ExpandedRequirements
# ---------------------------------------------------------------------------

@dataclass
class ExpandedRequirements:
    # Ingredient keywords excluded by restrictions (for dish-level checks)
    excluded_keywords: list[str] = field(default_factory=list)

    # Minimum number of safe (restriction-passing) dishes in the venue's menu
    min_safe_dish_count: int = 0

    # Whether we need ≥2 course types covering a valid combination
    requires_course_composition: bool = False

    # Minimum number of distinct course categories found among safe dishes
    min_course_types: int = 0

    # Valid course-type combo sets (venue needs to satisfy at least one)
    required_combos: list[frozenset[str]] = field(default_factory=list)


def expand_requirements(normalized: "NormalizedRequest") -> ExpandedRequirements:
    """Expand a NormalizedRequest into concrete dish requirements.

    Rules:
    - Any hard_restriction → add ingredient exclusion keywords
    - full_meal / lunch / dinner occasion → require course composition
    - vegan → require ≥3 safe dishes (stricter)
    """
    req = ExpandedRequirements()

    # --- Ingredient exclusions ---
    excluded: set[str] = set()
    for restriction in normalized.hard_restrictions:
        keywords = _RESTRICTION_KEYWORDS.get(restriction, [])
        excluded.update(keywords)
    req.excluded_keywords = sorted(excluded)

    # --- Course composition (for full-meal occasions) ---
    is_full_meal = (
        getattr(normalized, "intent_consumption", None) in {"full_meal", "lunch", "dinner"}
        or normalized.occasion in {"lunch", "dinner", "family", "date", "meeting", "friends"}
    )
    if is_full_meal:
        req.requires_course_composition = True
        req.min_course_types = 2
        req.required_combos = list(_VALID_LUNCH_COMBOS)

    # --- Minimum safe-dish count ---
    if normalized.hard_restrictions:
        req.min_safe_dish_count = 3
        if "vegan" in normalized.hard_restrictions:
            req.min_safe_dish_count = 4  # stricter for vegan
    elif is_full_meal:
        req.min_safe_dish_count = 5  # basic: must have real menu

    return req


# ---------------------------------------------------------------------------
# Venue compliance check
# ---------------------------------------------------------------------------

def _dish_name(dish: object) -> str:
    if isinstance(dish, dict):
        return str(dish.get("name", "")).lower()
    return str(dish).lower()


def _dish_is_safe(name: str, excluded_keywords: list[str]) -> bool:
    return not any(kw in name for kw in excluded_keywords)


def _dish_course_types(name: str) -> set[str]:
    found: set[str] = set()
    for course_type, patterns in _COURSE_PATTERNS.items():
        if any(p in name for p in patterns):
            found.add(course_type)
    return found


def venue_satisfies_requirements(venue: dict, req: ExpandedRequirements) -> bool:
    """Return True if venue's menu satisfies the expanded requirements.

    Called as a hard pre-filter — venues that fail are excluded before scoring.
    Returns True (pass) when:
    - No requirements (no restrictions, no composition needed)
    - Dishes data unavailable (fail-open: let scorer decide)
    """
    # No requirements — always pass
    if not req.excluded_keywords and not req.requires_course_composition and req.min_safe_dish_count == 0:
        return True

    raw = venue.get("dishes_json") or "[]"
    try:
        dishes = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return True  # can't parse → fail-open
    if not dishes:
        return True  # no dishes data → fail-open

    dish_names = [_dish_name(d) for d in dishes]

    # --- Safe dish count check ---
    if req.min_safe_dish_count > 0:
        if req.excluded_keywords:
            safe_names = [n for n in dish_names if _dish_is_safe(n, req.excluded_keywords)]
        else:
            safe_names = dish_names

        if len(safe_names) < req.min_safe_dish_count:
            return False

    # --- Course composition check ---
    if req.requires_course_composition and req.required_combos:
        if req.excluded_keywords:
            candidate_names = [n for n in dish_names if _dish_is_safe(n, req.excluded_keywords)]
        else:
            candidate_names = dish_names

        # Collect all course types present in safe dishes
        present_courses: set[str] = set()
        for name in candidate_names:
            present_courses.update(_dish_course_types(name))

        # Check if any valid combo is fully covered
        satisfies_combo = any(combo <= present_courses for combo in req.required_combos)

        if not satisfies_combo:
            # Soft fallback: if venue has ≥8 safe dishes with at least 2 types, pass anyway.
            # Avoids false-negatives when dish names are unlabeled (e.g., "Блюдо дня").
            if len(candidate_names) >= 8 and len(present_courses) >= 2:
                return True
            return False

    return True
