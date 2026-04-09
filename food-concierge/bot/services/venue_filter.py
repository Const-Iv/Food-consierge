import json
import math
import re

DOG_KEYWORDS = ["с собакой", "с питомцем", "с псом", "собака", "пёс", "пес", "собак"]

# Words to skip when extracting search keywords
_STOP_WORDS = {
    # Intent
    "привет", "здравствуйте", "добрый",
    "хочу", "хочется", "дай", "покажи", "подбери", "что", "нибудь",
    "съесть", "заказать", "купить", "взять", "какой", "хороший", "большой", "мне",
    "рядом", "сейчас", "сегодня", "недорого", "вкусно", "вкусное", "вкусный",
    "найди", "посоветуй", "куда", "сходить", "пойти", "поесть", "поест", "покушать",
    # Prepositions
    "на", "в", "за", "с", "без", "и", "или", "не", "но", "по", "из",
    "для", "до", "от", "при", "под", "над",
    # Context/occasion (parsed separately, not dish keywords)
    "женой", "мужем", "девушкой", "парнем", "другом", "друзьями",
    "детьми", "ребёнком", "ребенком", "семьёй", "семьей", "коллегами",
    "свечах", "свечи", "двоих", "троих", "четверых", "вдвоём", "вдвоем",
    "человек", "персон", "гостей", "компанией", "компании",
    "романтический", "романтическ", "деловой", "деловая",
    "тихом", "тихое", "уютном", "уютное", "красивом",
    "центре", "месте", "место", "атмосфер",
}


def detect_dog_request(query: str) -> bool:
    q = query.lower()
    return any(kw in q for kw in DOG_KEYWORDS)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def filter_venues_by_radius(
    venues: list[dict], user_lat: float, user_lon: float, radius_km: float
) -> list[dict]:
    result = []
    for v in venues:
        if v.get("lat") is None or v.get("lon") is None:
            continue
        dist = haversine_km(user_lat, user_lon, v["lat"], v["lon"])
        if dist <= radius_km:
            result.append({**v, "distance_km": round(dist, 2)})
    return sorted(result, key=lambda x: x["distance_km"])


def extract_keywords(query: str) -> list[str]:
    """Extract meaningful search keywords from user query."""
    words = re.findall(r"[а-яёА-ЯЁa-zA-Z]+", query.lower())
    # For short queries (1-3 meaningful words), keep 2-letter words too
    meaningful = [w for w in words if w not in _STOP_WORDS]
    min_len = 2 if len(meaningful) <= 3 else 3
    return [w for w in meaningful if len(w) >= min_len]


def extract_modifier_tags(query: str) -> list[str]:
    """Extract attribute tags from query modifiers (e.g. 'острая' → ['taste:spicy'])."""
    from bot.services.dish_tagger import MODIFIER_TO_TAGS
    tags: list[str] = []
    q = query.lower()
    # Check multi-word modifiers first
    for modifier, tag_list in MODIFIER_TO_TAGS.items():
        if modifier in q:
            tags.extend(tag_list)
    return list(set(tags))


def _score_dish(dish: dict, keywords: list[str], budget_max: int, query_phrase: str = "", modifier_tags: list[str] | None = None) -> float:
    name = (dish.get("name") or "").lower()
    desc = (dish.get("description") or "").lower()
    category = (dish.get("category") or "").lower()
    price = dish.get("price") or 0

    score = 0.0
    name_hits = 0
    name_words = [w for w in name.split() if len(w) >= 3]
    for kw in keywords:
        if kw in name:
            score += 3.0       # совпадение в названии — самый сильный сигнал
            name_hits += 1
        elif any(w in kw for w in name_words if len(w) >= 4):
            score += 2.5       # стем-матч: "шашлык" в "шашлыков"
            name_hits += 1
        elif kw in category:
            score += 2.0       # совпадение в категории — "бургер" в категории "Бургеры"
        elif kw in desc:
            score += 1.0       # совпадение в описании

    # Bonus: all keywords matched in dish name = exact dish match
    if len(keywords) > 1 and name_hits == len(keywords):
        score += 3.0  # "манго шейк" → "Манговый шейк" gets +3 bonus

    # Phrase bonus: full query phrase found in dish name (e.g. "фо бо" in "Фо Бо с говядиной")
    if query_phrase and len(query_phrase) >= 3 and query_phrase in name:
        score += 5.0  # very strong signal for exact phrase match

    # Attribute tag matching: "острая пицца" → check if dish has taste:spicy tag
    if modifier_tags and score > 0:
        from bot.services.dish_tagger import tag_dish
        dish_tags = tag_dish(dish)
        matched_tags = sum(1 for t in modifier_tags if t in dish_tags)
        if matched_tags:
            score += 2.0 * matched_tags  # +2 per matched attribute tag

    if budget_max and price > budget_max:
        score -= 1.0  # soft penalty, не жёсткий блок

    return score


