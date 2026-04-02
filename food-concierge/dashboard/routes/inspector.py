"""Recommendation Inspector — search and drill into individual recommendation requests."""

from __future__ import annotations
import json
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

import aiosqlite
from bot.db.database import get_db_path
from dashboard.auth import require_role

router = APIRouter(dependencies=[Depends(require_role("admin", "analyst"))])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _format_trace_value(value) -> str:
    if value in (None, "", [], {}):
        return "—"
    if isinstance(value, list):
        return ", ".join(str(item) for item in value) or "—"
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _build_inspector_trace(snapshot_context: dict, response_cards: list[dict], candidates: list[dict]) -> list[dict]:
    intent = snapshot_context.get("query_intent")
    if not isinstance(intent, dict):
        intent = {}

    rejection_counts: dict[str, int] = {}
    for candidate in candidates:
        reason = candidate.get("rejection_reason")
        if reason:
            rejection_counts[reason] = rejection_counts.get(reason, 0) + 1

    selected_venues = []
    for card in response_cards:
        matched_dishes = []
        for dish in (card.get("matched_dishes") or [])[:3]:
            if not isinstance(dish, dict):
                continue
            matched_dishes.append(
                {
                    "name": dish.get("name") or "—",
                    "reasons": _format_trace_value(dish.get("match_reasons") or []),
                    "strength": dish.get("match_strength") or 0,
                }
            )

        selected_venues.append(
            {
                "name": card.get("name") or f"venue:{card.get('venue_id')}",
                "search_stage": card.get("search_stage") or snapshot_context.get("search_stage") or "nearby",
                "matched_dishes": matched_dishes,
            }
        )

    return [
        {
            "title": "parsed intent",
            "items": [
                {"label": "dietary_flags", "value": _format_trace_value(intent.get("dietary_flags"))},
                {"label": "meal_slots", "value": _format_trace_value(intent.get("meal_slots"))},
                {"label": "course_tags", "value": _format_trace_value(intent.get("course_tags"))},
                {"label": "allowed_item_types", "value": _format_trace_value(intent.get("allowed_item_types"))},
                {"label": "service_mode", "value": _format_trace_value(snapshot_context.get("service_mode"))},
                {"label": "time_budget_minutes", "value": _format_trace_value(snapshot_context.get("time_budget_minutes"))},
            ],
        },
        {
            "title": "dish filters",
            "items": [
                {"label": "strict_query", "value": "yes" if intent else "no"},
                {"label": "search_stage", "value": _format_trace_value(snapshot_context.get("search_stage"))},
                {"label": "exact_match_count", "value": _format_trace_value(snapshot_context.get("exact_match_count"))},
                {"label": "dog_friendly", "value": _format_trace_value(snapshot_context.get("dog_friendly"))},
            ],
        },
        {
            "title": "venue selection",
            "items": [
                {"label": "selected_cards", "value": str(len(selected_venues))},
                {"label": "selected_venues", "value": _format_trace_value([venue["name"] for venue in selected_venues])},
                {"label": "rejection_reasons", "value": _format_trace_value(rejection_counts)},
            ],
            "venues": selected_venues,
        },
    ]


