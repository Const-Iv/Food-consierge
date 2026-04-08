"""
FastAPI web API for Food Concierge.
Reuses existing bot services (ranking, composer, confidence, menu_options).
"""

import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from bot.db.queries import (
    get_user_by_platform,
    get_user_by_phone,
    create_user_with_phone,
    ensure_platform_link,
    get_venues_all,
    update_user_profile,
    update_user_consents,
    update_work_location,
)
from bot.db.database import init_db
from api.schemas import (
    RecommendRequest, RecommendResponse,
    VenueCombosRequest,
    FeedbackRequest,
    AuthPhoneRequest, ProfileResponse, ProfileUpdate,
    ParseProfileRequest, ParseProfileResponse,
    EventRequest,
    venue_type_label,
)
from api.recommend import run_recommendation
from api.admin import router as admin_router
from api.events_api import router as events_router
from api.lunches_api import router as lunches_router
from api.weather import router as weather_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="Food Concierge API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(admin_router)
app.include_router(events_router)
app.include_router(lunches_router)
app.include_router(weather_router)


async def _get_user_by_tg_header(request: Request) -> dict | None:
    tg_id = request.headers.get("X-Telegram-User-Id")
    if not tg_id:
        return None
    return await get_user_by_platform("telegram", str(tg_id))


# ---------- Recommendations ----------

@app.post("/api/recommend", response_model=RecommendResponse)
async def recommend(req: RecommendRequest):
    """Run the full recommendation pipeline."""
    user = None
    if req.user_id:
        from bot.db.queries import get_user_by_id
        user = await get_user_by_id(req.user_id)

    return await run_recommendation(
        query=req.query,
        lat=req.lat,
        lon=req.lon,
        user=user,
        budget_max=req.budget_max,
        service_format=req.format,
    )


# ---------- Venue catalog ----------

@app.get("/api/venues/catalog")
async def venues_catalog():
    """Return all active venues with coordinates for map & list."""
    all_venues = await get_venues_all()
    results = []
    for v in all_venues:
        cuisine_raw = v.get("cuisine", "[]")
        try:
            cuisines = json.loads(cuisine_raw) if isinstance(cuisine_raw, str) else cuisine_raw
        except Exception:
            cuisines = []
        if isinstance(cuisines, str):
            cuisines = [cuisines]
        results.append({
            "id": v["id"],
            "name": v.get("name", ""),
            "address": v.get("address"),
            "lat": v.get("lat"),
            "lon": v.get("lon"),
            "cuisine": cuisines,
            "avg_check": v.get("avg_check"),
            "venue_type": v.get("venue_type"),
            "venue_type_label": venue_type_label(v.get("venue_type")),
            "rating_2gis": v.get("rating_2gis"),
            "rating_yandex": v.get("rating_yandex"),
            "url_2gis": v.get("url_2gis"),
            "url_yandex": v.get("url_yandex"),
            "cover_photo_url": v.get("cover_photo_url"),
        })
    return results


# ---------- Venue details ----------

@app.get("/api/venues/{venue_id}")
async def get_venue(venue_id: int):
    """Get venue details by ID."""
    all_venues = await get_venues_all()
    venue = next((v for v in all_venues if v["id"] == venue_id), None)
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found")

    # Parse JSON fields
    cuisine_raw = venue.get("cuisine", "[]")
    try:
        cuisines = json.loads(cuisine_raw) if isinstance(cuisine_raw, str) else cuisine_raw
    except Exception:
        cuisines = []

    dishes_raw = venue.get("dishes_json", "[]")
    try:
        dishes = json.loads(dishes_raw) if isinstance(dishes_raw, str) else dishes_raw
    except Exception:
        dishes = []

    tags_raw = venue.get("tags_json", "[]")
    try:
        tags = json.loads(tags_raw) if isinstance(tags_raw, str) else tags_raw
    except Exception:
        tags = []

    # Working hours
    from api.hours import fetch_venue_hours, format_working_hours, compute_is_open_now
    hours_rows = await fetch_venue_hours(venue_id)
    working_hours = format_working_hours(hours_rows) if hours_rows else None
    is_open_now = compute_is_open_now(hours_rows)

    return {
        "id": venue["id"],
        "name": venue.get("name", ""),
        "address": venue.get("address", ""),
        "cuisine": cuisines,
        "lat": venue.get("lat"),
        "lon": venue.get("lon"),
        "avg_check": venue.get("avg_check"),
        "phone": venue.get("phone"),
        "venue_type": venue.get("venue_type"),
        "venue_type_label": venue_type_label(venue.get("venue_type")),
        "rating_2gis": venue.get("rating_2gis"),
        "rating_yandex": venue.get("rating_yandex"),
        "maps_url": venue.get("maps_url"),
        "url_2gis": venue.get("url_2gis"),
        "url_yandex": venue.get("url_yandex"),
        "tags": tags,
        "working_hours": working_hours,
        "is_open_now": is_open_now,
        "dishes": [
            {
                "name": d.get("name", ""),
                "price": d.get("price", 0),
                "category": d.get("category", ""),
                "description": d.get("description", ""),
            }
            for d in dishes[:50]
        ],
    }


