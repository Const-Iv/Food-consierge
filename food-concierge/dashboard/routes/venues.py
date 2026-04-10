"""Venue catalog CRUD with merge support."""

import json
from fastapi import APIRouter, Depends, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

import aiosqlite
from bot.db.database import get_db_path
from bot.db.audit import log_audit
from dashboard.auth import require_role

router = APIRouter(dependencies=[Depends(require_role("admin", "operator"))])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))

_FEATURE_KEYS = [
    "wifi", "terrace", "kids_room", "parking", "dine_in",
    "takeaway", "delivery", "reservations", "bar", "live_music",
    "hookah", "non_smoking", "banquet", "karaoke",
]


def _parse_features_from_form(form_data: dict) -> dict:
    """Extract feature checkboxes from form into a features dict."""
    return {key: bool(form_data.get(f"feat_{key}")) for key in _FEATURE_KEYS}


def _parse_venue_features(tags_json_str: str | None) -> dict:
    """Parse venue_features from tags_json string."""
    if not tags_json_str:
        return {}
    try:
        tags = json.loads(tags_json_str)
        return tags.get("features", {})
    except Exception:
        return {}


@router.get("/venues", response_class=HTMLResponse)
async def venues_list(
    request: Request,
    city: str | None = None,
    has_menu: str | None = None,
    has_phone: str | None = None,
    is_active: str | None = None,
    page: int = 1,
):
    """Paginated venue list with filters."""
    per_page = 50
    offset = (page - 1) * per_page

    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row

        conditions = []
        params = []

        if city:
            conditions.append("v.address LIKE ?")
            params.append(f"%{city}%")
        if has_menu == "1":
            conditions.append("EXISTS (SELECT 1 FROM menus m WHERE m.venue_id = v.id AND m.is_current = 1)")
        elif has_menu == "0":
            conditions.append("NOT EXISTS (SELECT 1 FROM menus m WHERE m.venue_id = v.id AND m.is_current = 1)")
        if has_phone == "1":
            conditions.append("v.phone IS NOT NULL AND v.phone != ''")
        elif has_phone == "0":
            conditions.append("(v.phone IS NULL OR v.phone = '')")
        if is_active == "1":
            conditions.append("v.is_active = 1")
        elif is_active == "0":
            conditions.append("v.is_active = 0")

        where = " AND ".join(conditions) if conditions else "1=1"

        # Count
        async with db.execute(f"SELECT COUNT(*) FROM venues v WHERE {where}", params) as cur:
            total = (await cur.fetchone())[0]

        # Fetch page
        query = f"""
            SELECT v.*,
                   (SELECT COUNT(*) FROM menus m WHERE m.venue_id = v.id AND m.is_current = 1) as menu_count,
                   (SELECT COUNT(*) FROM dishes d WHERE d.venue_id = v.id AND d.is_available = 1) as dish_count
            FROM venues v
            WHERE {where}
            ORDER BY v.name ASC
            LIMIT ? OFFSET ?
        """
        async with db.execute(query, params + [per_page, offset]) as cur:
            venues = [dict(r) for r in await cur.fetchall()]

    total_pages = max(1, (total + per_page - 1) // per_page)

    return templates.TemplateResponse("venues.html", {
        "request": request,
        "venues": venues,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "filters": {
            "city": city or "",
            "has_menu": has_menu or "",
            "has_phone": has_phone or "",
            "is_active": is_active or "",
        },
    })


@router.get("/venues/create", response_class=HTMLResponse)
async def venue_create_form(request: Request):
    """Empty form for creating a new venue."""
    venue = {
        "id": None, "name": "", "address": "", "lat": None, "lon": None,
        "cuisine": "", "avg_check": None, "phone": "", "maps_url": "",
        "yandex_maps_url": "", "venue_type": "", "rating_2gis": None,
        "rating_yandex": None, "review_snippet": "", "description": "",
        "is_active": 1, "instagram": "", "vk": "", "telegram": "",
        "website": "", "tags_json": "{}",
    }
    return templates.TemplateResponse("venue_edit.html", {
        "request": request,
        "venue": venue,
        "is_new": True,
        "venue_features": {},
    })


@router.post("/venues/create")
async def venue_create(request: Request):
    """Create a new venue."""
    form = await request.form()
    features = _parse_features_from_form(form)
    tags_json_str = json.dumps({"features": features}, ensure_ascii=False)

    name = form.get("name", "")
    address = form.get("address", "")
    lat = form.get("lat", "")
    lon = form.get("lon", "")
    cuisine = form.get("cuisine", "")
    avg_check = form.get("avg_check", "")
    phone = form.get("phone", "")
    maps_url = form.get("maps_url", "")
    yandex_maps_url = form.get("yandex_maps_url", "")
    venue_type = form.get("venue_type", "")
    review_snippet = form.get("review_snippet", "")
    description = form.get("description", "")
    rating_2gis = form.get("rating_2gis", "")
    rating_yandex = form.get("rating_yandex", "")
    instagram = form.get("instagram", "")
    vk = form.get("vk", "")
    telegram = form.get("telegram", "")
    website = form.get("website", "")

    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("""
            INSERT INTO venues (name, address, lat, lon, cuisine, avg_check, phone,
                                maps_url, yandex_maps_url, venue_type, review_snippet,
                                description, rating_2gis, rating_yandex,
                                instagram, vk, telegram, website, tags_json, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
        """, (
            name, address or None,
            float(lat) if lat else None, float(lon) if lon else None,
            cuisine or None, int(avg_check) if avg_check else None,
            phone or None, maps_url or None, yandex_maps_url or None,
            venue_type or None, review_snippet or None, description or None,
            float(rating_2gis) if rating_2gis else None,
            float(rating_yandex) if rating_yandex else None,
            instagram or None, vk or None, telegram or None, website or None,
            tags_json_str,
        ))
        await db.commit()
    return RedirectResponse(url="/venues", status_code=303)


@router.get("/venues/{venue_id}/edit", response_class=HTMLResponse)
async def venue_edit_form(request: Request, venue_id: int):
    """Edit form for an existing venue."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM venues WHERE id = ?", (venue_id,)) as cur:
            venue = await cur.fetchone()
        if not venue:
            return HTMLResponse("<h1>Venue not found</h1>", status_code=404)

        venue = dict(venue)

        # Get other venues for merge dropdown
        async with db.execute(
            "SELECT id, name, address FROM venues WHERE id != ? AND is_active = 1 ORDER BY name",
            (venue_id,),
        ) as cur:
            other_venues = [dict(r) for r in await cur.fetchall()]

        # All dishes for this venue (shown inline on page)
        async with db.execute(
            """SELECT id, name, category, price, is_available, venue_id
               FROM dishes WHERE venue_id = ? ORDER BY is_available DESC, category, name""",
            (venue_id,),
        ) as cur:
            venue_dishes = [dict(r) for r in await cur.fetchall()]

        # Last score breakdown from recommendation_candidates
        async with db.execute(
            """SELECT rc.score_breakdown_json, rc.total_score, rr.query_text, rr.created_at
               FROM recommendation_candidates rc
               JOIN recommendation_requests rr ON rc.request_id = rr.id
               WHERE rc.venue_id = ?
               ORDER BY rc.id DESC LIMIT 1""",
            (venue_id,),
        ) as cur:
            score_row = await cur.fetchone()

    venue_features = _parse_venue_features(venue.get("tags_json"))

    # Parse tags for business_lunch and manual_boost
    existing_tags = {}
    if venue.get("tags_json"):
        try:
            existing_tags = json.loads(venue["tags_json"])
        except Exception:
            pass
    business_lunch = existing_tags.get("business_lunch", {})
    manual_boost = float(existing_tags.get("manual_score_boost", 0.0))

    # Last score breakdown
    last_scores = {}
    last_score_total = None
    last_score_query = None
    last_score_time = None
    if score_row:
        last_score_total = score_row[1]
        last_score_query = score_row[2]
        last_score_time = score_row[3]
        if score_row[0]:
            try:
                last_scores = json.loads(score_row[0])
            except Exception:
                pass

    from bot.services.ranking import DEFAULT_WEIGHTS

    return templates.TemplateResponse("venue_edit.html", {
        "request": request,
        "venue": venue,
        "is_new": False,
        "other_venues": other_venues,
        "venue_dishes": venue_dishes,
        "venue_features": venue_features,
        "business_lunch": business_lunch,
        "manual_boost": manual_boost,
        "last_scores": last_scores,
        "last_score_total": last_score_total,
        "last_score_query": last_score_query,
        "last_score_time": last_score_time,
        "default_weights": DEFAULT_WEIGHTS,
    })


@router.post("/venues/{venue_id}/edit")
async def venue_edit_save(request: Request, venue_id: int):
    """Save venue edits."""
    form = await request.form()

    name = form.get("name", "")
    address = form.get("address", "")
    lat = form.get("lat", "")
    lon = form.get("lon", "")
    cuisine = form.get("cuisine", "")
    avg_check = form.get("avg_check", "")
    phone = form.get("phone", "")
    maps_url = form.get("maps_url", "")
    yandex_maps_url = form.get("yandex_maps_url", "")
    venue_type = form.get("venue_type", "")
    review_snippet = form.get("review_snippet", "")
    description = form.get("description", "")
    rating_2gis = form.get("rating_2gis", "")
    rating_yandex = form.get("rating_yandex", "")
    instagram = form.get("instagram", "")
    vk = form.get("vk", "")
    telegram = form.get("telegram", "")
    website = form.get("website", "")

    new_features = _parse_features_from_form(form)

    # Business lunch
    has_lunch = bool(form.get("has_lunch"))
    bl_time_from = form.get("bl_time_from", "").strip()
    bl_time_to = form.get("bl_time_to", "").strip()
    bl_price = form.get("bl_price", "").strip()

    # Manual score boost
    manual_boost_str = form.get("manual_score_boost", "0").strip()
    try:
        manual_boost = round(float(manual_boost_str), 2)
    except (ValueError, TypeError):
        manual_boost = 0.0

    async with aiosqlite.connect(get_db_path()) as db:
        # Load existing tags_json to preserve other keys (promotions, vk_posts, etc.)
        async with db.execute("SELECT tags_json FROM venues WHERE id = ?", (venue_id,)) as cur:
            row = await cur.fetchone()
        existing_tags = {}
        if row and row[0]:
            try:
                existing_tags = json.loads(row[0])
            except Exception:
                pass
        existing_tags["features"] = new_features
        existing_tags["business_lunch"] = {
            "has_lunch": has_lunch,
            "time_from": bl_time_from or None,
            "time_to": bl_time_to or None,
            "price": int(bl_price) if bl_price.isdigit() else (float(bl_price) if bl_price else None),
        }
        if manual_boost != 0.0:
            existing_tags["manual_score_boost"] = manual_boost
        else:
            existing_tags.pop("manual_score_boost", None)
        new_tags_json = json.dumps(existing_tags, ensure_ascii=False)

        await db.execute("""
            UPDATE venues SET
                name = ?, address = ?, lat = ?, lon = ?, cuisine = ?,
                avg_check = ?, phone = ?, maps_url = ?, yandex_maps_url = ?,
                venue_type = ?, review_snippet = ?, description = ?,
                rating_2gis = ?, rating_yandex = ?,
                instagram = ?, vk = ?, telegram = ?, website = ?,
                tags_json = ?
            WHERE id = ?
        """, (
            name, address or None,
            float(lat) if lat else None, float(lon) if lon else None,
            cuisine or None, int(avg_check) if avg_check else None,
            phone or None, maps_url or None, yandex_maps_url or None,
            venue_type or None, review_snippet or None, description or None,
            float(rating_2gis) if rating_2gis else None,
            float(rating_yandex) if rating_yandex else None,
            instagram or None, vk or None, telegram or None, website or None,
            new_tags_json,
            venue_id,
        ))
        await db.commit()

    await log_audit("edit", "venue", venue_id,
                    new_value={"name": name, "cuisine": cuisine, "features": new_features},
                    actor="admin")
    return RedirectResponse(url=f"/venues/{venue_id}/edit", status_code=303)


@router.post("/venues/{venue_id}/toggle")
async def venue_toggle(venue_id: int):
    """Toggle venue active/inactive."""
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute("SELECT is_active FROM venues WHERE id = ?", (venue_id,)) as cur:
            row = await cur.fetchone()
        if row:
            new_val = 0 if row[0] else 1
            await db.execute("UPDATE venues SET is_active = ? WHERE id = ?", (new_val, venue_id))
            await db.commit()
            await log_audit("toggle", "venue", venue_id, old_value={"is_active": row[0]}, new_value={"is_active": new_val}, actor="admin")
    return RedirectResponse(url="/venues", status_code=303)


@router.post("/venues/{venue_id}/merge")
async def venue_merge(venue_id: int, slave_id: int = Form(...)):
    """Merge slave venue into master (venue_id). Transfers menus, dishes, affinities."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE menus SET venue_id = ? WHERE venue_id = ?", (venue_id, slave_id))
        await db.execute("UPDATE dishes SET venue_id = ? WHERE venue_id = ?", (venue_id, slave_id))
        await db.execute("UPDATE user_venue_affinity SET venue_id = ? WHERE venue_id = ?", (venue_id, slave_id))
        await db.execute("UPDATE venues SET is_active = 0 WHERE id = ?", (slave_id,))
        await db.commit()
    await log_audit("merge", "venue", venue_id, old_value={"slave_id": slave_id}, new_value={"master_id": venue_id}, actor="admin")
    return RedirectResponse(url=f"/venues/{venue_id}/edit", status_code=303)