@router.get("/inspector", response_class=HTMLResponse)
async def inspector_search(
    request: Request,
    request_id: int | None = None,
    telegram_id: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
):
    """Search recommendation requests with optional filters."""
    results = []
    searched = any([request_id, telegram_id, date_from, date_to])

    if searched:
        async with aiosqlite.connect(get_db_path()) as db:
            db.row_factory = aiosqlite.Row
            conditions = []
            params = []

            if request_id:
                conditions.append("rr.id = ?")
                params.append(request_id)
            if telegram_id:
                conditions.append("up.platform_id = ?")
                params.append(telegram_id)
            if date_from:
                conditions.append("rr.created_at >= ?")
                params.append(date_from)
            if date_to:
                conditions.append("rr.created_at <= ?")
                params.append(date_to + " 23:59:59")

            where = " AND ".join(conditions) if conditions else "1=1"

            query = f"""
                SELECT rr.id, rr.user_id, rr.query_text, rr.created_at,
                       resp.cards_json, resp.model_used, resp.latency_ms,
                       u.username, up.platform_id as telegram_id
                FROM recommendation_requests rr
                LEFT JOIN recommendation_responses resp ON resp.request_id = rr.id
                LEFT JOIN users u ON u.id = rr.user_id
                LEFT JOIN user_platforms up ON up.user_id = u.id AND up.platform = 'telegram'
                WHERE {where}
                ORDER BY rr.created_at DESC
                LIMIT 50
            """
            async with db.execute(query, params) as cur:
                rows = await cur.fetchall()
                for row in rows:
                    r = dict(row)
                    # Count cards
                    cards_count = 0
                    if r.get("cards_json"):
                        try:
                            cards = json.loads(r["cards_json"])
                            cards_count = len(cards) if isinstance(cards, list) else 1
                        except (json.JSONDecodeError, TypeError):
                            pass
                    r["cards_count"] = cards_count
                    results.append(r)

    return templates.TemplateResponse("inspector.html", {
        "request": request,
        "results": results,
        "searched": searched,
        "filters": {
            "request_id": request_id or "",
            "telegram_id": telegram_id or "",
            "date_from": date_from or "",
            "date_to": date_to or "",
        },
    })


@router.get("/inspector/{request_id}", response_class=HTMLResponse)
async def inspector_detail(request: Request, request_id: int):
    """Detail view for a single recommendation request."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row

        # Snapshot
        async with db.execute("""
            SELECT rr.*, u.username, up.platform_id as telegram_id
            FROM recommendation_requests rr
            LEFT JOIN users u ON u.id = rr.user_id
            LEFT JOIN user_platforms up ON up.user_id = u.id AND up.platform = 'telegram'
            WHERE rr.id = ?
        """, (request_id,)) as cur:
            snapshot = await cur.fetchone()

        if not snapshot:
            return HTMLResponse("<h1>Request not found</h1>", status_code=404)

        snapshot = dict(snapshot)
        # Parse context_json
        if snapshot.get("context_json"):
            try:
                snapshot["context"] = json.loads(snapshot["context_json"])
            except (json.JSONDecodeError, TypeError):
                snapshot["context"] = {}
        else:
            snapshot["context"] = {}

        # Response
        async with db.execute("""
            SELECT * FROM recommendation_responses WHERE request_id = ?
        """, (request_id,)) as cur:
            response_row = await cur.fetchone()

        response_data = None
        if response_row:
            response_data = dict(response_row)
            if response_data.get("cards_json"):
                try:
                    response_data["cards"] = json.loads(response_data["cards_json"])
                except (json.JSONDecodeError, TypeError):
                    response_data["cards"] = []
            else:
                response_data["cards"] = []

        # Candidates
        async with db.execute("""
            SELECT rc.*, v.name as venue_name
            FROM recommendation_candidates rc
            JOIN venues v ON v.id = rc.venue_id
            WHERE rc.request_id = ?
            ORDER BY rc.rank ASC
        """, (request_id,)) as cur:
            candidates_rows = await cur.fetchall()

        candidates = []
        for c in candidates_rows:
            cd = dict(c)
            if cd.get("score_breakdown_json"):
                try:
                    cd["score_breakdown"] = json.loads(cd["score_breakdown_json"])
                except (json.JSONDecodeError, TypeError):
                    cd["score_breakdown"] = {}
            else:
                cd["score_breakdown"] = {}
            candidates.append(cd)

        # Feedback events for same user within +/- 1 hour
        feedback = []
        if snapshot.get("user_id"):
            async with db.execute("""
                SELECT * FROM feedback_events
                WHERE user_id = ?
                  AND created_at >= datetime(?, '-1 hour')
                  AND created_at <= datetime(?, '+1 hour')
                ORDER BY created_at DESC
            """, (snapshot["user_id"], snapshot["created_at"], snapshot["created_at"])) as cur:
                feedback = [dict(r) for r in await cur.fetchall()]

    return templates.TemplateResponse("inspector_detail.html", {
        "request": request,
        "snapshot": snapshot,
        "response": response_data,
        "candidates": candidates,
        "feedback": feedback,
        "trace": _build_inspector_trace(
            snapshot.get("context") or {},
            response_data.get("cards") if response_data else [],
            candidates,
        ),
    })
