"""Menu freshness page — shows how up-to-date each venue's menu is."""

import json
from datetime import datetime, timezone

import aiosqlite
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from bot.db.database import get_db_path
from dashboard.auth import require_role

router = APIRouter(dependencies=[Depends(require_role("admin", "operator"))])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


async def _get_menu_freshness() -> list[dict]:
    """
    Join venues with their current menus and calculate freshness.
    Returns list sorted by freshness ASC (stalest first).
    """
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT
                v.id,
                v.name,
                v.address,
                v.cuisine,
                m.version,
                m.source,
                m.fetched_at AS menu_created_at,
                COALESCE(m.dish_count, 0) AS dish_count
            FROM venues v
            LEFT JOIN menus m ON m.venue_id = v.id AND m.is_current = 1
            WHERE v.is_active = 1
            ORDER BY m.fetched_at ASC NULLS FIRST
            """
        ) as cursor:
            rows = [dict(r) for r in await cursor.fetchall()]

    now = datetime.now(timezone.utc)
    for row in rows:
        created = row.get("menu_created_at")
        if created:
            try:
                dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                age_days = (now - dt).days
            except (ValueError, TypeError):
                age_days = 999
        else:
            age_days = 999

        row["age_days"] = age_days
        # Freshness percentage: 100% at 0 days, 0% at 30+ days
        row["freshness_pct"] = max(0, min(100, 100 - int(age_days * 100 / 30)))

    return rows


@router.get("/menus", response_class=HTMLResponse)
async def menu_versions(request: Request):
    """Render the menu freshness page."""
    venues = await _get_menu_freshness()

    return templates.TemplateResponse("menu_versions.html", {
        "request": request,
        "venues": venues,
    })
