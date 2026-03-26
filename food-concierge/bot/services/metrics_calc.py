"""KPI calculations from events table for the pilot dashboard."""
import aiosqlite
from bot.db.database import get_db_path

async def _count_events(event_name: str, days: int) -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM events WHERE event_name = ? AND event_time > datetime('now', ?)",
            (event_name, f"-{days} days"),
        ) as cursor:
            return (await cursor.fetchone())[0]

async def _total_sessions(days: int) -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM events "
            "WHERE event_name IN ('recommendation_shown', 'degraded_response', 'empty_response') "
            "AND event_time > datetime('now', ?)",
            (f"-{days} days",),
        ) as cursor:
            return (await cursor.fetchone())[0]

async def calculate_acceptance_rate(days: int = 7) -> float:
    total = await _total_sessions(days)
    if total == 0: return 0.0
    cta = await _count_events("cta_clicked", days)
    return round(cta / total, 4)

async def calculate_venue_selection_rate(days: int = 7) -> float:
    total = await _total_sessions(days)
    if total == 0: return 0.0
    selected = await _count_events("venue_selected", days)
    return round(selected / total, 4)

async def calculate_degraded_rate(days: int = 7) -> float:
    total = await _total_sessions(days)
    if total == 0: return 0.0
    degraded = await _count_events("degraded_response", days)
    return round(degraded / total, 4)

async def calculate_positive_fit_rate(days: int = 7) -> float:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT rating, COUNT(*) FROM feedback_events "
            "WHERE created_at > datetime('now', ?) GROUP BY rating",
            (f"-{days} days",),
        ) as cursor:
            counts = {row[0]: row[1] for row in await cursor.fetchall()}
    positive = counts.get(1, 0)
    total = sum(counts.values())
    if total == 0: return 0.0
    return round(positive / total, 4)

async def calculate_rqi(days: int = 7) -> float:
    acceptance = await calculate_acceptance_rate(days)
    venue_sel = await calculate_venue_selection_rate(days)
    fit_rate = await calculate_positive_fit_rate(days)
    degraded = await calculate_degraded_rate(days)
    rqi = 0.30 * acceptance + 0.15 * venue_sel + 0.20 * fit_rate - 0.10 * degraded
    return round(max(0.0, min(1.0, rqi)), 4)

async def get_wau(days: int = 7) -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT COUNT(DISTINCT user_id) FROM events "
            "WHERE event_time > datetime('now', ?) AND user_id IS NOT NULL",
            (f"-{days} days",),
        ) as cursor:
            return (await cursor.fetchone())[0]

async def get_dashboard_metrics(days: int = 7) -> dict:
    return {
        "wau": await get_wau(days),
        "acceptance_rate": await calculate_acceptance_rate(days),
        "venue_selection_rate": await calculate_venue_selection_rate(days),
        "degraded_rate": await calculate_degraded_rate(days),
        "positive_fit_rate": await calculate_positive_fit_rate(days),
        "rqi": await calculate_rqi(days),
        "period_days": days,
    }
