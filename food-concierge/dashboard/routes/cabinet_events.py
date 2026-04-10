# food-concierge/dashboard/routes/cabinet_events.py
"""
Venue cabinet — events, promos and discounts management routes.

Provides full CRUD for venue_events with recurring support.
"""

import os
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from dashboard.auth import require_role
from dashboard.routes.cabinet import _cabinet_context, _save_upload
from bot.db.cabinet_queries import (
    get_owned_venues,
    get_venue_for_edit,
    get_venue_events,
    get_event_by_id,
    create_event,
    update_event,
    delete_event,
)
from bot.db.audit import log_audit

router = APIRouter(prefix="/cabinet", tags=["cabinet-events"])
templates = Jinja2Templates(
    directory=str(Path(__file__).resolve().parent.parent / "templates")
)

_EVENT_TYPES = [
    ("", "Все"),
    ("event", "Мероприятия"),
    ("promo", "Акции"),
    ("discount", "Скидки"),
    ("lunch", "Бизнес-ланчи"),
]

_DAY_OF_WEEK_LABELS = [
    "Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"
]


def _owned_ids(venues: list[dict]) -> set[int]:
    return {v["id"] for v in venues}


def _check_ownership(user: dict, venue_id: int, owned: set[int]) -> bool:
    return user["role"] == "admin" or venue_id in owned


# ─── Event list ───────────────────────────────────────────────────────────────

