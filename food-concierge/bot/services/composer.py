"""
Composer: selects final set of venue cards from ranked candidates.
Handles familiar/new balance, diversity constraints, and quality thresholds.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict

from bot.services.ranking import ScoredVenue, ScoreBreakdown
from bot.services.confidence import (
    VenueConfidence,
    ConfidenceLevel,
    format_risk_note,
)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class RecommendationCard:
    venue: dict                         # original venue data
    relationship_type: str              # "familiar" or "new"
    relationship_label: str             # "Ваше место" or "Новое место" etc.
    total_score: float
    distance_km: float
    eta_minutes: int
    avg_check: int
    fit_explanation: str                # short "why it fits" text
    fit_bullets: list[str]              # structured reasons
    matched_dishes: list[dict]
    menu_options: list[dict] = field(default_factory=list)  # filled later
    risk_note: str | None = None        # from confidence service
    confidence_level: str = "medium"    # "high"/"medium"/"low"
    phone: str | None = None
    maps_url: str | None = None
    url_2gis: str | None = None
    url_yandex: str | None = None
    score_breakdown: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TARGET_CARDS = 3
DEFAULT_MAX_CARDS = 6
MIN_CARDS = 2
FAMILIAR_RATIO = 2 / 3         # 2 familiar + 1 new for 3 cards
MIN_TOTAL_SCORE = 0.25          # below this — don't recommend
DIVERSITY_MIN_DISTANCE_KM = 0.3  # cards should be at least this far apart


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Quick haversine for diversity check."""
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _venue_coords(venue: dict) -> tuple[float, float] | None:
    lat = venue.get("lat")
    lon = venue.get("lon")
    if lat is not None and lon is not None:
        return (float(lat), float(lon))
    return None


def _venue_cuisine(venue: dict) -> str:
    """Extract primary cuisine tag from venue dict."""
    import json as _json
    cuisine = venue.get("cuisine") or ""
    tags = venue.get("tags_json") or ""
    if isinstance(tags, str):
        try:
            tags = _json.loads(tags)
        except Exception:
            tags = {}
    if isinstance(tags, dict):
        cuisines = tags.get("cuisines") or tags.get("cuisine") or []
        if cuisines:
            return (cuisines[0] if isinstance(cuisines, list) else str(cuisines)).lower().strip()
    return cuisine.lower().strip()


def _venue_price_band(venue: dict) -> str:
    """Bucket avg_check into price bands."""
    avg = venue.get("avg_check") or 0
    if avg <= 600:
        return "budget"
    if avg <= 1200:
        return "mid"
    if avg <= 2500:
        return "upper_mid"
    return "premium"


# ---------------------------------------------------------------------------
# Fit explanation generation
# ---------------------------------------------------------------------------

_DIMENSION_LABELS: dict[str, str] = {
    "distance": "близко",
    "budget_fit": "в бюджете",
    "context_fit": "подходит по формату",
    "menu_coverage": "есть подходящие блюда",
    "restriction_safety": "безопасно по ограничениям",
    "preference_match": "подходит по кухне",
    "reliability": "надёжные данные",
    "service_fit": "укладывается по времени",
    "personal_affinity": "проверенное вами место",
}


def _generate_fit_explanation(scores: ScoreBreakdown) -> str:
    """Generate a short natural-language explanation from top scoring dimensions."""
    scored_dims = []
    for dim, label in _DIMENSION_LABELS.items():
        value = getattr(scores, dim, 0.0)
        scored_dims.append((value, label))

    scored_dims.sort(key=lambda x: -x[0])
    top = [label for value, label in scored_dims[:3] if value >= 0.6]

    if not top:
        return "Может подойти"
    if len(top) == 1:
        return top[0].capitalize()

    # "Близко, подходит по кухне и в бюджете"
    result = top[0].capitalize()
    if len(top) == 2:
        result += " и " + top[1]
    else:
        result += ", " + top[1] + " и " + top[2]
    return result


