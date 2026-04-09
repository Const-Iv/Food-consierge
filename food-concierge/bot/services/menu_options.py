"""
Menu option generator: creates 2 curated meal options per venue.
Each option is a set of 1-3 dishes with a role (lighter/filling/safest).
"""

from dataclasses import dataclass, field

from bot.services.dietary import canonicalize_restrictions, dish_conflicts_with_restriction
from bot.services.dish_matcher import is_exact_match, score_dish_for_request

# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class MenuItem:
    dish_name: str
    price: float
    category: str
    kcal: float | None = None
    allergens: list[str] = field(default_factory=list)


@dataclass
class MenuOptionScore:
    """Per-option composite score for ranking menu options (FR-9.1)."""
    price_fit: float = 0.0       # 0-1: how well total_price fits budget
    calorie_fit: float = 0.0     # 0-1: matches kcal goal (lighter/filling/protein)
    completeness: float = 0.0    # 0-1: covers query keywords / matched_dishes
    safety: float = 0.0          # 0-1: restriction safety confidence
    total: float = 0.0           # weighted composite


@dataclass
class MenuOption:
    role: str                    # "lighter", "filling", "safest", "budget", "premium"
    role_label: str              # Russian label
    items: list[MenuItem] = field(default_factory=list)
    total_price: float = 0.0
    total_kcal: float | None = None
    description: str = ""        # short note about the option
    score: MenuOptionScore = field(default_factory=MenuOptionScore)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ROLE_LABELS = {
    "lighter": "Полегче",
    "filling": "Посытнее",
    "safest": "Безопасный выбор",
    "budget": "Экономный",
    "premium": "На максимум",
    "query_match": "По вашему запросу",
    "protein_first": "Белковый",
    "low_sugar": "С меньшим сахаром",
    "kid_safe": "Для ребёнка",
    "meeting_safe": "Для встречи",
}

# Category keywords for role-based selection
_LIGHTER_CATEGORIES = ["салат", "суп", "закуск", "боул", "поке", "лёгк", "легк"]
_FILLING_CATEGORIES = [
    "основн", "горяч", "бургер", "пицца", "паста", "стейк", "гриль",
    "мясн", "блюд", "вок", "ролл",
]
# All drink-type categories (non-alcoholic + alcoholic) — excluded from food pool
_DRINK_CATEGORIES = [
    # Non-alcoholic
    "напиток", "чай", "кофе", "сок", "лимонад", "вод", "морс", "смузи",
    "бабл", "какао", "компот", "милкшейк", "фреш", "айс",
    # Alcoholic
    "вино", "пиво", "коктейл", "алкоголь", "настойк", "вермут", "шампан",
    "игрист", "джин", "водк", "виски", "текил", "коньяк", "кальвадос",
    "скотч", "бренди", "ликёр", "ликер", "сидр", "эль", "портер",
    "медовух", "ром", "аперит", "аперол", "амаретто", "глинтвейн",
    "безалкогол",
]
# Alcoholic drinks: should NOT be auto-added as meal complement
_ALCOHOL_CATEGORIES = [
    "вино", "пиво", "коктейл", "алкоголь", "настойк", "вермут", "шампан",
    "игрист", "джин", "водк", "виски", "текил", "коньяк", "кальвадос",
    "скотч", "бренди", "ликёр", "ликер", "сидр", "эль", "портер",
    "медовух", "ром", "аперит", "аперол", "амаретто", "глинтвейн",
]
# Non-food items (hookah, entertainment, condiments) — always excluded from meal combos
_NON_FOOD_CATEGORIES = ["кальян", "соус", "добавк", "специ", "приправ", "хлеб к"]
_DESSERT_CATEGORIES = ["десерт", "выпечк", "торт", "пирож", "мороженое"]

# Course type mapping: category keywords → broad course type (for diversity)
_COURSE_TYPE_MAP: list[tuple[list[str], str]] = [
    (["суп", "борщ", "солянк", "уха", "рассольн", "щи", "похлёбк", "бульон"], "soup"),
    (["салат", "с-т", "закуск"], "salad"),
    (["горяч", "второ", "основн", "мяс", "рыбн", "котлет", "стейк", "гриль", "вок", "паст", "пицц", "бургер", "шаурм", "ролл", "блюдо"], "main"),
    (["гарнир", "каша", "рис", "картоф", "пюре"], "side"),
    (["десерт", "выпечк", "торт", "пирож"], "dessert"),
    (["кофе", "чай", "сок", "лимонад", "напиток", "вод", "какао", "смузи", "морс"], "drink"),
]