# ---------- Venue Combos ----------

@app.post("/api/venue/combos")
async def venue_combos(req: VenueCombosRequest):
    """Generate new menu combo options for a specific venue with a (possibly refined) query."""
    from bot.db.queries import get_venue_by_id
    from bot.services.menu_options import generate_menu_options
    from bot.services.request_parser import parse_request
    from bot.services.decision_engine import _menu_request_context

    venue = await get_venue_by_id(req.venue_id)
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found")

    dishes_raw = venue.get("dishes_json", "[]")
    try:
        dishes = json.loads(dishes_raw) if isinstance(dishes_raw, str) else dishes_raw
    except Exception:
        dishes = []

    normalized = await parse_request(query_text=req.query, budget_max=req.budget_max)
    menu_context = _menu_request_context(normalized)
    hard_restrictions = list(normalized.hard_restrictions)
    budget_max = normalized.budget_constraint.max_rub or req.budget_max or 2000

    options = generate_menu_options(
        dishes=dishes,
        user_restrictions=hard_restrictions,
        budget_max=budget_max,
        matched_dishes=[],
        request_context=menu_context,
    )

    return {
        "menu_options": [
            {
                "role": opt.role,
                "role_label": opt.role_label,
                "items": [{"name": item.dish_name, "price": item.price} for item in opt.items],
                "total_price": opt.total_price,
            }
            for opt in options
        ]
    }


# ---------- Feedback ----------

@app.post("/api/feedback")
async def submit_feedback(req: FeedbackRequest, request: Request):
    """Save user feedback for a recommendation."""
    from bot.db.queries import save_rich_feedback, get_db_path
    from bot.services.profile_manager import FeedbackSignal, record_feedback
    import aiosqlite

    # Resolve venue name from venue_id
    venue_name = str(req.venue_id)
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute("SELECT name FROM venues WHERE id = ?", (req.venue_id,)) as cur:
            row = await cur.fetchone()
            if row:
                venue_name = row[0]

    # Map overall rating to numeric: excellent=5, ok=3, bad=1
    rating_map = {"excellent": 5, "ok": 3, "bad": 1}
    rating = rating_map.get(req.overall, 3)

    await save_rich_feedback(
        user_id=0,
        venue_name=venue_name,
        rating=rating,
        request_text=str(req.request_id or ""),
        feedback_type=req.accuracy,
        detail=req.choice,
    )

    # Propagate feedback to affinity layers
    user = await _get_user_by_tg_header(request)
    user_id = user["id"] if user else 0
    affinity_rating = 1 if rating >= 4 else (-1 if rating <= 2 else 0)
    signal = FeedbackSignal(
        user_id=user_id,
        venue_id=req.venue_id if hasattr(req, "venue_id") else None,
        venue_name=venue_name,
        rating=affinity_rating,
        dish_names=getattr(req, "dish_names", []) or [],
        cuisine=getattr(req, "cuisine", "") or "",
        visit_confirmed=getattr(req, "visit_confirmed", False) or False,
    )
    await record_feedback(signal)

    logger.info(f"Feedback: venue={req.venue_id} overall={req.overall} accuracy={req.accuracy}")
    return {"status": "ok"}


# ---------- Events ----------

@app.post("/api/events", status_code=204)
async def track_event(body: EventRequest, request: Request):
    """Track client-side user interaction events."""
    from bot.db.events import log_event

    user = await _get_user_by_tg_header(request)
    user_id = user["id"] if user else None

    await log_event(
        body.event_name,
        user_id=user_id,
        venue_id=body.venue_id,
        request_id=body.request_id,
        platform="webapp",
        payload=body.payload,
    )

    # Safety trigger: negative feedback → review queue
    if (
        body.event_name == "meal_feedback_submitted"
        and body.payload
        and body.payload.get("has_safety_signal")
    ):
        try:
            import aiosqlite
            from bot.db.database import get_db_path
            async with aiosqlite.connect(get_db_path()) as db:
                await db.execute(
                    """INSERT INTO review_queue
                       (entity_type, entity_id, severity, issue_type, status)
                       VALUES (?, ?, ?, ?, ?)""",
                    ("feedback", body.venue_id or 0, "critical", "safety_complaint", "pending"),
                )
                await db.commit()
        except Exception as e:
            logger.error(f"Failed to create review queue item: {e}")