def _build_fit_bullets(scores: ScoreBreakdown, eta: int) -> list[str]:
    """Build 2-4 structured reasons based on score values."""
    bullets: list[str] = []

    if scores.distance >= 0.8:
        bullets.append(f"Рядом — {eta} мин")
    if scores.budget_fit >= 0.8:
        bullets.append("В рамках бюджета")
    if scores.preference_match >= 0.7:
        bullets.append("Подходит по кухне")
    if scores.menu_coverage >= 0.7:
        bullets.append("Есть блюда по вашему запросу")
    if scores.restriction_safety >= 0.9:
        bullets.append("Безопасно по вашим ограничениям")
    if scores.personal_affinity >= 0.7:
        bullets.append("Вы здесь бывали и оценили")
    if scores.reliability >= 0.8:
        bullets.append("Проверенные данные о меню")

    # Ensure at least 2 bullets
    if len(bullets) < 2:
        if scores.context_fit >= 0.7 and "Подходит по формату" not in bullets:
            bullets.append("Подходит по формату")
        if scores.service_fit >= 0.7 and len(bullets) < 2:
            bullets.append("Укладывается по времени")

    # FR-11.2: truncate long bullets (max 60 chars)
    bullets = [b[:57] + "…" if len(b) > 60 else b for b in bullets]

    return bullets[:4]


# ---------------------------------------------------------------------------
# Card builder
# ---------------------------------------------------------------------------

def _build_card(
    scored: ScoredVenue,
    confidence: VenueConfidence | None,
    relationship_type: str,
    hard_restrictions: list[str] | None = None,
) -> RecommendationCard:
    """Build a single RecommendationCard from a ScoredVenue."""
    venue = scored.venue

    # Relationship label
    if relationship_type == "familiar":
        relationship_label = "Ваше место"
    elif scored.total_score >= 0.7:
        relationship_label = "Стоит попробовать"
    else:
        relationship_label = "Новое место"

    from bot.services.explainer import build_explanation
    explanation = build_explanation(
        venue=venue,
        scores=scored.scores,
        confidence=confidence,
        eta_minutes=scored.eta_minutes,
        relationship_type=relationship_type,
        hard_restrictions=hard_restrictions,
    )
    fit_explanation = explanation.short
    fit_bullets = explanation.bullets
    risk_note = explanation.risk_note
    confidence_level = confidence.level.value if confidence else "medium"

    return RecommendationCard(
        venue=venue,
        relationship_type=relationship_type,
        relationship_label=relationship_label,
        total_score=scored.total_score,
        distance_km=scored.distance_km,
        eta_minutes=scored.eta_minutes,
        avg_check=venue.get("avg_check") or 0,
        fit_explanation=fit_explanation,
        fit_bullets=fit_bullets,
        matched_dishes=scored.matched_dishes,
        risk_note=risk_note,
        confidence_level=confidence_level,
        phone=venue.get("phone"),
        maps_url=venue.get("maps_url"),
        url_2gis=venue.get("url_2gis"),
        url_yandex=venue.get("url_yandex"),
        score_breakdown=asdict(scored.scores),
    )


# ---------------------------------------------------------------------------
# Diversity filter
# ---------------------------------------------------------------------------