def _get_course_type(dish: dict) -> str | None:
    """Return broad course type for a dish based on category/name."""
    cat = _safe_category(dish).lower()
    name = _safe_name(dish).lower()
    text = f"{cat} {name}"
    for keywords, course_type in _COURSE_TYPE_MAP:
        if any(kw in text for kw in keywords):
            return course_type
    return None


def _count_requested_courses(keywords: list[str], raw_query: str | None) -> int:
    """Return number of distinct course types explicitly mentioned in the query.

    Used to determine how many dishes to include per menu option when the user
    lists specific items (e.g. "суп + салат + горячее + кофе" → 4).
    Minimum is 2.
    """
    text = " ".join(keywords).lower() + " " + (raw_query or "").lower()
    requested: set[str] = set()
    for kw_list, course_type in _COURSE_TYPE_MAP:
        if any(kw in text for kw in kw_list):
            requested.add(course_type)
    return max(2, len(requested))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _safe_price(dish: dict) -> float:
    """Extract price from dish dict, defaulting to 0."""
    try:
        p = dish.get("price")
        return float(p) if p is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


def _safe_kcal(dish: dict) -> float | None:
    """Extract kcal, returning None if absent."""
    try:
        v = dish.get("kcal")
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _safe_allergens(dish: dict) -> list[str]:
    """Extract allergens list from dish dict."""
    raw = dish.get("allergens")
    if isinstance(raw, list):
        return [str(a) for a in raw]
    return []


def _safe_category(dish: dict) -> str:
    return (dish.get("category") or "").strip().lower()


def _safe_name(dish: dict) -> str:
    return (dish.get("name") or "").strip()


def _matches_any(text: str, keywords: list[str]) -> bool:
    """Check if lowercased text contains any of the keywords."""
    text_lower = text.lower()
    return any(kw in text_lower for kw in keywords)


def _dish_violates_restrictions(dish: dict, restrictions: list[str]) -> bool:
    """Return True if the dish conflicts with any user restriction."""
    return any(dish_conflicts_with_restriction(dish, restriction) for restriction in restrictions)


_SOFT_EXCLUSION_KEYWORDS: dict[str, list[str]] = {
    "no_meat": ["мяс", "свинин", "говяд", "баранин", "кролик", "телятин", "котлет", "фарш", "бекон", "ветчин", "колбас", "сосис"],
    "no_fish": ["рыб", "лосос", "семг", "треск", "судак", "окун", "тунец", "форел", "минтай", "сельд", "скумбри"],
    "no_seafood": ["морепрод", "кревет", "мид", "устриц", "кальмар", "осьминог", "краб", "омар"],
    "no_dairy": ["молоч", "сливк", "сметан", "творог", "кефир", "йогурт", "ряженк", "молок"],
    "no_eggs": ["яйц", "яиц", "омлет", "глазунь"],
    "no_nuts": ["орех", "арахис", "кешью", "фисташ", "миндал", "фундук"],
    "no_onion": ["лук"],
    "no_garlic": ["чеснок"],
    "no_mushrooms": ["гриб", "шампин", "вешен", "белый гриб"],
    "no_pork": ["свинин", "свин", "хрюш", "поросен", "карбонад", "шейк"],
    "no_poultry": ["курин", "курятин", "индейк", "птиц", "бройлер"],
    "low_spice": ["остр", "перц", "чили", "халапень"],
    "no_rice": ["рис"],
    "no_pasta": ["паст", "спагет", "феттучин", "лингвин", "пенне"],
    "no_bread": ["хлеб", "тост", "булк", "батон"],
}


