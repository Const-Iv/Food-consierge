"""
Deterministic venue ranking engine.
Computes 9 component scores for each venue, combines into final VenueScore.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone

from bot.services.dietary import canonicalize_restrictions, dish_conflicts_with_restriction
from bot.services.dish_matcher import score_dish_for_request
from bot.services.synonyms import keyword_covered_by_dish
from bot.services.venue_filter import haversine_km, extract_keywords, extract_modifier_tags, _score_dish


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class ScoreBreakdown:
    distance: float = 0.0           # 0-1, closer is better
    budget_fit: float = 0.0         # 0-1, within budget is better
    context_fit: float = 0.0        # 0-1, matches occasion/time/party
    menu_coverage: float = 0.0      # 0-1, has dishes matching query
    menu_goal_fit: float = 0.0      # 0-1, matched dishes align with request goal
    restriction_safety: float = 0.0 # 0-1, safe for user restrictions
    preference_match: float = 0.0   # 0-1, matches cuisine prefs
    popularity: float = 0.0         # 0-1, based on actual venue ratings
    reliability: float = 0.0        # 0-1, data quality/freshness
    service_fit: float = 0.0        # 0-1, ETA fits time budget
    personal_affinity: float = 0.0  # 0-1, user history with venue


@dataclass
class ScoredVenue:
    venue: dict                                     # original venue dict
    scores: ScoreBreakdown = field(default_factory=ScoreBreakdown)
    total_score: float = 0.0
    distance_km: float = 0.0
    eta_minutes: int = 0
    matched_dishes: list = field(default_factory=list)
    is_familiar: bool = False                       # user has visited before
    rejection_reason: str | None = None             # why filtered out
    exploration_score: float = 0.0   # 0-1, novelty signal for non-familiar venues


# ---------------------------------------------------------------------------
# Default weights (must sum to 1.0)
# ---------------------------------------------------------------------------

DEFAULT_WEIGHTS: dict[str, float] = {
    "distance": 0.20,
    "budget_fit": 0.15,
    "context_fit": 0.10,
    "menu_coverage": 0.15,
    "menu_goal_fit": 0.05,
    "restriction_safety": 0.15,
    "preference_match": 0.10,
    "popularity": 0.05,
    "reliability": 0.01,
    "service_fit": 0.01,
    "personal_affinity": 0.03,
}


async def load_weights() -> dict[str, float]:
    """Load ranking weights from config table, fall back to DEFAULT_WEIGHTS."""
    try:
        import aiosqlite
        from bot.db.database import get_db_path
        async with aiosqlite.connect(get_db_path()) as db:
            async with db.execute(
                "SELECT value FROM config WHERE key = 'ranking_weights'"
            ) as cur:
                row = await cur.fetchone()
        if row and row[0]:
            saved = json.loads(row[0])
            merged = dict(DEFAULT_WEIGHTS)
            merged.update({k: float(v) for k, v in saved.items() if k in merged})
            return merged
    except Exception:
        pass
    return dict(DEFAULT_WEIGHTS)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    """Clamp a value to [lo, hi]."""
    return max(lo, min(hi, value))


def estimate_eta_minutes(distance_km: float) -> int:
    """Estimate travel + wait time in minutes.

    - Walking speed ~5 km/h for distances < 1 km
    - Driving speed ~30 km/h otherwise
    - Add 15 min average venue wait time
    """
    if distance_km <= 0:
        return 15  # just the wait
    if distance_km < 1.0:
        travel = distance_km / 5.0 * 60  # walking, minutes
    else:
        travel = distance_km / 30.0 * 60  # driving, minutes
    return round(travel + 15)


# ---------------------------------------------------------------------------
# Individual score functions (each returns 0.0 – 1.0)
# ---------------------------------------------------------------------------

def distance_score(distance_km: float, walk_zone_km: float = 1.5, max_km: float = 5.0) -> float:
    """Bi-zone distance decay.

    Walking zone (0 – walk_zone_km): slow decay from 1.0 to 0.6.
    Drive zone (walk_zone_km – max_km): fast decay from 0.6 to 0.0.
    Beyond max_km: 0.0.
    """
    if distance_km <= 0:
        return 1.0
    if distance_km >= max_km:
        return 0.0

    if distance_km <= walk_zone_km:
        # 1.0 at 0 km → 0.6 at walk_zone_km
        return _clamp(1.0 - (distance_km / walk_zone_km) * 0.4)
    else:
        # 0.6 at walk_zone_km → 0.0 at max_km
        drive_range = max_km - walk_zone_km
        return _clamp(0.6 - ((distance_km - walk_zone_km) / drive_range) * 0.6)


def budget_fit_score(
    avg_check: int | float | None,
    budget_min: int | None,
    budget_max: int | None,
) -> float:
    """1.0 when avg_check is inside [budget_min, budget_max].

    Steep penalty outside: 0.5 at 1.3× budget_max, 0.2 at 2× budget_max.
    Missing data → neutral 0.6.
    """
    if avg_check is None or avg_check <= 0:
        return 0.6  # no data — neutral

    b_min = budget_min or 0
    b_max = budget_max or 99999

    if b_min <= avg_check <= b_max:
        return 1.0

    if avg_check > b_max and b_max > 0:
        # Steep decay: 0.5 at 1.3× budget_max, 0.2 at 2× budget_max
        ratio = avg_check / b_max
        return _clamp(1.0 / (1.0 + (ratio - 1.0) * 3.0))

    if avg_check < b_min and b_min > 0:
        # Too cheap — mild penalty
        ratio = b_min / max(avg_check, 1)
        return _clamp(1.0 / (1.0 + (ratio - 1.0) * 0.5))

    return 0.6


def venue_type_fit_score(venue: dict, request_family: str | None, keywords: list[str]) -> float:
    """Penalize venue type mismatches.

    Returns 1.0 for good match, 0.4-0.6 for type mismatch.
    E.g. restaurant for 'фастфуд' query → 0.5; fastfood for 'romantic dinner' → 0.45.
    """
    venue_type = (venue.get("venue_type") or "restaurant").lower()
    avg_check = venue.get("avg_check") or 0
    query_text = " ".join(keywords).lower()

    # Fastfood / quick signals
    fast_signals = {"фастфуд", "быстро", "шаурм", "бургер", "пицц", "блин", "чебурек", "шашлык", "перекус", "стрит"}
    if any(s in query_text for s in fast_signals) or request_family == "T01":
        if venue_type in ("fastfood", "canteen", "darkstore"):
            return 1.0
        if venue_type in ("cafe",) and avg_check <= 600:
            return 0.85
        if venue_type == "restaurant" and avg_check > 700:
            return 0.45  # restaurant is wrong for fastfood queries
        return 0.7

    # Fine dining / romantic / celebration signals
    premium_signals = {"свидани", "романтик", "ужин", "ресторан", "изыскан", "премиум", "бизнес-ланч"}
    if any(s in query_text for s in premium_signals) or request_family in ("T11", "T10", "T13"):
        if venue_type in ("fastfood", "canteen"):
            return 0.35
        if venue_type == "restaurant":
            return 1.0
        if venue_type == "cafe" and avg_check >= 500:
            return 0.85
        return 0.7

    # Coffee / cafe signals
    cafe_signals = {"кофе", "кофейн", "чай", "десерт", "завтрак"}
    if any(s in query_text for s in cafe_signals):
        if venue_type in ("cafe",):
            return 1.0
        if venue_type in ("fastfood", "canteen"):
            return 0.65
        return 0.85

    return 1.0  # no strong signal — no penalty


def context_fit_score(venue: dict, context: dict | None) -> float:
    """Check venue tags against context flags.

    Context dict optional keys: dog_friendly, occasion, party_size, service_mode, query.
    Returns 0.0–1.0: base tag-match ratio + occasion bonus from venue_occasion module.
    """
    if not context:
        return 1.0  # no context requirements — full score

    # Lazy import to avoid circular dependency
    from bot.services.venue_occasion import get_occasion_score

    import re

    try:
        tags = json.loads(venue.get("tags") or "[]")
    except Exception:
        tags = []
    tags_lower = {t.lower() for t in tags}

    # Parse tags_json for direct tag checks (terrace, wine_list)
    tags_json_raw = venue.get("tags_json", "{}")
    if isinstance(tags_json_raw, str):
        try:
            tags_json = json.loads(tags_json_raw)
        except Exception:
            tags_json = {}
    else:
        tags_json = tags_json_raw if isinstance(tags_json_raw, dict) else {}

    # ---- Base score: hard context flags ----
    checks = 0
    matches = 0

    # dog_friendly
    if context.get("dog_friendly"):
        checks += 1
        if "dog_friendly" in tags_lower or "с животными" in tags_lower:
            matches += 1

    # occasion tag in venue tags (simple text match)
    occasion = context.get("occasion")
    if occasion:
        checks += 1
        occasion_l = occasion.lower()
        if occasion_l in tags_lower or any(occasion_l in t for t in tags_lower):
            matches += 1

    # party_size — large groups need spacious venues
    party_size = context.get("party_size")
    if party_size and party_size > 6:
        checks += 1
        if "банкет" in tags_lower or "большие компании" in tags_lower or "banquet" in tags_lower:
            matches += 1

    # service_mode (e.g. "takeaway", "delivery")
    service_mode = context.get("service_mode")
    if service_mode:
        checks += 1
        mode_l = service_mode.lower()
        if mode_l in tags_lower or any(mode_l in t for t in tags_lower):
            matches += 1

    # When occasion is detected, start from neutral base (0.55) so proxy
    # signals can push score up or down. Without detected occasion and no
    # hard flags: full 1.0 (no context preference).
    query_lower = (context.get("query") or "").lower()

    _occasion_map: dict[str, str] = {
        "meeting": "business",
        "date": "romantic",
        "family": "family",
        "celebration": "celebration",
        "friends": "friends",
        "solo": "solo",
        "after_work": "after_work",
    }
    detected_occasion = _occasion_map.get(occasion, "") if occasion else ""

    if not detected_occasion and query_lower:
        _keyword_patterns: list[tuple[str, str]] = [
            (r"роман|свидан|свечах|с женой|с девушкой", "romantic"),
            (r"бизнес|ланч|делов", "business"),
            (r"дет|ребен|семь", "family"),
            (r"день рождени|праздник|банкет|корпоратив", "celebration"),
            (r"друзь|компани", "friends"),
        ]
        for pattern, occ_type in _keyword_patterns:
            if re.search(pattern, query_lower):
                detected_occasion = occ_type
                break

    if checks == 0 and detected_occasion:
        base = 0.55  # neutral start — occasion signals will move this
    else:
        base = 1.0 if checks == 0 else _clamp(matches / checks)

    description_lower = (venue.get("description") or "").lower()

    # ---- Occasion bonus via venue_occasion module ----
    occasion_bonus = 0.0
    if detected_occasion:
        occasion_bonus = get_occasion_score(venue, detected_occasion) * 0.6

    # Fallback: direct tag matching
    if occasion_bonus == 0.0 and detected_occasion:
        _occasion_tags: dict[str, list[str]] = {
            "meeting": ["переговорн", "деловой", "конференц", "тихо", "wifi", "wi-fi"],
            "corporate": ["банкет", "корпоратив", "большой стол", "зал"],
            "date": ["романтик", "интим", "свечи", "уютн"],
            "family": ["детск", "семейн", "детское меню"],
        }
        fallback_keywords = _occasion_tags.get(detected_occasion, [])
        if any(kw in description_lower for kw in fallback_keywords):
            occasion_bonus = 0.20
        elif any(kw in tags_lower for kw in fallback_keywords):
            occasion_bonus = 0.15

    # ---- Proxy signals: avg_check + venue_type per occasion ----
    # Used when explicit occasion tags are absent — common for most venues.
    avg_check = venue.get("avg_check") or 0
    venue_type_raw = (venue.get("venue_type") or "").lower()
    _is_fastfood = any(s in venue_type_raw for s in ["fast", "фаст", "столов", "снэк"])
    rating = max(
        float(venue.get("rating_2gis") or 0),
        float(venue.get("rating_yandex") or 0),
    )

    if detected_occasion == "romantic":
        # Fine dining → good for romance; cheap fast food → bad
        if avg_check >= 1200:
            occasion_bonus += 0.22
        elif avg_check >= 700:
            occasion_bonus += 0.10
        elif avg_check and avg_check < 400:
            occasion_bonus -= 0.25
        if _is_fastfood:
            occasion_bonus -= 0.35
        # Cozy / quiet keywords in description
        if any(kw in description_lower for kw in ["уютн", "интимн", "камин", "свечи", "романтич"]):
            occasion_bonus += 0.15

    elif detected_occasion == "family":
        # Children-friendly keywords → strong signal
        if any(kw in description_lower for kw in ["детск", "семейн", "детское меню", "детская"]):
            occasion_bonus += 0.30
        elif any(kw in tags_lower for kw in ["детск", "семейн"]):
            occasion_bonus += 0.18
        # Bars → bad for families with kids
        if "бар" in venue_type_raw or "bar" in venue_type_raw:
            occasion_bonus -= 0.30
        # Affordable → slightly better for family
        if avg_check and avg_check <= 800:
            occasion_bonus += 0.05

    elif detected_occasion == "business":
        # Proper restaurant with decent avg_check → credible for business
        if avg_check >= 700:
            occasion_bonus += 0.12
        elif avg_check and avg_check < 300:
            occasion_bonus -= 0.20
        if _is_fastfood:
            occasion_bonus -= 0.30
        # High rating signals reliable venue
        if rating >= 4.5:
            occasion_bonus += 0.12
        elif rating >= 4.0:
            occasion_bonus += 0.05

    elif detected_occasion == "celebration":
        # Spacious / banquet → good; fast food → bad
        if any(kw in description_lower for kw in ["банкет", "зал", "торжеств", "мероприяти"]):
            occasion_bonus += 0.25
        if _is_fastfood:
            occasion_bonus -= 0.30
        if avg_check >= 1000:
            occasion_bonus += 0.10

    # ---- Direct tag bonuses for non-occasion query hints ----
    tag_bonus = 0.0
    features = tags_json.get("features", {}) if isinstance(tags_json.get("features"), dict) else {}
    if query_lower:
        # Terrace / outdoor
        if re.search(r"веранд|террас|на улице", query_lower):
            if tags_json.get("terrace") or features.get("terrace"):
                tag_bonus += 0.3

        # Wine
        if "вин" in query_lower:
            if tags_json.get("wine_list") or features.get("wine_list"):
                tag_bonus += 0.2

    # Goal tag bonus — boost for venues that match user's stated goal
    goal_tags = (context or {}).get("goal_tags", [])
    goal_bonus = 0.0
    if "high_protein" in goal_tags or "post_workout" in goal_tags:
        if any(kw in description_lower for kw in ["спорт", "protein", "фитнес", "ЗОЖ", "здоровое", "зож"]):
            goal_bonus += 0.08
    if "lighter" in goal_tags or "low_calorie" in goal_tags:
        if any(kw in description_lower for kw in ["лёгк", "легк", "диет", "light", "здоровое", "свежее"]):
            goal_bonus += 0.08
    if "comfort_food" in goal_tags:
        if any(kw in description_lower for kw in ["домашн", "уютн", "тепл", "традицион"]):
            goal_bonus += 0.05

    return _clamp(base + occasion_bonus + tag_bonus + goal_bonus)


def menu_coverage_score(
    matched_dishes: list,
    total_dishes: int,
    best_dish_score: float = 0.0,
    keyword_coverage: float = 1.0,
) -> float:
    """Score based on dish matches: count, quality, and keyword coverage.

    keyword_coverage: fraction of query keywords matched by at least one dish (0-1).
    A venue matching only 1 of 2 keywords scores lower than one matching both.
    """
    if total_dishes == 0:
        return 0.3  # no menu data — low but not zero
    n = len(matched_dishes)
    if n == 0:
        return 0.0
    # Count-based: 3 matches = 1.0
    count_score = n / 3.0
    # Quality-based: best match score >= 5 means exact dish name hit
    quality_score = min(1.0, best_dish_score / 5.0) if best_dish_score > 0 else 0.0
    # Take the better of count vs quality, then scale by keyword coverage
    raw = max(count_score, quality_score)
    # Penalize partial keyword coverage: only "манго" without "шейк" = 50% coverage
    return _clamp(raw * (0.5 + 0.5 * keyword_coverage))


def restriction_safety_score(
    venue_dishes: list[dict],
    user_restrictions: list[str],
) -> float:
    """Check allergens in dishes vs user restrictions.

    1.0 = all dishes safe, 0.0 = every dish contains an allergen.
    """
    if not user_restrictions:
        return 1.0  # no restrictions — always safe
    if not venue_dishes:
        return 0.5  # no dish data — uncertain

    restrictions = canonicalize_restrictions(user_restrictions)
    safe_count = 0

    for dish in venue_dishes:
        if not any(dish_conflicts_with_restriction(dish, restriction) for restriction in restrictions):
            safe_count += 1

    return _clamp(safe_count / len(venue_dishes))


def _norm_cuisine(s: str) -> str:
    """Normalize cuisine string: lowercase, strip ' кухня' suffix."""
    return s.lower().removesuffix(" кухня").removesuffix(" cuisine").strip()


# English cuisine tag → Russian root word (for cross-language matching)
_CUISINE_EN_RU: dict[str, str] = {
    "georgian": "грузинская",
    "armenian": "армянская",
    "uzbek": "узбекская",
    "azerbaijani": "азербайджанская",
    "caucasian": "кавказская",
    "japanese": "японская",
    "chinese": "китайская",
    "korean": "корейская",
    "thai": "тайская",
    "vietnamese": "вьетнамская",
    "italian": "итальянская",
    "french": "французская",
    "russian": "русская",
    "european": "европейская",
    "american": "американская",
    "mexican": "мексиканская",
    "indian": "индийская",
}


def preference_match_score(
    venue_cuisine: str | None,
    venue_tags: list[str],
    user_cuisines: list[str],
) -> float:
    """Match venue cuisine against user preferred cuisines.

    1.0 = direct match, 0.5 = partial/related, 0.3 = no match.
    """
    if not user_cuisines:
        return 0.5  # user has no preferences set — neutral, no bonus

    # venue_cuisine may be a JSON array string like '["asian", "italian"]'
    raw_cuisine = venue_cuisine or ""
    try:
        parsed = json.loads(raw_cuisine)
        if isinstance(parsed, list):
            venue_cuisines_l = {_norm_cuisine(c) for c in parsed}
        else:
            venue_cuisines_l = {_norm_cuisine(str(parsed))}
    except (json.JSONDecodeError, TypeError):
        venue_cuisines_l = {_norm_cuisine(raw_cuisine)} if raw_cuisine else set()

    # Normalize user prefs and expand EN→RU aliases
    user_l: set[str] = set()
    for c in user_cuisines:
        norm = _norm_cuisine(c)
        user_l.add(norm)
        ru = _CUISINE_EN_RU.get(norm)
        if ru:
            user_l.add(ru)

    tags_l = {_norm_cuisine(t) for t in venue_tags}

    # Direct match (any venue cuisine in user prefs)
    if venue_cuisines_l & user_l:
        return 1.0
    # Check tags for any preferred cuisine
    if user_l & tags_l:
        return 0.9
    # Substring match: e.g. user='грузинская' matches venue='грузинская кухня' after norm
    for vc in venue_cuisines_l:
        for uc in user_l:
            if uc in vc or vc in uc:
                return 1.0

    # Related-cuisine mapping (simplified)
    _related: dict[str, set[str]] = {
        "japanese": {"asian", "sushi", "ramen", "азиатская", "японская"},
        "японская": {"азиатская", "суши", "japanese"},
        "chinese": {"asian", "wok", "азиатская", "китайская"},
        "китайская": {"азиатская", "вок", "chinese"},
        "korean": {"asian", "азиатская", "корейская"},
        "корейская": {"азиатская", "asian", "korean"},
        "thai": {"asian", "азиатская", "тайская"},
        "vietnamese": {"asian", "азиатская", "вьетнамская"},
        "italian": {"european", "pizza", "pasta", "европейская", "итальянская"},
        "итальянская": {"европейская", "пицца", "italian"},
        "french": {"european", "европейская", "французская"},
        "georgian": {"caucasian", "кавказская", "грузинская"},
        "грузинская": {"кавказская", "caucasian", "georgian"},
        "armenian": {"caucasian", "кавказская", "армянская"},
        "армянская": {"кавказская", "caucasian", "armenian"},
        "uzbek": {"central_asian", "среднеазиатская", "узбекская"},
        "узбекская": {"среднеазиатская", "uzbek"},
    }

    for pref in user_l:
        related = _related.get(pref, set())
        if (venue_cuisines_l & related) or (related & tags_l):
            return 0.5

    # Also check reverse: venue cuisine related to any user pref
    for vc in venue_cuisines_l:
        venue_related = _related.get(vc, set())
        if venue_related & user_l:
            return 0.5

    return 0.3


def reliability_score(venue: dict) -> float:
    """Data quality score based on available information.

    Four base factors together produce the full 1.0 score:
    menu data, prices, ratings, and contact data.
    Recent reviews keep the score strong when base data is slightly incomplete.
    """
    score = 0.0

    # Has dishes
    try:
        dishes = json.loads(venue.get("dishes_json") or venue.get("delivery_dishes_json") or "[]")
        if dishes:
            score += 0.25
    except Exception:
        pass

    # Has prices (avg_check)
    if venue.get("avg_check") and venue["avg_check"] > 0:
        score += 0.25

    # Has ratings (any)
    if venue.get("rating_2gis") or venue.get("rating_yandex"):
        score += 0.25

    # Has contact path
    if venue.get("phone") or venue.get("maps_url") or venue.get("url_2gis") or venue.get("url_yandex"):
        score += 0.25

    # Bonus: has recent reviews (5+)
    if venue.get("_review_count", 0) >= 5 and score < 1.0:
        score += 0.1

    # Menu freshness penalty: if menu_updated_at is older than 6 months,
    # apply a light penalty (-0.15). No penalty if field is absent (unknown).
    menu_updated_at = venue.get("menu_updated_at")
    if menu_updated_at:
        try:
            updated_dt = datetime.fromisoformat(menu_updated_at)
            if updated_dt.tzinfo is None:
                updated_dt = updated_dt.replace(tzinfo=timezone.utc)
            age_days = (datetime.now(timezone.utc) - updated_dt).days
            if age_days > 365:
                score = min(score, 0.20)  # very stale menu — hard cap
            elif age_days > 180:
                score -= 0.15
        except (ValueError, TypeError):
            pass  # unparseable date — skip penalty

    return _clamp(score)


def popularity_score(venue: dict) -> float:
    """Score based on actual rating value and review volume.

    Neutral (0.5) when no rating data. Ranges from 0.1 (very low ratings) to 1.0.
    Formula: 0.5 + (best_rating - 3.0) / 2.0 + review_bonus
    review_bonus = min(review_count / 100, 0.2)
    Minimum score: 0.1 (never penalize to zero just for low rating).
    """
    r1 = venue.get("rating_2gis") or 0.0
    r2 = venue.get("rating_yandex") or 0.0
    best = max(float(r1), float(r2))

    if best <= 0:
        return 0.5  # no data — neutral

    base = (best - 3.0) / 2.0
    review_count = venue.get("_review_count", 0) or 0
    review_bonus = min(review_count / 100.0, 0.2)

    return _clamp(0.5 + base + review_bonus, lo=0.1)


def service_fit_score(
    distance_km: float,
    time_budget_minutes: int | None,
) -> float:
    """Check if ETA fits user's time budget.

    1.0 if within budget, smooth decay outside.
    None time_budget = 1.0 (no constraint).
    """
    if time_budget_minutes is None:
        return 1.0

    eta = estimate_eta_minutes(distance_km)
    if eta <= time_budget_minutes:
        return 1.0

    # Decay: 0.5 when ETA is 2× the budget
    overshoot = eta / max(time_budget_minutes, 1)
    return _clamp(1.0 / overshoot)


def personal_affinity_score(affinity: dict | None) -> float:
    """Score based on user-venue history.

    None = 0.5 (neutral, never visited).
    Uses visit_count and positive/negative feedback ratio.
    Favorited venues get a +0.3 bonus.
    """
    if affinity is None:
        return 0.5

    favorite_bonus = 0.3 if affinity.get("is_favorite") else 0.0

    visit_count = affinity.get("visit_count", 0)
    positive = affinity.get("positive_feedback_count", 0)
    negative = affinity.get("negative_feedback_count", 0)

    if visit_count == 0:
        # No visits but possibly favorited
        return _clamp(0.5 + favorite_bonus)

    total_feedback = positive + negative
    if total_feedback == 0:
        # Visited but no feedback — slightly positive (they came back or neutral)
        return _clamp(0.5 + min(visit_count, 5) * 0.05 + favorite_bonus)

    ratio = positive / total_feedback
    # Scale: 0.0 (all negative) → 1.0 (all positive), with visit boost
    base = ratio
    # Boost for repeat visits (up to +0.15 for 5+ visits)
    visit_boost = min(visit_count, 5) * 0.03
    return _clamp(base + visit_boost + favorite_bonus)


# ---------------------------------------------------------------------------
# Exploration score (for non-familiar venues)
# ---------------------------------------------------------------------------

EXPLORATION_WEIGHTS = {
    "cuisine_similarity": 0.25,
    "price_similarity": 0.20,
    "data_confidence": 0.25,
    "menu_coverage": 0.20,
    "novelty_value": 0.10,
}


def _cuisine_similarity(
    venue_cuisine: str | None,
    venue_tags: list[str],
    user_cuisines: list[str],
) -> float:
    """How similar venue cuisine is to user's preferred cuisines (0-1)."""
    # Reuse existing preference_match_score logic
    return preference_match_score(venue_cuisine, venue_tags, user_cuisines)


