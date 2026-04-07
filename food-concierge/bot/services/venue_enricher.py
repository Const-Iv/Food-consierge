"""
Venue enricher — loads reviews, events, features, weather for richer prompt context.

Two-level context system:
- Level 1: Batch wiki profiles + features (cheap, always in prompt)
- Level 2: On-demand topic-specific reviews (only when query matches specific topic)

Batch-oriented: all venue enrichment in minimal DB queries.
"""
import json
import logging
import time

import aiosqlite
import config

logger = logging.getLogger(__name__)

_weather_cache: dict = {"data": None, "ts": 0}
WEATHER_TTL = 300  # 5 minutes


# ---------------------------------------------------------------------------
# Feature name -> human-readable label mapping
# ---------------------------------------------------------------------------

_FEATURE_LABELS: dict[str, str] = {
    "parking": "Парковка",
    "wifi": "Wi-Fi",
    "kids_room": "Детская комната",
    "kids_menu": "Детское меню",
    "terrace": "Терраса",
    "live_music": "Живая музыка",
    "karaoke": "Караоке",
    "hookah": "Кальян",
    "delivery": "Доставка",
    "takeaway": "Навынос",
    "reservation": "Бронирование",
    "banquet_hall": "Банкетный зал",
    "business_lunch": "Бизнес-ланч",
    "breakfast": "Завтраки",
    "vip_room": "VIP-зал",
    "dance_floor": "Танцпол",
    "tv_screens": "ТВ-экраны",
    "wheelchair_access": "Доступная среда",
    "pet_friendly": "С животными",
    "panoramic_view": "Панорамный вид",
    "wine_list": "Винная карта",
    "english_menu": "English menu",
}