def _soft_exclusion_penalty(dish: dict, soft_exclusions: list[str]) -> float:
    """Return 0.7 multiplier if dish likely matches a soft exclusion, else 1.0.

    For classified dishes: checks restriction_flags.
    For unclassified dishes: keyword-based text matching.
    """
    if not soft_exclusions:
        return 1.0

    # For classified dishes — use restriction_flags
    restriction_flags = dish.get("restriction_flags") or []
    if restriction_flags:
        for excl in soft_exclusions:
            if excl in restriction_flags:
                return 0.7
        return 1.0

    # Unclassified: keyword text matching
    name = (dish.get("name") or "").lower()
    cat = (dish.get("category") or "").lower()
    desc = (dish.get("description") or "").lower()
    text = f"{name} {cat} {desc}"
    for excl in soft_exclusions:
        keywords = _SOFT_EXCLUSION_KEYWORDS.get(excl, [])
        if any(kw in text for kw in keywords):
            return 0.7
    return 1.0


def _is_drink(dish: dict) -> bool:
    """Return True if dish is a drink. Uses structured field when available, else text-matching."""
    entity_type = dish.get("entity_type")
    if entity_type is not None:
        return entity_type == "drink"
    return _matches_any(_safe_category(dish), _DRINK_CATEGORIES)


def _is_alcoholic_drink(dish: dict) -> bool:
    """Return True if dish is an alcoholic drink."""
    if dish.get("entity_type") == "drink":
        return bool(dish.get("is_alcoholic", False))
    cat = _safe_category(dish)
    # "безалкогол" is a substring of "безалкогольные" — must check non-alcoholic prefix first
    # to avoid "алкоголь" matching inside "безалкогольные напитки/коктейли".
    if "безалкогол" in cat:
        return False
    return (
        _matches_any(cat, _DRINK_CATEGORIES)
        and _matches_any(cat, _ALCOHOL_CATEGORIES)
    )


def _is_non_food(dish: dict) -> bool:
    """Return True if dish is non-food (hookah, entertainment)."""
    entity_type = dish.get("entity_type")
    if entity_type is not None:
        return entity_type == "hookah"
    return _matches_any(_safe_category(dish), _NON_FOOD_CATEGORIES)


def _can_be_primary(dish: dict) -> bool:
    """Return True if dish can serve as primary meal."""
    if dish.get("_classified"):
        return bool(dish.get("can_be_primary_meal", False))
    # Fallback: food items that aren't just drinks/desserts
    if _is_drink(dish) or _is_non_food(dish):
        return False
    cat = _safe_category(dish)
    return _matches_any(cat, _FILLING_CATEGORIES) or _matches_any(cat, _LIGHTER_CATEGORIES)


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def _filter_safe_dishes(dishes: list[dict], restrictions: list[str]) -> list[dict]:
    """Filter dishes that are safe for user's dietary restrictions."""
    restrictions = canonicalize_restrictions(restrictions)
    if not restrictions:
        return list(dishes)
    return [d for d in dishes if not _dish_violates_restrictions(d, restrictions)]


def _categorize_dishes(dishes: list[dict]) -> dict[str, list[dict]]:
    """Group dishes by normalized category."""
    groups: dict[str, list[dict]] = {}
    for d in dishes:
        cat = _safe_category(d) or "другое"
        groups.setdefault(cat, []).append(d)
    return groups


