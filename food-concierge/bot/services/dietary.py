from __future__ import annotations

from typing import Iterable


CANONICAL_RESTRICTIONS: tuple[str, ...] = (
    "no_dairy",
    "no_gluten",
    "no_nuts",
    "no_fish",
    "no_seafood",
    "no_eggs",
    "no_soy",
    "no_sesame",
    "no_celery",
    "vegan",
    "vegetarian",
    "vegetarian_lacto_ovo",
    "halal",
    "kosher",
    "no_pork",
    "no_meat",
    "no_poultry",
    "low_sugar",
    "low_carb",
)


RESTRICTION_ALIASES: dict[str, str] = {
    "dairy": "no_dairy",
    "milk": "no_dairy",
    "lactose": "no_dairy",
    "no_lactose": "no_dairy",
    "gluten": "no_gluten",
    "wheat": "no_gluten",
    "nuts": "no_nuts",
    "nut_allergy": "no_nuts",
    "tree_nuts": "no_nuts",
    "peanut": "no_nuts",
    "fish": "no_fish",
    "seafood": "no_seafood",
    "shellfish": "no_seafood",
    "shrimp": "no_seafood",
    "eggs": "no_eggs",
    "egg": "no_eggs",
    "soy": "no_soy",
    "sesame": "no_sesame",
    "celery": "no_celery",
    "pork": "no_pork",
    "meat": "no_meat",
    "poultry": "no_poultry",
    "no_chicken": "no_poultry",
    "no_turkey": "no_poultry",
    "lacto_ovo": "vegetarian_lacto_ovo",
    "lacto-ovo": "vegetarian_lacto_ovo",
    "ово-лакто": "vegetarian_lacto_ovo",
    "лакто-ово": "vegetarian_lacto_ovo",
    "sugar": "low_sugar",
    "carb": "low_carb",
    "carbs": "low_carb",
}


RESTRICTION_KEYWORDS: dict[str, list[str]] = {
    "no_dairy": [
        "молоко",
        "сливки",
        "сыр",
        "сырный",
        "творог",
        "йогурт",
        "сметана",
        "латте",
        "капучино",
        "dairy",
        "milk",
        "cheese",
        "cream",
        "butter",
        "lactose",
    ],
    "no_gluten": [
        "пшеница",
        "глютен",
        "мука",
        "хлеб",
        "паста",
        "лапша",
        "wheat",
        "gluten",
        "flour",
        "bread",
        "pasta",
        "noodle",
    ],
    "no_nuts": [
        "орех",
        "миндаль",
        "фундук",
        "кешью",
        "арахис",
        "фисташ",
        "nuts",
        "nut",
        "peanut",
        "almond",
        "cashew",
        "pistachio",
        "hazelnut",
    ],
    "no_fish": [
        "рыба",
        "лосось",
        "тунец",
        "сибас",
        "fish",
        "salmon",
        "tuna",
        "sea bass",
    ],
    "no_seafood": [
        "морепродукт",
        "кревет",
        "кальмар",
        "мид",
        "устриц",
        "осьминог",
        "seafood",
        "shrimp",
        "squid",
        "mussel",
        "oyster",
        "octopus",
    ],
    "no_eggs": [
        "яйц",
        "egg",
        "omelet",
        "омлет",
        "майонез",
        "mayo",
    ],
    "no_soy": [
        "соя",
        "соев",
        "soy",
        "tofu",
        "тофу",
        "мисо",
        "miso",
    ],
    "no_sesame": [
        "кунжут",
        "тахини",
        "sesame",
        "tahini",
    ],
    "no_celery": [
        "сельдер",
        "celery",
    ],
    "vegan": [
        "мясо",
        "куриц",
        "говяд",
        "свинин",
        "рыба",
        "яйц",
        "сыр",
        "молоко",
        "meat",
        "chicken",
        "beef",
        "pork",
        "fish",
        "eggs",
        "cheese",
        "milk",
        "honey",
    ],
    "vegetarian": [
        "мясо",
        "куриц",
        "говяд",
        "свинин",
        "meat",
        "chicken",
        "beef",
        "pork",
    ],
    "halal": ["pork", "свинин", "бекон", "bacon"],
    "kosher": ["pork", "shellfish", "свинин", "морепродукт"],
    "no_pork": ["свинин", "бекон", "pork", "bacon", "ham"],
    "no_meat": ["мясо", "куриц", "говяд", "свинин", "meat", "chicken", "beef", "pork"],
    "no_poultry": [
        "куриц",
        "индейк",
        "утк",
        "гусь",
        "перепел",
        "птиц",
        "chicken",
        "turkey",
        "duck",
        "poultry",
    ],
    "vegetarian_lacto_ovo": [
        "мясо",
        "куриц",
        "говяд",
        "свинин",
        "рыба",
        "морепродукт",
        "meat",
        "chicken",
        "beef",
        "pork",
        "fish",
        "seafood",
    ],
    "low_sugar": [
        "сахар",
        "сироп",
        "сладкий",
        "десерт",
        "газировка",
        "маринад терияки",
        "sugar",
        "syrup",
        "sweet",
        "dessert",
        "soda",
        "teriyaki",
    ],
    "low_carb": [
        "рис",
        "паста",
        "лапша",
        "картофель",
        "хлеб",
        "rice",
        "pasta",
        "noodle",
        "potato",
        "bread",
    ],
}


