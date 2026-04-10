# food-concierge/dashboard/routes/cabinet_stats.py
"""
Venue cabinet — statistics dashboard routes.
"""

import json
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from dashboard.auth import require_role
from dashboard.routes.cabinet import _cabinet_context
from bot.db.cabinet_queries import (
    get_owned_venues,
    get_venue_for_edit,
    get_venue_stats,
    get_venue_stats_daily,
    get_venue_reviews,
    get_venue_top_queries,
)

router = APIRouter(prefix="/cabinet", tags=["cabinet-stats"])
templates = Jinja2Templates(
    directory=str(Path(__file__).resolve().parent.parent / "templates")
)


def _owned_ids(venues: list[dict]) -> set[int]:
    return {v["id"] for v in venues}


def _check_ownership(user: dict, venue_id: int, owned: set[int]) -> bool:
    return user["role"] == "admin" or venue_id in owned


@router.get("/venues/{venue_id}/stats")
async def venue_stats(
    request: Request,
    venue_id: int,
    period: str = "week",
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    venue = await get_venue_for_edit(venue_id)
    if not venue:
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    # Clamp period to allowed values
    if period not in ("today", "week", "month"):
        period = "week"

    stats = await get_venue_stats(venue_id, period)
    daily = await get_venue_stats_daily(venue_id, period)
    reviews = await get_venue_reviews(venue_id, limit=20)
    top_queries = await get_venue_top_queries(venue_id, limit=10)

    return templates.TemplateResponse(
        request,
        "cabinet/stats.html",
        _cabinet_context(
            request, user, venues,
            page="stats",
            current_venue_id=venue_id,
            venue=venue,
            period=period,
            stats=stats,
            daily_json=json.dumps(daily, ensure_ascii=False),
            reviews=reviews,
            top_queries=top_queries,
        ),
    )
