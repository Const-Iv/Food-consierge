"""Audit log dashboard page."""

from __future__ import annotations
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

import aiosqlite
from bot.db.database import get_db_path
from dashboard.auth import require_role

router = APIRouter(dependencies=[Depends(require_role("admin", "analyst"))])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


@router.get("/audit", response_class=HTMLResponse)
async def audit_page(
    request: Request,
    entity_type: str | None = None,
    action: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    page: int = 1,
):
    """Display audit log with filters."""
    per_page = 50
    offset = (page - 1) * per_page

    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row

        conditions = []
        params = []

        if entity_type:
            conditions.append("entity_type = ?")
            params.append(entity_type)
        if action:
            conditions.append("action = ?")
            params.append(action)
        if date_from:
            conditions.append("created_at >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("created_at <= ?")
            params.append(date_to + " 23:59:59")

        where = " AND ".join(conditions) if conditions else "1=1"

        async with db.execute(f"SELECT COUNT(*) FROM audit_log WHERE {where}", params) as cur:
            total = (await cur.fetchone())[0]

        async with db.execute(
            f"SELECT * FROM audit_log WHERE {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
            params + [per_page, offset],
        ) as cur:
            entries = [dict(r) for r in await cur.fetchall()]

        # Get distinct values for filter dropdowns
        async with db.execute("SELECT DISTINCT entity_type FROM audit_log ORDER BY entity_type") as cur:
            entity_types = [r[0] for r in await cur.fetchall()]
        async with db.execute("SELECT DISTINCT action FROM audit_log ORDER BY action") as cur:
            actions = [r[0] for r in await cur.fetchall()]

    total_pages = max(1, (total + per_page - 1) // per_page)

    return templates.TemplateResponse("audit.html", {
        "request": request,
        "entries": entries,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "entity_types": entity_types,
        "actions": actions,
        "filters": {
            "entity_type": entity_type or "",
            "action": action or "",
            "date_from": date_from or "",
            "date_to": date_to or "",
        },
    })
