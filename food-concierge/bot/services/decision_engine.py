from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

import aiosqlite

_logger = logging.getLogger(__name__)

from bot.db.database import get_db_path
from bot.services.composer import RecommendationCard, compose_recommendations
from bot.services.confidence import ConfidenceLevel, VenueConfidence, calculate_confidence
from bot.services.dietary import canonicalize_restrictions
from bot.services.dish_matcher import is_exact_match
from bot.services.menu_options import generate_menu_options
from bot.services.ranking import ScoredVenue, rank_venues, load_weights
from bot.services.request_parser import RecommendationRequest, parse_request
from bot.services.venue_filter import haversine_km, is_venue_valid
from bot.services.event_bus import emit
from bot.services.profile_manager import load_restrictions, resolve_signal_conflicts
from bot.services.requirement_expander import ExpandedRequirements, expand_requirements, venue_satisfies_requirements


@dataclass
class EtaConstraint:
    max_minutes: int | None = None
    mode: str = "unknown"            # unknown/limit/minimize
    route_mode: bool = False
    return_required: bool = False


@dataclass
class BudgetConstraint:
    max_rub: int | None = None
    scope: str = "unknown"           # per_person/total/per_option/unknown
    strict: bool = False


@dataclass
class NormalizedRequest:
    query_text: str | None
    location: tuple[float, float] | None = None
    location_source: str | None = None
    anchor_type: str | None = None
    eta_constraint: EtaConstraint = field(default_factory=EtaConstraint)
    budget_constraint: BudgetConstraint = field(default_factory=BudgetConstraint)
    service_mode_required: str | None = None
    service_mode_preferred: str | None = None
    occasion: str | None = None
    party_profile: dict = field(default_factory=dict)
    hard_restrictions: list[str] = field(default_factory=list)
    soft_exclusions: list[str] = field(default_factory=list)
    goal_tags: list[str] = field(default_factory=list)
    familiarity_bias: str | None = None
    clarify_flags: list[str] = field(default_factory=list)
    parser_level_used: str = "structured"
    parser_confidence: float = 1.0
    request_family: str | None = None
    exact_dish: str | None = None
    cuisine_bias: str | None = None


@dataclass
class DecisionCard:
    card: RecommendationCard
    option_roles: list[str] = field(default_factory=list)
    exact_match: bool = False


@dataclass
class DecisionOutcome:
    status: str                        # full/partial/clarify_required/empty
    normalized_request: NormalizedRequest
    cards: list[RecommendationCard] = field(default_factory=list)
    decision_cards: list[DecisionCard] = field(default_factory=list)
    scored_venues: list[ScoredVenue] = field(default_factory=list)
    confidences: dict[int, VenueConfidence] = field(default_factory=dict)
    partial_reason: str | None = None
    response_text: str | None = None
    trace_id: str | None = None
    engine_versions: dict = field(default_factory=dict)


@dataclass
class GoldenCase:
    test_id: str
    type_id: str
    query: str
    parse_target: str


# Centralized confidence & scoring thresholds (FR-9.5)
CONFIG_THRESHOLDS: dict[str, float] = {
    "venue_confidence_baseline": 0.45,
    "venue_confidence_safe_mode": 0.65,
    "dish_confidence_baseline": 0.50,
    "dish_confidence_safe_mode": 0.75,
    "venue_score_admission": 0.52,
    "venue_score_premium": 0.62,
    "venue_score_safe_mode": 0.70,
    "menu_options_min": 2.0,
}

# Component version tags for reproducibility (NFR-9)
ENGINE_VERSIONS: dict[str, str] = {
    "parser": "3.1",
    "ranking": "2.5",
    "composer": "2.2",
    "menu_options": "2.1",
    "dietary": "1.3",
    "thresholds": "1.1",
}

