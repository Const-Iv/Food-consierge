"""
Venue occasion suitability scoring.

Layer 3 (Inferred): computes occasion scores from venue tags, type, description, price.
No external data needed -- works on what we already have.

Occasion types: romantic, business, family, celebration, friends, solo, after_work
Each returns 0.0-1.0 suitability score.
"""

from __future__ import annotations

import json
import re
from typing import Any

OCCASION_TYPES = (
    "romantic",
    "business",
    "family",
    "celebration",
    "friends",
    "solo",
    "after_work",
)

# Negative-signal keywords for "low-end / street food" venues
_CASUAL_KEYWORDS = [
    "шашлык", "шаурма", "фаст", "столовая", "пельмен",
    "блинная", "чебурек", "хот-дог", "фуд-корт", "бистро",
]


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def _parse_tags(venue: dict[str, Any]) -> dict[str, Any]:
    """Extract tags_json from venue dict, returning {} on any failure."""
    raw = venue.get("tags_json", "{}")
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except (json.JSONDecodeError, TypeError):
            return {}
    return {}


def _has_tag(tags: dict[str, Any], key: str) -> bool:
    """Check if a tag is present and truthy. Also checks nested 'features' dict."""
    if tags.get(key):
        return True
    features = tags.get("features")
    if isinstance(features, dict) and features.get(key):
        return True
    return False


def _text_fields(venue: dict[str, Any]) -> tuple[str, str]:
    """Return lowered (name, description)."""
    name = (venue.get("name") or "").lower()
    desc = (venue.get("description") or "").lower()
    return name, desc


def _has_casual_signal(name: str, desc: str) -> bool:
    combined = name + " " + desc
    return any(kw in combined for kw in _CASUAL_KEYWORDS)


def _avg_check(venue: dict[str, Any]) -> int | None:
    """Return avg_check as int or None."""
    val = venue.get("avg_check")
    if val is None:
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Per-occasion scorers
# ---------------------------------------------------------------------------

def _score_romantic(venue: dict[str, Any], tags: dict, name: str, desc: str) -> float:
    score = 0.0
    if _has_tag(tags, "romantic"):
        score += 0.3
    if _has_tag(tags, "wine_list"):
        score += 0.2
    if _has_tag(tags, "reservation"):
        score += 0.15
    if _has_tag(tags, "vip_room"):
        score += 0.15
    if _has_tag(tags, "live_music"):
        score += 0.1
    if (venue.get("venue_type") or "") == "restaurant":
        score += 0.1
    check = _avg_check(venue)
    if check is not None and check >= 800:
        score += 0.1
    if _has_tag(tags, "terrace") or _has_tag(tags, "panoramic_view"):
        score += 0.05
    # Penalties
    if _has_casual_signal(name, desc):
        score -= 0.4
    if _has_tag(tags, "karaoke") or _has_tag(tags, "dance_floor"):
        score -= 0.2
    if (venue.get("venue_type") or "") == "delivery":
        score -= 0.15
    return score


def _score_business(venue: dict[str, Any], tags: dict, name: str, desc: str) -> float:
    score = 0.0
    if _has_tag(tags, "business_lunch"):
        score += 0.3
    if _has_tag(tags, "reservation"):
        score += 0.2
    if _has_tag(tags, "wifi"):
        score += 0.15
    if (venue.get("venue_type") or "") == "restaurant":
        score += 0.15
    check = _avg_check(venue)
    if check is not None and check >= 600:
        score += 0.1
    if _has_tag(tags, "vip_room"):
        score += 0.1
    if any(kw in desc for kw in ("бизнес", "деловой")):
        score += 0.05
    # Penalties
    _biz_casual = ["шашлык", "шаурма", "фаст", "столовая"]
    if any(kw in name or kw in desc for kw in _biz_casual):
        score -= 0.3
    if _has_tag(tags, "karaoke") or _has_tag(tags, "hookah") or _has_tag(tags, "dance_floor"):
        score -= 0.2
    if (venue.get("venue_type") or "") == "delivery":
        score -= 0.15
    return score


def _score_family(venue: dict[str, Any], tags: dict, name: str, desc: str) -> float:
    score = 0.0
    if _has_tag(tags, "kids_room"):
        score += 0.35
    if _has_tag(tags, "kids_menu"):
        score += 0.2
    if _has_tag(tags, "kids_friendly"):
        score += 0.15
    if any(kw in desc for kw in ("детск", "детская комната")):
        score += 0.1
    check = _avg_check(venue)
    if check is not None and check < 800:
        score += 0.1
    if _has_tag(tags, "terrace"):
        score += 0.05
    # Penalties
    if _has_tag(tags, "hookah"):
        score -= 0.2
    if _has_tag(tags, "karaoke") or _has_tag(tags, "dance_floor"):
        score -= 0.15
    venue_type = (venue.get("venue_type") or "").lower()
    if venue_type == "bar" or "бар" in desc:
        score -= 0.1
    return score