def _select_dishes_for_role(
    dishes: list[dict],
    role: str,
    budget_max: int,
    count: int = 2,
    request_context: dict | None = None,
    enforce_course_diversity: bool = False,
) -> list[dict]:
    """
    Select dishes for a given role, respecting budget.
    Returns up to *count* dishes.
    """
    if not dishes:
        return []

    # Only consider dishes with price > 0
    priced = [d for d in dishes if _safe_price(d) > 0]
    if not priced:
        return dishes[:count]

    # Exclude drinks and non-food items from main dish pool
    food_only = [
        d for d in priced
        if not _is_drink(d) and not _is_non_food(d)
    ]
    if not food_only:
        # Fallback: venue has only drinks — use priced without non-food
        food_only = [d for d in priced if not _is_non_food(d)]
    if not food_only:
        food_only = priced

    if role == "query_match":
        context = request_context or {}
        keywords = context.get("keywords") or []
        goal_tags = context.get("goal_tags") or []
        soft_exclusions = context.get("soft_exclusions") or []
        exact_dish = context.get("exact_dish")
        pool = sorted(
            food_only,
            key=lambda d: -(score_dish_for_request(
                d,
                keywords,
                budget_max=budget_max,
                goal_tags=goal_tags,
                soft_exclusions=soft_exclusions,
                exact_dish=exact_dish,
            ) * _soft_exclusion_penalty(d, (request_context or {}).get("soft_exclusions", []))),
        )
    elif role in ("lighter", "budget"):
        # Prefer lighter categories, then sort by kcal (if available) or price ASC
        light = [d for d in food_only if _matches_any(_safe_category(d), _LIGHTER_CATEGORIES)]
        pool = light if light else food_only
        pool = sorted(pool, key=lambda d: (_safe_kcal(d) or _safe_price(d), _safe_price(d)))
        if role == "budget":
            pool = sorted(pool, key=lambda d: (_safe_price(d), _safe_kcal(d) or 0))
    elif role in ("filling", "premium"):
        # Prefer filling categories, then sort by kcal DESC or price DESC
        heavy = [d for d in food_only if _matches_any(_safe_category(d), _FILLING_CATEGORIES)]
        pool = heavy if heavy else food_only
        pool = sorted(pool, key=lambda d: (-(_safe_kcal(d) or 0), -_safe_price(d)))
    elif role == "safest":
        # Prefer dishes with most complete allergen data
        pool = sorted(food_only, key=lambda d: -len(_safe_allergens(d)))
    elif role == "protein_first":
        pool = sorted(food_only, key=lambda d: (-(d.get("protein_g") or 0), _safe_price(d)))
    elif role == "low_sugar":
        pool = sorted(food_only, key=lambda d: ((d.get("carbs_g") or 999), _safe_price(d)))
    elif role == "kid_safe":
        pool = sorted(
            food_only,
            key=lambda d: (
                not any(token in _safe_name(d).lower() for token in ("суп", "каша", "паста", "рис", "котлет")),
                _safe_price(d),
            ),
        )
    elif role == "meeting_safe":
        pool = sorted(
            food_only,
            key=lambda d: (
                any(token in _safe_name(d).lower() for token in ("бургер", "шаурм", "крылышк")),
                _safe_price(d),
                _safe_kcal(d) or 0,
            ),
        )
    else:
        pool = sorted(food_only, key=lambda d: _safe_price(d))

    # Greedily pick dishes within budget, avoiding duplicate course types (for query_match)
    # and duplicate categories (for all roles)
    selected: list[dict] = []
    running_total = 0.0
    used_categories: set[str] = set()
    used_course_types: set[str] = set()
    for d in pool:
        p = _safe_price(d)
        cat = _safe_category(d)
        course_type = _get_course_type(d)
        # Enforce max 1 per course type when explicitly requested (query_match)
        # or when solo diner (enforce_course_diversity=True) to avoid 2 pizzas / 2 salads
        if course_type and course_type in used_course_types and (role == "query_match" or enforce_course_diversity):
            continue
        if running_total + p <= budget_max and cat not in used_categories:
            selected.append(d)
            running_total += p
            used_categories.add(cat)
            if course_type:
                used_course_types.add(course_type)
            if len(selected) >= count:
                break

    # Fallback: allow same category/course-type if count not reached
    if len(selected) < count:
        for d in pool:
            if d in selected:
                continue
            p = _safe_price(d)
            if running_total + p <= budget_max:
                selected.append(d)
                running_total += p
                if len(selected) >= count:
                    break

    # If we have classified data, ensure at least one primary-meal-capable dish
    if selected and role not in ("query_match",):
        has_classified = any(d.get("_classified") for d in selected)
        if has_classified and not any(d.get("can_be_primary_meal") for d in selected):
            # Try to swap the last dish for a primary-meal-capable one
            primary_candidates = [
                d for d in food_only
                if d.get("can_be_primary_meal")
                and d not in selected
                and running_total - _safe_price(selected[-1]) + _safe_price(d) <= budget_max
            ]
            if primary_candidates:
                primary_candidates.sort(key=lambda d: _safe_price(d))
                replaced = selected[:-1] + [primary_candidates[0]]
                selected = replaced

    return selected


