# food-concierge/dashboard/routes/cabinet.py
import json
import os
import random
import shutil
import uuid
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path
from dashboard.auth import require_role
from bot.db.cabinet_queries import (
    get_owned_venues, search_venues_for_claim,
    create_venue_ownership, get_venue_phone,
    get_venue_for_edit, update_venue_card,
    get_venue_hours, upsert_venue_hours,
)
from bot.db.audit import log_audit
from api.schemas import VENUE_TYPE_LABELS
import config

router = APIRouter(prefix="/cabinet", tags=["cabinet"])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))

# In-memory SMS code store (replace with Redis in production)
_sms_codes: dict[tuple[int, int], str] = {}


def _cabinet_context(request: Request, user: dict, venues: list, **extra) -> dict:
    return {
        "user": user,
        "venues": venues,
        "venue_type_labels": VENUE_TYPE_LABELS,
        "current_venue_id": extra.get("current_venue_id"),
        "page": extra.get("page", ""),
        **extra,
    }


@router.get("/my-venues")
async def my_venues(request: Request, user: dict = Depends(require_role("venue_owner"))):
    venues = await get_owned_venues(user["user_id"])
    return templates.TemplateResponse(
        request,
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
        request,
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
        request,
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
            request,
            "cabinet/verify_venue.html",
            _cabinet_context(request, user, venues, page="verify",
                             q="", results=None, sms_sent=True,
                             venue_id=venue_id, masked_phone=masked, error="Неверный код"),
        )
    _sms_codes.pop((user["user_id"], venue_id), None)
    await create_venue_ownership(user["user_id"], venue_id, "sms")
    return RedirectResponse(url=f"/cabinet/venues/{venue_id}/card", status_code=303)


# ─── Helper ───────────────────────────────────────────────────────────────────

