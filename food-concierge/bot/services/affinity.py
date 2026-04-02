"""
Affinity scoring service.

Calculates a [0.0, 1.0] score per user-venue pair based on:
  - visit frequency (40%)
  - feedback ratio (30%)
  - recency of last visit (30%)

Does NOT replace learning.py — that module handles raw incremental updates.
This module owns the *formula-based* score recalculation and decay.
"""

from __future__ import annotations
from datetime import datetime, timezone

import aiosqlite

from bot.db.database import get_db_path


# ── Pure scoring formula ─────────────────────────────────────────


def calculate_affinity_score(
    visit_count: int,
    positive: int,
    negative: int,
    days_since_visit: float | None,
) -> float:
    """
    Calculate affinity score from raw signals.

    Formula:
        visit_factor   = min(visit_count / 5.0, 1.0)
        feedback_factor = (positive - negative) / max(positive + negative, 1)
        recency_factor  = max(0.0, 1.0 - days_since_visit / 60.0)
                          if days_since_visit is not None else 0.0
        score = 0.4 * visit_factor + 0.3 * feedback_factor + 0.3 * recency_factor

    Returns value clamped to [0.0, 1.0], rounded to 4 decimal places.
    Returns 0.0 when all inputs are zero / None.
    """
    if visit_count == 0 and positive == 0 and negative == 0 and days_since_visit is None:
        return 0.0

    visit_factor = min(visit_count / 5.0, 1.0)

    total_feedback = positive + negative
    feedback_factor = (positive - negative) / max(total_feedback, 1)

    if days_since_visit is not None:
        recency_factor = max(0.0, 1.0 - days_since_visit / 60.0)
    else:
        recency_factor = 0.0

    score = 0.4 * visit_factor + 0.3 * feedback_factor + 0.3 * recency_factor
    score = max(0.0, min(1.0, score))
    return round(score, 4)


# ── DB helpers ───────────────────────────────────────────────────


def _days_since(last_visited_at: str | None) -> float | None:
    """Return fractional days between last_visited_at (ISO string) and now UTC."""
    if not last_visited_at:
        return None
    try:
        dt = datetime.fromisoformat(last_visited_at.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - dt
        return delta.total_seconds() / 86400.0
    except (ValueError, TypeError):
        return None


# ── Async DB operations ──────────────────────────────────────────


async def recalc_venue_affinity(user_id: int, venue_id: int) -> float:
    """
    Read the user_venue_affinity row, recalculate score using the formula,
    persist it, and return the new score.
    Creates the row if it does not exist yet.
    """
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row

        # Ensure row exists
        await db.execute(
            "INSERT OR IGNORE INTO user_venue_affinity (user_id, venue_id) VALUES (?, ?)",
            (user_id, venue_id),
        )
        await db.commit()

        async with db.execute(
            "SELECT visit_count, positive_feedback_count, negative_feedback_count, last_visited_at "
            "FROM user_venue_affinity WHERE user_id = ? AND venue_id = ?",
            (user_id, venue_id),
        ) as cursor:
            row = await cursor.fetchone()

        visit_count = row["visit_count"] or 0
        positive = row["positive_feedback_count"] or 0
        negative = row["negative_feedback_count"] or 0
        days = _days_since(row["last_visited_at"])

        score = calculate_affinity_score(visit_count, positive, negative, days)

        await db.execute(
            "UPDATE user_venue_affinity SET affinity_score = ? WHERE user_id = ? AND venue_id = ?",
            (score, user_id, venue_id),
        )
        await db.commit()

    return score


async def update_affinity_from_visit(user_id: int, venue_id: int) -> float:
    """
    Record a visit: increment visit_count, set last_visited_at to now,
    then recalculate and persist the affinity score.
    Returns the new score.
    """
    async with aiosqlite.connect(get_db_path()) as db:
        # Ensure row exists
        await db.execute(
            "INSERT OR IGNORE INTO user_venue_affinity (user_id, venue_id) VALUES (?, ?)",
            (user_id, venue_id),
        )
        await db.execute(
            "UPDATE user_venue_affinity "
            "SET visit_count = visit_count + 1, "
            "    last_visited_at = datetime('now') "
            "WHERE user_id = ? AND venue_id = ?",
            (user_id, venue_id),
        )
        await db.commit()

    return await recalc_venue_affinity(user_id, venue_id)


async def decay_all_affinities(decay_factor: float = 0.95, min_days_idle: int = 30) -> int:
    """
    Apply time-based decay: multiply affinity_score by *decay_factor* for every
    row whose last_visited_at is older than *min_days_idle* days (or NULL).
    Returns the number of rows updated.
    """
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "UPDATE user_venue_affinity "
            "SET affinity_score = affinity_score * ? "
            "WHERE last_visited_at < datetime('now', ? || ' days') "
            "   OR last_visited_at IS NULL",
            (decay_factor, f"-{min_days_idle}"),
        )
        await db.commit()
        return cursor.rowcount
