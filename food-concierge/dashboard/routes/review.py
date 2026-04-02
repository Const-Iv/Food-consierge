"""Review queue management page."""

from __future__ import annotations
from fastapi import APIRouter, Depends, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from bot.services.review_scanner import (
    scan_quality_issues,
    get_review_queue,
    update_review_status,
    _count_open_issues,
)
from bot.db.audit import log_audit
from dashboard.auth import require_role

router = APIRouter(dependencies=[Depends(require_role("admin", "moderator"))])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


@router.get("/review", response_class=HTMLResponse)
async def review_page(request: Request, severity: str | None = None):
    """Render the review queue with optional severity filter."""
    items = await get_review_queue(status=None, severity=severity)
    counts = await _count_open_issues(["P0", "P1", "P2", "P3"])

    return templates.TemplateResponse("review.html", {
        "request": request,
        "items": items,
        "counts": counts,
        "current_severity": severity,
    })


@router.post("/review/scan")
async def trigger_scan():
    """Run a quality scan and redirect back to the review page."""
    await scan_quality_issues()
    return RedirectResponse(url="/review", status_code=303)


@router.post("/review/{review_id}/action")
async def review_action(review_id: int, action: str = Form(...)):
    """
    Handle review action: 'fixed' sets status to resolved,
    'suppressed' sets status to suppressed (and deactivates venue).
    """
    status_map = {
        "fixed": "resolved",
        "suppressed": "suppressed",
    }
    status = status_map.get(action, "resolved")
    await update_review_status(review_id, status)
    await log_audit("status_change", "review_queue", review_id, old_value={"action": action}, new_value={"status": status}, actor="admin")
    return RedirectResponse(url="/review", status_code=303)