REQUEST_FAMILY_WEIGHTS: dict[str, dict[str, float]] = {
    "T01": {"distance": 0.24, "service_fit": 0.18, "budget_fit": 0.14, "menu_coverage": 0.16, "restriction_safety": 0.1},
    "T02": {"budget_fit": 0.32, "menu_coverage": 0.15, "distance": 0.15},
    "T04": {"restriction_safety": 0.30, "reliability": 0.15, "menu_coverage": 0.15},
    "T05": {"menu_coverage": 0.2, "budget_fit": 0.14, "restriction_safety": 0.12},
    "T06": {"menu_coverage": 0.18, "budget_fit": 0.12, "distance": 0.18},
    "T07": {"menu_coverage": 0.2, "restriction_safety": 0.18, "reliability": 0.1},
    "T08": {"context_fit": 0.18, "distance": 0.18},
    "T09": {"distance": 0.25, "service_fit": 0.12},
    "T10": {"context_fit": 0.22, "reliability": 0.18, "distance": 0.12},
    "T11": {"context_fit": 0.22, "preference_match": 0.14, "budget_fit": 0.1},
    "T12": {"restriction_safety": 0.24, "context_fit": 0.18},
    "T14": {"preference_match": 0.18, "menu_coverage": 0.18},
    "T15": {"menu_coverage": 0.24, "distance": 0.14},
    "T16": {"personal_affinity": 0.14},
    "T17": {"service_fit": 0.16, "context_fit": 0.16},
    "T18": {"menu_coverage": 0.18, "restriction_safety": 0.15},
    "T19": {"restriction_safety": 0.2, "menu_coverage": 0.18, "context_fit": 0.15, "budget_fit": 0.15},
    "T03": {"preference_match": 0.22, "menu_coverage": 0.16, "budget_fit": 0.12},
    "T13": {"context_fit": 0.22, "service_fit": 0.18, "distance": 0.14},
    "T20": {"restriction_safety": 0.20, "menu_coverage": 0.18, "context_fit": 0.14},
}


BLOCKING_CLARIFY_FLAGS: set[str] = {
    "hard_or_soft",
    "which_allergy",
    "which_hard",
    "format_priority",
    "which_dish",
    "goal_required",
    "missing_core_fields",
    "criteria_required",
    "anchor",
    "budget_priority",
    "time_of_day",
    "occasion",
    "budget_scope",
    "actual_party",
}


def _load_dishes_for_venue(venue_id: int) -> list[dict] | None:
    """
    Load dishes from relational tables if available.
    Returns None if no data in dishes table for this venue.
    Falls back to None → caller uses dishes_json.
    """
    try:
        import sqlite3
        path = get_db_path()
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        cur.execute("""
            SELECT
                d.id, d.name, d.description, d.category, d.price as price,
                d.kcal, d.protein_g, d.fat_g, d.carbs_g, d.allergens, d.tags,
                d.is_available,
                dc.entity_type, dc.course_role, dc.can_be_primary_meal, dc.is_alcoholic,
                dc.goal_tags as dc_goal_tags,
                df.contains_meat, df.contains_fish, df.contains_seafood,
                df.contains_dairy, df.contains_egg, df.contains_gluten,
                df.contains_nuts, df.contains_sesame,
                df.contains_animal_broth, df.broth_base_uncertain,
                dcp.fried_flag, dcp.grilled_flag, dcp.smoked_flag
            FROM dishes d
            LEFT JOIN dish_classification dc ON dc.dish_id = d.id
            LEFT JOIN dish_flags df ON df.dish_id = d.id
            LEFT JOIN dish_cooking_profile dcp ON dcp.dish_id = d.id
            WHERE d.venue_id = ? AND d.is_available != 0
            ORDER BY d.id
        """, (venue_id,))

        rows = cur.fetchall()
        conn.close()

        if not rows:
            return None  # No data — use dishes_json fallback

        dishes = []
        for row in rows:
            d = dict(row)
            # Build restriction_flags from boolean columns
            d["restriction_flags"] = {
                "contains_meat": bool(d.pop("contains_meat", False) or False),
                "contains_fish": bool(d.pop("contains_fish", False) or False),
                "contains_seafood": bool(d.pop("contains_seafood", False) or False),
                "contains_dairy": bool(d.pop("contains_dairy", False) or False),
                "contains_egg": bool(d.pop("contains_egg", False) or False),
                "contains_gluten": bool(d.pop("contains_gluten", False) or False),
                "contains_nuts": bool(d.pop("contains_nuts", False) or False),
                "contains_sesame": bool(d.pop("contains_sesame", False) or False),
            }
            # Build hidden_derivatives
            hidden = []
            if d.pop("contains_animal_broth", False):
                hidden.append("meat_broth")
            if d.pop("broth_base_uncertain", False):
                hidden.append("broth_base_uncertain")
            d["hidden_derivatives"] = hidden
            # Build cooking_profile
            d["cooking_profile"] = {
                "fried": bool(d.pop("fried_flag", False) or False),
                "grilled": bool(d.pop("grilled_flag", False) or False),
                "smoked": bool(d.pop("smoked_flag", False) or False),
            }
            # Normalize classification fields
            d["can_be_primary_meal"] = bool(d.get("can_be_primary_meal", False))
            d["is_alcoholic"] = bool(d.get("is_alcoholic", False))
            d["_classified"] = True
            # Clean up None values in flags
            d["restriction_flags"] = {k: v for k, v in d["restriction_flags"].items() if v is not None}
            dishes.append(d)

        return dishes
    except Exception:
        return None  # Any error → fallback to dishes_json


