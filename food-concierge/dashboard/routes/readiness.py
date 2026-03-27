"""Launch readiness dashboard page."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from bot.services.launch_readiness import check_readiness, LAUNCH_CRITERIA
from dashboard.auth import require_role

router = APIRouter(dependencies=[Depends(require_role("admin"))])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


CATEGORY_LABELS = {
    "catalog": "Catalog Quality",
    "recommendations": "Recommendation Quality",
    "ux": "User Experience",
    "risk": "Risk & Safety",
}

CRITERION_LABELS = {
    "min_venues": "Active Venues",
    "menu_coverage_pct": "Menu Coverage (%)",
    "cta_coverage_pct": "CTA Coverage (%)",
    "phone_coverage_pct": "Phone Coverage (%)",
    "three_cards_pct": "3-Card Responses (%)",
    "two_cards_pct": "2+ Card Responses (%)",
    "low_confidence_pct": "Low Confidence Exposure (%)",
    "onboarding_completion_pct": "Onboarding Completion (%)",
    "first_result_pct": "First Result Success (%)",
    "acceptance_pct": "Acceptance Rate (%)",
    "broken_cta_pct": "Broken CTA (%)",
    "safety_complaints": "Safety Complaints",
}


@router.get("/readiness", response_class=HTMLResponse)
async def readiness_page(request: Request):
    """Render the launch readiness checklist."""
    readiness = await check_readiness()

    # Compute overall readiness
    total_checks = 0
    passed_checks = 0
    for category, checks in readiness.items():
        for criterion, info in checks.items():
            total_checks += 1
            if info["passed"]:
                passed_checks += 1

    overall_pct = round(passed_checks / total_checks * 100) if total_checks > 0 else 0

    return templates.TemplateResponse("readiness.html", {
        "request": request,
        "readiness": readiness,
        "category_labels": CATEGORY_LABELS,
        "criterion_labels": CRITERION_LABELS,
        "total_checks": total_checks,
        "passed_checks": passed_checks,
        "overall_pct": overall_pct,
    })
