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

        price = bl.get("price")
        time_from = bl.get("time_from") or ""
        time_to = bl.get("time_to") or ""
        description = bl.get("description") or ""

        # Filter out entries with clearly invalid price (parser garbage)
        if price is not None and not (100 <= price <= 3000):
            continue
        # Filter out breakfast times (time_from before 10:30 is not a business lunch)
        if time_from:
            try:
                h = int(time_from.split(':')[0])
                if h < 10 or (h == 10 and int(time_from.split(':')[1]) < 30):
                    time_from = ""
                    time_to = ""
            except (ValueError, IndexError):
                pass
        # Require at least one meaningful field: valid price, time, or description
        if not price and not time_from and not description:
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
            "lunch_price": price,
            "lunch_time_from": time_from,
            "lunch_time_to": time_to,
            "lunch_description": description,
        })
    return result
