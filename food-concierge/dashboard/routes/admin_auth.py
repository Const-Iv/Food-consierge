"""Admin password-based login/logout for the dashboard."""

import os
from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from dashboard.auth import create_admin_session

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))

_ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin")
_COOKIE_NAME = "admin_session"
_COOKIE_MAX_AGE = 30 * 24 * 3600  # 30 days


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, error: str = ""):
    return templates.TemplateResponse("login.html", {"request": request, "error": error})


@router.post("/login")
async def login_submit(request: Request, password: str = Form(...)):
    if password == _ADMIN_PASSWORD:
        token = create_admin_session()
        response = RedirectResponse(url="/dashboard", status_code=303)
        response.set_cookie(
            _COOKIE_NAME,
            token,
            max_age=_COOKIE_MAX_AGE,
            httponly=True,
            samesite="lax",
        )
        return response
    return RedirectResponse(url="/login?error=1", status_code=303)


@router.get("/logout")
async def logout():
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(_COOKIE_NAME)
    response.delete_cookie("dashboard_user_id")
    response.delete_cookie("cabinet_session")
    return response
