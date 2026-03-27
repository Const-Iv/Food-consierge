"""Guardrail metrics — threshold monitoring for pilot safety."""

import aiosqlite
from bot.db.database import get_db_path

THRESHOLDS = {
    "safety_complaint_rate": 0.01,      # <1%
    "low_confidence_exposure": 0.15,    # <15%
    "broken_cta_rate": 0.01,            # <1%
    "outdated_menu_rate": 0.10,         # <10%
    "degraded_response_rate": 0.15,     # <15%
}

LABELS = {
    "safety_complaint_rate": "Safety Complaint Rate",
    "low_confidence_exposure": "Low Confidence Exposure",
    "broken_cta_rate": "Broken CTA Rate",
    "outdated_menu_rate": "Outdated Menu Rate",
    "degraded_response_rate": "Degraded Response Rate",
}


async def _safety_complaint_rate(db, days: int) -> float:
    """feedback_events with feedback_type='safety' / total feedback."""
    async with db.execute(
        "SELECT COUNT(*) FROM feedback_events WHERE created_at > datetime('now', ?)",
        (f"-{days} days",),
    ) as cur:
        total = (await cur.fetchone())[0]
    if total == 0:
        return 0.0
    async with db.execute(
        "SELECT COUNT(*) FROM feedback_events "
        "WHERE feedback_type = 'safety' AND created_at > datetime('now', ?)",
        (f"-{days} days",),
    ) as cur:
        safety = (await cur.fetchone())[0]
    return round(safety / total, 4)


async def _low_confidence_exposure(db, days: int) -> float:
    """Events with low_confidence payload / total recommendation_shown events."""
    async with db.execute(
        "SELECT COUNT(*) FROM events "
        "WHERE event_name = 'recommendation_shown' AND event_time > datetime('now', ?)",
        (f"-{days} days",),
    ) as cur:
        total = (await cur.fetchone())[0]
    if total == 0:
        return 0.0
    async with db.execute(
        "SELECT COUNT(*) FROM events "
        "WHERE event_name = 'recommendation_shown' "
        "AND payload LIKE '%low_confidence%' "
        "AND event_time > datetime('now', ?)",
        (f"-{days} days",),
    ) as cur:
        low_conf = (await cur.fetchone())[0]
    return round(low_conf / total, 4)


async def _broken_cta_rate(db, _days: int) -> float:
    """Active venues without any phone or maps_url / total active venues."""
    async with db.execute(
        "SELECT COUNT(*) FROM venues WHERE is_active = 1",
    ) as cur:
        total = (await cur.fetchone())[0]
    if total == 0:
        return 0.0
    async with db.execute(
        "SELECT COUNT(*) FROM venues "
        "WHERE is_active = 1 AND (phone IS NULL OR phone = '') "
        "AND (maps_url IS NULL OR maps_url = '') "
        "AND (yandex_maps_url IS NULL OR yandex_maps_url = '')",
    ) as cur:
        broken = (await cur.fetchone())[0]
    return round(broken / total, 4)


async def _outdated_menu_rate(db, _days: int) -> float:
    """Active venues with stale menu (>30 days) or no menu / total active venues."""
    async with db.execute(
        "SELECT COUNT(*) FROM venues WHERE is_active = 1",
    ) as cur:
        total = (await cur.fetchone())[0]
    if total == 0:
        return 0.0
    async with db.execute(
        "SELECT COUNT(*) FROM venues "
        "WHERE is_active = 1 AND (dishes_json IS NULL OR dishes_json = '[]')",
    ) as cur:
        no_menu = (await cur.fetchone())[0]
    async with db.execute(
        "SELECT COUNT(DISTINCT v.id) FROM venues v "
        "JOIN menus m ON m.venue_id = v.id AND m.is_current = 1 "
        "WHERE v.is_active = 1 AND m.fetched_at < datetime('now', '-30 days')",
    ) as cur:
        stale = (await cur.fetchone())[0]
    outdated = no_menu + stale
    return round(min(outdated, total) / total, 4)


async def _degraded_response_rate(db, days: int) -> float:
    """Degraded responses / total sessions."""
    async with db.execute(
        "SELECT COUNT(*) FROM events "
        "WHERE event_name IN ('recommendation_shown', 'degraded_response', 'empty_response') "
        "AND event_time > datetime('now', ?)",
        (f"-{days} days",),
    ) as cur:
        total = (await cur.fetchone())[0]
    if total == 0:
        return 0.0
    async with db.execute(
        "SELECT COUNT(*) FROM events "
        "WHERE event_name = 'degraded_response' AND event_time > datetime('now', ?)",
        (f"-{days} days",),
    ) as cur:
        degraded = (await cur.fetchone())[0]
    return round(degraded / total, 4)


_CALCULATORS = {
    "safety_complaint_rate": _safety_complaint_rate,
    "low_confidence_exposure": _low_confidence_exposure,
    "broken_cta_rate": _broken_cta_rate,
    "outdated_menu_rate": _outdated_menu_rate,
    "degraded_response_rate": _degraded_response_rate,
}


async def calculate_guardrails(days: int = 7) -> dict:
    """Returns dict with each guardrail: {name: {value, threshold, label, is_ok}}."""
    result = {}
    async with aiosqlite.connect(get_db_path()) as db:
        for name, threshold in THRESHOLDS.items():
            calc_fn = _CALCULATORS[name]
            value = await calc_fn(db, days)
            result[name] = {
                "value": value,
                "threshold": threshold,
                "label": LABELS[name],
                "is_ok": value <= threshold,
            }
    return result


async def check_guardrails(days: int = 7) -> list[dict]:
    """Returns list of breached guardrails with severity."""
    all_guardrails = await calculate_guardrails(days)
    breached = []
    for name, info in all_guardrails.items():
        if not info["is_ok"]:
            ratio = info["value"] / info["threshold"] if info["threshold"] > 0 else 999
            severity = "critical" if ratio >= 2.0 else "warning"
            breached.append({
                "name": name,
                "label": info["label"],
                "value": info["value"],
                "threshold": info["threshold"],
                "severity": severity,
            })
    return breached
