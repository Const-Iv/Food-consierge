"""
Menu option generator: creates 2 curated meal options per venue.
Each option is a set of 1-3 dishes with a role (lighter/filling/safest).
"""

from __future__ import annotations
from dataclasses import dataclass, field
from bot.services.dish_intelligence import QueryIntent, ensure_dish_signals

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
class MenuOption:
    role: str                    # "lighter", "filling", "safest", "budget", "premium"
    role_label: str              # Russian label
    items: list[MenuItem] = field(default_factory=list)
    total_price: float = 0.0
    total_kcal: float | None = None
    description: str = ""        # short note about the option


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
}

RESTRICTION_ALLERGEN_MAP = {
    "no_dairy": [
        "молоко", "сливки", "сыр", "масло сливочное", "творог",
        "dairy", "milk", "cheese",
    ],
    "no_gluten": [
        "пшеница", "мука", "глютен", "хлеб",
        "gluten", "wheat",
    ],
    "no_nuts": [
        "орех", "фундук", "миндаль", "кешью", "арахис",
        "nuts", "peanut",
    ],
    "no_seafood": [
        "рыба", "креветка", "морепродукт",
        "fish", "shrimp", "seafood",
    ],
    "no_eggs": ["яйцо", "яйца", "eggs"],
    "vegetarian": [
        "мясо", "курица", "свинина", "говядина",
        "meat", "chicken", "pork", "beef",
    ],
    "vegan": [
        "мясо", "молоко", "яйцо", "сыр", "масло сливочное", "мёд",
        "meat", "dairy", "eggs", "honey",
    ],
    "no_alcohol": [
        "вино", "пиво", "коньяк", "водка", "виски",
        "wine", "beer", "alcohol",
    ],
}

# Category keywords for role-based selection
_LIGHTER_CATEGORIES = ["салат", "суп", "закуск", "боул", "поке", "лёгк", "легк"]
_FILLING_CATEGORIES = [
    "основн", "горяч", "бургер", "пицца", "паста", "стейк", "гриль",
    "мясн", "блюд", "вок", "ролл",
]
_DRINK_CATEGORIES = ["напиток", "чай", "кофе", "сок", "лимонад", "вод", "морс", "смузи"]
_DESSERT_CATEGORIES = ["десерт", "выпечк", "торт", "пирож", "мороженое"]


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


def _safe_signals(dish: dict) -> dict:
    return ensure_dish_signals(dish).get("signals", {})


def _matches_any(text: str, keywords: list[str]) -> bool:
    """Check if lowercased text contains any of the keywords."""
    text_lower = text.lower()
    return any(kw in text_lower for kw in keywords)


def _is_food_like(dish: dict) -> bool:
    return _safe_signals(dish).get("item_type", "food") == "food"


def _dish_violates_restrictions(dish: dict, restrictions: list[str]) -> bool:
    """Return True if the dish conflicts with any user restriction."""
    allergens = _safe_allergens(dish)
    name_lower = _safe_name(dish).lower()
    cat_lower = _safe_category(dish)

    for restriction in restrictions:
        bad_keywords = RESTRICTION_ALLERGEN_MAP.get(restriction, [])
        if not bad_keywords:
            continue
        # Check allergens field
        for allergen in allergens:
            allergen_lower = allergen.lower()
            for kw in bad_keywords:
                if kw in allergen_lower:
                    return True
        # Check dish name for restriction keywords
        for kw in bad_keywords:
            if kw in name_lower or kw in cat_lower:
                return True
    return False


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def _filter_safe_dishes(dishes: list[dict], restrictions: list[str]) -> list[dict]:
    """Filter dishes that are safe for user's dietary restrictions."""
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

    if role in ("lighter", "budget"):
        # Prefer lighter categories, then sort by kcal (if available) or price ASC
        light = [d for d in priced if _matches_any(_safe_category(d), _LIGHTER_CATEGORIES)]
        pool = light if light else priced
        pool = sorted(pool, key=lambda d: (_safe_kcal(d) or _safe_price(d), _safe_price(d)))
    elif role in ("filling", "premium"):
        # Prefer filling categories, then sort by kcal DESC or price DESC
        heavy = [d for d in priced if _matches_any(_safe_category(d), _FILLING_CATEGORIES)]
        pool = heavy if heavy else priced
        pool = sorted(pool, key=lambda d: (-(_safe_kcal(d) or 0), -_safe_price(d)))
    elif role == "safest":
        # Prefer dishes with most complete allergen data
        pool = sorted(priced, key=lambda d: -len(_safe_allergens(d)))
    else:
        pool = sorted(priced, key=lambda d: _safe_price(d))

    # Greedily pick dishes within budget
    selected: list[dict] = []
    running_total = 0.0
    for d in pool:
        p = _safe_price(d)
        if running_total + p <= budget_max:
            selected.append(d)
            running_total += p
            if len(selected) >= count:
                break

    return selected


