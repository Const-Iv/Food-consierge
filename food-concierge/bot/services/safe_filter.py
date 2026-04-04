"""Safe mode filtering — only pass high-confidence venues when user has strict restrictions."""

import json
import logging

from bot.services.dietary import canonicalize_restrictions

logger = logging.getLogger(__name__)

# Confidence thresholds per PRD
SAFE_MODE_VENUE_CONFIDENCE = 0.65
SAFE_MODE_DISH_CONFIDENCE = 0.75
NORMAL_VENUE_CONFIDENCE = 0.45
NORMAL_DISH_CONFIDENCE = 0.50

# Restrictions that trigger stricter filtering
STRICT_RESTRICTIONS = {
    "no_dairy",
    "no_gluten",
    "vegan",
    "no_nuts",
    "no_seafood",
    "no_fish",
    "no_eggs",
    "no_soy",
    "no_sesame",
    "no_celery",
}


def has_strict_restrictions(user: dict) -> bool:
    """Check if user has restrictions that require careful filtering."""
    try:
        restrictions = json.loads(user.get("restrictions") or "[]")
    except Exception:
        restrictions = []
    restrictions = canonicalize_restrictions(restrictions)
    return bool(set(restrictions) & STRICT_RESTRICTIONS)


def get_confidence_thresholds(user: dict) -> tuple[float, float]:
    """Return (venue_threshold, dish_threshold) based on user's mode."""
    safe_mode = user.get("safe_mode", 0) or 0
    if safe_mode or has_strict_restrictions(user):
        return SAFE_MODE_VENUE_CONFIDENCE, SAFE_MODE_DISH_CONFIDENCE
    return NORMAL_VENUE_CONFIDENCE, NORMAL_DISH_CONFIDENCE


def filter_by_confidence(venues: list[dict], venue_threshold: float, dish_threshold: float) -> list[dict]:
    """Filter venues and dishes by confidence thresholds."""
    filtered = []
    for v in venues:
        # Venue-level confidence (use avg of ratings as proxy if no explicit confidence)
        venue_conf = v.get("confidence", 1.0)
        if isinstance(venue_conf, (int, float)) and venue_conf < venue_threshold:
            continue

        # Filter matched dishes by confidence
        matched = v.get("matched_dishes", [])
        if matched:
            safe_dishes = []
            for d in matched:
                dish_conf = d.get("confidence", 1.0)
                if isinstance(dish_conf, (int, float)) and dish_conf < dish_threshold:
                    continue
                safe_dishes.append(d)
            if not safe_dishes:
                continue
            v = {**v, "matched_dishes": safe_dishes}

        filtered.append(v)

    return filtered


def apply_safe_mode(venues: list[dict], user: dict) -> tuple[list[dict], str | None]:
    """
    Apply safe mode filtering. Returns (filtered_venues, risk_note).
    risk_note is a warning string if safe mode reduced results, None otherwise.
    """
    venue_thresh, dish_thresh = get_confidence_thresholds(user)
    original_count = len(venues)
    filtered = filter_by_confidence(venues, venue_thresh, dish_thresh)
    removed = original_count - len(filtered)

    risk_note = None
    if removed > 0:
        safe_on = user.get("safe_mode", 0) or 0
        if safe_on:
            risk_note = f"🛡 Безопасный режим: отфильтровано {removed} заведений с низкой уверенностью по составу"
        elif has_strict_restrictions(user):
            risk_note = f"⚠️ Из-за ваших ограничений отфильтровано {removed} заведений с неподтверждённым составом"

    return filtered, risk_note
