"""
Scenario detection and weight tuning.

Detects the user's current scenario from query text + time of day,
then returns adjusted ranking weights to emphasize relevant signals.
"""

import re
from datetime import datetime


# Scenario definitions with keyword patterns and weight overrides
SCENARIOS = {
    "quick_lunch": {
        "keywords": [
            "быстро", "быстрый обед", "перекус", "перекусить", "на бегу",
            "бизнес.?ланч", "бизнес ланч", "обед", "ланч",
        ],
        "time_range": (11, 15),  # 11:00 – 15:00
        "weights": {
            "distance": 0.25,      # closer matters more
            "service_fit": 0.15,   # speed matters
            "budget_fit": 0.15,
            "menu_coverage": 0.15,
            "restriction_safety": 0.10,
            "preference_match": 0.05,
            "context_fit": 0.05,
            "reliability": 0.05,
            "personal_affinity": 0.05,
        },
        "label": "Быстрый обед",
        "description": "Ближе, быстрее, в рамках бюджета",
    },
    "dinner": {
        "keywords": [
            "ужин", r"\bвечер\b", "вечером", "поужинать", "романтик",
            "посидеть", "на вечер",
        ],
        "time_range": (17, 23),
        "weights": {
            "distance": 0.10,
            "budget_fit": 0.10,
            "context_fit": 0.15,    # occasion matters more
            "menu_coverage": 0.15,
            "restriction_safety": 0.15,
            "preference_match": 0.15, # taste matters
            "reliability": 0.05,
            "service_fit": 0.05,
            "personal_affinity": 0.10, # familiarity for special evening
        },
        "label": "Ужин / вечер",
        "description": "Кухня, атмосфера и предпочтения важнее расстояния",
    },
    "meeting": {
        "keywords": [
            "встреч", "деловая", "деловой", "переговор", "клиент", "коллег",
            "партнёр", "бизнес", "рабочий",
        ],
        "time_range": None,  # any time
        "weights": {
            "distance": 0.10,
            "budget_fit": 0.10,
            "context_fit": 0.20,    # ambiance critical
            "menu_coverage": 0.10,
            "restriction_safety": 0.10,
            "preference_match": 0.05,
            "reliability": 0.20,    # must be reliable
            "service_fit": 0.10,
            "personal_affinity": 0.05,
        },
        "label": "Деловая встреча",
        "description": "Надёжность, атмосфера и сервис",
    },
    "family": {
        "keywords": [
            "с дет", "ребёнк", "ребенк", "семь", "семей",
            "детск", "дочк", "сын", "малыш",
        ],
        "time_range": None,
        "weights": {
            "distance": 0.15,
            "budget_fit": 0.15,
            "context_fit": 0.15,
            "menu_coverage": 0.10,
            "restriction_safety": 0.20,  # safety paramount
            "preference_match": 0.05,
            "reliability": 0.10,
            "service_fit": 0.05,
            "personal_affinity": 0.05,
        },
        "label": "С детьми / семейный",
        "description": "Безопасность, удобство, знакомые места",
    },
    "budget": {
        "keywords": [
            "дёшев", "дешев", "недорог", "бюджет", "эконом",
            "до 500", "до 300", "подешевле",
        ],
        "time_range": None,
        "weights": {
            "distance": 0.15,
            "budget_fit": 0.30,     # budget is king
            "context_fit": 0.05,
            "menu_coverage": 0.15,
            "restriction_safety": 0.10,
            "preference_match": 0.10,
            "reliability": 0.05,
            "service_fit": 0.05,
            "personal_affinity": 0.05,
        },
        "label": "Бюджетный",
        "description": "Максимум вкуса за минимум денег",
    },
    "celebration": {
        "keywords": [
            "день рождени", "юбилей", "праздник", "отметить", "банкет",
            "корпоратив",
        ],
        "time_range": None,
        "weights": {
            "distance": 0.10,
            "budget_fit": 0.10,
            "context_fit": 0.25,    # venue atmosphere critical
            "menu_coverage": 0.10,
            "restriction_safety": 0.10,
            "preference_match": 0.05,
            "reliability": 0.15,    # must be reliable for events
            "service_fit": 0.05,
            "personal_affinity": 0.10,
        },
        "label": "Праздник / событие",
        "description": "Банкетный зал, бронирование, атмосфера",
    },
    "date": {
        "keywords": [
            "свидани", "при свечах", "с женой", "с девушкой",
            "вдвоём", "вдвоем",
        ],
        "time_range": None,
        "weights": {
            "distance": 0.10,
            "budget_fit": 0.10,
            "context_fit": 0.25,    # romantic atmosphere is key
            "menu_coverage": 0.10,
            "restriction_safety": 0.10,
            "preference_match": 0.10,
            "reliability": 0.10,
            "service_fit": 0.05,
            "personal_affinity": 0.10,
        },
        "label": "Свидание",
        "description": "Романтика, винная карта, бронирование",
    },
}