def _resolve_roles(
    request_context: dict | None,
    has_restrictions: bool,
    has_matches: bool,
) -> tuple[str, str]:
    request_context = request_context or {}
    goal_tags = set(request_context.get("goal_tags") or [])
    request_family = request_context.get("request_family")

    if has_matches and request_context.get("exact_dish"):
        return "query_match", "budget"
    if has_matches:
        if "high_protein" in goal_tags:
            return "query_match", "protein_first"
        if "low_sugar" in goal_tags or "low_carb" in goal_tags:
            return "query_match", "low_sugar"
        if has_restrictions or "safe" in goal_tags or request_family == "T04":
            return "query_match", "safest"
        return "query_match", "filling"

    if has_restrictions or "safe" in goal_tags or request_family == "T04":
        return "safest", "lighter"
    if request_family == "T02":
        return "budget", "lighter"
    if request_family == "T05" or "high_protein" in goal_tags:
        return "protein_first", "lighter"
    if request_family == "T07" or "low_sugar" in goal_tags or "low_carb" in goal_tags:
        return "low_sugar", "protein_first"
    if request_family == "T12":
        return "kid_safe", "lighter"
    if request_family == "T10":
        return "meeting_safe", "lighter"
    if request_family == "T06" or "light" in goal_tags:
        return "lighter", "filling"
    if request_family == "T01" or "fast" in goal_tags:
        return "budget", "query_match" if has_matches else "lighter"
    return "lighter", "filling"


def _try_add_drink(
    selected: list[dict],
    all_dishes: list[dict],
    budget_remaining: float,
) -> list[dict]:
    """If budget allows, append a non-alcoholic drink to the selection."""
    drinks = [
        d for d in all_dishes
        if _is_drink(d)
        and not _is_alcoholic_drink(d)
        and 0 < _safe_price(d) <= budget_remaining
        and d not in selected
    ]
    if drinks:
        drinks.sort(key=lambda d: _safe_price(d))
        return selected + [drinks[0]]
    return selected


def _try_add_dessert(
    selected: list[dict],
    all_dishes: list[dict],
    budget_remaining: float,
) -> list[dict]:
    """If budget allows, append a dessert to the selection."""
    desserts = [
        d for d in all_dishes
        if _matches_any(_safe_category(d), _DESSERT_CATEGORIES)
        and 0 < _safe_price(d) <= budget_remaining
        and d not in selected
    ]
    if desserts:
        desserts.sort(key=lambda d: _safe_price(d))
        return selected + [desserts[0]]
    return selected


def _build_option(dishes: list[dict], role: str) -> MenuOption:
    """Build a MenuOption from a list of dish dicts."""
    items = []
    total_price = 0.0
    total_kcal_acc = 0.0
    has_any_kcal = False

    for d in dishes:
        price = _safe_price(d)
        rounded_price = round(price)
        kcal = _safe_kcal(d)
        items.append(MenuItem(
            dish_name=_safe_name(d) or "Без названия",
            price=rounded_price,
            category=_safe_category(d),
            kcal=kcal,
            allergens=_safe_allergens(d),
        ))
        total_price += rounded_price  # sum rounded prices so display matches total
        if kcal is not None:
            total_kcal_acc += kcal
            has_any_kcal = True

    return MenuOption(
        role=role,
        role_label=ROLE_LABELS.get(role, role),
        items=items,
        total_price=total_price,
        total_kcal=round(total_kcal_acc, 0) if has_any_kcal else None,
    )


# ---------------------------------------------------------------------------
# Option scoring (FR-9.1)
# ---------------------------------------------------------------------------

