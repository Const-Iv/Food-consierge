"""
Deterministic venue ranking engine.
Computes 9 component scores for each venue, combines into final VenueScore.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, asdict

from bot.services.dietary import canonicalize_restrictions, dish_conflicts_with_restriction
from bot.services.dish_matcher import score_dish_for_request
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


# ---------------------------------------------------------------------------
# Default weights (must sum to 1.0)
# ---------------------------------------------------------------------------

DEFAULT_WEIGHTS: dict[str, float] = {
    "distance": 0.20,
    "budget_fit": 0.15,
    "context_fit": 0.10,
    "menu_coverage": 0.15,
    "restriction_safety": 0.15,
    "preference_match": 0.10,
    "reliability": 0.05,
    "service_fit": 0.05,
    "personal_affinity": 0.05,
}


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

def distance_score(distance_km: float, max_km: float = 5.0) -> float:
    """Linear decay from 1.0 at 0 km to 0.0 at *max_km*."""
    if max_km <= 0:
        return 1.0
    return _clamp(1.0 - distance_km / max_km)


def budget_fit_score(
    avg_check: int | float | None,
    budget_min: int | None,
    budget_max: int | None,
) -> float:
    """1.0 when avg_check is inside [budget_min, budget_max].

    Smooth penalty outside: score = 0.5 at 2× budget_max (or 0.5× budget_min).
    Missing data → neutral 0.6.
    """
    if avg_check is None or avg_check <= 0:
        return 0.6  # no data — neutral

    b_min = budget_min or 0
    b_max = budget_max or 99999

    if b_min <= avg_check <= b_max:
        return 1.0

    if avg_check > b_max and b_max > 0:
        # Exponential decay: 0.5 at 2× budget_max
        ratio = avg_check / b_max
        return _clamp(1.0 / (1.0 + (ratio - 1.0)))

    if avg_check < b_min and b_min > 0:
        # Too cheap — mild penalty
        ratio = b_min / max(avg_check, 1)
        return _clamp(1.0 / (1.0 + (ratio - 1.0) * 0.5))

    return 0.6


def context_fit_score(venue: dict, context: dict | None) -> float:
    """Check venue tags against context flags.

    Context dict optional keys: dog_friendly, occasion, party_size, service_mode, query.
    Returns 1.0 if all requested flags match, penalty per miss.
    Semantic tag matching adds bonus score for business lunch, romantic, etc.
    """
    if not context:
        return 1.0  # no context requirements — full score

    try:
        tags = json.loads(venue.get("tags") or "[]")
    except Exception:
        tags = []
    tags_lower = {t.lower() for t in tags}

    checks = 0
    matches = 0

    # dog_friendly
    if context.get("dog_friendly"):
        checks += 1
        if "dog_friendly" in tags_lower or "с животными" in tags_lower:
            matches += 1

    # occasion (e.g. "romantic", "business", "family")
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

    if checks == 0:
        base = 1.0
    else:
        base = _clamp(matches / checks)

    # --- Semantic tag matching (bonus on top of base score) ---
    query_lower = (context.get("query") or "").lower()
    bonus = 0.0

    # Parse tags_json for structured tag data
    tags_json_raw = venue.get("tags_json", "{}")
    if isinstance(tags_json_raw, str):
        try:
            tags_json = json.loads(tags_json_raw)
        except Exception:
            tags_json = {}
    else:
        tags_json = tags_json_raw if isinstance(tags_json_raw, dict) else {}

    description_lower = (venue.get("description") or "").lower()

    if query_lower or occasion:
        # Business lunch / meeting
        is_business = occasion == "meeting" or "бизнес" in query_lower or "ланч" in query_lower
        if is_business:
            venue_name_lower = (venue.get("name") or "").lower()
            has_business_signal = False
            if tags_json.get("business_lunch"):
                bonus += 0.4
                has_business_signal = True
            elif any(kw in description_lower for kw in ["бизнес-ланч", "бизнес ланч", "деловой обед"]):
                bonus += 0.2
                has_business_signal = True
            if tags_json.get("reservation"):
                bonus += 0.1
                has_business_signal = True
            if tags_json.get("wifi"):
                bonus += 0.05
            if (venue.get("venue_type") or "") == "restaurant":
                bonus += 0.1
                has_business_signal = True
            # Penalty for casual/street food
            _casual = ["шашлык", "шаурма", "фаст", "столовая", "пельмен",
                       "блинная", "чебурек", "хот-дог", "фуд-корт"]
            if any(w in venue_name_lower or w in description_lower for w in _casual):
                bonus -= 0.3
            elif not has_business_signal:
                bonus -= 0.1

        # Romantic / date
        is_date = occasion == "date" or "роман" in query_lower or "свидан" in query_lower or "свечах" in query_lower
        if is_date:
            venue_name_lower = (venue.get("name") or "").lower()
            venue_type = (venue.get("venue_type") or "").lower()
            has_romantic_signal = False

            if tags_json.get("romantic") or "роман" in description_lower:
                bonus += 0.4
                has_romantic_signal = True
            if tags_json.get("wine_list") or "винн" in description_lower:
                bonus += 0.15
                has_romantic_signal = True
            if tags_json.get("reservation"):
                bonus += 0.1
                has_romantic_signal = True
            if tags_json.get("vip_room"):
                bonus += 0.1
                has_romantic_signal = True
            if tags_json.get("live_music"):
                bonus += 0.05
            # Restaurant type is more fitting for dates than cafe/delivery
            if venue_type == "restaurant":
                bonus += 0.1
                has_romantic_signal = True

            # Penalty for clearly unromantic venues
            if tags_json.get("karaoke") or tags_json.get("dance_floor"):
                bonus -= 0.2
            _unromantic = ["шашлык", "шаурма", "фаст", "fast food", "столовая",
                           "пельмен", "блинная", "чебурек", "пирожк", "хот-дог",
                           "фуд-корт", "food court", "бистро"]
            if any(w in venue_name_lower or w in description_lower for w in _unromantic):
                bonus -= 0.4
            elif not has_romantic_signal:
                # No romantic features at all — mild penalty
                bonus -= 0.15

        # Family / children
        is_family = occasion == "family" or "дет" in query_lower or "семь" in query_lower or "ребен" in query_lower
        if is_family:
            if tags_json.get("kids_room") or "детская комната" in description_lower:
                bonus += 0.4
            elif tags_json.get("kids_menu") or "детское меню" in description_lower:
                bonus += 0.2
            elif tags_json.get("kids_friendly") or "детск" in description_lower:
                bonus += 0.15

        # Celebration (birthday, party)
        is_celebration = occasion == "celebration" or "день рождени" in query_lower or "праздник" in query_lower
        if is_celebration:
            if tags_json.get("banquet_hall") or "банкет" in description_lower:
                bonus += 0.4
            if tags_json.get("vip_room"):
                bonus += 0.15
            if tags_json.get("reservation"):
                bonus += 0.1
            if tags_json.get("live_music"):
                bonus += 0.1

        # Friends / after work
        is_social = occasion in ("friends", "after_work") or "друзь" in query_lower or "компани" in query_lower
        if is_social:
            if tags_json.get("hookah"):
                bonus += 0.1
            if tags_json.get("live_music") or tags_json.get("karaoke"):
                bonus += 0.15
            if tags_json.get("dance_floor"):
                bonus += 0.1
            if tags_json.get("tv_screens"):
                bonus += 0.05

        # Terrace / outdoor
        if "терраc" in query_lower or "веранд" in query_lower or "на улице" in query_lower:
            if tags_json.get("terrace"):
                bonus += 0.3

        # Wine
        if "вин" in query_lower:
            if tags_json.get("wine_list"):
                bonus += 0.2

    return _clamp(base + bonus)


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


def preference_match_score(
    venue_cuisine: str | None,
    venue_tags: list[str],
    user_cuisines: list[str],
) -> float:
    """Match venue cuisine against user preferred cuisines.

    1.0 = direct match, 0.5 = partial/related, 0.3 = no match.
    """
    if not user_cuisines:
        return 0.7  # user has no preferences set — neutral-positive

    # venue_cuisine may be a JSON array string like '["asian", "italian"]'
    raw_cuisine = venue_cuisine or ""
    try:
        parsed = json.loads(raw_cuisine)
        if isinstance(parsed, list):
            venue_cuisines_l = {c.lower() for c in parsed}
        else:
            venue_cuisines_l = {str(parsed).lower()}
    except (json.JSONDecodeError, TypeError):
        venue_cuisines_l = {raw_cuisine.lower()} if raw_cuisine else set()

    user_l = {c.lower() for c in user_cuisines}
    tags_l = {t.lower() for t in venue_tags}

    # Direct match (any venue cuisine in user prefs)
    if venue_cuisines_l & user_l:
        return 1.0
    # Check tags for any preferred cuisine
    if user_l & tags_l:
        return 0.9

    # Related-cuisine mapping (simplified)
    _related: dict[str, set[str]] = {
        "japanese": {"asian", "sushi", "ramen"},
        "chinese": {"asian", "wok"},
        "korean": {"asian"},
        "thai": {"asian"},
        "vietnamese": {"asian"},
        "italian": {"european", "pizza", "pasta"},
        "french": {"european"},
        "georgian": {"caucasian", "кавказская"},
        "armenian": {"caucasian", "кавказская"},
        "uzbek": {"central_asian", "среднеазиатская"},
        "японская": {"азиатская", "суши"},
        "китайская": {"азиатская", "вок"},
        "итальянская": {"европейская", "пицца"},
        "грузинская": {"кавказская"},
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

    return _clamp(score)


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
    """
    if affinity is None:
        return 0.5

    visit_count = affinity.get("visit_count", 0)
    positive = affinity.get("positive_feedback_count", 0)
    negative = affinity.get("negative_feedback_count", 0)

    if visit_count == 0:
        return 0.5

    total_feedback = positive + negative
    if total_feedback == 0:
        # Visited but no feedback — slightly positive (they came back or neutral)
        return _clamp(0.5 + min(visit_count, 5) * 0.05)

    ratio = positive / total_feedback
    # Scale: 0.0 (all negative) → 1.0 (all positive), with visit boost
    base = ratio
    # Boost for repeat visits (up to +0.15 for 5+ visits)
    visit_boost = min(visit_count, 5) * 0.03
    return _clamp(base + visit_boost)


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
                for d in matched:
                    dname = (d.get("name") or "").lower()
                    ddesc = (d.get("description") or "").lower()
                    dcat = (d.get("category") or "").lower()
                    for kw in keywords:
                        if kw in dname or kw in ddesc or kw in dcat:
                            covered.add(kw)
                kw_coverage = len(covered) / len(keywords)
        else:
            matched = []
            goal_fit = 0.0

        # Get affinity record
        venue_id = venue.get("id")
        aff = affinities.get(venue_id) if venue_id else None

        # Compute all 9 scores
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

        # Build result
        sv = ScoredVenue(
            venue=venue,
            scores=scores,
            total_score=total,
            distance_km=dist_km,
            eta_minutes=eta,
            matched_dishes=matched,
            is_familiar=is_familiar,
        )

        # Hard allergen filter
        if scores.restriction_safety < 0.3:
            sv.rejection_reason = "allergen_risk"

        results.append(sv)

    # Sort: non-rejected first by total_score DESC, then rejected
    results.sort(
        key=lambda sv: (sv.rejection_reason is None, sv.total_score),
        reverse=True,
    )

    return results
