from __future__ import annotations

import re as _re

from bot.services.dietary import dish_conflicts_with_restriction


EXACT_DISH_ALIASES: dict[str, tuple[str, ...]] = {
    "cheeseburger": ("чизбургер", "cheeseburger"),
    "burger": ("бургер", "burger"),
    "pizza": ("пицца", "pizza"),
    "pasta": ("паста", "pasta"),
    "sushi": ("суши", "ролл", "роллы", "суши сет", "sushi", "roll"),
    "ramen": ("рамен", "ramen"),
    "tom_yum": ("том ям", "tom yum"),
    "steak": ("стейк", "steak"),
    "shawarma": ("шаурм", "shawarma"),
    "bowl": ("боул", "bowl"),
    "poke": ("поке", "poke"),
    "salad": ("салат", "salad"),
    "soup": ("суп", "pho", "фо", "мисо-суп", "miso soup", "soup"),
    "omelet": ("омлет", "omelet", "omelette"),
    "syrniki": ("сырник", "сырники", "syrniki"),
    "buckwheat": ("гречк", "buckwheat"),
    "cutlet_mash": ("котлет", "пюре", "cutlet", "mash"),
    "noodle": ("лапш", "удон", "noodle", "udon"),
    "shakshuka": ("шакшук", "shakshuka"),
    "kebab": ("шашлык", "шашлыч", "кебаб", "kebab"),
    "hummus": ("хумус", "hummus", "пита", "pita"),
}


def _alias_in_text(alias: str, text: str) -> bool:
    """Check if alias appears in text, but NOT as a hyphenated suffix (e.g. 'по-бургерски')."""
    return bool(_re.search(r'(?<!-)' + _re.escape(alias), text))


def _lower_text(dish: dict) -> str:
    tags = dish.get("tags") or []
    return " ".join(
        [
            str(dish.get("name") or ""),
            str(dish.get("category") or ""),
            str(dish.get("description") or ""),
            " ".join(str(tag) for tag in tags),
        ]
    ).lower()


def _exact_aliases(exact_dish: str | None) -> tuple[str, ...]:
    if not exact_dish:
        return ()
    return EXACT_DISH_ALIASES.get(exact_dish, (exact_dish,))


def score_dish_for_request(
    dish: dict,
    keywords: list[str],
    *,
    budget_max: int | None = None,
    goal_tags: list[str] | None = None,
    soft_exclusions: list[str] | None = None,
    exact_dish: str | None = None,
    modifier_tags: list[str] | None = None,
) -> float:
    text = _lower_text(dish)
    name = str(dish.get("name") or "").lower()
    price = float(dish.get("price") or 0)
    kcal = float(dish.get("kcal") or 0)
    protein = float(dish.get("protein_g") or 0)
    carbs = float(dish.get("carbs_g") or 0)
    score = 0.0

    name_words = [w for w in name.split() if len(w) >= 3]
    for keyword in keywords:
        if keyword in name:
            score += 3.0
        elif any(w in keyword for w in name_words if len(w) >= 4):
            score += 2.5  # stem match: "шашлык" in "шашлыков"
        elif keyword in text:
            score += 1.2

    if exact_dish:
        aliases = _exact_aliases(exact_dish)
        if any(_alias_in_text(alias, name) for alias in aliases):
            score += 5.0
        elif any(_alias_in_text(alias, text) for alias in aliases):
            score += 2.0
        else:
            score -= 2.0

    goal_tags = goal_tags or []
    if "high_protein" in goal_tags:
        score += min(protein / 12.0, 3.0)
    if "light" in goal_tags:
        if 0 < kcal <= 650:
            score += 2.0
        elif kcal >= 900:
            score -= 2.5
    if "low_sugar" in goal_tags:
        if 0 < carbs <= 20:
            score += 2.0
        elif carbs >= 45:
            score -= 2.5
        if any(token in text for token in ("сироп", "сладк", "dessert", "терияки", "teriyaki")):
            score -= 2.0
    if "low_carb" in goal_tags:
        if 0 < carbs <= 25:
            score += 2.0
        elif carbs >= 45:
            score -= 2.5
        if any(token in text for token in ("рис", "паста", "лапша", "rice", "pasta", "noodle")):
            score -= 1.5
    if "safe" in goal_tags and dish.get("allergens"):
        score += 0.5

    if modifier_tags and score > 0:
        from bot.services.dish_tagger import tag_dish
        dish_tags = tag_dish(dish)
        matched_mod = sum(1 for t in modifier_tags if t in dish_tags)
        if matched_mod:
            score += 2.0 * matched_mod

    for soft_exclusion in soft_exclusions or []:
        if dish_conflicts_with_restriction(dish, soft_exclusion):
            score -= 2.5

    if budget_max and price > budget_max:
        score -= 2.0

    return round(score, 4)


def is_exact_match(dish: dict, exact_dish: str | None) -> bool:
    if not exact_dish:
        return False
    text = _lower_text(dish)
    return any(_alias_in_text(alias, text) for alias in _exact_aliases(exact_dish))
