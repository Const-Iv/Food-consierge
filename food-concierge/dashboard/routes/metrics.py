"""Dashboard metrics page — KPI cards for the pilot."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from bot.services.metrics_calc import get_dashboard_metrics
from bot.services.guardrails import calculate_guardrails
from bot.db.queries import get_venue_count, get_venues_without_menu
from dashboard.auth import require_role

router = APIRouter(dependencies=[Depends(require_role("admin", "analyst"))])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, days: int = 7):
    """Render the main KPI dashboard."""
    metrics = await get_dashboard_metrics(days)
    venue_count = await get_venue_count()
    venues_no_menu = await get_venues_without_menu()
    guardrails = await calculate_guardrails(days)

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "metrics": metrics,
        "venue_count": venue_count,
        "venues_no_menu_count": len(venues_no_menu),
        "guardrails": guardrails,
        "days": days,
    })