def compute_menu_option_score(
    option: MenuOption,
    budget_max: float,
    goal_tags: list[str] | None = None,
    hard_restrictions: list[str] | None = None,
    matched_dishes: list[dict] | None = None,
) -> MenuOptionScore:
    """Compute composite score for a menu option (FR-9.1)."""
    goal_tags = goal_tags or []
    hard_restrictions = hard_restrictions or []
    matched_dishes = matched_dishes or []

    # --- price_fit: 1.0 if well within budget, 0.0 if over ---
    if budget_max > 0 and option.total_price > 0:
        ratio = option.total_price / budget_max
        if ratio <= 0.7:
            price_fit = 1.0
        elif ratio <= 1.0:
            price_fit = 1.0 - (ratio - 0.7) / 0.3  # linear decay 0.7→1.0 maps to 1.0→0.0
        else:
            price_fit = 0.0
    else:
        price_fit = 0.5  # unknown budget

    # --- calorie_fit: matches goal ---
    kcal = option.total_kcal or 0
    calorie_fit = 0.5  # default neutral
    if kcal > 0:
        if "lighter" in goal_tags or option.role == "lighter":
            calorie_fit = 1.0 if kcal <= 600 else max(0.0, 1.0 - (kcal - 600) / 600)
        elif "filling" in goal_tags or "high_protein" in goal_tags or option.role in ("filling", "protein_first"):
            calorie_fit = 1.0 if kcal >= 800 else kcal / 800
        else:
            calorie_fit = 1.0 if 400 <= kcal <= 900 else 0.6

    # --- completeness: fraction of matched_dishes names found in option items ---
    if matched_dishes:
        matched_names = {(d.get("name") or "").lower() for d in matched_dishes}
        item_names = {item.dish_name.lower() for item in option.items}
        hits = sum(1 for n in matched_names if any(n in iname or iname in n for iname in item_names))
        completeness = min(1.0, hits / max(1, len(matched_names)))
    else:
        completeness = 0.5

    # --- safety: based on allergens in items vs restrictions ---
    if not hard_restrictions:
        safety = 1.0
    else:
        unsafe = sum(1 for item in option.items if item.allergens)
        safety = 1.0 if unsafe == 0 else max(0.0, 1.0 - unsafe / len(option.items))

    # --- total weighted score ---
    total = (
        0.30 * price_fit +
        0.20 * calorie_fit +
        0.20 * completeness +
        0.30 * safety
    )

    return MenuOptionScore(
        price_fit=round(price_fit, 3),
        calorie_fit=round(calorie_fit, 3),
        completeness=round(completeness, 3),
        safety=round(safety, 3),
        total=round(total, 3),
    )


# ---------------------------------------------------------------------------
# Main function
# ---------------------------------------------------------------------------