def _midpoint(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def _looks_fast(query_text: str | None) -> bool:
    text = (query_text or "").lower()
    return any(token in text for token in ("быстро", "срочно", "между встреч", "не опоздать", "без очеред"))


def _has_distance_based_eta(query_text: str | None) -> bool:
    text = (query_text or "").lower()
    return any(token in text for token in ("радиус", "метр", "км", "пешком"))


def normalize_request(parsed: RecommendationRequest, user: dict | None = None) -> NormalizedRequest:
    user = user or {}
    user_restrictions = canonicalize_restrictions(_load_json_list(user.get("restrictions")))
    request_restrictions = canonicalize_restrictions(parsed.hard_allergens)
    # FR-4.1: fall back to user_restrictions table if request and profile are both empty
    if not request_restrictions and not user_restrictions:
        user_id = (user or {}).get("id")
        if user_id:
            stored = load_restrictions(user_id)
            if stored:
                user_restrictions = canonicalize_restrictions(stored.get("hard_restrictions", []))
    hard_restrictions = resolve_signal_conflicts(
        request_restrictions, user_restrictions, parsed.strictness_level or ""
    )
    soft_exclusions = list(parsed.soft_exclusions)
    for restriction in hard_restrictions:
        if restriction in soft_exclusions:
            soft_exclusions.remove(restriction)

    location = parsed.location
    location_source = parsed.location_source
    anchor_type = parsed.anchor_type

    if anchor_type == "home" and user.get("home_lat") is not None and user.get("home_lon") is not None:
        location = (float(user["home_lat"]), float(user["home_lon"]))
        location_source = "home"
    elif anchor_type == "office" and user.get("work_lat") is not None and user.get("work_lon") is not None:
        location = (float(user["work_lat"]), float(user["work_lon"]))
        location_source = "work"
    elif anchor_type == "route":
        home = None
        work = None
        if user.get("home_lat") is not None and user.get("home_lon") is not None:
            home = (float(user["home_lat"]), float(user["home_lon"]))
        if user.get("work_lat") is not None and user.get("work_lon") is not None:
            work = (float(user["work_lat"]), float(user["work_lon"]))
        if home and work:
            location = _midpoint(home, work)
            location_source = "route"

    eta_mode = "limit" if parsed.time_budget_min else "unknown"
    if _looks_fast(parsed.query_text):
        eta_mode = "minimize" if parsed.time_budget_min is None else "limit"

    budget_scope = parsed.budget_scope or "unknown"
    if parsed.budget_limit_rub is not None and budget_scope == "unknown":
        budget_scope = "per_person"

    familiarity_bias = parsed.familiarity_bias
    if familiarity_bias is None:
        discovery_pref = user.get("discovery_pref")
        if discovery_pref == "more_new":
            familiarity_bias = "prefer_new"
        elif discovery_pref == "more_familiar":
            familiarity_bias = "prefer_familiar"

    return NormalizedRequest(
        query_text=parsed.query_text,
        location=location,
        location_source=location_source,
        anchor_type=anchor_type,
        eta_constraint=EtaConstraint(
            max_minutes=parsed.time_budget_min,
            mode=eta_mode,
            route_mode=anchor_type == "route",
            return_required="вернуться" in (parsed.query_text or "").lower(),
        ),
        budget_constraint=BudgetConstraint(
            max_rub=parsed.budget_limit_rub,
            scope=budget_scope,
            strict=parsed.request_family in {"T02", "T04", "T07", "T15", "T19"},
        ),
        service_mode_required=parsed.service_mode_required,
        service_mode_preferred=parsed.service_mode_preferred,
        occasion=parsed.occasion_type,
        party_profile={
            "size": parsed.party_size or 1,
            "has_child": parsed.occasion_type == "family" or "family" in (parsed.request_family or ""),
        },
        hard_restrictions=hard_restrictions,
        soft_exclusions=soft_exclusions,
        goal_tags=list(parsed.goal_tags),
        familiarity_bias=familiarity_bias,
        clarify_flags=list(parsed.clarify_flags),
        parser_level_used=parsed.parser_level_used,
        parser_confidence=parsed.parser_confidence,
        request_family=parsed.request_family,
        exact_dish=parsed.exact_dish,
        cuisine_bias=parsed.cuisine_bias,
    )


def _load_json_list(raw: object) -> list[str]:
    if isinstance(raw, list):
        return [str(item) for item in raw]
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(item) for item in parsed]
        except Exception:
            return [raw]
    return []


def _user_for_ranking(user: dict | None, normalized: NormalizedRequest) -> dict:
    base = dict(user or {})
    base.setdefault("preferred_cuisines", "[]")
    base["restrictions"] = json.dumps(normalized.hard_restrictions, ensure_ascii=False)
    if normalized.budget_constraint.max_rub is not None:
        base["budget_max"] = normalized.budget_constraint.max_rub
    # Inject query cuisine bias into preferred_cuisines so ranker scores it
    if normalized.cuisine_bias:
        try:
            existing = json.loads(base.get("preferred_cuisines") or "[]")
        except Exception:
            existing = []
        if normalized.cuisine_bias.lower() not in [c.lower() for c in existing]:
            base["preferred_cuisines"] = json.dumps(
                [normalized.cuisine_bias] + existing, ensure_ascii=False
            )
    return base