def _try_add_drink(
    selected: list[dict],
    all_dishes: list[dict],
    budget_remaining: float,
) -> list[dict]:
    """If budget allows, append a drink to the selection."""
    drinks = [
        d for d in all_dishes
        if _matches_any(_safe_category(d), _DRINK_CATEGORIES)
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
        kcal = _safe_kcal(d)
        items.append(MenuItem(
            dish_name=_safe_name(d) or "Без названия",
            price=price,
            category=_safe_category(d),
            kcal=kcal,
            allergens=_safe_allergens(d),
        ))
        total_price += price
        if kcal is not None:
            total_kcal_acc += kcal
            has_any_kcal = True

    return MenuOption(
        role=role,
        role_label=ROLE_LABELS.get(role, role),
        items=items,
        total_price=round(total_price, 0),
        total_kcal=round(total_kcal_acc, 0) if has_any_kcal else None,
    )


# ---------------------------------------------------------------------------
# Main function
# ---------------------------------------------------------------------------

def generate_menu_options(
    dishes: list[dict],
    user_restrictions: list[str],
    budget_max: int,
    matched_dishes: list[dict] | None = None,
    query_intent: QueryIntent | None = None,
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
    safe_dishes = _filter_safe_dishes(dishes, user_restrictions)
    has_restrictions = bool(user_restrictions)
    allow_non_food = bool(query_intent and query_intent.allowed_item_types != ["food"])
    if not allow_non_food:
        safe_dishes = [dish for dish in safe_dishes if _is_food_like(dish)]

    # Filter matched dishes for safety
    safe_matched: list[dict] = []
    if matched_dishes:
        safe_matched = _filter_safe_dishes(matched_dishes, user_restrictions)
        if not allow_non_food:
            safe_matched = [dish for dish in safe_matched if _is_food_like(dish)]

    if not safe_dishes:
        safe_dishes = dishes

    # 2. Option 1 — show matched query dishes directly (if any), else lighter combo
    if safe_matched:
        # Show the actual query-matched dishes (up to 3); do not inject drinks for food-first queries.
        opt1_dishes = [d for d in safe_matched if _safe_price(d) > 0][:3]
        if not opt1_dishes:
            opt1_dishes = safe_matched[:3]
        opt1_role = "query_match"
    else:
        opt1_dishes = _select_dishes_for_role(safe_dishes, "lighter", budget_max, count=2)
        if opt1_dishes and allow_non_food:
            remaining = budget_max - sum(_safe_price(d) for d in opt1_dishes)
            opt1_dishes = _try_add_drink(opt1_dishes, safe_dishes, remaining)
        opt1_role = "lighter"
        if has_restrictions and opt1_dishes and all(
            not _dish_violates_restrictions(d, user_restrictions) for d in opt1_dishes
        ):
            opt1_role = "safest"

    option1 = _build_option(opt1_dishes, opt1_role) if opt1_dishes else None

    # 3. Option 2 — filling combo, excluding dishes already in option 1
    opt1_names = {_safe_name(d) for d in opt1_dishes} if opt1_dishes else set()
    remaining_pool = [d for d in safe_dishes if _safe_name(d) not in opt1_names]
    if len(remaining_pool) < 2:
        remaining_pool = safe_dishes

    opt2_dishes = _select_dishes_for_role(remaining_pool, "filling", budget_max, count=2)
    if opt2_dishes:
        if allow_non_food:
            remaining = budget_max - sum(_safe_price(d) for d in opt2_dishes)
            opt2_dishes = _try_add_drink(opt2_dishes, remaining_pool, remaining)
            remaining = budget_max - sum(_safe_price(d) for d in opt2_dishes)
            opt2_dishes = _try_add_dessert(opt2_dishes, remaining_pool, remaining)

    opt2_role = "filling"
    if has_restrictions and opt2_dishes and all(
        not _dish_violates_restrictions(d, user_restrictions) for d in opt2_dishes
    ):
        opt2_role = "safest"

    option2 = _build_option(opt2_dishes, opt2_role) if opt2_dishes else None

    # 4. Collect results
    options: list[MenuOption] = []
    if option1:
        options.append(option1)
    if option2:
        options.append(option2)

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
