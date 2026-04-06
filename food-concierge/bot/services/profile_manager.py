"""
ProfileManager — manages user affinity layers and feedback backpropagation.

Wraps existing DB queries with higher-level logic:
- get_profile(): returns merged user profile with affinity map
- record_feedback(): updates venue + dish affinities from meal feedback
- record_visit(): marks visit confirmed, boosts venue affinity
- get_affinity_for_venues(): returns {venue_id: score} for ranking

Affinity score range: -1.0 to 1.0
  positive_feedback_count → +0.2 per rating
  negative_feedback_count → -0.3 per rating (floored at -1.0)
  visit_confirmed → +0.1 (uncapped)
"""
from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass, field

from bot.db.database import get_db_path
from bot.db.queries import (
    get_user_venue_affinity,
    update_user_venue_affinity,
    increment_venue_affinity,
    update_dish_affinity,
    get_user_affinity_map,
    get_user_affinities,
)

logger = logging.getLogger(__name__)


@dataclass
class UserProfile:
    user_id: int
    budget_max: float | None = None
    preferred_cuisines: list[str] = field(default_factory=list)
    hard_restrictions: list[str] = field(default_factory=list)
    soft_exclusions: list[str] = field(default_factory=list)
    discovery_pref: str = "balanced"   # balanced / more_new / more_familiar
    affinity_map: dict[int, float] = field(default_factory=dict)  # venue_id → score


@dataclass
class FeedbackSignal:
    user_id: int
    venue_id: int | None
    venue_name: str
    rating: int                  # 1 = positive, -1 = negative, 0 = neutral
    dish_names: list[str] = field(default_factory=list)
    cuisine: str = ""
    visit_confirmed: bool = False


async def get_affinity_for_venues(user_id: int, venue_ids: list[int]) -> dict[int, float]:
    """Return {venue_id: affinity_score} for the given venues. Missing → 0.0."""
    if not user_id or not venue_ids:
        return {}
    full_map = await get_user_affinity_map(user_id)
    return {vid: full_map.get(vid, 0.0) for vid in venue_ids}


async def record_feedback(signal: FeedbackSignal) -> None:
    """
    Update affinity from a feedback signal.
    Called after user rates a meal or confirms a visit.
    """
    if signal.rating != 0 and signal.venue_name:
        try:
            await increment_venue_affinity(signal.user_id, signal.venue_name, signal.rating)
        except Exception as exc:
            logger.error("profile_manager: increment_venue_affinity failed: %s", exc)

    # Update dish-level affinities
    for dish_name in signal.dish_names:
        if dish_name:
            try:
                await update_dish_affinity(signal.user_id, dish_name, signal.cuisine, signal.rating)
            except Exception as exc:
                logger.error("profile_manager: update_dish_affinity failed: %s", exc)

    # Visit confirmed: small additional boost regardless of rating
    if signal.visit_confirmed and signal.venue_id is not None:
        try:
            affinity = await get_user_venue_affinity(signal.user_id, signal.venue_id)
            current = (affinity or {}).get("affinity_score", 0.0)
            new_score = min(1.0, current + 0.1)
            await update_user_venue_affinity(
                signal.user_id,
                signal.venue_id,
                affinity_score=new_score,
                visit_count=(affinity or {}).get("visit_count", 0) + 1,
            )
        except Exception as exc:
            logger.error("profile_manager: visit_confirmed boost failed: %s", exc)

    logger.info(
        "profile_manager: feedback recorded user=%s venue=%s rating=%d visit=%s",
        signal.user_id, signal.venue_name, signal.rating, signal.visit_confirmed,
    )


def save_restrictions(user_id: int, hard: list[str], soft: list[str], strictness_level: str | None = None) -> None:
    """Persist user restrictions to user_restrictions table (sync)."""
    try:
        with sqlite3.connect(get_db_path()) as _db:
            _db.execute(
                """INSERT INTO user_restrictions (user_id, hard_restrictions, soft_exclusions, strictness_level, updated_at)
                   VALUES (?, ?, ?, ?, datetime('now'))
                   ON CONFLICT(user_id) DO UPDATE SET
                       hard_restrictions=excluded.hard_restrictions,
                       soft_exclusions=excluded.soft_exclusions,
                       strictness_level=excluded.strictness_level,
                       updated_at=excluded.updated_at""",
                (user_id, json.dumps(hard), json.dumps(soft), strictness_level),
            )
    except Exception as _e:
        logger.warning("save_restrictions failed for user_id=%s: %s", user_id, _e)


def load_restrictions(user_id: int) -> dict | None:
    """Load user restrictions from user_restrictions table (sync). Returns None if not found."""
    try:
        with sqlite3.connect(get_db_path()) as _db:
            row = _db.execute(
                "SELECT hard_restrictions, soft_exclusions, strictness_level FROM user_restrictions WHERE user_id=?",
                (user_id,),
            ).fetchone()
        if row:
            return {
                "hard_restrictions": json.loads(row[0] or "[]"),
                "soft_exclusions": json.loads(row[1] or "[]"),
                "strictness_level": row[2],
            }
    except Exception as _e:
        logger.warning("load_restrictions failed for user_id=%s: %s", user_id, _e)
    return None


def resolve_signal_conflicts(
    request_restrictions: list[str],
    profile_restrictions: list[str],
    strictness_level: str,
) -> list[str]:
    """Merge request + profile restrictions, higher strictness wins on conflict."""
    merged = set(request_restrictions) | set(profile_restrictions)
    # Remove contradictions: if both "no_meat" and "vegetarian" → keep "vegetarian" (stricter)
    if "vegan" in merged:
        merged -= {"vegetarian", "vegetarian_lacto_ovo", "no_meat", "no_dairy", "no_eggs", "no_fish"}
        merged.add("vegan")
    elif "vegetarian" in merged:
        merged -= {"vegetarian_lacto_ovo", "no_meat"}
        merged.add("vegetarian")
    return sorted(merged)


async def build_user_profile(user: dict) -> UserProfile:
    """Build UserProfile from raw user dict (as stored in DB)."""
    import json as _json
    user_id = user.get("id") or 0
    affinity_map: dict[int, float] = {}
    if user_id:
        try:
            affinity_map = await get_user_affinity_map(user_id)
        except Exception:
            pass

    # Parse preferred_cuisines
    raw_cuisines = user.get("preferred_cuisines") or "[]"
    try:
        cuisines = _json.loads(raw_cuisines) if isinstance(raw_cuisines, str) else list(raw_cuisines)
    except Exception:
        cuisines = []

    # Parse restrictions
    raw_restrictions = user.get("restrictions") or "[]"
    try:
        restrictions = _json.loads(raw_restrictions) if isinstance(raw_restrictions, str) else list(raw_restrictions)
    except Exception:
        restrictions = []

    return UserProfile(
        user_id=user_id,
        budget_max=user.get("budget_max"),
        preferred_cuisines=cuisines,
        hard_restrictions=restrictions,
        discovery_pref=user.get("discovery_pref") or "balanced",
        affinity_map=affinity_map,
    )