def _price_similarity(
    avg_check: int | float | None,
    user_avg_check: int | float | None,
) -> float:
    """How close venue avg_check is to user's usual range (0-1)."""
    if avg_check is None or avg_check <= 0:
        return 0.5  # unknown — neutral
    if user_avg_check is None or user_avg_check <= 0:
        return 0.5  # no user data — neutral

    ratio = avg_check / user_avg_check
    # Perfect match at ratio=1.0, decays toward 0 as ratio diverges
    # 0.5× or 2× the user's avg gives score ~0.5
    if ratio >= 1.0:
        return _clamp(1.0 / ratio)
    else:
        return _clamp(ratio)


def _data_confidence(venue: dict) -> float:
    """Venue data confidence score based on available fields (0-1)."""
    return reliability_score(venue)


def _menu_coverage_ratio(matched_dishes_count: int, total_dishes: int) -> float:
    """Fraction of matched dishes, capped at threshold (0-1)."""
    if total_dishes == 0:
        return 0.2  # no menu — low
    # 5 matches = full coverage score
    threshold = 5
    return _clamp(matched_dishes_count / threshold)


def _novelty_value(visit_count: int = 0) -> float:
    """1.0 for never-seen venues, decay with exposure count."""
    if visit_count <= 0:
        return 1.0
    # Exponential decay: 0.5 after 2 visits, ~0.25 after 4
    return _clamp(1.0 / (1.0 + visit_count * 0.5))