def _context_flags(normalized: NormalizedRequest) -> dict:
    return {
        "time_budget_minutes": normalized.eta_constraint.max_minutes,
        "occasion": normalized.occasion,
        "party_size": normalized.party_profile.get("size"),
        "service_mode": normalized.service_mode_required or normalized.service_mode_preferred,
        "query": normalized.query_text or "",
        "goal_tags": normalized.goal_tags,
        "soft_exclusions": normalized.soft_exclusions,
        "exact_dish": normalized.exact_dish,
    }


def _discovery_pref(normalized: NormalizedRequest, user: dict | None) -> str:
    if normalized.familiarity_bias == "prefer_new":
        return "more_new"
    if normalized.familiarity_bias in {"prefer_familiar", "trust"}:
        return "more_familiar"
    return (user or {}).get("discovery_pref") or "balanced"


def _supports_service_mode(venue: dict, service_mode: str | None) -> bool:
    if service_mode is None:
        return True
    raw = venue.get("tags_json") or venue.get("tags") or "{}"
    try:
        tags = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except Exception:
        tags = {}

    if service_mode == "delivery":
        return (
            tags.get("delivery") is True
            or bool(tags.get("chibbis_url"))
            or bool(tags.get("yandex_eda_url"))
            or venue.get("venue_type") == "delivery"
        )
    if service_mode == "takeaway":
        return tags.get("takeaway") is not False
    if service_mode == "dine_in":
        return tags.get("dine_in") is not False and venue.get("venue_type") != "delivery"
    return True


def _load_venue_tags(venue: dict) -> tuple[set[str], dict]:
    raw_tags = venue.get("tags") or "[]"
    try:
        tags_list = json.loads(raw_tags) if isinstance(raw_tags, str) else (raw_tags or [])
    except Exception:
        tags_list = []
    raw_tags_json = venue.get("tags_json") or "{}"
    try:
        tags_json = json.loads(raw_tags_json) if isinstance(raw_tags_json, str) else (raw_tags_json or {})
    except Exception:
        tags_json = {}
    return {str(tag).lower() for tag in tags_list}, tags_json if isinstance(tags_json, dict) else {}


def _effective_eta_minutes(scored: ScoredVenue, normalized: NormalizedRequest) -> int:
    eta = int(scored.eta_minutes or 0)
    if eta <= 0:
        return eta

    tags, tags_json = _load_venue_tags(scored.venue)
    description = (scored.venue.get("description") or "").lower()

    reduction = 0
    if "fast" in tags or "grab-and-go" in description or "быстро" in description:
        reduction += 5
    if tags_json.get("takeaway") is True or "takeaway" in tags:
        reduction += 3
    if normalized.service_mode_required == "takeaway" and tags_json.get("takeaway") is True:
        reduction += 2
    if normalized.service_mode_required == "delivery" and tags_json.get("delivery") is True:
        reduction += 2
    if scored.distance_km <= 0.35:
        reduction += 1

    penalty = 0
    if "slow" in tags or scored.venue.get("venue_type") == "fine_dining":
        penalty += 6

    return max(5, eta - reduction + penalty)


