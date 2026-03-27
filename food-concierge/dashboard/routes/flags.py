"""Feature flags admin UI."""

from fastapi import APIRouter, Depends, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

import aiosqlite
from bot.db.database import get_db_path
from bot.services.feature_flags import get_all_flags, set_flag
from bot.db.audit import log_audit
from dashboard.auth import require_role

router = APIRouter(dependencies=[Depends(require_role("admin"))])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


@router.get("/flags", response_class=HTMLResponse)
async def flags_page(request: Request):
    """Display all feature flags with inline edit."""
    flags = await get_all_flags()
    return templates.TemplateResponse("flags.html", {
        "request": request,
        "flags": flags,
    })


@router.post("/flags")
async def create_flag(
    name: str = Form(...),
    value: str = Form(...),
    description: str = Form(""),
):
    """Create a new feature flag."""
    name = name.strip().lower().replace(" ", "_")
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT OR IGNORE INTO feature_flags (name, value, description) VALUES (?, ?, ?)",
            (name, value.strip(), description.strip()),
        )
        await db.commit()
    await log_audit(
        "create", "feature_flag", 0,
        new_value={"name": name, "value": value, "description": description},
        actor="admin",
    )
    return RedirectResponse(url="/flags", status_code=303)


@router.post("/flags/{flag_name}")
async def update_flag(flag_name: str, value: str = Form(...)):
    """Update a single flag value."""
    # Get old value for audit
    flags = await get_all_flags()
    old_val = next((f["value"] for f in flags if f["name"] == flag_name), None)

    await set_flag(flag_name, value)
    await log_audit(
        "edit", "feature_flag", 0,
        old_value={"name": flag_name, "value": old_val},
        new_value={"name": flag_name, "value": value},
        actor="admin",
    )
    return RedirectResponse(url="/flags", status_code=303)