def generate_menu_options(
    dishes: list[dict],
    user_restrictions: list[str],
    budget_max: int,
    matched_dishes: list[dict] | None = None,
    request_context: dict | None = None,
    soft_exclusions: list[str] | None = None,
) -> list[MenuOption]:
    """
    Generate exactly 2 MenuOption objects for a venue.

    Args:
        dishes: all dishes from venues.dishes_json (parsed).
        user_restrictions: user restriction labels, e.g. ["no_dairy", "vegetarian"].
        budget_max: user's budget ceiling.
        matched_dishes: RAG-matched dishes to prioritise (optional).

    Returns:
        list of 1-2 MenuOption objects.
    """
    if not dishes:
        return []

    # 1. Filter out dishes violating restrictions
    user_restrictions = canonicalize_restrictions(user_restrictions)
    soft_exclusions = soft_exclusions or []
    safe_dishes = _filter_safe_dishes(dishes, user_restrictions)
    has_restrictions = bool(user_restrictions)

    # Filter matched dishes for safety
    safe_matched: list[dict] = []
    if matched_dishes:
        safe_matched = _filter_safe_dishes(matched_dishes, user_restrictions)

    if not safe_dishes:
        safe_dishes = dishes

    # Detect explicitly requested drink keywords (user asked for coffee, tea, etc.)
    _query_lower = " ".join((request_context or {}).get("keywords") or []).lower()
    _explicit_drink_keywords = ["кофе", "чай", "сок", "лимонад", "кофейк", "капучин", "латте", "американо", "эспрессо"]
    _drink_explicitly_requested = any(kw in _query_lower for kw in _explicit_drink_keywords)

    # Intent-based dish filtering
    intent = (request_context or {}).get("intent_consumption")
    if intent == "full_meal":
        # Exclude drinks unless user explicitly asked for one (кофе, чай, etc.)
        if not _drink_explicitly_requested:
            non_drink = [
                d for d in safe_dishes
                if d.get("entity_type") not in ("drink", "hookah")
                and not (_is_drink(d) and d.get("entity_type") is None)
            ]
            if non_drink:
                safe_dishes = non_drink
        # For classified dishes: also require can_be_primary_meal
        has_classified = any(d.get("_classified") for d in safe_dishes)
        if has_classified:
            primary_capable = [
                d for d in safe_dishes
                if d.get("can_be_primary_meal", True)  # unclassified pass through
                and d.get("entity_type") != "drink"
                and d.get("entity_type") != "hookah"
            ]
            if primary_capable:
                safe_dishes = primary_capable
    elif intent == "drink_only":
        drinks = [d for d in safe_dishes if _is_drink(d)]
        if drinks:
            safe_dishes = drinks
    elif intent == "dessert_only":
        desserts = [d for d in safe_dishes if _matches_any(_safe_category(d), _DESSERT_CATEGORIES)]
        if desserts:
            safe_dishes = desserts
    elif intent == "coffee_and_food":
        # Coffee visit: 1 non-alcoholic drink + 1 light food (snack/dessert/starter)
        has_classified = any(d.get("_classified") for d in safe_dishes)
        if has_classified:
            light_food = [
                d for d in safe_dishes
                if not _is_drink(d)
                and d.get("entity_type") in ("food", "dessert")
                and d.get("course_role") in ("starter", "dessert", "snack", "breakfast", "other", None)
                and not d.get("can_be_primary_meal", False)
            ]
            if light_food:
                safe_dishes = light_food
    elif intent in ("snack", "light_meal"):
        # Prefer lighter dishes; let role-based selection handle specifics
        pass

    effective_context = {
        **(request_context or {}),
        "soft_exclusions": soft_exclusions,
    }
    role1, role2 = _resolve_roles(effective_context, has_restrictions, bool(safe_matched))

    # Dynamic dish count: count distinct course types requested in query
    # (e.g. "суп + салат + горячее + кофе" → 4 dishes per option)
    _party_size = (request_context or {}).get("party_size") or 1
    _keywords = (request_context or {}).get("keywords") or []
    _raw_query = (request_context or {}).get("query_text") or ""
    _solo = _party_size <= 1

    # For query_match role: use requested course count; for others: default 2
    if role1 == "query_match":
        _count1 = _count_requested_courses(_keywords, _raw_query)
    else:
        _count1 = 2
    _count2 = 2  # option 2 always 2 dishes (contrast/alternative)

    # Party size: scale dish counts and budget for groups (≥2 people)
    # Option 1 = "на стол" (shared spread), Option 2 = individual portions
    if _party_size >= 2:
        # "На стол": diverse spread — 1 dish per person + extras, cap at 6
        _count1 = min(_party_size + 2, 6)
        # "Каждому": individual portions — 1-2 per person, cap at 5
        _count2 = min(_party_size, 5)
        budget_max = budget_max * _party_size

    # Enforce 1 dish per course type for solo diner (prevents 2 pizzas, 2 salads)
    # For groups: allow repeats (2 шашлыка etc.)
    _enforce_diversity = _solo

    source_pool1 = safe_matched if role1 == "query_match" and safe_matched else safe_dishes
    opt1_dishes = _select_dishes_for_role(
        source_pool1, role1, budget_max, count=_count1,
        request_context=effective_context, enforce_course_diversity=_enforce_diversity,
    )
    if role1 == "query_match" and effective_context.get("exact_dish"):
        exact_matches = [dish for dish in opt1_dishes if is_exact_match(dish, effective_context["exact_dish"])]
        if exact_matches:
            opt1_dishes = exact_matches[:_count1]
    # Only auto-add drink for non-query_match options (query_match builds its own set)
    if opt1_dishes and role1 != "query_match":
        remaining = budget_max - sum(_safe_price(d) for d in opt1_dishes)
        opt1_dishes = _try_add_drink(opt1_dishes, safe_dishes, remaining)
    opt1_role = role1

    option1 = _build_option(opt1_dishes, opt1_role) if opt1_dishes else None

    # 3. Option 2 — filling combo, excluding dishes already in option 1
    opt1_names = {_safe_name(d) for d in opt1_dishes} if opt1_dishes else set()
    remaining_pool = [d for d in safe_dishes if _safe_name(d) not in opt1_names]
    if len(remaining_pool) < 2:
        remaining_pool = safe_dishes

    source_pool2 = safe_matched if role2 == "query_match" and safe_matched else remaining_pool
    opt2_dishes = _select_dishes_for_role(
        source_pool2, role2, budget_max, count=_count2,
        request_context=effective_context, enforce_course_diversity=_enforce_diversity,
    )
    if opt2_dishes:
        remaining = budget_max - sum(_safe_price(d) for d in opt2_dishes)
        opt2_dishes = _try_add_drink(opt2_dishes, remaining_pool, remaining)
        remaining = budget_max - sum(_safe_price(d) for d in opt2_dishes)
        opt2_dishes = _try_add_dessert(opt2_dishes, remaining_pool, remaining)

    if opt2_dishes and {_safe_name(d) for d in opt2_dishes} == opt1_names:
        fallback_pool = [d for d in remaining_pool if _safe_name(d) not in opt1_names]
        if fallback_pool:
            opt2_dishes = _select_dishes_for_role(
                fallback_pool, "filling", budget_max, count=_count2,
                request_context=effective_context, enforce_course_diversity=_enforce_diversity,
            )
            if opt2_dishes:
                remaining = budget_max - sum(_safe_price(d) for d in opt2_dishes)
                opt2_dishes = _try_add_drink(opt2_dishes, fallback_pool, remaining)

    opt2_role = role2

    option2 = _build_option(opt2_dishes, opt2_role) if opt2_dishes else None

    # FR-8.4: guarantee contrast between options
    if option1 and option2 and len(option1.items) > 0 and len(option2.items) > 0:
        # If both options have same role — reassign option2 role
        if option1.role == option2.role:
            _contrast_map = {
                "lighter": "filling",
                "filling": "lighter",
                "safest": "query_match",
                "budget": "premium",
                "premium": "budget",
                "query_match": "filling",
                "protein_first": "lighter",
            }
            option2.role = _contrast_map.get(option2.role, "filling")
            option2.role_label = ROLE_LABELS.get(option2.role, option2.role)
        # If item sets are identical (same names) — flag option2 as "premium" variant
        names1 = {i.dish_name for i in option1.items}
        names2 = {i.dish_name for i in option2.items}
        if names1 == names2:
            option2.role = "premium"
            option2.role_label = ROLE_LABELS.get("premium", "На максимум")

    # 4. Collect results — annotate group labels
    if _party_size >= 2:
        if option1:
            option1.role_label = f"На стол ({_party_size} чел.)"
        if option2:
            option2.role_label = f"Каждому (~{budget_max // _party_size}₽/чел.)"

    options: list[MenuOption] = []
    if option1:
        options.append(option1)
    if option2 and (option1 is None or option2.items != option1.items):
        options.append(option2)

    # Score each option (FR-9.1 MenuOptionScore)
    _goal_tags = (request_context or {}).get("goal_tags", [])
    for opt in options:
        opt.score = compute_menu_option_score(
            opt,
            budget_max=budget_max,
            goal_tags=_goal_tags,
            hard_restrictions=list(user_restrictions or []),
            matched_dishes=matched_dishes or [],
        )

    # Re-sort options by score so best 2 bubble up
    options.sort(key=lambda o: -o.score.total)

    return options


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def format_menu_options_text(options: list[MenuOption]) -> str:
    """
    Format menu options for display in a Telegram message.

    Example output:
        🍽 Вариант 1 — Полегче (~850р):
          • Салат Цезарь — 450р
          • Чай зелёный — 200р

        🍽 Вариант 2 — Посытнее (~1400р):
          • Стейк рибай — 890р
          • Картофель по-деревенски — 290р
          • Морс клюквенный — 220р
    """
    if not options:
        return ""

    blocks: list[str] = []
    for idx, opt in enumerate(options, start=1):
        price_str = f"~{int(opt.total_price)}р" if opt.total_price else ""
        kcal_str = f", ~{int(opt.total_kcal)} ккал" if opt.total_kcal else ""
        header = f"\U0001f37d\ufe0f Вариант {idx} — {opt.role_label}"
        if price_str:
            header += f" ({price_str}{kcal_str})"
        header += ":"

        lines = [header]
        for item in opt.items:
            p = f" — {int(item.price)}р" if item.price else ""
            lines.append(f"  \u2022 {item.dish_name}{p}")

        if opt.description:
            lines.append(f"  {opt.description}")

        blocks.append("\n".join(lines))

    return "\n\n".join(blocks)