def exploration_score(
    venue: dict,
    user_cuisines: list[str],
    user_avg_check: int | float | None,
    venue_tags: list[str],
    matched_dishes_count: int,
    total_dishes: int,
    visit_count: int = 0,
) -> float:
    """Compute exploration score for a non-familiar venue.

    5 components weighted:
    - cuisine_similarity (0.25): how close to user preferences
    - price_similarity (0.20): how close avg_check to user's usual
    - data_confidence (0.25): venue data quality
    - menu_coverage (0.20): matched dishes ratio
    - novelty_value (0.10): bonus for never-visited venues
    """
    e1 = _cuisine_similarity(venue.get("cuisine"), venue_tags, user_cuisines)
    e2 = _price_similarity(venue.get("avg_check"), user_avg_check)
    e3 = _data_confidence(venue)
    e4 = _menu_coverage_ratio(matched_dishes_count, total_dishes)
    e5 = _novelty_value(visit_count)

    score = (
        EXPLORATION_WEIGHTS["cuisine_similarity"] * e1
        + EXPLORATION_WEIGHTS["price_similarity"] * e2
        + EXPLORATION_WEIGHTS["data_confidence"] * e3
        + EXPLORATION_WEIGHTS["menu_coverage"] * e4
        + EXPLORATION_WEIGHTS["novelty_value"] * e5
    )
    return _clamp(round(score, 4))