_PROMPT_FEATURES = {
    "wifi", "kids_room", "kids_menu", "terrace", "live_music", "karaoke",
    "hookah", "delivery", "takeaway", "reservation", "banquet_hall",
    "business_lunch", "breakfast", "vip_room", "dance_floor",
    "wheelchair_access", "pet_friendly", "panoramic_view", "wine_list",
    "parking",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _query(sql: str, params: tuple = ()) -> list[dict]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(sql, params) as cur:
            return [dict(r) for r in await cur.fetchall()]


def get_venue_features(tags_json_str: str | None) -> list[str]:
    """Parse tags_json and return human-readable feature list."""
    if not tags_json_str:
        return []
    try:
        tags_data = json.loads(tags_json_str)
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(tags_data, dict):
        return []
    features = tags_data.get("features", {})
    if not isinstance(features, dict):
        return []
    return [
        _FEATURE_LABELS.get(key, key)
        for key, value in features.items()
        if value and key in _PROMPT_FEATURES
    ]


def get_business_lunch_info(tags_json_str: str | None) -> str | None:
    """Extract business lunch info from tags_json."""
    if not tags_json_str:
        return None
    try:
        tags_data = json.loads(tags_json_str)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(tags_data, dict):
        return None
    bl = tags_data.get("business_lunch", {})
    if not isinstance(bl, dict) or not bl.get("has_lunch"):
        return None
    parts = ["Бизнес-ланч"]
    time_from = bl.get("time_from", "")
    time_to = bl.get("time_to", "")
    if time_from and time_to:
        parts.append(f"{time_from}-{time_to}")
    price = bl.get("price")
    if price:
        parts.append(f"({price}р)")
    return " ".join(parts)


def get_venue_seasonal(tags_json_str: str | None) -> list[str]:
    """Extract seasonal menu items from tags_json."""
    if not tags_json_str:
        return []
    try:
        tags_data = json.loads(tags_json_str)
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(tags_data, dict):
        return []
    seasonal = tags_data.get("seasonal", [])
    if not isinstance(seasonal, list):
        return []
    result = []
    for item in seasonal:
        if isinstance(item, dict):
            type_name = item.get("type_name", "")
            text = item.get("text", "")
            if type_name and text:
                result.append(f"{type_name.capitalize()} меню: {text}")
            elif text:
                result.append(text)
    return result


# ---------------------------------------------------------------------------
# Level 1: Wiki profiles (batch)
# ---------------------------------------------------------------------------

async def get_wiki_profiles_batch(venue_ids: list[int]) -> dict[int, str]:
    if not venue_ids:
        return {}
    ph = ",".join(["?"] * len(venue_ids))
    try:
        rows = await _query(
            f"SELECT venue_id, prompt_text FROM venue_wiki WHERE venue_id IN ({ph})",
            tuple(venue_ids)
        )
        return {r["venue_id"]: r["prompt_text"] for r in rows if r.get("prompt_text")}
    except Exception:
        return {}  # Table may not have data yet


async def get_wiki_meta_batch(venue_ids: list[int]) -> dict[int, dict]:
    """Get wiki metadata for ranking: trend, review counts, avg sentiment.

    Returns {venue_id: {"trend": str, "review_count": int}}
    """
    if not venue_ids:
        return {}
    ph = ",".join(["?"] * len(venue_ids))
    try:
        rows = await _query(
            f"""SELECT venue_id, summary, review_count, avg_sentiment
                FROM venue_wiki WHERE venue_id IN ({ph})""",
            tuple(venue_ids)
        )
        result = {}
        for r in rows:
            # summary field contains trend text like "улучшается (4.6 → 5.0)" or "стабильно 4.5" or "ухудшается..."
            summary = r.get("summary") or ""
            if "улучшается" in summary:
                trend = "improving"
            elif "ухудшается" in summary:
                trend = "declining"
            else:
                trend = "stable"
            result[r["venue_id"]] = {
                "trend": trend,
                "review_count": r.get("review_count") or 0,
            }
        return result
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# Level 2: Topic-specific review search
# ---------------------------------------------------------------------------

TOPIC_KEYWORDS = {
    "kids": ["дет", "ребен", "ребён", "малыш", "игр", "аниматор"],
    "terrace": ["террас", "веранд", "улиц", "на воздух", "летн"],
    "service": ["обслуж", "официант", "персонал", "ждать", "быстр"],
    "atmosphere": ["атмосфер", "интерьер", "уют", "обстановк"],
    "portions": ["порц", "мало еды", "размер"],
    "price": ["цен", "дорог", "дёшев", "дешев", "переплат"],
    "delivery": ["доставк", "привез", "курьер"],
    "parking": ["парков", "машин"],
}


def detect_topics(query: str) -> list[str]:
    """Detect which review topics user cares about."""
    q = query.lower()
    topics = []
    if any(w in q for w in ["ребен", "ребён", "дет", "малыш", "семь"]):
        topics.append("kids")
    if any(w in q for w in ["террас", "улиц", "веранд"]):
        topics.append("terrace")
    if any(w in q for w in ["быстр", "обслуж", "сервис"]):
        topics.append("service")
    if any(w in q for w in ["уют", "атмосфер", "романти", "тих"]):
        topics.append("atmosphere")
    if any(w in q for w in ["недорог", "дёшев", "бюджет"]):
        topics.append("price")
    if any(w in q for w in ["доставк", "на дом"]):
        topics.append("delivery")
    if any(w in q for w in ["парков", "машин"]):
        topics.append("parking")
    return topics


async def get_topic_reviews(venue_id: int, topics: list[str], limit: int = 2) -> list[str]:
    """Get reviews matching specific topics. Only called when topic detected."""
    if not topics:
        return []
    conditions = []
    for topic in topics:
        for kw in TOPIC_KEYWORDS.get(topic, []):
            conditions.append("lower(text) LIKE '%%%s%%'" % kw)
    if not conditions:
        return []
    where = " OR ".join(conditions)
    rows = await _query(
        "SELECT text, rating FROM venue_reviews WHERE venue_id=? AND (%s) ORDER BY rating DESC LIMIT ?" % where,
        (venue_id, limit)
    )
    return [r["text"][:120] for r in rows if r.get("text")]


# ---------------------------------------------------------------------------
# Batch reviews: top positive + negative per venue
# ---------------------------------------------------------------------------

async def get_reviews_batch(venue_ids: list[int]) -> dict[int, dict]:
    """Get top 3 positive + 2 negative reviews for each venue in batch.

    Returns: {venue_id: {"positive": [...], "negative": [...]}}
    """
    if not venue_ids:
        return {}

    result: dict[int, dict] = {vid: {"positive": [], "negative": []} for vid in venue_ids}
    ph = ",".join(["?"] * len(venue_ids))

    # Positive reviews (rating >= 4)
    try:
        rows = await _query(
            f"""SELECT venue_id, text, rating FROM venue_reviews
                WHERE venue_id IN ({ph}) AND rating >= 4 AND text IS NOT NULL AND length(text) > 10
                ORDER BY venue_id, date DESC""",
            tuple(venue_ids)
        )
        counts: dict[int, int] = {}
        for r in rows:
            vid = r["venue_id"]
            counts[vid] = counts.get(vid, 0) + 1
            if counts[vid] <= 3:
                text = str(r["text"]).strip()
                if len(text) > 100:
                    text = text[:97] + "..."
                result[vid]["positive"].append(text)
    except Exception as e:
        logger.warning(f"Positive reviews batch failed: {e}")

    # Negative reviews (rating <= 2)
    try:
        rows = await _query(
            f"""SELECT venue_id, text, rating FROM venue_reviews
                WHERE venue_id IN ({ph}) AND rating <= 2 AND text IS NOT NULL AND length(text) > 10
                ORDER BY venue_id, date DESC""",
            tuple(venue_ids)
        )
        counts = {}
        for r in rows:
            vid = r["venue_id"]
            counts[vid] = counts.get(vid, 0) + 1
            if counts[vid] <= 2:
                text = str(r["text"]).strip()
                if len(text) > 100:
                    text = text[:97] + "..."
                result[vid]["negative"].append(text)
    except Exception as e:
        logger.warning(f"Negative reviews batch failed: {e}")

    return result


# ---------------------------------------------------------------------------
# Today's events (batch)
# ---------------------------------------------------------------------------

async def get_venue_events_today_batch(venue_ids: list[int]) -> dict[int, list[str]]:
    """Get today's events for multiple venues in one query."""
    if not venue_ids:
        return {}
    from datetime import datetime, timedelta
    now = datetime.utcnow() + timedelta(hours=3)
    today = now.strftime("%Y-%m-%d")
    dow = now.weekday()

    ph = ",".join(["?"] * len(venue_ids))
    rows = await _query(
        f"""SELECT venue_id, type, title, event_time, price FROM venue_events
            WHERE venue_id IN ({ph}) AND is_active=1 AND category != 'lunch' AND (
                (is_recurring=1 AND day_of_week=?) OR
                (is_recurring=0 AND event_date=?)
            ) ORDER BY venue_id, type""",
        tuple(venue_ids) + (dow, today)
    )

    result: dict[int, list[str]] = {}
    emoji = {"event": "🎪", "promo": "🏷", "lunch": "🍽", "regular": "📌", "discount": "💰"}
    for r in rows:
        vid = r["venue_id"]
        if vid not in result:
            result[vid] = []
        if len(result[vid]) >= 3:
            continue
        text = emoji.get(r["type"], "") + r["title"][:50]
        if r["event_time"]:
            text += " " + r["event_time"]
        if r["price"]:
            text += " " + str(r["price"]) + "р"
        result[vid].append(text)

    return result


# ---------------------------------------------------------------------------
# Weather (cached)
# ---------------------------------------------------------------------------

async def get_weather_context() -> str:
    """Return weather string for Kirov. Cached for 5 min."""
    now = time.time()
    if _weather_cache["data"] and now - _weather_cache["ts"] < WEATHER_TTL:
        return _weather_cache["data"]
    try:
        import httpx
        async with httpx.AsyncClient() as client:
            r = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={"latitude": 58.6035, "longitude": 49.668,
                        "current": "temperature_2m,weather_code",
                        "timezone": "Europe/Moscow"},
                timeout=3
            )
            d = r.json()["current"]
            temp = d["temperature_2m"]
            code = d["weather_code"]
            if code >= 61:
                weather = "дождь/снег, %d°C" % temp
            elif code >= 45:
                weather = "пасмурно, %d°C" % temp
            elif code <= 1:
                weather = "ясно, %d°C" % temp
            else:
                weather = "%d°C" % temp
            _weather_cache["data"] = weather
            _weather_cache["ts"] = now
            return weather
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Main: build enriched context for all venues at once
# ---------------------------------------------------------------------------

