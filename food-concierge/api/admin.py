"""
Admin API — management without direct DB access.
Auth: X-Admin-Key header (from env ADMIN_API_KEY).
"""
import json
import logging
import os

import aiosqlite
from fastapi import APIRouter, Body, HTTPException, Request
from pydantic import BaseModel as _BaseModel
from typing import Optional as _Optional

from bot.db.database import get_db_path
from bot.db.events import get_events, get_event_counts
from api.schemas import ConfigUpdate


class VenueOverride(_BaseModel):
    name: _Optional[str] = None
    description: _Optional[str] = None
    price_level: _Optional[int] = None
    tags_json: _Optional[str] = None   # raw JSON string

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

        # Enriched inspection fields (FR-14.2): fetch venue row for state fields
        async with db.execute(
            "SELECT is_active, tags_json, source FROM venues WHERE id = ?",
            (venue_id,),
        ) as vcur:
            vrow = await vcur.fetchone()

    venue_data = dict(vrow) if vrow else {}

    # suppression state
    venue_data["suppression_state"] = "suppressed" if not venue_data.get("is_active", 1) else "active"

    # manual override state — check if tags_json contains "manual_override" key
    tags_raw = venue_data.get("tags_json") or "{}"
    try:
        tags = json.loads(tags_raw)
        venue_data["manual_override_state"] = "overridden" if tags.get("manual_override") else "none"
    except Exception:
        venue_data["manual_override_state"] = "unknown"

    # parser version from engine constants (if available)
    try:
        from bot.services.decision_engine import ENGINE_VERSIONS
        venue_data["engine_versions"] = ENGINE_VERSIONS
    except Exception:
        venue_data["engine_versions"] = {}

    # source_type
    venue_data["source_type"] = venue_data.get("source") or "unknown"

    events = await get_events(venue_id=venue_id, limit=20)
    return {
        "venue_id": venue_id,
        "latest_candidate": candidate,
        "recent_events": events,
        **venue_data,
    }


@router.post("/venues/{venue_id}/suppress", status_code=204)
async def suppress_venue(venue_id: int, request: Request):
    """Suppress venue from recommendations (FR-14.1 override/suppress flow)."""
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE venues SET is_active = 0 WHERE id = ?",
            (venue_id,),
        )
        # Log the suppression event
        await db.execute(
            "INSERT OR IGNORE INTO review_queue (item_type, item_id, reason, priority, status) "
            "VALUES ('venue', ?, 'admin_suppressed', 'P1', 'resolved')",
            (venue_id,),
        )
        await db.commit()


@router.post("/venues/{venue_id}/unsuppress", status_code=204)
async def unsuppress_venue(venue_id: int, request: Request):
    """Re-activate a suppressed venue."""
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE venues SET is_active = 1 WHERE id = ?",
            (venue_id,),
        )
        await db.commit()


@router.patch("/venues/{venue_id}/override", status_code=204)
async def override_venue(venue_id: int, body: VenueOverride, request: Request):
    """Override specific venue fields for recommendation tuning."""
    _check_admin_auth(request)
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        return
    fields = ", ".join(f"{k} = ?" for k in updates)
    values = list(updates.values()) + [venue_id]
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(f"UPDATE venues SET {fields} WHERE id = ?", values)
        await db.commit()


@router.get("/recommendation-log")
async def get_recommendation_log(request: Request, limit: int = 50):
    """View recent recommendation decisions (FR-14.1 inspector)."""
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        # Try recommendation_log table, fallback to recommendation_events
        try:
            async with db.execute(
                "SELECT * FROM recommendation_log ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ) as cur:
                rows = [dict(r) for r in await cur.fetchall()]
        except Exception:
            try:
                async with db.execute(
                    "SELECT * FROM recommendation_events ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ) as cur:
                    rows = [dict(r) for r in await cur.fetchall()]
            except Exception:
                rows = []
    return {"items": rows, "count": len(rows)}


@router.get("/incidents")
async def get_incidents(request: Request, status: str = None, limit: int = 50):
    """View safety incidents (AC-9)."""
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        if status:
            async with db.execute(
                "SELECT * FROM safety_incidents WHERE status=? ORDER BY created_at DESC LIMIT ?",
                (status, limit),
            ) as cur:
                rows = [dict(r) for r in await cur.fetchall()]
        else:
            async with db.execute(
                "SELECT * FROM safety_incidents ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ) as cur:
                rows = [dict(r) for r in await cur.fetchall()]
    return {"items": rows, "count": len(rows)}


@router.get("/venues")
async def list_venues(request: Request, active_only: bool = False, limit: int = 200):
    """List venues for admin inspector."""
    _check_admin_auth(request)
    where = "WHERE is_active = 1" if active_only else ""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            f"SELECT id, name, address, venue_type, is_active, price_level FROM venues {where} ORDER BY name LIMIT ?",
            (limit,),
        ) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
    return {"venues": rows, "count": len(rows)}
