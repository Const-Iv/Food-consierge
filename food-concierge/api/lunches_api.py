"""Lunch venues API — returns venues with business_lunch data from tags_json."""
import json
from fastapi import APIRouter
import aiosqlite
import config

router = APIRouter(prefix="/api/lunches", tags=["lunches"])


async def _query(sql, params=()):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(sql, params) as cur:
            return [dict(r) for r in await cur.fetchall()]


@router.get("")
async def list_lunch_venues():
    """Return all active venues that have business lunch info in tags_json."""
    rows = await _query(
        """SELECT id, name, cuisine, address, lat, lon, tags_json,
                  COALESCE(rating_2gis, rating_yandex) as rating,
                  cover_photo_url as photo_url
           FROM venues
           WHERE is_active=1 AND tags_json LIKE '%has_lunch%'
           ORDER BY COALESCE(rating_2gis, rating_yandex) DESC"""
    )
    result = []
    for r in rows:
        try:
            tags = json.loads(r["tags_json"]) if r.get("tags_json") else {}
        except (json.JSONDecodeError, TypeError):
            tags = {}
        bl = tags.get("business_lunch", {})
        if not isinstance(bl, dict) or not bl.get("has_lunch"):
            continue
        result.append({
            "id": r["id"],
            "name": r["name"],
            "cuisine": r["cuisine"],
            "address": r["address"],
            "lat": r["lat"],
            "lon": r["lon"],
            "rating": r["rating"],
            "photo_url": r["photo_url"],
            "lunch_price": bl.get("price"),
            "lunch_time_from": bl.get("time_from") or "",
            "lunch_time_to": bl.get("time_to") or "",
            "lunch_description": bl.get("description") or "",
        })
    return result