# ---------- User profile ----------

@app.get("/api/user/{user_id}/profile")
async def get_profile(user_id: int):
    """Get user profile and preferences."""
    from bot.db.queries import get_user_by_id
    user = await get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return {
        "id": user["id"],
        "username": user.get("username"),
        "preferred_cuisines": json.loads(user.get("preferred_cuisines") or "[]"),
        "restrictions": json.loads(user.get("restrictions") or "[]"),
        "budget_min": user.get("budget_min"),
        "budget_max": user.get("budget_max"),
        "home_address": user.get("home_address"),
    }


@app.put("/api/user/{user_id}/profile")
async def update_profile(user_id: int, data: dict):
    """Update user profile fields."""
    allowed = {"preferred_cuisines", "restrictions", "budget_min", "budget_max"}
    updates = {}
    for k, v in data.items():
        if k in allowed:
            updates[k] = json.dumps(v) if isinstance(v, list) else v
    if updates:
        await update_user_profile(user_id, **updates)
    return {"status": "ok"}


# ---------- Unified profile (phone-based) ----------

def _build_profile_response(user: dict, is_new: bool = False) -> dict:
    def parse_json_list(raw) -> list:
        if not raw:
            return []
        try:
            val = json.loads(raw) if isinstance(raw, str) else raw
            return val if isinstance(val, list) else []
        except Exception:
            return []

    return {
        "id": user["id"],
        "phone": user.get("phone"),
        "username": user.get("username"),
        "is_guest": user.get("is_guest", 1),
        "onboarding_done": user.get("onboarding_done", 0),
        "preferred_cuisines": parse_json_list(user.get("preferred_cuisines")),
        "restrictions": parse_json_list(user.get("restrictions")),
        "budget_min": user.get("budget_min", 0),
        "budget_max": user.get("budget_max", 2000),
        "home_address": user.get("home_address"),
        "home_lat": user.get("home_lat"),
        "home_lon": user.get("home_lon"),
        "work_address": user.get("work_address"),
        "work_lat": user.get("work_lat"),
        "work_lon": user.get("work_lon"),
        "profile_notes": user.get("profile_notes"),
        "consent_terms": user.get("consent_terms", 0),
        "consent_data": user.get("consent_data", 0),
        "consent_food_prefs": user.get("consent_food_prefs", 0),
        "consent_marketing": user.get("consent_marketing", 0),
        "is_new": is_new,
    }


@app.post("/api/auth/phone")
async def auth_phone(req: AuthPhoneRequest):
    """Register or find user by phone. Returns profile + is_new flag."""
    user = await get_user_by_phone(req.phone)
    is_new = user is None
    if is_new:
        user_id = await create_user_with_phone(req.phone, req.telegram_id)
    else:
        user_id = user["id"]
        await ensure_platform_link(user_id, "telegram", req.telegram_id)

    from bot.db.queries import get_user_by_id
    user = await get_user_by_id(user_id)
    return _build_profile_response(user, is_new=is_new)


@app.get("/api/profile")
async def get_profile_endpoint(request: Request):
    """Get current user profile by Telegram ID header."""
    user = await _get_user_by_tg_header(request)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return _build_profile_response(user)