# Abstract venue/context words that indicate the user is NOT searching for a specific dish
_ABSTRACT_WORDS = {
    "место", "места", "ресторан", "кафе", "бар", "столовая", "кофейня",
    "кухня", "кухни", "кухню", "завтрак", "обед", "ужин", "перекус",
    "атмосфер", "уютн", "красив", "новые", "веранда", "терраса",
    "рядом", "рядышком", "близко", "центр", "город",
    "доставка", "доставк", "навынос", "самовывоз",
    "посидеть", "отдохнуть", "отметить", "праздник", "свидание",
    # Intent words — user wants something, not naming a dish
    "хочу", "хочется", "поесть", "покушать", "перекусить",
    "куда", "сходить", "пойти", "найди", "подбери", "посоветуй",
    "нибудь", "вкусно", "вкусного", "нужно",
}

SPECIFIC_DISH_CONFIG = {
    "weights": {
        "distance": 0.10,
        "budget_fit": 0.10,
        "context_fit": 0.05,
        "menu_coverage": 0.35,     # dish match is king
        "restriction_safety": 0.15,
        "preference_match": 0.05,
        "reliability": 0.05,
        "service_fit": 0.10,
        "personal_affinity": 0.05,
    },
    "label": "Конкретное блюдо",
    "description": "Поиск по названию блюда — приоритет совпадению в меню",
}


def _is_dish_query(query: str) -> bool:
    """Detect if the query looks like a specific dish name (not a venue/context search)."""
    words = re.findall(r"[а-яёА-ЯЁa-zA-Z]+", query.lower())
    meaningful = [w for w in words if len(w) > 2]

    # Too long or too short — probably not a dish name
    if len(meaningful) < 1 or len(meaningful) > 4:
        return False

    # If any word is abstract (venue/context), it's not a dish query
    for w in meaningful:
        for abstract in _ABSTRACT_WORDS:
            if abstract in w or w in abstract:
                return False

    return True


def detect_scenario(query: str, current_hour: int | None = None) -> tuple[str | None, dict | None]:
    """
    Detect scenario from query text and time of day.

    Returns (scenario_name, scenario_config) or (None, None) if no match.
    Keyword match takes priority over time-of-day.
    """
    query_lower = query.lower()

    # 1. Match by keywords (strongest signal)
    for name, config in SCENARIOS.items():
        for kw in config["keywords"]:
            if re.search(kw, query_lower):
                return name, config

    # 2. Specific dish detection (short, concrete query with no abstract words)
    if _is_dish_query(query):
        return "specific_dish", SPECIFIC_DISH_CONFIG

    # 3. Fallback: match by time of day
    if current_hour is None:
        current_hour = datetime.now().hour

    for name, config in SCENARIOS.items():
        time_range = config.get("time_range")
        if time_range:
            start, end = time_range
            if start <= current_hour <= end:
                return name, config

    return None, None


def get_scenario_weights(query: str, current_hour: int | None = None) -> tuple[dict[str, float] | None, str | None]:
    """
    Get adjusted ranking weights for the detected scenario.

    Returns (weights_dict, scenario_label) or (None, None) for default behavior.
    """
    name, config = detect_scenario(query, current_hour)
    if config is None:
        return None, None
    return config["weights"], config["label"]