def _get_cuisine_key(venue: dict) -> str:
    """Extract a normalized cuisine string for diversity grouping."""
    raw = venue.get("cuisine") or ""
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list) and parsed:
            return str(parsed[0]).lower()
    except Exception:
        pass
    return raw.lower() or "unknown"


def diversify_results(
    results: list[ScoredVenue],
    top_n: int = 6,
    max_same_cuisine: int = 3,
) -> list[ScoredVenue]:
    """Ensure top_n results don't have more than max_same_cuisine from one cuisine.

    Rejected venues (allergen_risk etc.) are always kept at the end untouched.
    Non-rejected venues beyond the top_n cap are returned in original score order.
    """
    accepted = [sv for sv in results if sv.rejection_reason is None]
    rejected = [sv for sv in results if sv.rejection_reason is not None]

    final: list[ScoredVenue] = []
    cuisine_count: dict[str, int] = {}
    deferred: list[ScoredVenue] = []

    for sv in accepted:
        key = _get_cuisine_key(sv.venue)
        count = cuisine_count.get(key, 0)
        if len(final) < top_n and count >= max_same_cuisine:
            deferred.append(sv)
        else:
            final.append(sv)
            cuisine_count[key] = count + 1

    # Fill remaining top_n slots from deferred, still respecting max_same_cuisine
    remaining_deferred: list[ScoredVenue] = []
    for sv in deferred:
        if len(final) >= top_n:
            remaining_deferred.append(sv)
            continue
        key = _get_cuisine_key(sv.venue)
        if cuisine_count.get(key, 0) < max_same_cuisine:
            final.append(sv)
            cuisine_count[key] = cuisine_count.get(key, 0) + 1
        else:
            remaining_deferred.append(sv)

    # All remaining accepted venues (past top_n) in original score order
    tail = [sv for sv in accepted if sv not in final and sv not in remaining_deferred]
    return final + remaining_deferred + tail + rejected