def _pre_filter_venues(
    venues: list[dict],
    normalized: NormalizedRequest,
    anchor_location: tuple[float, float] | None,
    max_radius_km: float | None = None,
) -> list[dict]:
    # Radius is computed once; caller may pass max_radius_km for tiered expansion.
    # Default is 2km (proximity-first), overridden by time/anchor constraints when no explicit value given.
    if max_radius_km is not None:
        _radius = max_radius_km
    elif normalized.eta_constraint.max_minutes and normalized.eta_constraint.max_minutes <= 15:
        _radius = 2.5
    elif normalized.anchor_type in {"home", "office", "route", "metro"}:
        _radius = 6.0
    else:
        _radius = 2.0  # proximity-first default (Stage 2)

    filtered: list[dict] = []
    for venue in venues:
        if not venue.get("is_active", 1):
            continue
        if not is_venue_valid(venue):
            continue
        tags, tags_json = _load_venue_tags(venue)
        _social_context = (
            normalized.party_profile.get("size", 1) > 1
            or normalized.request_family in {"T10", "T11", "T12", "T13"}
            or normalized.occasion in {"meeting", "date", "family", "pair", "friends", "dinner", "lunch"}
            or bool(set(normalized.goal_tags) & {"atmosphere", "quiet", "family_fit"})
        )
        if normalized.service_mode_required is None:
            # Always exclude delivery-only venues unless explicitly requesting delivery
            if venue.get("venue_type") == "delivery":
                continue
            # Exclude venues that explicitly don't support dine_in
            # (dine_in=False means takeaway/delivery-only, not suitable for in-place visits)
            if tags_json.get("dine_in") is False:
                continue
        if not _supports_service_mode(venue, normalized.service_mode_required):
            continue
        if anchor_location and venue.get("lat") is not None and venue.get("lon") is not None:
            distance = haversine_km(anchor_location[0], anchor_location[1], float(venue["lat"]), float(venue["lon"]))
            if distance > _radius:
                continue
        # Data completeness gate: skip venues with no coordinates if anchor known
        if anchor_location and venue.get("lat") is None:
            continue
        # Budget gate: skip venues where avg_check far exceeds budget
        if normalized.budget_constraint.max_rub is not None:
            avg_check = venue.get("avg_check") or 0
            threshold = 1.5 if normalized.budget_constraint.strict else 2.2
            if avg_check > 0 and avg_check > normalized.budget_constraint.max_rub * threshold:
                continue
        # For full_meal intent: require at least 5 dishes
        if getattr(normalized, "intent_consumption", None) == "full_meal":
            _raw_dishes = venue.get("dishes_json") or "[]"
            try:
                _dish_count = len(json.loads(_raw_dishes))
            except Exception:
                _dish_count = 0
            if _dish_count < 5:
                continue
        filtered.append(venue)
    return filtered


def _confidence_reject(confidence: VenueConfidence, normalized: NormalizedRequest) -> bool:
    # Safe mode: T04 or hard allergen restrictions → stricter threshold
    is_safe_mode = (
        normalized.request_family == "T04"
        or "safe" in normalized.goal_tags
        or any(r in normalized.hard_restrictions for r in ["no_nuts", "no_gluten", "no_sesame", "no_dairy"])
    )
    if is_safe_mode:
        # Require at least MEDIUM confidence; reject LOW and INSUFFICIENT
        if confidence.level not in {ConfidenceLevel.HIGH, ConfidenceLevel.MEDIUM}:
            return True
        # Reject if any critical or high-severity risk
        if any(risk.severity in {"critical", "high"} for risk in confidence.risks):
            return True
        return False
    # Baseline mode: only reject INSUFFICIENT
    if confidence.level == ConfidenceLevel.INSUFFICIENT:
        return True
    return any(risk.severity == "critical" for risk in confidence.risks)


def _menu_request_context(normalized: NormalizedRequest) -> dict:
    keywords = [word for word in (normalized.query_text or "").lower().split() if len(word) > 2]
    return {
        "goal_tags": normalized.goal_tags,
        "request_family": normalized.request_family,
        "exact_dish": normalized.exact_dish,
        "keywords": keywords,
        "intent_consumption": getattr(normalized, "intent_consumption", None),
        "party_size": normalized.party_profile.get("size", 1),
        "query_text": normalized.query_text,
    }


def _format_cards_text(cards: list[RecommendationCard], status: str, reason: str | None = None) -> str:
    if not cards:
        if status == "clarify_required":
            return "Нужно уточнение по запросу, чтобы не придумывать неподходящий вариант."
        if reason:
            return reason
        return "Подходящих вариантов сейчас не нашлось."

    lines = []
    for index, card in enumerate(cards, start=1):
        line = f"{index}. {card.relationship_label}: {card.venue.get('name', '')}"
        if card.fit_explanation:
            line += f"\n   {card.fit_explanation}"
        lines.append(line)
    if status == "partial" and reason:
        lines.append(f"\n{reason}")
    return "\n\n".join(lines)


def _requires_clarifier(normalized: NormalizedRequest) -> bool:
    if normalized.request_family == "T20":
        return True
    return bool(set(normalized.clarify_flags) & BLOCKING_CLARIFY_FLAGS)


# Restriction tag → human-readable hint prepended to query text
_RESTRICTION_HINTS: dict[str, str] = {
    "no_meat":     "я не ем мясо",
    "no_poultry":  "я не ем птицу",
    "no_fish":     "я не ем рыбу",
    "no_seafood":  "я не ем морепродукты",
    "no_dairy":    "я не ем молочное",
    "no_gluten":   "без глютена",
    "no_nuts":     "аллергия на орехи",
    "no_sesame":   "без кунжута",
    "vegan":       "я веган",
    "vegetarian":  "я вегетарианец",
    "halal":       "только халяль",
    "kosher":      "только кошер",
}


