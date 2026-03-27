"""Recommendation Inspector — search and drill into individual recommendation requests."""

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
    })