def apply_diversity_filter(
    cards: list[ScoredVenue],
    min_dist_km: float,
    max_same_cuisine: int = 2,
    max_same_price_band: int = 2,
) -> list[ScoredVenue]:
    """Filter venues for diversity:

    - Geographic: keep cards >= min_dist_km apart (existing logic)
    - Cuisine: max max_same_cuisine cards with same cuisine
    - Price band: max max_same_price_band cards in same price band

    Input must be sorted by total_score DESC. Higher-scored venues are kept.
    """
    if not cards:
        return cards

    kept: list[ScoredVenue] = []
    cuisine_counts: dict[str, int] = {}
    price_band_counts: dict[str, int] = {}

    for candidate in cards:
        c_coords = _venue_coords(candidate.venue)

        # Geo check (existing logic)
        too_close = False
        if c_coords is not None:
            for already in kept:
                a_coords = _venue_coords(already.venue)
                if a_coords is None:
                    continue
                dist = _haversine_km(c_coords[0], c_coords[1], a_coords[0], a_coords[1])
                if dist < min_dist_km:
                    too_close = True
                    break
        if too_close:
            continue

        # Cuisine diversity check
        cuisine = _venue_cuisine(candidate.venue)
        if cuisine and cuisine_counts.get(cuisine, 0) >= max_same_cuisine:
            continue

        # Price band diversity check
        band = _venue_price_band(candidate.venue)
        if price_band_counts.get(band, 0) >= max_same_price_band:
            continue

        kept.append(candidate)
        if cuisine:
            cuisine_counts[cuisine] = cuisine_counts.get(cuisine, 0) + 1
        price_band_counts[band] = price_band_counts.get(band, 0) + 1

    return kept


# ---------------------------------------------------------------------------
# Composition scoring (FR-10.4)
# ---------------------------------------------------------------------------

def _composition_score(card: RecommendationCard, sv: ScoredVenue) -> float:
    """Composite score for card ordering per FR-10.4."""
    if card.relationship_type == "familiar":
        affinity = getattr(sv, "personal_affinity", None) or 0.0
        return 0.75 * card.total_score + 0.25 * affinity
    else:
        exploration = getattr(sv, "exploration_score", None) or 0.0
        return 0.70 * card.total_score + 0.30 * exploration


# ---------------------------------------------------------------------------
# Main composition
# ---------------------------------------------------------------------------

