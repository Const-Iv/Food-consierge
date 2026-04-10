# food-concierge/dashboard/routes/cabinet_menu.py
"""
Venue cabinet — menu management routes.

Provides CRUD for dishes, bulk actions and CSV import.
"""

import csv
import io
import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from dashboard.auth import require_role
from dashboard.routes.cabinet import _cabinet_context, _save_upload
from bot.db.cabinet_queries import (
    get_owned_venues,
    get_venue_for_edit,
    get_venue_dishes,
    get_dish_by_id,
    create_dish,
    update_dish,
    set_dish_hidden,
    delete_dish,
    bulk_dishes_action,
    get_venue_dish_categories,
)
from bot.db.audit import log_audit

router = APIRouter(prefix="/cabinet", tags=["cabinet-menu"])
templates = Jinja2Templates(
    directory=str(Path(__file__).resolve().parent.parent / "templates")
)


def _owned_ids(venues: list[dict]) -> set[int]:
    return {v["id"] for v in venues}


def _check_ownership(user: dict, venue_id: int, owned: set[int]) -> bool:
    return user["role"] == "admin" or venue_id in owned


# ─── Dish list ────────────────────────────────────────────────────────────────

@router.get("/venues/{venue_id}/menu")
async def venue_menu_list(
    request: Request,
    venue_id: int,
    category: str = "",
    search: str = "",
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    venue = await get_venue_for_edit(venue_id)
    if not venue:
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    dishes = await get_venue_dishes(venue_id, category=category or None)

    # Apply search filter in-process (simpler than SQL LIKE for small menus)
    if search:
        q = search.lower()
        dishes = [d for d in dishes if q in (d.get("name") or "").lower()]

    categories = await get_venue_dish_categories(venue_id)

    return templates.TemplateResponse(
        request,
        "cabinet/menu.html",
        _cabinet_context(
            request, user, venues,
            page="menu",
            current_venue_id=venue_id,
            venue=venue,
            dishes=dishes,
            categories=categories,
            active_category=category,
            search=search,
        ),
    )


# ─── New dish ─────────────────────────────────────────────────────────────────

@router.get("/venues/{venue_id}/dishes/new")
async def dish_new_get(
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

    categories = await get_venue_dish_categories(venue_id)

    return templates.TemplateResponse(
        request,
        "cabinet/dish_edit.html",
        _cabinet_context(
            request, user, venues,
            page="menu",
            current_venue_id=venue_id,
            venue=venue,
            dish=None,
            categories=categories,
            is_new=True,
        ),
    )


@router.post("/venues/{venue_id}/dishes/new")
async def dish_new_post(
    request: Request,
    venue_id: int,
    user: dict = Depends(require_role("venue_owner")),
    name: str = Form(...),
    price: str = Form(""),
    category: str = Form(""),
    description: str = Form(""),
    kcal: str = Form(""),
    protein_g: str = Form(""),
    fat_g: str = Form(""),
    carbs_g: str = Form(""),
    allergens: str = Form(""),
    tags: str = Form(""),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    def _float(s: str) -> float | None:
        try:
            return float(s) if s.strip() else None
        except ValueError:
            return None

    allergens_json = json.dumps(
        [a.strip() for a in allergens.split(",") if a.strip()],
        ensure_ascii=False,
    )
    tags_json = json.dumps(
        [t.strip() for t in tags.split(",") if t.strip()],
        ensure_ascii=False,
    )

    dish_id = await create_dish(
        venue_id=venue_id,
        name=name.strip(),
        price=_float(price),
        category=category.strip() or None,
        description=description.strip() or None,
        kcal=_float(kcal),
        protein_g=_float(protein_g),
        fat_g=_float(fat_g),
        carbs_g=_float(carbs_g),
        allergens=allergens_json,
        tags=tags_json,
    )

    await log_audit(
        action="create_dish",
        entity_type="dish",
        entity_id=dish_id,
        new_value={"venue_id": venue_id, "name": name},
        actor=str(user.get("user_id", "unknown")),
    )

    return RedirectResponse(
        url=f"/cabinet/venues/{venue_id}/menu", status_code=303
    )


# ─── Edit dish ────────────────────────────────────────────────────────────────

@router.get("/venues/{venue_id}/dishes/{dish_id}/edit")
async def dish_edit_get(
    request: Request,
    venue_id: int,
    dish_id: int,
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    venue = await get_venue_for_edit(venue_id)
    dish = await get_dish_by_id(dish_id)
    if not venue or not dish or dish.get("venue_id") != venue_id:
        return RedirectResponse(
            url=f"/cabinet/venues/{venue_id}/menu", status_code=303
        )

    categories = await get_venue_dish_categories(venue_id)

    # Decode JSON fields to comma-separated strings for the form
    def _csv_from_json(field: str | None) -> str:
        if not field:
            return ""
        try:
            lst = json.loads(field)
            return ", ".join(str(x) for x in lst) if isinstance(lst, list) else field
        except Exception:
            return field or ""

    dish["allergens_str"] = _csv_from_json(dish.get("allergens"))
    dish["tags_str"] = _csv_from_json(dish.get("tags"))

    return templates.TemplateResponse(
        request,
        "cabinet/dish_edit.html",
        _cabinet_context(
            request, user, venues,
            page="menu",
            current_venue_id=venue_id,
            venue=venue,
            dish=dish,
            categories=categories,
            is_new=False,
        ),
    )


@router.post("/venues/{venue_id}/dishes/{dish_id}/edit")
async def dish_edit_post(
    request: Request,
    venue_id: int,
    dish_id: int,
    user: dict = Depends(require_role("venue_owner")),
    name: str = Form(...),
    price: str = Form(""),
    category: str = Form(""),
    description: str = Form(""),
    kcal: str = Form(""),
    protein_g: str = Form(""),
    fat_g: str = Form(""),
    carbs_g: str = Form(""),
    allergens: str = Form(""),
    tags: str = Form(""),
    is_available: str = Form("1"),
    is_hidden: str = Form(""),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    dish = await get_dish_by_id(dish_id)
    if not dish or dish.get("venue_id") != venue_id:
        return RedirectResponse(
            url=f"/cabinet/venues/{venue_id}/menu", status_code=303
        )

    def _float(s: str) -> float | None:
        try:
            return float(s) if s.strip() else None
        except ValueError:
            return None

    allergens_json = json.dumps(
        [a.strip() for a in allergens.split(",") if a.strip()],
        ensure_ascii=False,
    )
    tags_json = json.dumps(
        [t.strip() for t in tags.split(",") if t.strip()],
        ensure_ascii=False,
    )

    old_dish = dict(dish)
    await update_dish(
        dish_id,
        name=name.strip(),
        price=_float(price),
        category=category.strip() or None,
        description=description.strip() or None,
        kcal=_float(kcal),
        protein_g=_float(protein_g),
        fat_g=_float(fat_g),
        carbs_g=_float(carbs_g),
        allergens=allergens_json,
        tags=tags_json,
        is_available=1 if is_available == "1" else 0,
        is_hidden=1 if is_hidden else 0,
    )

    new_dish = await get_dish_by_id(dish_id)
    await log_audit(
        action="update_dish",
        entity_type="dish",
        entity_id=dish_id,
        old_value=old_dish,
        new_value=new_dish,
        actor=str(user.get("user_id", "unknown")),
    )

    return RedirectResponse(
        url=f"/cabinet/venues/{venue_id}/menu", status_code=303
    )


# ─── Photo upload for dish ────────────────────────────────────────────────────

@router.post("/venues/{venue_id}/dishes/{dish_id}/upload-photo")
async def dish_upload_photo(
    venue_id: int,
    dish_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    dish = await get_dish_by_id(dish_id)
    if not dish or dish.get("venue_id") != venue_id:
        return RedirectResponse(
            url=f"/cabinet/venues/{venue_id}/menu", status_code=303
        )

    try:
        url = _save_upload(file, venue_id, subfolder="dishes")
    except ValueError:
        return RedirectResponse(
            url=f"/cabinet/venues/{venue_id}/dishes/{dish_id}/edit?error=bad_format",
            status_code=303,
        )

    # Store URL in manual_overrides_json
    overrides: dict = {}
    try:
        overrides = json.loads(dish.get("manual_overrides_json") or "{}")
    except Exception:
        pass
    overrides["photo_url"] = url

    await update_dish(dish_id, manual_overrides_json=json.dumps(overrides, ensure_ascii=False))
    await log_audit(
        action="upload_dish_photo",
        entity_type="dish",
        entity_id=dish_id,
        new_value=url,
        actor=str(user.get("user_id", "unknown")),
    )

    return RedirectResponse(
        url=f"/cabinet/venues/{venue_id}/dishes/{dish_id}/edit?success=1",
        status_code=303,
    )


# ─── Bulk actions ─────────────────────────────────────────────────────────────

@router.post("/venues/{venue_id}/dishes/bulk")
async def dishes_bulk(
    request: Request,
    venue_id: int,
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    form = await request.form()
    raw_ids = form.getlist("dish_ids")
    action = form.get("action", "")
    category_value = form.get("category_value", "")

    dish_ids = []
    for raw in raw_ids:
        try:
            dish_ids.append(int(raw))
        except (ValueError, TypeError):
            pass

    if dish_ids and action:
        await bulk_dishes_action(dish_ids, action, value=category_value, venue_id=venue_id)
        await log_audit(
            action=f"bulk_{action}",
            entity_type="dish",
            entity_id=venue_id,
            new_value={"dish_ids": dish_ids, "category_value": category_value},
            actor=str(user.get("user_id", "unknown")),
        )

    return RedirectResponse(
        url=f"/cabinet/venues/{venue_id}/menu", status_code=303
    )


# ─── CSV import ───────────────────────────────────────────────────────────────

@router.post("/venues/{venue_id}/dishes/import-csv")
async def dishes_import_csv(
    venue_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_role("venue_owner")),
):
    venues = await get_owned_venues(user["user_id"])
    if not _check_ownership(user, venue_id, _owned_ids(venues)):
        return RedirectResponse(url="/cabinet/my-venues", status_code=303)

    content = await file.read()
    text = content.decode("utf-8-sig", errors="replace")  # handle BOM
    reader = csv.DictReader(io.StringIO(text))

    imported = 0
    for row in reader:
        name = (row.get("name") or "").strip()
        if not name:
            continue
        price_raw = (row.get("price") or "").strip()
        price: float | None = None
        try:
            price = float(price_raw) if price_raw else None
        except ValueError:
            pass

        await create_dish(
            venue_id=venue_id,
            name=name,
            price=price,
            category=(row.get("category") or "").strip() or None,
            description=(row.get("description") or "").strip() or None,
        )
        imported += 1

    await log_audit(
        action="import_csv",
        entity_type="dish",
        entity_id=venue_id,
        new_value={"imported": imported},
        actor=str(user.get("user_id", "unknown")),
    )

    return RedirectResponse(
        url=f"/cabinet/venues/{venue_id}/menu?imported={imported}", status_code=303
    )