def _enrich_query_with_profile(query: str, user: dict | None) -> str:
    """Prepend user profile restrictions to the query text before parsing.

    This lets parse_request see the full context — e.g. 'я вегетарианец,
    хочу пообедать' instead of just 'хочу пообедать' — so occasion,
    intent_consumption and hard_allergens are all inferred together.
    """
    if not user:
        return query

    profile_hints: list[str] = []

    # Dietary restrictions from profile
    raw_restrictions = user.get("restrictions") or "[]"
    try:
        restrictions: list[str] = (
            json.loads(raw_restrictions) if isinstance(raw_restrictions, str) else raw_restrictions
        )
    except Exception:
        restrictions = []

    for r in restrictions:
        hint = _RESTRICTION_HINTS.get(r)
        if hint and hint.lower() not in query.lower():
            profile_hints.append(hint)

    # Preferred cuisines (soft signal — helps parse_request pick cuisine_bias)
    raw_cuisines = user.get("preferred_cuisines") or "[]"
    try:
        cuisines: list[str] = (
            json.loads(raw_cuisines) if isinstance(raw_cuisines, str) else raw_cuisines
        )
    except Exception:
        cuisines = []
    if cuisines and not any(c.lower() in query.lower() for c in cuisines):
        if len(cuisines) == 1:
            profile_hints.append(f"предпочитаю {cuisines[0]} кухню")

    if not profile_hints:
        return query

    enriched = ", ".join(profile_hints) + ". " + query
    _logger.debug("enrich_query: %r → %r", query, enriched)
    return enriched


