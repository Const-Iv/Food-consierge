"""
FastAPI web API for Food Concierge.
Reuses existing bot services (ranking, composer, confidence, menu_options).
"""

import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from bot.db.queries import (
    get_user_by_platform,
    get_venues_all,
    update_user_profile,
)
from bot.db.database import init_db
from api.schemas import (
    RecommendRequest, RecommendResponse,
    FeedbackRequest,
)
from api.recommend import run_recommendation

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
    )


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
        "rating_2gis": venue.get("rating_2gis"),
        "rating_yandex": venue.get("rating_yandex"),
        "maps_url": venue.get("maps_url"),
        "url_2gis": venue.get("url_2gis"),
        "url_yandex": venue.get("url_yandex"),
        "tags": tags,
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


# ---------- Feedback ----------

@app.post("/api/feedback")
async def submit_feedback(req: FeedbackRequest):
    """Save user feedback for a recommendation."""
    from bot.db.queries import save_rich_feedback, get_db_path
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

    logger.info(f"Feedback: venue={req.venue_id} overall={req.overall} accuracy={req.accuracy}")
    return {"status": "ok"}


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