def canonicalize_restriction(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().lower()
    if not cleaned:
        return None
    if cleaned in CANONICAL_RESTRICTIONS:
        return cleaned
    return RESTRICTION_ALIASES.get(cleaned, cleaned)


def canonicalize_restrictions(values: Iterable[str] | None) -> list[str]:
    if not values:
        return []
    result: list[str] = []
    for value in values:
        canonical = canonicalize_restriction(value)
        if canonical and canonical not in result:
            result.append(canonical)
    return result


def restriction_keywords(restriction: str) -> list[str]:
    canonical = canonicalize_restriction(restriction)
    if canonical is None:
        return []
    return RESTRICTION_KEYWORDS.get(canonical, [canonical])


_RESTRICTION_FLAG_MAP: dict[str, list[str]] = {
    "no_meat": ["contains_meat"],
    "no_poultry": ["contains_meat"],          # poultry is included in contains_meat
    "vegetarian": ["contains_meat", "contains_fish", "contains_seafood"],
    "vegetarian_lacto_ovo": ["contains_meat", "contains_fish", "contains_seafood"],
    "vegan": ["contains_meat", "contains_fish", "contains_seafood", "contains_dairy", "contains_egg"],
    "no_fish": ["contains_fish"],
    "no_seafood": ["contains_seafood"],
    "no_dairy": ["contains_dairy"],
    "no_egg": ["contains_egg"],
    "no_eggs": ["contains_egg"],
    "no_gluten": ["contains_gluten"],
    "no_nuts": ["contains_nuts"],
    "no_sesame": ["contains_sesame"],
}


def dish_conflicts_with_restriction(dish: dict, canonical: str, safe_mode: bool = False) -> bool:
    # Fast path: use structured flags if available
    if dish.get("_classified") and "restriction_flags" in dish:
        flags = dish["restriction_flags"]
        canonical_key = canonicalize_restriction(canonical)
        conflicting_flags = _RESTRICTION_FLAG_MAP.get(canonical_key or "", [])
        if conflicting_flags:
            return any(flags.get(flag, False) for flag in conflicting_flags)
        # No mapping found — fall through to text matching

    # Check hidden_derivatives for animal-origin conflicts
    hidden = dish.get("hidden_derivatives") or []
    if hidden:
        canonical_key = canonicalize_restriction(canonical)
        if canonical_key in ("no_meat", "vegetarian", "vegetarian_lacto_ovo", "vegan"):
            if "meat_broth" in hidden:
                return True  # Dish contains meat broth — conflicts with no_meat/vegan
            if "broth_base_uncertain" in hidden:
                # Soft signal: uncertain broth — return True only in safe mode
                if dish.get("confidence_score", 1.0) < 0.6:
                    return True
        if canonical_key in ("no_fish", "vegan"):
            if "fish_broth" in hidden:
                return True
        if canonical_key in ("no_dairy", "vegan"):
            if "sauce_uncertain" in hidden and dish.get("confidence_score", 1.0) < 0.5:
                return True

    # AC-4: in safe mode, skip text fallback for classified dishes
    # If we have structured data and it says "safe" — trust it
    if safe_mode and dish.get("_classified"):
        return False  # structured data said safe; don't second-guess with text

    keywords = restriction_keywords(canonical)
    if not keywords:
        return False

    fields = [
        dish.get("name") or "",
        dish.get("category") or "",
        dish.get("description") or "",
        " ".join(str(t) for t in dish.get("tags") or []),
    ]
    allergens = dish.get("allergens") or []
    haystack = " ".join(str(part).lower() for part in fields)

    for allergen in allergens:
        allergen_lower = str(allergen).lower()
        if any(keyword in allergen_lower for keyword in keywords):
            return True

    return any(keyword in haystack for keyword in keywords)
