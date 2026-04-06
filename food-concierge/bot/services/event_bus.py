"""
In-process event bus for Food Concierge (FR-13).

Lightweight synchronous pub/sub. Handlers are called in registration order.
Events are also logged at DEBUG level for observability.

Usage:
    from bot.services.event_bus import emit, on

    @on("recommendation_request_created")
    def handle(payload: dict) -> None:
        ...

    emit("recommendation_request_created", {"query": "...", "user_id": 1})
"""
from __future__ import annotations

import json
import logging
import sqlite3
from collections import defaultdict
from typing import Callable

from bot.db.database import get_db_path

logger = logging.getLogger(__name__)

_handlers: dict[str, list[Callable[[dict], None]]] = defaultdict(list)


def on(event_name: str) -> Callable:
    """Decorator: register a synchronous handler for event_name."""
    def decorator(fn: Callable[[dict], None]) -> Callable[[dict], None]:
        _handlers[event_name].append(fn)
        return fn
    return decorator


def emit(event_name: str, payload: dict | None = None) -> None:
    """Emit an event synchronously. Exceptions in handlers are caught and logged."""
    payload = payload or {}
    logger.debug("event:%s payload=%r", event_name, payload)
    for handler in _handlers.get(event_name, []):
        try:
            handler(payload)
        except Exception as exc:
            logger.error("event_bus: handler %s for %s raised: %s", handler.__name__, event_name, exc)


# ---------------------------------------------------------------------------
# Built-in logging handlers — no external dependencies
# ---------------------------------------------------------------------------

@on("candidate_filtered_out")
def _log_filtered(payload: dict) -> None:
    logger.debug(
        "venue_filtered venue_id=%s reason=%s",
        payload.get("venue_id"),
        payload.get("reason"),
    )


@on("candidate_scored")
def _log_scored(payload: dict) -> None:
    logger.debug(
        "venue_scored venue_id=%s score=%.3f",
        payload.get("venue_id"),
        payload.get("score", 0),
    )


@on("response_composed")
def _log_composed(payload: dict) -> None:
    logger.info(
        "response_composed user_id=%s cards=%d status=%s",
        payload.get("user_id"),
        payload.get("card_count", 0),
        payload.get("status"),
    )


# ---------------------------------------------------------------------------
# FR-13.2 reactive handlers
# ---------------------------------------------------------------------------

@on("menu_updated")
def _on_menu_updated(payload: dict) -> None:
    """When venue menu is updated, mark dishes for re-classification review and check menu freshness."""
    venue_id = payload.get("venue_id")
    if not venue_id:
        return
    logger.info(
        "menu_updated venue_id=%s — dishes may need re-classification",
        venue_id,
    )
    # Emit downstream: request re-classification check
    emit("dish_reclassification_needed", {"venue_id": venue_id, "reason": "menu_updated"})

    # Check menu freshness and add to review_queue if stale (> 180 days)
    try:
        with sqlite3.connect(get_db_path()) as _db:
            row = _db.execute(
                "SELECT menu_updated_at FROM venues WHERE id=?", (venue_id,)
            ).fetchone()
        if row and row[0]:
            from datetime import datetime, timezone
            updated = datetime.fromisoformat(row[0])
            if updated.tzinfo is None:
                updated = updated.replace(tzinfo=timezone.utc)
            age_days = (datetime.now(timezone.utc) - updated).days
            if age_days > 180:
                with sqlite3.connect(get_db_path()) as _db:
                    _db.execute(
                        """INSERT OR IGNORE INTO review_queue
                           (entity_type, entity_id, severity, issue_type, description)
                           VALUES ('venue', ?, 'P2', 'stale_menu', 'Menu not updated in over 180 days')""",
                        (venue_id,),
                    )
                logger.info("review_queue: stale_menu added for venue_id=%s (age=%d days)", venue_id, age_days)
    except Exception as _e:
        logger.warning("_on_menu_updated freshness check failed for venue_id=%s: %s", venue_id, _e)


@on("dish_reclassified")
def _on_dish_reclassified(payload: dict) -> None:
    """When a dish is reclassified, invalidate cached menu options for its venue."""
    dish_id = payload.get("dish_id")
    venue_id = payload.get("venue_id")
    logger.info(
        "dish_reclassified dish_id=%s venue_id=%s — menu options cache invalidated",
        dish_id,
        venue_id,
    )
    emit("venue_menu_options_invalidated", {"venue_id": venue_id})


@on("meal_feedback_submitted")
def _on_safety_feedback(payload: dict) -> None:
    """AC-9: create incident if feedback contains safety flag."""
    if not payload.get("safety_flag"):
        return
    venue_id = payload.get("venue_id")
    user_id = payload.get("user_id")
    restriction = payload.get("restriction")
    logger.warning(
        "SAFETY_INCIDENT venue_id=%s user_id=%s restriction=%s — creating review item",
        venue_id, user_id, restriction,
    )
    # Signal to admin pipeline: this needs human review
    emit("safety_incident_created", {
        "venue_id": venue_id,
        "user_id": user_id,
        "restriction": restriction,
        "severity": "high",
    })


@on("safety_incident_created")
def _log_safety_incident(payload: dict) -> None:
    logger.error(
        "SAFETY_INCIDENT created venue_id=%s user_id=%s restriction=%s severity=%s",
        payload.get("venue_id"),
        payload.get("user_id"),
        payload.get("restriction"),
        payload.get("severity"),
    )
    try:
        with sqlite3.connect(get_db_path()) as _db:
            _db.execute(
                """INSERT INTO safety_incidents
                   (incident_type, venue_id, user_id, restriction, severity, details)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    "safety",
                    payload.get("venue_id"),
                    payload.get("user_id"),
                    payload.get("restriction"),
                    payload.get("severity", "high"),
                    json.dumps({k: v for k, v in payload.items()
                                if k not in ("venue_id", "user_id", "restriction", "severity")}),
                ),
            )
    except Exception as _e:
        logger.warning("safety_incidents write failed: %s", _e)
