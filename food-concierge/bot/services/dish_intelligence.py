"""
Deterministic dish intelligence and strict query intent parsing.

This module keeps the core selection logic in hard-coded rules:
- normalize dish signals during ingest/storage
- parse user query into a strict QueryIntent
- score dishes against the intent without AI
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field


_STOP_WORDS = {
    "хочу", "хочется", "дай", "покажи", "найди", "подбери", "что", "нибудь",
    "поесть", "съесть", "заказать", "купить", "взять", "можно", "какой",
    "рядом", "сейчас", "сегодня", "быстро", "вкусно", "в", "на", "с",
    "без", "и", "или", "не", "но", "по", "из", "для", "до", "от",
    "при", "под", "над", "около", "мне", "могу", "надо", "хороший",
}

_ITEM_TYPE_RULES: dict[str, list[str]] = {
    "drink": [
        "напит", "эспрессо", "американо", "капучино", "латте", "раф",
        "флэт уайт", "чай", "кофе", "матча", "какао", "лимонад", "морс",
        "сок", "смузи", "вода", "вино", "пиво", "сидр", "коктейл",
        "берн", "кола",
    ],
    "dessert": [
        "десерт", "торт", "чизкейк", "пирож", "морожен", "медовик",
        "тирамису", "эклер", "брауни", "печенье", "пончик", "сорбет",
        "моти", "вафл", "блин", "сырник",
    ],
    "side": [
        "гарнир", "фри", "картофель", "рис", "соус", "хлеб", "лаваш",
        "наггетс", "добавка", "снеки", "закуска к пиву",
    ],
}

_COURSE_TAG_RULES: dict[str, list[str]] = {
    "soup": ["суп", "том ям", "рамэн", "рамен", "бульон", "уха"],
    "salad": ["салат", "цезарь", "оливье", "винегрет"],
    "main": [
        "горяч", "основн", "стейк", "шашлык", "котлет", "курица", "говядина",
        "плов", "жаркое", "шницель", "бифштекс", "лазанья", "хинкали",
        "хачапури", "гриль", "карри",
    ],
    "bowl": ["боул", "поке", "poke"],
    "pizza": ["пицца", "pizza"],
    "burger": ["бургер", "чизбургер", "гамбургер"],
    "pasta": ["паста", "спагетти", "карбонара", "фетучини", "пенне"],
    "coffee": ["кофе", "эспрессо", "американо", "капучино", "латте", "раф"],
    "tea": ["чай", "улун", "сенча", "матча"],
    "dessert": _ITEM_TYPE_RULES["dessert"],
}

_QUERY_COURSE_RULES = {
    "burger": ["бургер", "чизбургер", "гамбургер"],
    "pizza": ["пицца", "pizza"],
    "pasta": ["паста", "спагетти", "карбонара", "фетучини"],
    "soup": ["суп", "том ям", "рамэн", "рамен"],
    "salad": ["салат"],
    "bowl": ["боул", "поке", "poke"],
    "coffee": ["кофе", "эспрессо", "капучино", "латте", "раф"],
    "tea": ["чай", "матча"],
    "dessert": ["десерт", "сладк", "чизкейк", "торт", "морожен", "сорбет"],
    "sushi": ["суши", "ролл", "роллы", "сашими"],
}

_MEAL_QUERY_RULES: dict[str, list[str]] = {
    "breakfast": ["завтрак", "завтраком", "утром"],
    "lunch": ["обед", "ланч", "бизнес-ланч", "бизнес ланч"],
    "dinner": ["ужин", "вечером", "на вечер"],
    "snack": ["перекус", "закуска", "что-нибудь", "что нибудь"],
}

_MEAL_BY_COURSE: dict[str, list[str]] = {
    "soup": ["lunch", "dinner"],
    "salad": ["lunch", "dinner"],
    "main": ["lunch", "dinner"],
    "bowl": ["lunch", "dinner"],
    "pizza": ["lunch", "dinner"],
    "burger": ["lunch", "dinner"],
    "pasta": ["lunch", "dinner"],
    "coffee": ["breakfast", "snack"],
    "tea": ["breakfast", "snack"],
    "dessert": ["snack"],
}

_DIETARY_QUERY_RULES: dict[str, list[str]] = {
    "vegan": ["веган", "vegan", "растительн", "plant based", "plant-based", "постн"],
    "vegetarian": ["вегетариан", "vegetarian", "без мяса", "не ем мясо"],
    "dairy_free": ["без молоч", "без лакт", "dairy free", "lactose free"],
    "egg_free": ["без яиц", "без яйца", "egg free"],
    "fish_free": ["без рыбы", "без морепродукт", "fish free", "seafood free"],
    "gluten_free": ["без глют", "gluten free", "без муки"],
}

_POSITIVE_DIETARY_HINTS: dict[str, list[str]] = {
    "vegan": ["веган", "vegan", "постн", "растительн", "plant based", "plant-based"],
    "vegetarian": ["вегетариан", "vegetarian"],
    "dairy_free": ["без молоч", "без лакт", "dairy free", "lactose free", "сорбет"],
    "egg_free": ["без яиц", "egg free"],
    "fish_free": ["без рыбы", "без морепродукт", "fish free"],
    "gluten_free": ["без глют", "gluten free", "без муки"],
}

_NEGATIVE_DIETARY_HINTS: dict[str, list[str]] = {
    "vegan": [
        "мяс", "куриц", "говяд", "свин", "бекон", "ветчин", "рыб", "лосось",
        "тунц", "кревет", "мид", "сыр", "сливк", "молок", "йогурт",
        "маскарпоне", "яйц", "мёд", "honey",
    ],
    "vegetarian": [
        "мяс", "куриц", "говяд", "свин", "бекон", "ветчин", "рыб", "лосось",
        "тунц", "кревет", "мид",
    ],
    "dairy_free": ["сыр", "сливк", "молок", "йогурт", "творог", "сметан", "cheese", "milk"],
    "egg_free": ["яйц", "омлет", "майонез", "eggs", "egg"],
    "fish_free": ["рыб", "лосось", "тунц", "кревет", "мид", "seafood", "fish", "shrimp"],
    "gluten_free": ["мук", "пшен", "хлеб", "лаваш", "булк", "wheat", "gluten"],
}

_PLANT_FORWARD_HINTS = [
    "овощ", "гриб", "тофу", "хумус", "авокадо", "фалафель", "нут",
    "чечев", "фасол", "тыкв", "брокколи", "батат", "шпинат", "салат",
    "боул", "поке", "рис с овощ", "овсян", "гречк",
]


@dataclass
class QueryIntent:
    original_query: str
    dietary_flags: list[str] = field(default_factory=list)
    meal_slots: list[str] = field(default_factory=list)
    allowed_item_types: list[str] = field(default_factory=lambda: ["food"])
    course_tags: list[str] = field(default_factory=list)
    query_terms: list[str] = field(default_factory=list)
    explicit_drink: bool = False
    explicit_dessert: bool = False

    def as_dict(self) -> dict:
        return {
            "original_query": self.original_query,
            "dietary_flags": self.dietary_flags,
            "meal_slots": self.meal_slots,
            "allowed_item_types": self.allowed_item_types,
            "course_tags": self.course_tags,
            "query_terms": self.query_terms,
            "explicit_drink": self.explicit_drink,
            "explicit_dessert": self.explicit_dessert,
        }


@dataclass
class ExactSearchResult:
    scored_venues: list
    intent: QueryIntent
    search_stage: str
    exact_match_count: int


def _norm_text(*parts: object) -> str:
    text_parts: list[str] = []
    for part in parts:
        if part is None:
            continue
        if isinstance(part, list):
            text_parts.extend(str(item) for item in part if item is not None)
        else:
            text_parts.append(str(part))
    return " ".join(text_parts).lower()


def _load_str_list(raw: object) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(item) for item in raw if item is not None]
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(item) for item in parsed if item is not None]
        except Exception:
            return [raw]
    return [str(raw)]


def _contains_any(text: str, patterns: list[str]) -> bool:
    return any(pattern in text for pattern in patterns)


def _extract_terms(query: str) -> list[str]:
    words = re.findall(r"[а-яёa-z0-9-]+", query.lower())
    return [word for word in words if len(word) > 2 and word not in _STOP_WORDS]


def _infer_item_type(text: str) -> str:
    for item_type in ("drink", "dessert", "side"):
        if _contains_any(text, _ITEM_TYPE_RULES[item_type]):
            return item_type
    return "food"


def _infer_course_tags(text: str) -> list[str]:
    tags: list[str] = []
    for tag, patterns in _COURSE_TAG_RULES.items():
        if _contains_any(text, patterns):
            tags.append(tag)
    if not tags and _contains_any(text, _ITEM_TYPE_RULES["dessert"]):
        tags.append("dessert")
    return tags


def _infer_meal_slots(course_tags: list[str], text: str) -> list[str]:
    slots: list[str] = []
    for slot, patterns in _MEAL_QUERY_RULES.items():
        if _contains_any(text, patterns):
            slots.append(slot)
    for tag in course_tags:
        for slot in _MEAL_BY_COURSE.get(tag, []):
            if slot not in slots:
                slots.append(slot)
    item_type = _infer_item_type(text)
    if item_type in {"drink", "dessert", "side"} and "snack" not in slots:
        slots.append("snack")
    return slots


def _infer_dietary_flags(text: str, allergens: list[str]) -> list[str]:
    flags: list[str] = []
    allergens_text = _norm_text(allergens)
    combined_text = _norm_text(text, allergens_text)

    for flag, patterns in _POSITIVE_DIETARY_HINTS.items():
        if _contains_any(combined_text, patterns):
            flags.append(flag)

    if "vegan" in flags and "vegetarian" not in flags:
        flags.append("vegetarian")

    has_animal_hint = _contains_any(combined_text, _NEGATIVE_DIETARY_HINTS["vegan"])
    has_plant_hint = _contains_any(combined_text, _PLANT_FORWARD_HINTS)
    if has_plant_hint and not has_animal_hint and "vegan" not in flags:
        flags.append("vegan")
        if "vegetarian" not in flags:
            flags.append("vegetarian")

    if "dairy_free" not in flags and not _contains_any(combined_text, _NEGATIVE_DIETARY_HINTS["dairy_free"]):
        if "vegan" in flags or "сорбет" in combined_text:
            flags.append("dairy_free")

    if "egg_free" not in flags and not _contains_any(combined_text, _NEGATIVE_DIETARY_HINTS["egg_free"]):
        if "vegan" in flags:
            flags.append("egg_free")

    if "fish_free" not in flags and not _contains_any(combined_text, _NEGATIVE_DIETARY_HINTS["fish_free"]):
        if "vegan" in flags or "vegetarian" in flags:
            flags.append("fish_free")

    return flags


def classify_dish_signals(dish: dict) -> dict:
    """Build deterministic normalized dish signals."""
    tags = _load_str_list(dish.get("tags"))
    page_tags = _load_str_list(dish.get("page_tags"))
    source_groups = _load_str_list(dish.get("source_groups"))
    allergens = _load_str_list(dish.get("allergens"))

    combined_text = _norm_text(
        dish.get("name"),
        dish.get("category"),
        dish.get("description"),
        tags,
        page_tags,
        source_groups,
    )

    item_type = _infer_item_type(combined_text)
    course_tags = _infer_course_tags(combined_text)
    meal_slots = _infer_meal_slots(course_tags, combined_text)
    dietary_flags = _infer_dietary_flags(combined_text, allergens)

    normalized_source_groups = []
    for raw in _load_str_list(dish.get("category")) + tags + page_tags + source_groups:
        value = str(raw).strip().lower()
        if value and value not in normalized_source_groups:
            normalized_source_groups.append(value)

    confidence = 0.55
    if item_type != "food":
        confidence += 0.15
    if course_tags:
        confidence += 0.1
    if dietary_flags:
        confidence += 0.1
    if normalized_source_groups:
        confidence += 0.05

    return {
        "item_type": item_type,
        "meal_slots": meal_slots,
        "dietary_flags": dietary_flags,
        "course_tags": course_tags,
        "source_groups": normalized_source_groups,
        "confidence": round(min(confidence, 0.99), 2),
    }


def ensure_dish_signals(dish: dict) -> dict:
    """Return a copy of dish with normalized signals attached."""
    enriched = dict(dish)
    raw_signals = enriched.get("signals")
    if isinstance(raw_signals, str):
        try:
            raw_signals = json.loads(raw_signals)
        except Exception:
            raw_signals = None
    if not isinstance(raw_signals, dict):
        raw_signals = classify_dish_signals(enriched)
    enriched["signals"] = raw_signals
    return enriched


def normalize_dishes_for_storage(dishes: list[dict]) -> list[dict]:
    """Attach deterministic signals to every stored dish payload."""
    return [ensure_dish_signals(dish) for dish in dishes]


def parse_query_intent(query: str) -> QueryIntent:
    """Parse user query into a strict deterministic query intent."""
    query_lower = (query or "").lower()
    course_tags: list[str] = []
    for tag, patterns in _QUERY_COURSE_RULES.items():
        if _contains_any(query_lower, patterns):
            course_tags.append(tag)

    meal_slots = [slot for slot, patterns in _MEAL_QUERY_RULES.items() if _contains_any(query_lower, patterns)]
    dietary_flags = [flag for flag, patterns in _DIETARY_QUERY_RULES.items() if _contains_any(query_lower, patterns)]

    explicit_drink = any(tag in {"coffee", "tea"} for tag in course_tags) or _contains_any(query_lower, _ITEM_TYPE_RULES["drink"])
    explicit_dessert = "dessert" in course_tags or _contains_any(query_lower, _ITEM_TYPE_RULES["dessert"])

    if explicit_drink:
        allowed_item_types = ["drink"]
    elif explicit_dessert:
        allowed_item_types = ["dessert"]
    else:
        allowed_item_types = ["food"]

    return QueryIntent(
        original_query=query,
        dietary_flags=dietary_flags,
        meal_slots=meal_slots,
        allowed_item_types=allowed_item_types,
        course_tags=course_tags,
        query_terms=_extract_terms(query_lower),
        explicit_drink=explicit_drink,
        explicit_dessert=explicit_dessert,
    )


def query_intent_to_restrictions(intent: QueryIntent) -> list[str]:
    """Map query intent dietary flags to existing runtime restriction labels."""
    mapping = {
        "vegan": "vegan",
        "vegetarian": "vegetarian",
        "dairy_free": "no_dairy",
        "egg_free": "no_eggs",
        "fish_free": "no_seafood",
        "gluten_free": "no_gluten",
    }
    restrictions: list[str] = []
    for flag in intent.dietary_flags:
        mapped = mapping.get(flag)
        if mapped and mapped not in restrictions:
            restrictions.append(mapped)
    return restrictions


def merge_restrictions(base_restrictions: list[str], intent: QueryIntent) -> list[str]:
    merged: list[str] = []
    for restriction in base_restrictions + query_intent_to_restrictions(intent):
        if restriction not in merged:
            merged.append(restriction)
    return merged


def _dish_text(dish: dict) -> str:
    return _norm_text(
        dish.get("name"),
        dish.get("category"),
        dish.get("description"),
        _load_str_list(dish.get("tags")),
        _load_str_list(dish.get("allergens")),
        _load_str_list(dish.get("source_groups")),
    )


def _dish_satisfies_flag(dish: dict, flag: str) -> bool:
    enriched = ensure_dish_signals(dish)
    signals = enriched["signals"]
    if flag in signals.get("dietary_flags", []):
        return True

    text = _dish_text(enriched)
    if flag == "vegan":
        return (
            not _contains_any(text, _NEGATIVE_DIETARY_HINTS["vegan"])
            and _contains_any(text, _PLANT_FORWARD_HINTS)
        )
    if flag == "vegetarian":
        return not _contains_any(text, _NEGATIVE_DIETARY_HINTS["vegetarian"])
    return not _contains_any(text, _NEGATIVE_DIETARY_HINTS.get(flag, []))


def _keyword_match_score(dish_text: str, terms: list[str]) -> float:
    if not terms:
        return 0.0
    matched = sum(1 for term in terms if term in dish_text)
    return min(matched / max(len(terms), 1), 1.0)


def score_dish_against_intent(
    dish: dict,
    intent: QueryIntent,
    budget_max: int | None = None,
) -> tuple[float, list[str]]:
    """Return (match_strength, human-readable reasons)."""
    enriched = ensure_dish_signals(dish)
    signals = enriched["signals"]
    item_type = signals.get("item_type", "food")
    dish_text = _dish_text(enriched)
    reasons: list[str] = []
    score = 0.0

    if intent.allowed_item_types and item_type not in intent.allowed_item_types:
        return 0.0, []

    for flag in intent.dietary_flags:
        if not _dish_satisfies_flag(enriched, flag):
            return 0.0, []
        reasons.append(flag)
        score += 0.25

    course_overlap = [tag for tag in intent.course_tags if tag in signals.get("course_tags", [])]
    if intent.course_tags:
        if course_overlap:
            reasons.extend(course_overlap)
            score += 0.45 + 0.1 * min(len(course_overlap), 2)
        else:
            keyword_score = _keyword_match_score(dish_text, intent.query_terms)
            if keyword_score <= 0:
                return 0.0, []
            score += 0.3 * keyword_score
            reasons.append("query")
    else:
        if item_type == "food":
            score += 0.25
            reasons.append("food")
        elif item_type in {"drink", "dessert"} and intent.allowed_item_types == [item_type]:
            score += 0.3
            reasons.append(item_type)

    if intent.meal_slots:
        meal_overlap = [slot for slot in intent.meal_slots if slot in signals.get("meal_slots", [])]
        if meal_overlap:
            reasons.extend(meal_overlap)
            score += 0.2
        elif item_type == "food" and not intent.course_tags:
            score += 0.05

    keyword_score = _keyword_match_score(dish_text, intent.query_terms)
    if keyword_score > 0:
        score += 0.15 * keyword_score
        if "query" not in reasons:
            reasons.append("query")

    price = dish.get("price") or 0
    if budget_max and price and price > budget_max:
        score -= 0.1

    score = max(score, 0.0)
    threshold = 0.5 if intent.course_tags or intent.dietary_flags else 0.35
    if not intent.course_tags and not intent.dietary_flags and not intent.meal_slots:
        threshold = 0.2
    if score < threshold:
        return 0.0, []

    return round(min(score, 1.0), 4), reasons[:4]


def match_dishes_for_intent(
    dishes: list[dict],
    intent: QueryIntent,
    budget_max: int | None = None,
    top_n: int = 6,
) -> list[dict]:
    """Return strict deterministic dish matches annotated with reasons and strength."""
    matched: list[dict] = []
    for dish in dishes:
        enriched = ensure_dish_signals(dish)
        strength, reasons = score_dish_against_intent(enriched, intent, budget_max)
        if strength <= 0:
            continue
        enriched["match_strength"] = strength
        enriched["match_reasons"] = reasons
        matched.append(enriched)

    matched.sort(
        key=lambda dish: (
            -(dish.get("match_strength") or 0.0),
            -(dish.get("price") or 0),
            dish.get("name") or "",
        )
    )
    return matched[:top_n]


def collect_exact_match_candidates(
    venues: list[dict],
    user_lat: float,
    user_lon: float,
    user: dict,
    query: str,
    context_flags: dict | None = None,
    affinities: dict[int, dict] | None = None,
    weights: dict | None = None,
    budget_max_override: int | None = None,
    near_km: float = 2.0,
    extended_km: float = 5.0,
    target_count: int = 3,
) -> ExactSearchResult:
    """Collect only exact-match venues across nearby -> extended -> broader pools."""
    from bot.services.ranking import rank_venues
    from bot.services.venue_filter import haversine_km

    intent = parse_query_intent(query)

    nearby: list[dict] = []
    extended: list[dict] = []
    broader: list[dict] = []
    for venue in venues:
        lat = venue.get("lat")
        lon = venue.get("lon")
        if lat is None or lon is None:
            broader.append(venue)
            continue
        distance = haversine_km(user_lat, user_lon, lat, lon)
        if distance <= near_km:
            nearby.append(venue)
        elif distance <= extended_km:
            extended.append(venue)
        else:
            broader.append(venue)

    collected = []
    seen_ids: set[int] = set()
    search_stage = "empty_exact"

    for stage_name, pool in (
        ("nearby", nearby),
        ("extended", extended),
        ("broader_pool", broader),
    ):
        if not pool:
            continue
        ranked = rank_venues(
            venues=pool,
            user_lat=user_lat,
            user_lon=user_lon,
            user=user,
            query=query,
            context_flags=context_flags,
            affinities=affinities,
            weights=weights,
            budget_max_override=budget_max_override,
            query_intent=intent,
        )
        stage_matches = [sv for sv in ranked if sv.matched_dishes and sv.rejection_reason != "no_exact_match"]
        for sv in stage_matches:
            venue_id = sv.venue.get("id")
            if venue_id in seen_ids:
                continue
            sv.search_stage = stage_name
            collected.append(sv)
            if venue_id is not None:
                seen_ids.add(venue_id)
        if stage_matches:
            search_stage = stage_name
        if len(collected) >= target_count:
            break

    collected.sort(
        key=lambda sv: (
            -(sv.top_match_strength or 0.0),
            -len(sv.matched_dishes),
            -sv.total_score,
            sv.distance_km,
        )
    )

    return ExactSearchResult(
        scored_venues=collected,
        intent=intent,
        search_stage=search_stage,
        exact_match_count=len(collected),
    )