def _save_upload(file: UploadFile, venue_id: int, subfolder: str = "") -> str:
    ext = os.path.splitext(file.filename or "img.jpg")[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp"):
        raise ValueError("Unsupported format")
    dest_dir = os.path.join(config.UPLOAD_DIR, "venues", str(venue_id), subfolder) if subfolder \
        else os.path.join(config.UPLOAD_DIR, "venues", str(venue_id))
    os.makedirs(dest_dir, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join(dest_dir, filename)
    with open(filepath, "wb") as f:
        shutil.copyfileobj(file.file, f)
    if subfolder:
        return f"/uploads/venues/{venue_id}/{subfolder}/{filename}"
    return f"/uploads/venues/{venue_id}/{filename}"


def _ownership_check(user: dict, venue_id: int, owned_ids: set) -> bool:
    """Return True if access is allowed."""
    return user["role"] == "admin" or venue_id in owned_ids


# ─── Card view / save ─────────────────────────────────────────────────────────

_DAY_NAMES = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]


@router.get("/venues/{venue_id}/card")
async def venue_card_get(
    request: Request, venue_id: int,
    success: int = 0,
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    owned_ids = {v["id"] for v in venues}
    if not _ownership_check(user, venue_id, owned_ids):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    venue = await get_venue_for_edit(venue_id)
    if not venue:
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    raw_hours = await get_venue_hours(venue_id)
    hours_by_day = {h["weekday"]: h for h in raw_hours}
    hours = [
        hours_by_day.get(i, {"weekday": i, "open_time": "", "close_time": "", "is_closed": 0})
        for i in range(7)
    ]

    # Parse JSON fields safely
    tags = {}
    try:
        tags = json.loads(venue.get("tags_json") or "{}")
    except Exception:
        pass

    cuisine_list: list[str] = []
    try:
        cuisine_list = json.loads(venue.get("cuisine") or "[]")
    except Exception:
        pass

    gallery: list[str] = []
    try:
        gallery = json.loads(venue.get("gallery_json") or "[]")
    except Exception:
        pass

    return templates.TemplateResponse(
        request,
        "cabinet/venue_card.html",
        _cabinet_context(
            request, user, venues,
            page="card",
            current_venue_id=venue_id,
            venue=venue,
            hours=hours,
            day_names=_DAY_NAMES,
            tags=tags,
            cuisine_str=", ".join(cuisine_list),
            gallery=gallery,
            success=success,
        ),
    )


@router.post("/venues/{venue_id}/card")
async def venue_card_post(
    request: Request,
    venue_id: int,
    user: dict = Depends(require_role("venue_owner")),
    name: str = Form(""),
    address: str = Form(""),
    phone: str = Form(""),
    venue_type: str = Form(""),
    description: str = Form(""),
    avg_check: str = Form(""),
    cuisine: str = Form(""),
    instagram: str = Form(""),
    vk: str = Form(""),
    telegram: str = Form(""),
    website: str = Form(""),
    tags_delivery: str = Form(""),
    tags_takeaway: str = Form(""),
    tags_dine_in: str = Form(""),
    tags_wifi: str = Form(""),
    tags_reservations: str = Form(""),
):
    venues = await get_owned_venues(user["user_id"])
    owned_ids = {v["id"] for v in venues}
    if not _ownership_check(user, venue_id, owned_ids):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    old_venue = await get_venue_for_edit(venue_id)

    # Build tags_json
    tags = {
        "delivery": bool(tags_delivery),
        "takeaway": bool(tags_takeaway),
        "dine_in": bool(tags_dine_in),
        "wifi": bool(tags_wifi),
        "reservations": bool(tags_reservations),
    }

    # Build cuisine JSON array from comma-separated string
    cuisine_list = [c.strip() for c in cuisine.split(",") if c.strip()]

    # Parse avg_check safely
    avg_check_val: int | None = None
    try:
        avg_check_val = int(avg_check) if avg_check.strip() else None
    except ValueError:
        pass

    await update_venue_card(
        venue_id,
        name=name or None,
        address=address or None,
        phone=phone or None,
        venue_type=venue_type or None,
        description=description or None,
        avg_check=avg_check_val,
        cuisine=json.dumps(cuisine_list, ensure_ascii=False),
        instagram=instagram or None,
        vk=vk or None,
        telegram=telegram or None,
        website=website or None,
        tags_json=json.dumps(tags, ensure_ascii=False),
    )

    # Parse hours from form: hours_0_open, hours_0_close, hours_0_closed … hours_6_*
    form_data = await request.form()
    hours: list[dict] = []
    for i in range(7):
        is_closed = bool(form_data.get(f"hours_{i}_closed"))
        hours.append({
            "weekday": i,
            "open_time": str(form_data.get(f"hours_{i}_open", "")),
            "close_time": str(form_data.get(f"hours_{i}_close", "")),
            "is_closed": 1 if is_closed else 0,
            "special_rules": "",
        })
    await upsert_venue_hours(venue_id, hours)

    new_venue = await get_venue_for_edit(venue_id)
    await log_audit(
        action="update_venue_card",
        entity_type="venue",
        entity_id=venue_id,
        old_value=json.dumps(old_venue, ensure_ascii=False, default=str) if old_venue else None,
        new_value=json.dumps(new_venue, ensure_ascii=False, default=str) if new_venue else None,
        actor=str(user.get("user_id", "unknown")),
    )

    return RedirectResponse(url=f"/cabinet/venues/{venue_id}/card?success=1", status_code=303)


# ─── Photo upload ─────────────────────────────────────────────────────────────

@router.post("/venues/{venue_id}/upload-cover")
async def upload_cover(
    venue_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    owned_ids = {v["id"] for v in venues}
    if not _ownership_check(user, venue_id, owned_ids):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    try:
        url = _save_upload(file, venue_id)
    except ValueError:
        return RedirectResponse(
            url=f"/cabinet/venues/{venue_id}/card?error=bad_format", status_code=303
        )

    await update_venue_card(venue_id, cover_photo_url=url)
    await log_audit(
        action="upload_cover",
        entity_type="venue",
        entity_id=venue_id,
        new_value=url,
        actor=str(user.get("user_id", "unknown")),
    )
    return RedirectResponse(url=f"/cabinet/venues/{venue_id}/card?success=1", status_code=303)


@router.post("/venues/{venue_id}/upload-gallery")
async def upload_gallery(
    venue_id: int,
    files: list[UploadFile] = File(...),
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    owned_ids = {v["id"] for v in venues}
    if not _ownership_check(user, venue_id, owned_ids):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    venue = await get_venue_for_edit(venue_id)
    if not venue:
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    gallery: list[str] = []
    try:
        gallery = json.loads(venue.get("gallery_json") or "[]")
    except Exception:
        pass

    for file in files:
        if len(gallery) >= 10:
            break
        try:
            url = _save_upload(file, venue_id, "gallery")
            gallery.append(url)
        except ValueError:
            continue

    await update_venue_card(venue_id, gallery_json=json.dumps(gallery, ensure_ascii=False))
    await log_audit(
        action="upload_gallery",
        entity_type="venue",
        entity_id=venue_id,
        new_value=json.dumps(gallery, ensure_ascii=False),
        actor=str(user.get("user_id", "unknown")),
    )
    return RedirectResponse(url=f"/cabinet/venues/{venue_id}/card?success=1", status_code=303)
