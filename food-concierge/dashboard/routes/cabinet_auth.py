"""
Venue owner cabinet — email/password authentication routes.

Prefix: /cabinet
"""

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from dashboard.auth import create_session_cookie
from bot.db.cabinet_queries import register_venue_owner, verify_venue_owner_password

router = APIRouter(prefix="/cabinet", tags=["cabinet"])

_templates_dir = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(_templates_dir))

_COOKIE_NAME = "cabinet_session"
_COOKIE_MAX_AGE = 30 * 24 * 3600  # 30 days


# ── Login ──────────────────────────────────────────────────────────────────

@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(
        "cabinet/login.html", {"request": request, "error": None}
    )


@router.post("/login", response_class=HTMLResponse)
async def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
):
    user = await verify_venue_owner_password(email, password)
    if not user:
        return templates.TemplateResponse(
            "cabinet/login.html",
            {"request": request, "error": "Неверный email или пароль"},
            status_code=401,
        )

    token = create_session_cookie(user["id"])
    response = RedirectResponse(url="/cabinet/my-venues", status_code=303)
    response.set_cookie(
        key=_COOKIE_NAME,
        value=token,
        max_age=_COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
    )
    return response


# ── Register ───────────────────────────────────────────────────────────────

@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return templates.TemplateResponse(
        "cabinet/register.html", {"request": request, "error": None}
    )


@router.post("/register", response_class=HTMLResponse)
async def register_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    password_confirm: str = Form(...),
):
    if password != password_confirm:
        return templates.TemplateResponse(
            "cabinet/register.html",
            {"request": request, "error": "Пароли не совпадают"},
            status_code=422,
        )

    if len(password) < 6:
        return templates.TemplateResponse(
            "cabinet/register.html",
            {"request": request, "error": "Пароль должен содержать не менее 6 символов"},
            status_code=422,
        )

    try:
        user_id = await register_venue_owner(email, password)
    except ValueError:
        return templates.TemplateResponse(
            "cabinet/register.html",
            {"request": request, "error": "Этот email уже зарегистрирован"},
            status_code=409,
        )

    token = create_session_cookie(user_id)
    response = RedirectResponse(url="/cabinet/my-venues", status_code=303)
    response.set_cookie(
        key=_COOKIE_NAME,
        value=token,
        max_age=_COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
    )
    return response


# ── Logout ─────────────────────────────────────────────────────────────────

@router.get("/logout")
async def logout():
    response = RedirectResponse(url="/cabinet/login", status_code=303)
    response.delete_cookie(key=_COOKIE_NAME)
    return response