@app.put("/api/profile")
async def update_profile_endpoint(request: Request, data: ProfileUpdate):
    """Update current user profile fields."""
    user = await _get_user_by_tg_header(request)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    updates: dict = {}
    if data.preferred_cuisines is not None:
        updates["preferred_cuisines"] = json.dumps(data.preferred_cuisines, ensure_ascii=False)
    if data.restrictions is not None:
        updates["restrictions"] = json.dumps(data.restrictions, ensure_ascii=False)
    if data.budget_max is not None:
        updates["budget_max"] = data.budget_max
    if data.profile_notes is not None:
        updates["profile_notes"] = data.profile_notes
    if data.is_guest is not None:
        updates["is_guest"] = data.is_guest
    if data.onboarding_done is not None:
        updates["onboarding_done"] = data.onboarding_done

    # Consents
    consent_fields = ("consent_terms", "consent_data", "consent_food_prefs", "consent_marketing")
    consent_updates = {f: getattr(data, f) for f in consent_fields if getattr(data, f) is not None}
    if consent_updates:
        await update_user_consents(user["id"],
            consent_terms=consent_updates.get("consent_terms", user.get("consent_terms", 0)),
            consent_data=consent_updates.get("consent_data", user.get("consent_data", 0)),
            consent_food_prefs=consent_updates.get("consent_food_prefs", user.get("consent_food_prefs", 0)),
            consent_marketing=consent_updates.get("consent_marketing", user.get("consent_marketing", 0)),
        )

    # Geocode addresses
    try:
        if data.home_address is not None:
            from bot.services.geocoder import geocode_address
            result = await geocode_address(data.home_address)
            if result:
                lat, lon, display = result
                updates["home_address"] = display
                updates["home_lat"] = lat
                updates["home_lon"] = lon
            else:
                updates["home_address"] = data.home_address
                updates["home_lat"] = None
                updates["home_lon"] = None

        if data.work_address is not None:
            from bot.services.geocoder import geocode_address
            result = await geocode_address(data.work_address)
            if result:
                lat, lon, display = result
                await update_work_location(user["id"], lat=lat, lon=lon, address=display)
            else:
                await update_work_location(user["id"], lat=None, lon=None, address=data.work_address)

        if updates:
            await update_user_profile(user["id"], **updates)
    except Exception:
        logger.exception("update_profile failed for user=%s updates=%s", user.get("id"), list(updates.keys()))
        raise HTTPException(status_code=500, detail="Failed to save profile")

    return {"status": "ok"}


@app.post("/api/geocode")
async def geocode_endpoint(request: Request):
    """Geocode a text address to lat/lon via Nominatim."""
    body = await request.json()
    address = (body.get("address") or "").strip()
    if not address:
        raise HTTPException(status_code=400, detail="address required")
    from bot.services.geocoder import geocode_address
    result = await geocode_address(address)
    if not result:
        raise HTTPException(status_code=404, detail="Address not found")
    lat, lon, display = result
    return {"lat": lat, "lon": lon, "display": display}


# ---------- Visit Survey ----------

@app.post("/api/survey/submit")
async def submit_survey(request: Request):
    """Record visit survey result from webapp."""
    import aiosqlite
    from bot.db.queries import get_db_path
    body = await request.json()

    venue_id = body.get("venue_id")
    venue_name = body.get("venue_name", "")
    visited = body.get("visited", False)
    rating = body.get("rating")          # 1-5 or None
    tags = body.get("tags", [])          # list of strings
    will_return = body.get("will_return") # True/False/None
    comment = body.get("comment", "")
    user_id = body.get("user_id")        # optional

    tags_json = json.dumps(tags, ensure_ascii=False)

    async with aiosqlite.connect(get_db_path()) as db:
        # Write intent record
        await db.execute(
            """INSERT INTO venue_intents
               (user_id, venue_id, venue_name, survey_result, rating, tags_json, will_return, comment, surveyed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))""",
            (user_id, venue_id, venue_name,
             "visited" if visited else "not_visited",
             rating, tags_json,
             1 if will_return else (0 if will_return is False else None),
             comment or None),
        )
        # If visited + user_id → write to visits table
        if visited and user_id and rating:
            try:
                await db.execute(
                    "INSERT INTO visits (user_id, venue_id, visited_at, rating, comment, created_at) VALUES (?, ?, datetime('now'), ?, ?, datetime('now'))",
                    (user_id, venue_id, rating, comment or None),
                )
            except Exception:
                pass  # user_id may not exist in users table
        await db.commit()

    logger.info(f"Survey: venue={venue_id} visited={visited} rating={rating} tags={tags}")
    return {"status": "ok"}


@app.post("/api/profile/parse", response_model=ParseProfileResponse)
async def parse_profile_endpoint(req: ParseProfileRequest):
    """AI-parse free-form text into structured profile fields. No auth required."""
    from bot.services.profile_parser import parse_profile_text
    parsed = await parse_profile_text(req.text)
    return ParseProfileResponse(
        restrictions=parsed.restrictions,
        cuisines=parsed.cuisines,
        work_address=parsed.work_address,
        home_address=parsed.home_address,
        trusted_venues=parsed.trusted_venues,
        notes=parsed.notes,
    )