def compose_recommendations(
    scored_venues: list[ScoredVenue],
    confidences: dict[int, VenueConfidence],
    user_query: str,
    discovery_pref: str = "balanced",
    max_cards: int = DEFAULT_MAX_CARDS,
    hard_restrictions: list[str] | None = None,
) -> list[RecommendationCard]:
    """Select and compose the final set of recommendation cards.

    Steps:
    1. Filter out rejected, INSUFFICIENT confidence, and low-score venues.
    2. Split into familiar / new pools.
    3. Select target mix (2 familiar + 1 new by default).
    4. Apply diversity filter.
    5. Build and order cards.
    """
    # --- Step 1: filter ---
    pool: list[ScoredVenue] = []
    for sv in scored_venues:
        if sv.rejection_reason:
            continue

        venue_id = sv.venue.get("id")
        conf = confidences.get(venue_id) if venue_id else None
        if conf and conf.level == ConfidenceLevel.INSUFFICIENT:
            continue

        if sv.total_score < MIN_TOTAL_SCORE:
            continue

        pool.append(sv)

    if not pool:
        return []

    # --- Step 2: split ---
    familiar = [sv for sv in pool if sv.is_familiar]
    new = [sv for sv in pool if not sv.is_familiar]

    # Both lists are already sorted by total_score DESC from ranking
    familiar.sort(key=lambda sv: -sv.total_score)
    new.sort(key=lambda sv: -sv.total_score)

    # --- Step 3: select target mix ---
    if discovery_pref == "more_new":
        target_familiar = 1
        target_new = TARGET_CARDS - target_familiar  # 2
    elif discovery_pref == "more_familiar":
        target_familiar = TARGET_CARDS
        target_new = 0
    else:  # "balanced" (default)
        target_familiar = round(TARGET_CARDS * FAMILIAR_RATIO)  # 2
        target_new = TARGET_CARDS - target_familiar  # 1

    selected_familiar = familiar[:target_familiar]
    selected_new = new[:target_new]

    # Fill shortages
    shortage = TARGET_CARDS - len(selected_familiar) - len(selected_new)
    if shortage > 0:
        # Try to fill from the pool that has extras
        remaining_familiar = familiar[len(selected_familiar):]
        remaining_new = new[len(selected_new):]
        fillers = sorted(
            remaining_familiar + remaining_new,
            key=lambda sv: -sv.total_score,
        )
        for filler in fillers:
            if shortage <= 0:
                break
            selected_familiar.append(filler) if filler.is_familiar else selected_new.append(filler)
            shortage -= 1

    all_selected = selected_familiar + selected_new
    if len(all_selected) < MIN_CARDS:
        # Return what we have, even if below target
        pass

    # --- Step 4: diversity ---
    # Sort all by score for diversity filtering (higher scores kept)
    all_selected.sort(key=lambda sv: -sv.total_score)
    diverse = apply_diversity_filter(all_selected, DIVERSITY_MIN_DISTANCE_KM)

    # If diversity removed too many, backfill from pool up to TARGET_CARDS
    if len(diverse) < TARGET_CARDS:
        used_ids = {sv.venue.get("id") for sv in diverse}
        for sv in pool:
            if len(diverse) >= TARGET_CARDS:
                break
            if sv.venue.get("id") not in used_ids:
                diverse.append(sv)
                used_ids.add(sv.venue.get("id"))

    # --- Step 4b: backfill extras up to max_cards ---
    used_ids = {sv.venue.get("id") for sv in diverse}
    extras: list[ScoredVenue] = []
    if max_cards > len(diverse):
        for sv in pool:
            if len(diverse) + len(extras) >= max_cards:
                break
            if sv.venue.get("id") not in used_ids:
                extras.append(sv)
                used_ids.add(sv.venue.get("id"))

    # --- Step 5: build cards and order ---
    # Pre-compute composition scores per FR-10.4 before building cards
    _comp_scores: dict[int, float] = {}
    for sv in diverse + extras:
        venue_id = sv.venue.get("id")
        if venue_id:
            affinity = getattr(sv, "personal_affinity", None) or 0.0
            exploration = getattr(sv, "exploration_score", None) or 0.0
            if sv.is_familiar:
                _comp_scores[venue_id] = 0.75 * sv.total_score + 0.25 * affinity
            else:
                _comp_scores[venue_id] = 0.70 * sv.total_score + 0.30 * exploration

    familiar_cards: list[RecommendationCard] = []
    new_cards: list[RecommendationCard] = []

    for sv in diverse + extras:
        venue_id = sv.venue.get("id")
        conf = confidences.get(venue_id) if venue_id else None
        rel_type = "familiar" if sv.is_familiar else "new"
        card = _build_card(sv, conf, rel_type, hard_restrictions=hard_restrictions)

        if rel_type == "familiar":
            familiar_cards.append(card)
        else:
            new_cards.append(card)

    # Each group sorted by composition score DESC (FR-10.4)
    familiar_cards.sort(key=lambda c: -_comp_scores.get(c.venue.get("id", -1), c.total_score))
    new_cards.sort(key=lambda c: -_comp_scores.get(c.venue.get("id", -1), c.total_score))

    if discovery_pref == "more_familiar" and not familiar_cards and familiar:
        preferred = familiar[0]
        venue_id = preferred.venue.get("id")
        conf = confidences.get(venue_id) if venue_id else None
        familiar_cards = [_build_card(preferred, conf, "familiar", hard_restrictions=hard_restrictions)]
        new_cards = new_cards[: max(0, TARGET_CARDS - 1)]

    final_cards = familiar_cards + new_cards

    # Ensure explanation diversity — shuffle if top-2 start identically
    if len(final_cards) >= 2:
        first_words = [c.fit_explanation.split()[0] if c.fit_explanation else "" for c in final_cards[:2]]
        if first_words[0] == first_words[1] and first_words[0]:
            # Swap second and third if available
            if len(final_cards) >= 3:
                final_cards[1], final_cards[2] = final_cards[2], final_cards[1]

    return final_cards