def _score_celebration(venue: dict[str, Any], tags: dict, name: str, desc: str) -> float:
    score = 0.0
    if _has_tag(tags, "banquet_hall"):
        score += 0.3
    if _has_tag(tags, "vip_room"):
        score += 0.2
    if _has_tag(tags, "reservation"):
        score += 0.15
    if _has_tag(tags, "live_music"):
        score += 0.1
    if _has_tag(tags, "dance_floor") or _has_tag(tags, "karaoke"):
        score += 0.1
    if (venue.get("venue_type") or "") == "restaurant":
        score += 0.1
    check = _avg_check(venue)
    if check is not None and check >= 800:
        score += 0.05
    # Penalties
    _celeb_casual = ["фаст", "столовая"]
    if any(kw in name or kw in desc for kw in _celeb_casual):
        score -= 0.2
    return score


def _score_friends(venue: dict[str, Any], tags: dict, name: str, desc: str) -> float:
    score = 0.0
    if _has_tag(tags, "hookah"):
        score += 0.2
    if _has_tag(tags, "live_music") or _has_tag(tags, "karaoke"):
        score += 0.15
    if _has_tag(tags, "dance_floor"):
        score += 0.1
    if _has_tag(tags, "tv_screens"):
        score += 0.1
    if _has_tag(tags, "terrace"):
        score += 0.1
    if _has_tag(tags, "beer"):
        score += 0.05
    check = _avg_check(venue)
    if check is not None and check < 1000:
        score += 0.05
    return score


def _score_solo(venue: dict[str, Any], tags: dict, name: str, desc: str) -> float:
    score = 0.0
    if _has_tag(tags, "wifi"):
        score += 0.2
    if _has_tag(tags, "breakfast"):
        score += 0.15
    venue_type = (venue.get("venue_type") or "").lower()
    if venue_type in ("cafe", "coffee"):
        score += 0.1
    check = _avg_check(venue)
    if check is not None and check < 600:
        score += 0.1
    if _has_tag(tags, "terrace"):
        score += 0.05
    # Penalty for group-oriented venues
    if any(kw in desc for kw in ("банкет", "большие компании", "групп")):
        score -= 0.1
    return score


def _score_after_work(venue: dict[str, Any], tags: dict, name: str, desc: str) -> float:
    score = 0.0
    if _has_tag(tags, "hookah"):
        score += 0.15
    if _has_tag(tags, "live_music"):
        score += 0.15
    if _has_tag(tags, "beer") or any(kw in desc for kw in ("пив", "коктейл")):
        score += 0.1
    if _has_tag(tags, "terrace"):
        score += 0.1
    if _has_tag(tags, "tv_screens"):
        score += 0.1
    check = _avg_check(venue)
    if check is not None and check < 1200:
        score += 0.05
    return score


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

_SCORERS = {
    "romantic": _score_romantic,
    "business": _score_business,
    "family": _score_family,
    "celebration": _score_celebration,
    "friends": _score_friends,
    "solo": _score_solo,
    "after_work": _score_after_work,
}


def compute_occasion_scores(venue: dict[str, Any]) -> dict[str, float]:
    """Compute suitability scores for all occasion types.

    Args:
        venue: dict with keys from the ``venues`` table
               (name, description, venue_type, avg_check, tags_json, ...).

    Returns:
        Dict mapping occasion name -> score in [0.0, 1.0].
    """
    tags = _parse_tags(venue)
    name, desc = _text_fields(venue)

    return {
        occasion: _clamp(scorer(venue, tags, name, desc))
        for occasion, scorer in _SCORERS.items()
    }


def get_occasion_score(venue: dict[str, Any], occasion: str) -> float:
    """Return the suitability score for a single occasion type.

    Combines Layer 3 (inferred from tags/type/description) with
    Layer 2 (mined from reviews, stored in occasion_json column).
    Formula: max(inferred, review_score) with 60/40 blend when both exist.

    Args:
        venue: dict with venue data.
        occasion: one of OCCASION_TYPES (e.g. "romantic", "business").

    Returns:
        Float in [0.0, 1.0]. Returns 0.0 for unknown occasion types.
    """
    scorer = _SCORERS.get(occasion)
    if scorer is None:
        return 0.0
    tags = _parse_tags(venue)
    name, desc = _text_fields(venue)
    raw_inferred = scorer(venue, tags, name, desc)
    inferred = _clamp(raw_inferred)

    # Layer 2: review-mined occasion scores (from mine_reviews_occasions.py)
    review_score = 0.0
    occasion_raw = venue.get("occasion_json")
    if occasion_raw:
        try:
            occasion_data = json.loads(occasion_raw) if isinstance(occasion_raw, str) else occasion_raw
            if isinstance(occasion_data, dict):
                review_score = float(occasion_data.get(occasion, 0.0))
        except (json.JSONDecodeError, TypeError, ValueError):
            pass

    # If Layer 3 gave a PENALTY (raw < 0), venue is clearly unsuitable —
    # don't let review noise override it (e.g. шашлычная with "уютно" reviews)
    if raw_inferred < -0.1:
        return _clamp(raw_inferred * 0.5 + review_score * 0.2)

    if review_score > 0 and inferred > 0:
        # Both signals: blend 60% inferred + 40% review
        return _clamp(0.6 * inferred + 0.4 * review_score)
    elif review_score > 0:
        # Only review data (no venue tags) — trust reviews but cap at 0.5
        return _clamp(min(review_score, 0.5))
    else:
        # Only inferred (no reviews) — use as-is
        return inferred