@router.get("/venues/{venue_id}/events")
async def venue_events_list(
    request: Request,
    venue_id: int,
    type_filter: str = "",
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    venue = await get_venue_for_edit(venue_id)
    if not venue:
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    events = await get_venue_events(venue_id, event_type=type_filter or None)

    return templates.TemplateResponse(
        request,
        "cabinet/events.html",
        _cabinet_context(
            request, user, venues,
            page="events",
            current_venue_id=venue_id,
            venue=venue,
            events=events,
            event_types=_EVENT_TYPES,
            active_type=type_filter,
        ),
    )


# ─── New event ────────────────────────────────────────────────────────────────

@router.get("/venues/{venue_id}/events/new")
async def event_new_get(
    request: Request,
    venue_id: int,
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    venue = await get_venue_for_edit(venue_id)
    if not venue:
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    return templates.TemplateResponse(
        request,
        "cabinet/event_edit.html",
        _cabinet_context(
            request, user, venues,
            page="events",
            current_venue_id=venue_id,
            venue=venue,
            event=None,
            is_new=True,
            day_labels=_DAY_OF_WEEK_LABELS,
        ),
    )


@router.post("/venues/{venue_id}/events/new")
async def event_new_post(
    request: Request,
    venue_id: int,
    user: dict = Depends(require_role("venue_owner")),
    title: str = Form(...),
    description: str = Form(""),
    event_type: str = Form("event"),
    category: str = Form(""),
    event_date: str = Form(""),
    event_time: str = Form(""),
    price: str = Form(""),
    is_recurring: str = Form(""),
    day_of_week: str = Form(""),
    status: str = Form("active"),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    event_id = await create_event(
        venue_id=venue_id,
        title=title.strip(),
        description=description.strip(),
        event_type=event_type,
        category=category.strip(),
        event_date=event_date,
        event_time=event_time,
        price=price.strip(),
        created_by=user["user_id"],
        is_recurring=bool(is_recurring),
        day_of_week=day_of_week,
        status=status,
    )

    await log_audit(
        action="create_event",
        entity_type="venue_event",
        entity_id=event_id,
        new_value={"venue_id": venue_id, "title": title, "type": event_type},
        actor=str(user.get("user_id", "unknown")),
    )

    return RedirectResponse(
        url=f"/cabinet/venues/{venue_id}/events", status_code=303
    )


# ─── Edit event ───────────────────────────────────────────────────────────────

@router.get("/venues/{venue_id}/events/{event_id}/edit")
async def event_edit_get(
    request: Request,
    venue_id: int,
    event_id: int,
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    venue = await get_venue_for_edit(venue_id)
    event = await get_event_by_id(event_id)
    if not venue or not event or event.get("venue_id") != venue_id:
        return RedirectResponse(
            url=f"/cabinet/venues/{venue_id}/events", status_code=303
        )

    return templates.TemplateResponse(
        request,
        "cabinet/event_edit.html",
        _cabinet_context(
            request, user, venues,
            page="events",
            current_venue_id=venue_id,
            venue=venue,
            event=event,
            is_new=False,
            day_labels=_DAY_OF_WEEK_LABELS,
        ),
    )


@router.post("/venues/{venue_id}/events/{event_id}/edit")
async def event_edit_post(
    request: Request,
    venue_id: int,
    event_id: int,
    user: dict = Depends(require_role("venue_owner")),
    title: str = Form(...),
    description: str = Form(""),
    event_type: str = Form("event"),
    category: str = Form(""),
    event_date: str = Form(""),
    event_time: str = Form(""),
    price: str = Form(""),
    is_recurring: str = Form(""),
    day_of_week: str = Form(""),
    status: str = Form("active"),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    event = await get_event_by_id(event_id)
    if not event or event.get("venue_id") != venue_id:
        return RedirectResponse(
            url=f"/cabinet/venues/{venue_id}/events", status_code=303
        )

    old_event = dict(event)
    await update_event(
        event_id,
        title=title.strip(),
        description=description.strip(),
        type=event_type,
        category=category.strip(),
        event_date=event_date,
        event_time=event_time,
        price=price.strip(),
        is_recurring=1 if is_recurring else 0,
        day_of_week=day_of_week,
        status=status,
    )

    new_event = await get_event_by_id(event_id)
    await log_audit(
        action="update_event",
        entity_type="venue_event",
        entity_id=event_id,
        old_value=old_event,
        new_value=new_event,
        actor=str(user.get("user_id", "unknown")),
    )

    return RedirectResponse(
        url=f"/cabinet/venues/{venue_id}/events", status_code=303
    )


# ─── Delete event ─────────────────────────────────────────────────────────────

@router.post("/venues/{venue_id}/events/{event_id}/delete")
async def event_delete(
    venue_id: int,
    event_id: int,
    user: dict = Depends(require_role("venue_owner")),
    confirm: str = Form(""),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    event = await get_event_by_id(event_id)
    if not event or event.get("venue_id") != venue_id:
        return RedirectResponse(
            url=f"/cabinet/venues/{venue_id}/events", status_code=303
        )

    if confirm == "yes":
        await delete_event(event_id)
        await log_audit(
            action="delete_event",
            entity_type="venue_event",
            entity_id=event_id,
            old_value=event,
            actor=str(user.get("user_id", "unknown")),
        )

    return RedirectResponse(
        url=f"/cabinet/venues/{venue_id}/events", status_code=303
    )


# ─── Image upload ─────────────────────────────────────────────────────────────

@router.post("/venues/{venue_id}/events/{event_id}/upload-image")
async def event_upload_image(
    venue_id: int,
    event_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    event = await get_event_by_id(event_id)
    if not event or event.get("venue_id") != venue_id:
        return RedirectResponse(
            url=f"/cabinet/venues/{venue_id}/events", status_code=303
        )

    try:
        url = _save_upload(file, venue_id, subfolder="events")
    except ValueError:
        return RedirectResponse(
            url=f"/cabinet/venues/{venue_id}/events/{event_id}/edit?error=bad_format",
            status_code=303,
        )

    await update_event(event_id, image_url=url)
    await log_audit(
        action="upload_event_image",
        entity_type="venue_event",
        entity_id=event_id,
        new_value=url,
        actor=str(user.get("user_id", "unknown")),
    )

    return RedirectResponse(
        url=f"/cabinet/venues/{venue_id}/events/{event_id}/edit?success=1",
        status_code=303,
    )