def search_dishes(
    venues: list[dict],
    query: str,
    budget_max: int = 9999,
    top_per_venue: int = 6,
    affinity_map: dict[int, float] | None = None,
) -> list[dict]:
    """
    RAG retrieval: for each venue find dishes matching query keywords.
    Returns venues enriched with 'matched_dishes' and 'relevance_score',
    sorted by relevance desc then distance asc.
    affinity_map: {venue_id: affinity_score} — boost/penalize venues based on user history.
    """
    keywords = extract_keywords(query)

    result = []
    for v in venues:
        try:
            dishes = json.loads(v.get("dishes_json") or "[]")
        except Exception:
            dishes = []

        if keywords:
            phrase = query.lower().strip()
            scored = sorted(
                ((d, _score_dish(d, keywords, budget_max, query_phrase=phrase)) for d in dishes),
                key=lambda x: -x[1],
            )
            matched = [d for d, s in scored if s > 0][:top_per_venue]
            relevance = sum(s for _, s in scored[:top_per_venue] if s > 0)
        else:
            # No keywords — show cheapest food items as sample
            food = [d for d in dishes if 100 < (d.get("price") or 0) < budget_max]
            matched = sorted(food, key=lambda d: d.get("price") or 0)[:top_per_venue]
            relevance = 0.0

        affinity_boost = 0.0
        if affinity_map and v.get("id"):
            affinity_boost = affinity_map.get(v["id"], 0.0)

        result.append({**v, "matched_dishes": matched, "relevance_score": relevance + affinity_boost})

    return sorted(result, key=lambda x: (-x["relevance_score"], x.get("distance_km", 0)))


def is_venue_valid(venue: dict) -> bool:
    """Check if venue has minimum data quality for recommendation."""
    try:
        dishes = json.loads(venue.get("dishes_json") or "[]")
    except Exception:
        dishes = []
    has_dishes = len(dishes) >= 2
    has_cta = bool(venue.get("url_2gis") or venue.get("maps_url") or venue.get("url_yandex"))
    has_address = bool(venue.get("address"))
    return has_dishes and has_cta and has_address


def two_stage_filter(
    venues: list[dict],
    user_lat: float,
    user_lon: float,
    primary_km: float = 2.0,
    extended_km: float = 5.0,
    min_valid: int = 3,
) -> list[dict]:
    """Two-stage radius: primary zone first, extend if not enough valid venues."""
    primary = filter_venues_by_radius(venues, user_lat, user_lon, primary_km)
    valid_primary = [v for v in primary if is_venue_valid(v)]
    if len(valid_primary) >= min_valid:
        return primary
    extended = filter_venues_by_radius(venues, user_lat, user_lon, extended_km)
    return extended


def format_venues_for_prompt(venues: list[dict]) -> str:
    """Format venues with RAG-selected dishes for Claude context."""
    lines = []
    for v in venues:
        lines.append(f"\n{v['name']} ({v.get('distance_km', '?')} км)")
        lines.append(f"  Адрес: {v.get('address', '—')}")
        lines.append(f"  Средний чек: ~{v.get('avg_check', '?')}р")

        # Ratings
        rating_parts = []
        if v.get("rating_2gis"):
            rating_parts.append(f"2ГИС {v['rating_2gis']}")
        if v.get("rating_yandex"):
            rating_parts.append(f"Яндекс {v['rating_yandex']}")
        if rating_parts:
            lines.append(f"  Рейтинг: ⭐ {' · '.join(rating_parts)}")

        if v.get("review_snippet"):
            lines.append(f"  Хвалят за: {v['review_snippet']}")

        # Links
        link_parts = []
        if v.get("url_2gis"):
            link_parts.append(f"2ГИС: {v['url_2gis']}")
        elif v.get("maps_url"):
            link_parts.append(f"Карты: {v['maps_url']}")
        if v.get("url_yandex"):
            link_parts.append(f"Яндекс: {v['url_yandex']}")
        if link_parts:
            lines.append(f"  Ссылки: {' | '.join(link_parts)}")

        dishes = v.get("matched_dishes") or []
        if dishes:
            lines.append("  Релевантные блюда:")
            for d in dishes:
                line = f"    • {d['name']} — {d.get('price', '?')}р"
                kbzhu = []
                if d.get("kcal"):      kbzhu.append(f"{d['kcal']} ккал")
                if d.get("protein_g"): kbzhu.append(f"Б{d['protein_g']}г")
                if d.get("fat_g"):     kbzhu.append(f"Ж{d['fat_g']}г")
                if d.get("carbs_g"):   kbzhu.append(f"У{d['carbs_g']}г")
                if kbzhu:
                    line += f" ({', '.join(kbzhu)})"
                if d.get("allergens"):
                    line += f" [аллергены: {', '.join(d['allergens'])}]"
                lines.append(line)
        else:
            lines.append("  (блюда по запросу не найдены — порекомендуй исходя из кухни заведения)")

    return "\n".join(lines)