# ---------------------------------------------------------------------------
# Main ranking function
# ---------------------------------------------------------------------------

def rank_venues(
    venues: list[dict],
    user_lat: float,
    user_lon: float,
    user: dict,
    query: str,
    context_flags: dict | None = None,
    affinities: dict[int, dict] | None = None,
    weights: dict | None = None,
    budget_max_override: int | None = None,
    request_family: str | None = None,
) -> list[ScoredVenue]:
    """Rank venues deterministically using 9 component scores.

    Args:
        venues: list of venue dicts from DB
        user_lat: user's current latitude
        user_lon: user's current longitude
        user: user profile dict (preferred_cuisines, restrictions, budget_min, budget_max, ...)
        query: user's search query text
        context_flags: optional dict with dog_friendly, occasion, party_size, service_mode
        affinities: venue_id -> user_venue_affinity record
        weights: custom weight overrides (merged with DEFAULT_WEIGHTS)
        budget_max_override: override user's budget_max for this query

    Returns:
        List of ScoredVenue sorted by total_score DESC.
        Venues with restriction_safety < 0.3 are included but marked with rejection_reason.
    """
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    # Normalize so weights always sum to 1.0, even when scenario overrides
    # don't include menu_goal_fit (they were written before it existed).
    _w_sum = sum(w.values())
    if _w_sum > 0 and abs(_w_sum - 1.0) > 1e-6:
        w = {k: v / _w_sum for k, v in w.items()}
    affinities = affinities or {}

    # Parse user profile fields
    try:
        user_cuisines = json.loads(user.get("preferred_cuisines") or "[]")
    except Exception:
        user_cuisines = []
    try:
        user_restrictions = json.loads(user.get("restrictions") or "[]")
    except Exception:
        user_restrictions = []
    user_restrictions = canonicalize_restrictions(user_restrictions)

    budget_min = user.get("budget_min") or 0
    budget_max = budget_max_override or user.get("budget_max") or 99999

    keywords = extract_keywords(query)
    modifier_tags = extract_modifier_tags(query)
    # Inject query into context_flags so context_fit_score can do semantic matching
    if context_flags is None:
        context_flags = {}
    context_flags.setdefault("query", query)
    time_budget = context_flags.get("time_budget_minutes")
    goal_tags = context_flags.get("goal_tags") or []
    soft_exclusions = context_flags.get("soft_exclusions") or []
    exact_dish = context_flags.get("exact_dish")

    results: list[ScoredVenue] = []

    for venue in venues:
        v_lat = venue.get("lat")
        v_lon = venue.get("lon")

        # Compute distance
        if v_lat is not None and v_lon is not None:
            dist_km = haversine_km(user_lat, user_lon, v_lat, v_lon)
        else:
            dist_km = 999.0  # unknown location — heavy penalty

        dist_km = round(dist_km, 2)
        eta = estimate_eta_minutes(dist_km)

        # Parse venue data
        try:
            dishes = json.loads(venue.get("dishes_json") or venue.get("delivery_dishes_json") or "[]")
        except Exception:
            dishes = []

        try:
            venue_tags = json.loads(venue.get("tags") or "[]")
        except Exception:
            venue_tags = []

        # Find matched dishes using venue_filter scoring
        best_dish_score = 0.0
        kw_coverage = 1.0
        query_phrase = query.lower().strip()
        if keywords:
            scored_dishes = sorted(
                (
                    (
                        d,
                        score_dish_for_request(
                            d,
                            keywords,
                            budget_max=budget_max,
                            goal_tags=goal_tags,
                            soft_exclusions=soft_exclusions,
                            exact_dish=exact_dish,
                            modifier_tags=modifier_tags,
                        ),
                    )
                    for d in dishes
                ),
                key=lambda x: -x[1],
            )
            matched = [d for d, s in scored_dishes if s > 0][:6]
            goal_fit = sum(max(s, 0.0) for _, s in scored_dishes[:3]) / 9.0 if scored_dishes else 0.0
            if scored_dishes and scored_dishes[0][1] > 0:
                best_dish_score = scored_dishes[0][1]
            if len(keywords) > 1 and matched:
                covered = set()
                for kw in keywords:
                    if any(keyword_covered_by_dish(kw, d) for d in matched):
                        covered.add(kw)
                kw_coverage = len(covered) / len(keywords)
        else:
            matched = []
            goal_fit = 0.0

        # Get affinity record
        venue_id = venue.get("id")
        aff = affinities.get(venue_id) if venue_id else None

        # Compute all component scores
        scores = ScoreBreakdown(
            distance=distance_score(dist_km),
            budget_fit=budget_fit_score(venue.get("avg_check"), budget_min, budget_max),
            context_fit=context_fit_score(venue, context_flags),
            menu_coverage=menu_coverage_score(matched, len(dishes), best_dish_score, kw_coverage),
            menu_goal_fit=_clamp(goal_fit),
            restriction_safety=restriction_safety_score(
                matched if matched else dishes[:10],  # check matched or sample
                user_restrictions,
            ),
            preference_match=preference_match_score(
                venue.get("cuisine"), venue_tags, user_cuisines,
            ),
            popularity=popularity_score(venue),
            reliability=reliability_score(venue),
            service_fit=service_fit_score(dist_km, time_budget),
            personal_affinity=personal_affinity_score(aff),
        )

        # Weighted total
        total = sum(
            getattr(scores, component) * w.get(component, 0.0)
            for component in DEFAULT_WEIGHTS
        )
        total = round(total, 4)

        # Venue type fit multiplier — hard penalty for type mismatch (not diluted by weights)
        _type_fit = venue_type_fit_score(venue, request_family, keywords or [])
        if _type_fit < 1.0:
            total = round(total * _type_fit, 4)

        is_familiar = aff is not None and (aff.get("visit_count", 0) > 0)

        # For non-familiar venues, blend exploration score into personal_affinity
        if not is_familiar:
            visit_count = aff.get("visit_count", 0) if aff else 0
            exp_score = exploration_score(
                venue=venue,
                user_cuisines=user_cuisines,
                user_avg_check=user.get("avg_check_usual") or (budget_max if budget_max < 99999 else None),
                venue_tags=venue_tags,
                matched_dishes_count=len(matched),
                total_dishes=len(dishes),
                visit_count=visit_count,
            )
            # Replace the neutral personal_affinity with exploration score
            affinity_weight = w.get("personal_affinity", 0.05)
            total = total - scores.personal_affinity * affinity_weight + exp_score * affinity_weight
            total = round(total, 4)

        # Wiki trend adjustment: improving venues get small boost, declining get penalty
        _trend = venue.get("_wiki_trend", "")
        if _trend == "improving":
            total = _clamp(total + 0.03)
        elif _trend == "declining":
            total = _clamp(total - 0.04)

        # Event boost: venues with events today get boost for evening/social queries
        if venue.get("_has_events_today") and context_flags:
            _q = query.lower()
            _evening = any(w in _q for w in ["вечер", "ночь", "компани", "тусовк", "праздник", "день рождени", "корпоратив"])
            if _evening:
                total = _clamp(total + 0.03)

        # Manual admin score boost (set via admin dashboard per-venue)
        _tags_raw = venue.get("tags_json") or "{}"
        try:
            _tags = json.loads(_tags_raw) if isinstance(_tags_raw, str) else _tags_raw
            _boost = float(_tags.get("manual_score_boost", 0.0))
            if _boost != 0.0:
                total = _clamp(total + _boost)
        except Exception:
            pass

        # When no keyword match, show top dishes by price as display fallback
        display_dishes = matched or [
            d for d in dishes if float(d.get("price") or 0) > 0
        ][:3]

        # Build result
        sv = ScoredVenue(
            venue=venue,
            scores=scores,
            total_score=total,
            distance_km=dist_km,
            eta_minutes=eta,
            matched_dishes=display_dishes,
            is_familiar=is_familiar,
        )
        if not is_familiar:
            sv.exploration_score = exp_score

        # Hard allergen filter
        if scores.restriction_safety < 0.3:
            sv.rejection_reason = "allergen_risk"

        results.append(sv)

    # Sort: non-rejected first by total_score DESC, then rejected
    results.sort(
        key=lambda sv: (sv.rejection_reason is None, sv.total_score),
        reverse=True,
    )

    return diversify_results(results, top_n=6, max_same_cuisine=3)
