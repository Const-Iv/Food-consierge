"""
Admin API — management without direct DB access.
Auth: X-Admin-Key header (from env ADMIN_API_KEY).
"""
import json
import logging
import os

import aiosqlite
from fastapi import APIRouter, HTTPException, Request

from bot.db.database import get_db_path
from bot.db.events import get_events, get_event_counts
from api.schemas import ConfigUpdate

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin", tags=["admin"])


def _check_admin_auth(request: Request) -> None:
    expected = os.environ.get("ADMIN_API_KEY", "")
    if not expected:
        raise HTTPException(status_code=503, detail="Admin API not configured")
    provided = request.headers.get("X-Admin-Key", "")
    if provided != expected:
        raise HTTPException(status_code=403, detail="Forbidden")


@router.get("/review-queue")
async def get_review_queue(request: Request, status: str = "pending"):
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM review_queue WHERE status = ? ORDER BY created_at DESC LIMIT 100",
            (status,),
        ) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
    return {"items": rows, "count": len(rows)}


@router.post("/review-queue/{item_id}/resolve", status_code=204)
async def resolve_review_item(item_id: int, request: Request):
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE review_queue SET status='resolved', resolved_at=CURRENT_TIMESTAMP WHERE id=?",
            (item_id,),
        )
        await db.commit()


@router.get("/config")
async def get_config(request: Request):
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT key, value FROM config ORDER BY key") as cur:
            rows = [dict(r) for r in await cur.fetchall()]
    return {"config": rows}


@router.post("/config", status_code=204)
async def update_config(body: ConfigUpdate, request: Request):
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        for key, value in body.updates.items():
            await db.execute(
                "INSERT INTO config (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP",
                (key, value),
            )
        await db.commit()


@router.get("/metrics")
async def get_metrics(request: Request, days: int = 7):
    _check_admin_auth(request)
    counts = await get_event_counts(days=days)
    return {"days": days, "event_counts": counts}


@router.get("/venues/{venue_id}/inspect")
async def inspect_venue(venue_id: int, request: Request):
    """Return latest recommendation snapshot for a venue."""
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT rc.*, rr.context_json, rr.query_text, rr.created_at as req_time
               FROM recommendation_candidates rc
               JOIN recommendation_requests rr ON rc.request_id = rr.id
               WHERE rc.venue_id = ?
               ORDER BY rc.id DESC LIMIT 1""",
            (venue_id,),
        ) as cur:
            row = await cur.fetchone()
            candidate = dict(row) if row else {}

    events = await get_events(venue_id=venue_id, limit=20)
    return {"venue_id": venue_id, "latest_candidate": candidate, "recent_events": events}
