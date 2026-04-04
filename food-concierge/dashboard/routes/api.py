"""
WebApp JSON API endpoints for the Telegram Mini App.

Auth: X-Telegram-User-Id header (MVP simple auth).
"""

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

import aiosqlite
from bot.db.database import get_db_path
from bot.db.queries import (
    get_user_by_platform,
    get_user_history,
    save_feedback,
)
from bot.db.events import log_event
from bot.services.affinity import update_affinity_from_visit

router = APIRouter(prefix="/api", tags=["webapp"])


# ── Helpers ──────────────────────────────────────────────────────


async def _get_user(telegram_user_id: str) -> dict:
    """Resolve Telegram user ID to internal user. Raises 404 if not found."""
    user = await get_user_by_platform("telegram", telegram_user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def _require_tg_header(x_telegram_user_id: str | None) -> str:
    if not x_telegram_user_id:
        raise HTTPException(status_code=401, detail="X-Telegram-User-Id header required")
    return x_telegram_user_id


# ── Request / Response models ────────────────────────────────────


class RecommendRequest(BaseModel):
    lat: float | None = None
    lon: float | None = None
    query: str = ""


class FeedbackRequest(BaseModel):
    venue_name: str
    rating: int
    comment: str = ""


class VisitConfirmRequest(BaseModel):
    venue_id: int
    recommendation_id: int | None = None


class DetailedFeedbackRequest(BaseModel):
    venue_name: str
    overall: str       # "excellent" | "ok" | "bad"
    fit: str           # "exact" | "partial" | "miss"
    choice: str        # "option1" | "option2" | "other" | "didnt_go"
    negative_reason: str | None = None


class ProfileUpdateRequest(BaseModel):
    preferred_cuisines: list[str] | None = None
    restrictions: list[str] | None = None
    budget_min: int | None = None
    budget_max: int | None = None


# ── Endpoints ────────────────────────────────────────────────────


@router.post("/recommend")
async def recommend(
    body: RecommendRequest,
    x_telegram_user_id: str | None = Header(None),
):
    """
    Get a food recommendation. Mirrors the bot pipeline but returns JSON.
    """
    tg_id = _require_tg_header(x_telegram_user_id)
    user = await _get_user(tg_id)

    # Import here to avoid circular imports at module level
    from bot.services.venue_filter import two_stage_filter, format_venues_for_prompt
    from bot.services.prompt_builder import build_system_prompt, build_user_context
    from bot.services.claude_client import get_recommendation

    # Filter venues
    venues = await two_stage_filter(
        lat=body.lat,
        lon=body.lon,
        query=body.query,
        user_id=user["id"],
    )

    if not venues:
        return {"text": "К сожалению, подходящих заведений не найдено. Попробуйте другой запрос.", "venues": []}

    # Build prompt
    venue_text = format_venues_for_prompt(venues)
    system_prompt = build_system_prompt()
    user_context = await build_user_context(user["id"])
    user_message = f"{body.query}\n\n{user_context}\n\nДоступные заведения:\n{venue_text}"

    # Get recommendation
    result = await get_recommendation(system_prompt, user_message)

    await log_event("webapp_recommendation", user_id=user["id"], platform="webapp")

    return {
        "text": result,
        "venues": [
            {"name": v.get("name"), "address": v.get("address"), "cuisine": v.get("cuisine")}
            for v in venues[:5]
        ],
    }


@router.get("/profile")
async def profile(x_telegram_user_id: str | None = Header(None)):
    """Get user profile."""
    tg_id = _require_tg_header(x_telegram_user_id)
    user = await _get_user(tg_id)

    # Strip sensitive fields
    safe_fields = ["id", "username", "phone", "default_lat", "default_lon",
                   "budget_pref", "cuisine_pref", "dietary_pref", "onboarding_done"]
    return {k: user.get(k) for k in safe_fields}


@router.get("/history")
async def history(
    x_telegram_user_id: str | None = Header(None),
    limit: int = 10,
):
    """Get recommendation history for the user."""
    tg_id = _require_tg_header(x_telegram_user_id)
    user = await _get_user(tg_id)

    items = await get_user_history(user["id"], limit=limit)
    # Enrich items with venue_names parsed from cards_json
    import json as _json
    for item in items:
        cards_raw = item.pop("cards_json", None)
        if cards_raw:
            try:
                cards = _json.loads(cards_raw)
                if isinstance(cards, list):
                    item["venue_names"] = ", ".join(
                        c.get("venue_name", "") for c in cards if c.get("venue_name")
                    )
            except (_json.JSONDecodeError, TypeError):
                pass
    return {"items": items}


@router.post("/feedback")
async def feedback(
    body: FeedbackRequest,
    x_telegram_user_id: str | None = Header(None),
):
    """Save user feedback about a venue."""
    tg_id = _require_tg_header(x_telegram_user_id)
    user = await _get_user(tg_id)

    await save_feedback(
        user_id=user["id"],
        venue_name=body.venue_name,
        rating=body.rating,
        request_text=body.comment,
    )

    await log_event(
        "webapp_feedback",
        user_id=user["id"],
        platform="webapp",
        payload={"venue": body.venue_name, "rating": body.rating},
    )

    return {"status": "ok"}


@router.post("/visit/confirm")
async def visit_confirm(
    body: VisitConfirmRequest,
    x_telegram_user_id: str | None = Header(None),
):
    """Confirm a visit and update affinity score."""
    tg_id = _require_tg_header(x_telegram_user_id)
    user = await _get_user(tg_id)

    new_score = await update_affinity_from_visit(user["id"], body.venue_id)

    await log_event(
        "visit_confirmed",
        user_id=user["id"],
        venue_id=body.venue_id,
        platform="webapp",
    )

    return {"status": "ok", "affinity_score": new_score}


@router.get("/venues/{venue_id}")
async def get_venue(venue_id: int):
    """Get venue details with dishes."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM venues WHERE id = ?", (venue_id,)) as cur:
            venue = await cur.fetchone()
        if not venue:
            raise HTTPException(status_code=404, detail="Venue not found")
        async with db.execute(
            "SELECT * FROM dishes WHERE venue_id = ? AND is_available = 1 ORDER BY category, name",
            (venue_id,),
        ) as cur:
            dishes = [dict(r) for r in await cur.fetchall()]
    result = dict(venue)
    result["dishes"] = dishes
    return result


@router.post("/feedback/detailed")
async def detailed_feedback(
    body: DetailedFeedbackRequest,
    x_telegram_user_id: str | None = Header(None),
):
    """Save detailed post-meal feedback."""
    tg_id = _require_tg_header(x_telegram_user_id)
    user = await _get_user(tg_id)

    import json as _json

    await log_event(
        "detailed_feedback",
        user_id=user["id"],
        platform="webapp",
        payload={
            "venue_name": body.venue_name,
            "overall": body.overall,
            "fit": body.fit,
            "choice": body.choice,
            "negative_reason": body.negative_reason,
        },
    )

    # Also save as regular feedback with mapped rating
    rating_map = {"excellent": 5, "ok": 3, "bad": 1}
    rating = rating_map.get(body.overall, 3)

    await save_feedback(
        user_id=user["id"],
        venue_name=body.venue_name,
        rating=rating,
        request_text=_json.dumps(
            {"fit": body.fit, "choice": body.choice, "negative_reason": body.negative_reason},
            ensure_ascii=False,
        ),
    )

    return {"status": "ok"}


@router.put("/profile")
async def update_profile(
    body: ProfileUpdateRequest,
    x_telegram_user_id: str | None = Header(None),
):
    """Update user profile preferences."""
    tg_id = _require_tg_header(x_telegram_user_id)
    user = await _get_user(tg_id)

    import json as _json

    updates: list[str] = []
    params: list[object] = []

    if body.preferred_cuisines is not None:
        updates.append("cuisine_pref = ?")
        params.append(_json.dumps(body.preferred_cuisines, ensure_ascii=False))
    if body.restrictions is not None:
        updates.append("dietary_pref = ?")
        params.append(_json.dumps(body.restrictions, ensure_ascii=False))
    if body.budget_max is not None:
        updates.append("budget_pref = ?")
        params.append(body.budget_max)

    if not updates:
        return {"status": "ok"}

    params.append(user["id"])

    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            f"UPDATE users SET {', '.join(updates)} WHERE id = ?",
            params,
        )
        await db.commit()

    return {"status": "ok"}
