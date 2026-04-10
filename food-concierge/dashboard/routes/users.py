"""Bot users list."""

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


@router.get("/users", response_class=HTMLResponse)
async def users_list(request: Request):
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT u.id, u.username, u.phone, u.onboarding_done,
                   u.budget_min, u.budget_max, u.preferred_cuisines,
                   u.restrictions, u.home_address, u.created_at,
                   u.role,
                   p.platform, p.platform_id
            FROM users u
            LEFT JOIN user_platforms p ON p.user_id = u.id
            ORDER BY u.id DESC
        """) as cur:
            rows = [dict(r) for r in await cur.fetchall()]

        async with db.execute(
            "SELECT user_id, COUNT(*) as cnt FROM feedback_events GROUP BY user_id"
        ) as cur:
            fb_map = {r[0]: r[1] for r in await cur.fetchall()}

    for r in rows:
        r["feedback_count"] = fb_map.get(r["id"], 0)
        try:
            r["cuisines_list"] = json.loads(r["preferred_cuisines"] or "[]")
        except Exception:
            r["cuisines_list"] = []

    return templates.TemplateResponse(request, "users.html", {
        "users": rows,
        "total": len(rows),
    })
