# food-concierge/dashboard/routes/cabinet_integrations.py
"""
Venue cabinet — POS integrations and delivery links management routes.
"""

import json
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from dashboard.auth import require_role
from dashboard.routes.cabinet import _cabinet_context
from bot.db.cabinet_queries import (
    get_owned_venues,
    get_venue_for_edit,
    get_venue_integrations,
    upsert_integration,
    delete_integration,
    update_delivery_links,
)
from bot.db.audit import log_audit

router = APIRouter(prefix="/cabinet", tags=["cabinet-integrations"])
templates = Jinja2Templates(
    directory=str(Path(__file__).resolve().parent.parent / "templates")
)


def _owned_ids(venues: list[dict]) -> set[int]:
    return {v["id"] for v in venues}


def _check_ownership(user: dict, venue_id: int, owned: set[int]) -> bool:
    return user["role"] == "admin" or venue_id in owned


# ─── Integrations page ────────────────────────────────────────────────────────

@router.get("/venues/{venue_id}/integrations")
async def venue_integrations_get(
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

    integrations = await get_venue_integrations(venue_id)
    # Index by type for easy template lookup; also parse config_json into a dict
    integrations_by_type: dict[str, dict] = {}
    for row in integrations:
        r = dict(row)
        try:
            r["config"] = json.loads(r.get("config_json") or "{}")
        except (json.JSONDecodeError, TypeError):
            r["config"] = {}
        integrations_by_type[r["type"]] = r

    # Parse existing delivery links from venue
    delivery_links: list[dict] = []
    raw = venue.get("delivery_links_json") or "[]"
    try:
        delivery_links = json.loads(raw)
        if not isinstance(delivery_links, list):
            delivery_links = []
    except (json.JSONDecodeError, TypeError):
        delivery_links = []

    return templates.TemplateResponse(
        "cabinet/integrations.html",
        _cabinet_context(
            request, user, venues,
            page="integrations",
            current_venue_id=venue_id,
            venue=venue,
            integrations_by_type=integrations_by_type,
            delivery_links=delivery_links,
        ),
    )


# ─── Save POS config ──────────────────────────────────────────────────────────

@router.post("/venues/{venue_id}/integrations/pos")
async def venue_integrations_pos_post(
    request: Request,
    venue_id: int,
    user: dict = Depends(require_role("venue_owner")),
    pos_type: str = Form("none"),
    api_login: str = Form(""),
    org_id: str = Form(""),
    api_key: str = Form(""),
    sync_interval: str = Form("daily"),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    if pos_type == "none":
        # Remove any existing POS integrations
        integrations = await get_venue_integrations(venue_id)
        for row in integrations:
            if row["type"] in ("iiko", "sbis"):
                await delete_integration(row["id"])
    elif pos_type == "iiko":
        config = json.dumps({"api_login": api_login.strip(), "org_id": org_id.strip()})
        int_id = await upsert_integration(venue_id, "iiko", config, sync_interval)
        await log_audit(
            action="upsert_pos_integration",
            entity_type="venue_integration",
            entity_id=int_id,
            new_value={"venue_id": venue_id, "type": "iiko", "sync_interval": sync_interval},
            actor=str(user.get("user_id", "unknown")),
        )
    elif pos_type == "sbis":
        config = json.dumps({"api_key": api_key.strip()})
        int_id = await upsert_integration(venue_id, "sbis", config, sync_interval)
        await log_audit(
            action="upsert_pos_integration",
            entity_type="venue_integration",
            entity_id=int_id,
            new_value={"venue_id": venue_id, "type": "sbis", "sync_interval": sync_interval},
            actor=str(user.get("user_id", "unknown")),
        )

    return RedirectResponse(
        url=f"/cabinet/venues/{venue_id}/integrations?saved=pos", status_code=303
    )


# ─── Save delivery links ──────────────────────────────────────────────────────

@router.post("/venues/{venue_id}/delivery-links")
async def venue_delivery_links_post(
    request: Request,
    venue_id: int,
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    # Parse dynamic form fields: link_name_0, link_url_0, link_name_1, link_url_1, ...
    form = await request.form()
    links: list[dict] = []
    idx = 0
    while True:
        name = form.get(f"link_name_{idx}", "").strip()
        url = form.get(f"link_url_{idx}", "").strip()
        if name is None and url is None:
            break
        if name or url:
            links.append({"name": name, "url": url})
        # Stop when no more keys exist
        if f"link_name_{idx}" not in form and f"link_url_{idx}" not in form:
            break
        idx += 1

    links_json = json.dumps(links, ensure_ascii=False)
    await update_delivery_links(venue_id, links_json)
    await log_audit(
        action="update_delivery_links",
        entity_type="venue",
        entity_id=venue_id,
        new_value={"links": links},
        actor=str(user.get("user_id", "unknown")),
    )

    return RedirectResponse(
        url=f"/cabinet/venues/{venue_id}/integrations?saved=delivery", status_code=303
    )
