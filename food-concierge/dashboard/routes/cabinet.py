# food-concierge/dashboard/routes/cabinet.py
import random
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path
from dashboard.auth import require_role
from bot.db.cabinet_queries import (
    get_owned_venues, search_venues_for_claim,
    create_venue_ownership, get_venue_phone,
)

router = APIRouter(prefix="/cabinet", tags=["cabinet"])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))

# In-memory SMS code store (replace with Redis in production)
_sms_codes: dict[tuple[int, int], str] = {}


def _cabinet_context(request: Request, user: dict, venues: list, **extra) -> dict:
    return {
        "request": request,
        "user": user,
        "venues": venues,
        "current_venue_id": extra.get("current_venue_id"),
        "page": extra.get("page", ""),
        **extra,
    }


@router.get("/my-venues")
async def my_venues(request: Request, user: dict = Depends(require_role("venue_owner"))):
    venues = await get_owned_venues(user["user_id"])
    return templates.TemplateResponse(
        "cabinet/my_venues.html",
        _cabinet_context(request, user, venues, page="my_venues"),
    )


@router.get("/verify-venue")
async def verify_venue_page(
    request: Request, q: str = "", user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    results = None
    if q.strip():
        results = await search_venues_for_claim(q.strip())
    return templates.TemplateResponse(
        "cabinet/verify_venue.html",
        _cabinet_context(request, user, venues, page="verify", q=q, results=results,
                         sms_sent=False, venue_id=None, masked_phone=None, error=None),
    )


@router.post("/verify-venue/send-code")
async def send_sms_code(
    request: Request, venue_id: int = Form(...),
    user: dict = Depends(require_role("venue_owner")),
):
    phone = await get_venue_phone(venue_id)
    if not phone:
        return RedirectResponse(url="/cabinet/verify-venue?error=no_phone", status_code=303)
    code = f"{random.randint(1000, 9999)}"
    _sms_codes[(user["user_id"], venue_id)] = code
    print(f"[SMS STUB] Code {code} for venue {venue_id} to {phone}")
    venues = await get_owned_venues(user["user_id"])
    masked = phone[:4] + "***" + phone[-2:] if len(phone) > 6 else phone
    return templates.TemplateResponse(
        "cabinet/verify_venue.html",
        _cabinet_context(request, user, venues, page="verify",
                         q="", results=None, sms_sent=True,
                         venue_id=venue_id, masked_phone=masked, error=None),
    )


@router.post("/verify-venue/confirm")
async def confirm_sms_code(
    request: Request, venue_id: int = Form(...), code: str = Form(...),
    user: dict = Depends(require_role("venue_owner")),
):
    expected = _sms_codes.get((user["user_id"], venue_id))
    if not expected or code.strip() != expected:
        venues = await get_owned_venues(user["user_id"])
        phone = await get_venue_phone(venue_id)
        masked = phone[:4] + "***" + phone[-2:] if phone and len(phone) > 6 else (phone or "")
        return templates.TemplateResponse(
            "cabinet/verify_venue.html",
            _cabinet_context(request, user, venues, page="verify",
                             q="", results=None, sms_sent=True,
                             venue_id=venue_id, masked_phone=masked, error="Неверный код"),
        )
    _sms_codes.pop((user["user_id"], venue_id), None)
    await create_venue_ownership(user["user_id"], venue_id, "sms")
    return RedirectResponse(url=f"/cabinet/venues/{venue_id}/card", status_code=303)
