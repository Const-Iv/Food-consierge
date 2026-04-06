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

import logging
from collections import defaultdict
from typing import Callable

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