async def run_decision_engine(
    *,
    query: str,
    lat: float | None,
    lon: float | None,
    user: dict | None,
    venues: list[dict],
    affinities: dict[int, dict] | None = None,
    clarifier_data: dict | None = None,
) -> DecisionOutcome:
    # Stage 1: enrich query with user profile before parsing
    enriched_query = _enrich_query_with_profile(query, user)

    parsed = await parse_request(
        query_text=enriched_query,
        lat=lat,
        lon=lon,
        budget_max=(user or {}).get("budget_max"),
        user_profile=user,
        clarifier_data=clarifier_data,
    )
    # Keep original query in normalized.query_text for display purposes
    parsed.query_text = query

    import uuid as _uuid
    _trace_id = str(_uuid.uuid4())[:8]
    normalized = normalize_request(parsed, user)

    # Stage 2: expand normalized request into concrete dish requirements
    expanded_req = expand_requirements(normalized)

    emit("recommendation_request_created", {
        "query": query,
        "user_id": (user or {}).get("id"),
        "request_family": normalized.request_family,
        "hard_restrictions": normalized.hard_restrictions,
        "trace_id": _trace_id,
    })

    if _requires_clarifier(normalized):
        return DecisionOutcome(
            status="clarify_required",
            normalized_request=normalized,
            partial_reason="Запрос противоречивый или неполный; нужен clarifier.",
            response_text=_format_cards_text([], "clarify_required"),
            trace_id=_trace_id,
            engine_versions=ENGINE_VERSIONS,
        )

    anchor_location = normalized.location

    # Stage 2: proximity-first tiered selection.
    # Start at 2km, expand to 5km then 15km only when candidates are insufficient.
    # Time-constrained queries use a fixed radius — no expansion (user has an explicit time budget).
    _MIN_CANDIDATES = 6
    if anchor_location is None or (
        normalized.eta_constraint.max_minutes and normalized.eta_constraint.max_minutes <= 15
    ):
        filtered_venues = _pre_filter_venues(venues, normalized, anchor_location)
    else:
        _tier_radii = (
            (3.0, 6.0, 15.0)
            if normalized.anchor_type in {"home", "office", "route", "metro"}
            else (2.0, 5.0, 15.0)
        )
        filtered_venues = []
        for _r in _tier_radii:
            filtered_venues = _pre_filter_venues(venues, normalized, anchor_location, max_radius_km=_r)
            if len(filtered_venues) >= _MIN_CANDIDATES:
                break

    if not filtered_venues or anchor_location is None:
        return DecisionOutcome(
            status="empty",
            normalized_request=normalized,
            partial_reason="Недостаточно данных для детерминированного подбора.",
            response_text=_format_cards_text([], "empty", "Недостаточно данных для подбора."),
            trace_id=_trace_id,
            engine_versions=ENGINE_VERSIONS,
        )

    # Pre-load today's events for ranking boost
    try:
        from bot.services.venue_enricher import get_venue_events_today_batch
        _vids = [v.get("id") for v in filtered_venues if v.get("id")]
        _events_map = await get_venue_events_today_batch(_vids)
        for v in filtered_venues:
            vid = v.get("id")
            if vid:
                v["_has_events_today"] = bool(_events_map.get(vid))
    except Exception:
        pass

    # Quick pre-filter: for full_meal intent, exclude venues with no food items at all
    if getattr(normalized, "intent_consumption", None) == "full_meal":
        def _has_any_food(venue: dict) -> bool:
            raw = venue.get("dishes_json") or "[]"
            try:
                dishes = json.loads(raw)
            except Exception:
                return False
            if not dishes:
                return False
            has_classified = any(d.get("_classified") for d in dishes)
            if has_classified:
                return any(d.get("can_be_primary_meal", False) or d.get("entity_type") == "food" for d in dishes)
            return True  # can't tell without classification, let through
        filtered_venues = [v for v in filtered_venues if _has_any_food(v)]

    # Stage 2 hard-filter: venue must satisfy expanded dish requirements.
    # Uses dietary exclusions + course-composition rules before scoring.
    # Fail-open: if too few venues pass (< _MIN_CANDIDATES), skip this filter
    # to avoid empty results when dish data is sparse.
    _req_filtered = [v for v in filtered_venues if venue_satisfies_requirements(v, expanded_req)]
    if len(_req_filtered) >= max(3, _MIN_CANDIDATES // 2):
        filtered_venues = _req_filtered
        _logger.debug(
            "requirement_filter: %d → %d venues (restrictions=%s, course=%s)",
            len(filtered_venues) + (len(filtered_venues) - len(_req_filtered)),
            len(filtered_venues),
            normalized.hard_restrictions,
            expanded_req.requires_course_composition,
        )
    else:
        _logger.debug(
            "requirement_filter skipped (only %d/%d pass): restrictions=%s",
            len(_req_filtered), len(filtered_venues), normalized.hard_restrictions,
        )

    hard_restrictions = normalized.hard_restrictions
    menu_context = _menu_request_context(normalized)
    user_for_ranking = _user_for_ranking(user, normalized)

    # AC-6: VenueScore is computed only for venues that have ≥2 valid menu options.
    # Pre-feasibility pass: load dishes and try to build options before ranking.
    _budget_max_pre = normalized.budget_constraint.max_rub or user_for_ranking.get("budget_max") or 2000
    _t04_safe = bool(normalized.hard_restrictions and (
        normalized.request_family == "T04"
        or any(r in normalized.hard_restrictions for r in ["no_nuts", "no_gluten", "no_sesame"])
    ))
    _dishes_cache: dict[int, list[dict]] = {}
    _feasible_ids: set[int] = set()

    for _v in filtered_venues:
        _vid = _v.get("id")
        if _vid is None:
            continue
        _dishes = _load_dishes_for_venue(_vid)
        if _dishes is None:
            _raw = _v.get("dishes_json") or _v.get("delivery_dishes_json") or "[]"
            try:
                _dishes = json.loads(_raw)
            except Exception:
                _dishes = []
        if _t04_safe and _dishes:
            from bot.services.confidence import dishes_safe_for_restrictions
            _safe = dishes_safe_for_restrictions(_dishes, normalized.hard_restrictions, min_confidence=0.65)
            if len(_safe) >= 2:
                _dishes = _safe
        _pre_opts = generate_menu_options(
            dishes=_dishes,
            user_restrictions=hard_restrictions,
            budget_max=_budget_max_pre,
            matched_dishes=[],
            request_context=menu_context,
            soft_exclusions=normalized.soft_exclusions,
        )
        if len(_pre_opts) >= 2:
            _feasible_ids.add(_vid)
            _dishes_cache[_vid] = _dishes
        else:
            emit("candidate_filtered_out", {
                "venue_id": _vid,
                "reason": "insufficient_menu_options_pre_check",
                "options_found": len(_pre_opts),
                "trace_id": _trace_id,
            })

    filtered_venues = [v for v in filtered_venues if v.get("id") in _feasible_ids]

    _db_weights = await load_weights()
    _family_weights = REQUEST_FAMILY_WEIGHTS.get(normalized.request_family or "", None)
    weights = {**_db_weights, **(_family_weights or {})}
    scored = rank_venues(
        venues=filtered_venues,
        user_lat=anchor_location[0],
        user_lon=anchor_location[1],
        user=user_for_ranking,
        query=query,
        context_flags=_context_flags(normalized),
        affinities=affinities or {},
        weights=weights,
        budget_max_override=normalized.budget_constraint.max_rub,
        request_family=normalized.request_family,
    )

    for _sv in scored:
        emit("candidate_scored", {
            "venue_id": _sv.venue.get("id"),
            "score": _sv.total_score,
            "distance_km": getattr(_sv, "distance_km", None),
            "trace_id": _trace_id,
        })

    confidences: dict[int, VenueConfidence] = {}
    options_by_venue: dict[int, list[dict]] = {}

    for sv in scored:
        venue_id = sv.venue.get("id")
        if venue_id is None:
            continue
        sv.eta_minutes = _effective_eta_minutes(sv, normalized)

        confidence = calculate_confidence(sv.venue, hard_restrictions, sv.matched_dishes)
        confidences[venue_id] = confidence

        if _confidence_reject(confidence, normalized):
            sv.rejection_reason = sv.rejection_reason or "low_confidence"
            continue

        if normalized.exact_dish and not any(is_exact_match(d, normalized.exact_dish) for d in sv.matched_dishes):
            sv.rejection_reason = sv.rejection_reason or "exact_dish_missing"
            continue

        if (
            normalized.eta_constraint.max_minutes
            and not _has_distance_based_eta(normalized.query_text)
            and sv.eta_minutes > normalized.eta_constraint.max_minutes
        ):
            sv.rejection_reason = sv.rejection_reason or "too_slow"
            continue

        # Use cached dishes from pre-feasibility pass (AC-6)
        dishes = _dishes_cache.get(venue_id)
        if dishes is None:
            dishes = []

        options = generate_menu_options(
            dishes=dishes,
            user_restrictions=hard_restrictions,
            budget_max=normalized.budget_constraint.max_rub or user_for_ranking.get("budget_max") or 2000,
            matched_dishes=sv.matched_dishes,
            request_context=menu_context,
            soft_exclusions=normalized.soft_exclusions,
        )
        if len(options) < 2:
            sv.rejection_reason = sv.rejection_reason or "insufficient_menu_options"
            continue

        if normalized.budget_constraint.strict and normalized.budget_constraint.max_rub is not None:
            if any(option.total_price > normalized.budget_constraint.max_rub for option in options):
                sv.rejection_reason = sv.rejection_reason or "budget_exceeded_strict"
                continue

        options_by_venue[venue_id] = [
            {
                "role": option.role,
                "role_label": option.role_label,
                "items": [{"name": item.dish_name, "price": item.price} for item in option.items],
                "total_price": option.total_price,
            }
            for option in options
        ]

    cards = compose_recommendations(
        scored_venues=scored,
        confidences=confidences,
        user_query=query,
        discovery_pref=_discovery_pref(normalized, user),
        hard_restrictions=normalized.hard_restrictions or None,
    )

    decision_cards: list[DecisionCard] = []
    hydrated_cards: list[RecommendationCard] = []
    for card in cards:
        venue_id = card.venue.get("id")
        if venue_id is None or venue_id not in options_by_venue:
            continue
        card.menu_options = options_by_venue[venue_id]
        hydrated_cards.append(card)
        decision_cards.append(
            DecisionCard(
                card=card,
                option_roles=[option["role"] for option in card.menu_options],
                exact_match=bool(
                    normalized.exact_dish
                    and any(
                        is_exact_match({"name": item["name"]}, normalized.exact_dish)
                        for option in card.menu_options
                        for item in option["items"]
                    )
                ),
            )
        )

    if not hydrated_cards:
        return DecisionOutcome(
            status="empty",
            normalized_request=normalized,
            scored_venues=scored,
            confidences=confidences,
            partial_reason="Сильных валидных карточек не нашлось.",
            response_text=_format_cards_text([], "empty", "Сильных валидных карточек не нашлось."),
            trace_id=_trace_id,
            engine_versions=ENGINE_VERSIONS,
        )

    status = "full" if len(hydrated_cards) >= 3 else "partial"
    reason = None
    if status == "partial":
        reason = "Нашлись только частично подходящие варианты, без мусорного добивания выдачи."

    emit("response_composed", {
        "user_id": (user or {}).get("id"),
        "card_count": len(hydrated_cards),
        "status": status,
        "request_family": normalized.request_family,
        "trace_id": _trace_id,
    })

    # Log recommendation decision (FR-14.1)
    try:
        async with aiosqlite.connect(get_db_path()) as _db:
            await _db.execute(
                """INSERT INTO recommendation_log
                   (trace_id, user_id, query_text, request_family,
                    hard_restrictions, strictness_level, card_count, status,
                    rejection_reasons, engine_versions)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    _trace_id,
                    (user or {}).get("id"),
                    normalized.query_text,
                    normalized.request_family,
                    json.dumps(normalized.hard_restrictions),
                    getattr(normalized, "strictness_level", None),
                    len(hydrated_cards),
                    status,
                    json.dumps({}),
                    json.dumps(ENGINE_VERSIONS),
                ),
            )
            await _db.commit()
    except Exception as _e:
        _logger.warning("recommendation_log write failed: %s", _e)

    return DecisionOutcome(
        status=status,
        normalized_request=normalized,
        cards=hydrated_cards,
        decision_cards=decision_cards,
        scored_venues=scored,
        confidences=confidences,
        partial_reason=reason,
        response_text=_format_cards_text(hydrated_cards, status, reason),
        trace_id=_trace_id,
        engine_versions=ENGINE_VERSIONS,
    )
