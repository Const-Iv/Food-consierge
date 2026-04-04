"""
Rule-based dish attribute tagger.

Extracts tags from dish name, description, category, and price.
Tags are used by _score_dish to match modifier queries like "острая пицца".

Two-level approach:
  Level 1: Rule-based (this module) — free, instant, deterministic
  Level 2: AI batch (future) — for ambiguous dishes where rules fail
"""
import re

# ---------------------------------------------------------------------------
# Tag taxonomy
# ---------------------------------------------------------------------------
# taste:  spicy, sweet, sour, mild
# size:   small, medium, large
# diet:   vegan, vegetarian, halal, gluten_free, lactose_free, low_calorie
# temp:   hot, cold
# cook:   grilled, fried, baked, raw, steamed, smoked
# type:   drink, dessert, snack, soup, salad, main, side, breakfast
# occasion: kids, sharing

# ---------------------------------------------------------------------------
# Rule patterns: (regex_or_substr, tag)
# ---------------------------------------------------------------------------

_NAME_RULES: list[tuple[str, str]] = [
    # Taste
    (r"остр[ыоаяие]", "taste:spicy"),
    (r"чили", "taste:spicy"),
    (r"васаби", "taste:spicy"),
    (r"халапеньо", "taste:spicy"),
    (r"табаско", "taste:spicy"),
    (r"карри", "taste:spicy"),
    (r"сладк[ийаяое]", "taste:sweet"),
    (r"кисл[ыоаяие]", "taste:sour"),

    # Size
    (r"мини\b", "size:small"),
    (r"\b25\s*см", "size:small"),
    (r"\b30\s*см", "size:medium"),
    (r"\b33\s*см", "size:medium"),
    (r"\b35\s*см", "size:large"),
    (r"\b40\s*см", "size:large"),
    (r"\b41\s*см", "size:large"),
    (r"\bxl\b", "size:large"),
    (r"больш[оаие]", "size:large"),
    (r"двойн[оаие]", "size:large"),
    (r"семейн", "size:large"),
    (r"порция 1[56]00", "size:large"),

    # Diet
    (r"веган", "diet:vegan"),
    (r"вегетариан", "diet:vegetarian"),
    (r"без глютен", "diet:gluten_free"),
    (r"безглютен", "diet:gluten_free"),
    (r"gluten.?free", "diet:gluten_free"),
    (r"без лактоз", "diet:lactose_free"),
    (r"халяль", "diet:halal"),
    (r"halal", "diet:halal"),
    (r"пп[\s-]", "diet:low_calorie"),
    (r"фитнес", "diet:low_calorie"),
    (r"лёгк[ийаяое]|легк[ийаяое]", "diet:low_calorie"),
    (r"диетическ", "diet:low_calorie"),

    # Temperature / cooking
    (r"гриль", "cook:grilled"),
    (r"на углях", "cook:grilled"),
    (r"жарен", "cook:fried"),
    (r"фри\b", "cook:fried"),
    (r"темпура", "cook:fried"),
    (r"печён|запечён", "cook:baked"),
    (r"в духовке", "cook:baked"),
    (r"сырой|тартар|raw", "cook:raw"),
    (r"на пару|steam", "cook:steamed"),
    (r"копчён|копчен|смок", "cook:smoked"),

    # Occasion
    (r"детск", "occasion:kids"),
    (r"на компанию", "occasion:sharing"),
    (r"сет\b", "occasion:sharing"),
]

_CATEGORY_TO_TYPE: dict[str, str] = {
    "напитки": "type:drink",
    "коктейли": "type:drink",
    "лимонады": "type:drink",
    "чай": "type:drink",
    "кофе": "type:drink",
    "смузи": "type:drink",
    "шейки": "type:drink",
    "соки": "type:drink",
    "десерты": "type:dessert",
    "торты": "type:dessert",
    "выпечка": "type:dessert",
    "мороженое": "type:dessert",
    "супы": "type:soup",
    "салаты": "type:salad",
    "закуски": "type:snack",
    "гарниры": "type:side",
    "завтраки": "type:breakfast",
    "основные": "type:main",
    "горячее": "type:main",
    "пицца": "type:main",
    "бургеры": "type:main",
    "паста": "type:main",
    "wok": "type:main",
    "вок": "type:main",
    "роллы": "type:main",
    "суши": "type:main",
    "детское меню": "occasion:kids",
    "детское": "occasion:kids",
}


def tag_dish(dish: dict) -> list[str]:
    """Extract attribute tags from a dish dict.

    Args:
        dish: dict with keys: name, description, category, price

    Returns:
        List of tag strings like ["taste:spicy", "size:large", "type:main"]
    """
    tags: set[str] = set()

    name = (dish.get("name") or "").lower()
    desc = (dish.get("description") or "").lower()
    category = (dish.get("category") or "").lower()
    text = f"{name} {desc}"

    # Apply name/desc rules
    for pattern, tag in _NAME_RULES:
        if re.search(pattern, text, re.IGNORECASE):
            tags.add(tag)

    # Apply category rules
    for cat_key, tag in _CATEGORY_TO_TYPE.items():
        if cat_key in category:
            tags.add(tag)
            break

    # Price-based size inference (if no size tag yet)
    if not any(t.startswith("size:") for t in tags):
        price = dish.get("price") or 0
        if price > 0:
            # Very cheap = likely small/side
            if price < 200:
                tags.add("size:small")

    return sorted(tags)


# ---------------------------------------------------------------------------
# Query modifier mapping: user words → tag searches
# ---------------------------------------------------------------------------

MODIFIER_TO_TAGS: dict[str, list[str]] = {
    # Taste
    "острый": ["taste:spicy"], "острая": ["taste:spicy"], "острое": ["taste:spicy"],
    "сладкий": ["taste:sweet"], "сладкая": ["taste:sweet"], "сладкое": ["taste:sweet"],
    "кислый": ["taste:sour"],
    # Size
    "большой": ["size:large"], "большая": ["size:large"], "большое": ["size:large"],
    "маленький": ["size:small"], "маленькая": ["size:small"], "мини": ["size:small"],
    "двойной": ["size:large"], "двойная": ["size:large"],
    "семейный": ["size:large"], "семейная": ["size:large"],
    # Diet
    "веганский": ["diet:vegan"], "веганская": ["diet:vegan"],
    "вегетарианский": ["diet:vegetarian"],
    "безглютеновый": ["diet:gluten_free"], "безглютеновая": ["diet:gluten_free"],
    "диетический": ["diet:low_calorie"], "диетическая": ["diet:low_calorie"],
    "лёгкий": ["diet:low_calorie"], "легкий": ["diet:low_calorie"],
    "халяльный": ["diet:halal"],
    # Cooking
    "жареный": ["cook:fried"], "жареная": ["cook:fried"],
    "на гриле": ["cook:grilled"], "гриль": ["cook:grilled"],
    "запечённый": ["cook:baked"], "запеченный": ["cook:baked"],
    "копчёный": ["cook:smoked"], "копченый": ["cook:smoked"],
    # Occasion
    "детский": ["occasion:kids"], "детская": ["occasion:kids"], "детское": ["occasion:kids"],
}