async def enrich_venues_for_prompt(
    venue_ids: list[int],
    venues_data: list[dict],
    user_query: str = "",
) -> dict[int, str]:
    """Build enriched context for all candidate venues.

    Returns {venue_id: "prompt text"} -- ready to insert into AI prompt.
    Efficient: batch queries, minimal DB calls.
    """
    # Level 1: wiki profiles (batch)
    wikis = await get_wiki_profiles_batch(venue_ids)

    # Wiki metadata for ranking signals (trend, review_count)
    wiki_meta = await get_wiki_meta_batch(venue_ids)

    # Batch reviews (top positive + negative)
    reviews = await get_reviews_batch(venue_ids)

    # Today's events (batch)
    events = await get_venue_events_today_batch(venue_ids)

    # Level 2: topic reviews (only if query has specific topics)
    topics = detect_topics(user_query) if user_query else []

    # Weather (cached)
    weather = await get_weather_context()

    result = {}
    for vid, vdata in zip(venue_ids, venues_data):
        parts = []
        tags_json_str = vdata.get("tags_json") or vdata.get("tags") or ""

        # Wiki profile or fallback header
        if vid in wikis:
            parts.append(wikis[vid])
        else:
            name = vdata.get("name", "?")
            cuisine = vdata.get("cuisine", "")
            check = vdata.get("avg_check", "")
            r2gis = vdata.get("rating_2gis", "")
            hours = vdata.get("work_hours", "")
            header = f"{name} | {cuisine} | ~{check}р"
            if r2gis:
                header += f" | ⭐{r2gis} 2ГИС"
            if hours:
                header += f" | {hours}"
            parts.append(header)

        # Features from tags_json
        features = get_venue_features(tags_json_str)
        if features:
            parts.append("Фичи: " + ", ".join(features))

        # Business lunch
        bl_info = get_business_lunch_info(tags_json_str)
        if bl_info:
            parts.append(bl_info)

        # Reviews (positive + negative)
        venue_reviews = reviews.get(vid, {})
        if venue_reviews.get("positive"):
            parts.append('Отзывы (+): ' + ' | '.join('"%s"' % r for r in venue_reviews["positive"]))
        if venue_reviews.get("negative"):
            parts.append('Отзывы (-): ' + ' | '.join('"%s"' % r for r in venue_reviews["negative"]))

        # Topic reviews (Level 2 -- only when relevant)
        if topics:
            topic_revs = await get_topic_reviews(vid, topics, limit=2)
            if topic_revs:
                parts.append("По теме: " + " | ".join('"%s"' % r for r in topic_revs))

        # Events today
        venue_events = events.get(vid, [])
        if venue_events:
            parts.append("Сегодня: " + "; ".join(venue_events))

        # Seasonal
        seasonal = get_venue_seasonal(tags_json_str)
        if seasonal:
            parts.append("Сезон: " + ", ".join(seasonal))

        # Weather (only add once, to first venue)
        if weather and vid == venue_ids[0]:
            parts.append("Погода: " + weather)

        # Inject ranking signals into venue dict for ranking.py to use
        wiki_m = wiki_meta.get(vid, {})
        vdata["_wiki_trend"] = wiki_m.get("trend", "")
        vdata["_review_count"] = wiki_m.get("review_count", 0)
        vdata["_has_events_today"] = bool(events.get(vid))

        result[vid] = "\n".join(parts)

    return result
