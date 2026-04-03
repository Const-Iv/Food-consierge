"""Venue events API endpoints."""
from datetime import datetime, timedelta
from fastapi import APIRouter, Query
import aiosqlite
import config

router = APIRouter(prefix="/api/events", tags=["events"])

DOW_NAMES = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


async def _query(sql, params=()):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(sql, params) as cur:
            return [dict(r) for r in await cur.fetchall()]


def _enrich(rows):
    for r in rows:
        dow = r.get("day_of_week")
        r["day_of_week_name"] = DOW_NAMES[dow] if dow is not None and 0 <= dow <= 6 else None
    return rows


@router.get("")
async def list_events(
    type: str = None,
    venue_id: int = None,
    category: str = None,
    day_of_week: int = None,
    date: str = None,
    limit: int = Query(50, le=200),
):
    conditions = ["e.is_active=1"]
    params = []
    if type and type != "all":
        conditions.append("e.type=?")
        params.append(type)
    if venue_id:
        conditions.append("e.venue_id=?")
        params.append(venue_id)
    if category:
        conditions.append("e.category=?")
        params.append(category)
    if day_of_week is not None:
        conditions.append("e.day_of_week=?")
        params.append(day_of_week)
    if date:
        conditions.append("(e.event_date=? OR (e.is_recurring=1))")
        params.append(date)
    where = " AND ".join(conditions)
    rows = await _query(
        f"""SELECT e.*, v.name as venue_name, v.address as venue_address,
                   v.lat as venue_lat, v.lon as venue_lon
            FROM venue_events e LEFT JOIN venues v ON v.id=e.venue_id
            WHERE {where}
            ORDER BY COALESCE(e.event_date, '2099-12-31') DESC, e.event_time ASC LIMIT ?""",
        tuple(params + [limit])
    )
    return _enrich(rows)


@router.get("/today")
async def today_events():
    now = datetime.utcnow() + timedelta(hours=3)
    today_str = now.strftime("%Y-%m-%d")
    dow = now.weekday()
    rows = await _query(
        """SELECT e.*, v.name as venue_name, v.address as venue_address,
                  v.lat as venue_lat, v.lon as venue_lon
            FROM venue_events e LEFT JOIN venues v ON v.id=e.venue_id
            WHERE e.is_active=1 AND (
                (e.is_recurring=1 AND e.day_of_week=?) OR
                (e.is_recurring=0 AND e.event_date=?)
            )
            ORDER BY e.type, e.event_time""",
        (dow, today_str)
    )
    return {"date": today_str, "day_of_week": dow, "events": _enrich(rows), "count": len(rows)}


@router.get("/week")
async def week_events():
    result = {}
    now = datetime.utcnow() + timedelta(hours=3)
    week_start = now - timedelta(days=now.weekday())
    for i in range(7):
        d = (week_start + timedelta(days=i)).strftime("%Y-%m-%d")
        rows = await _query(
            """SELECT e.*, v.name as venue_name, v.address as venue_address
                FROM venue_events e LEFT JOIN venues v ON v.id=e.venue_id
                WHERE e.is_active=1 AND (
                    (e.is_recurring=1 AND e.day_of_week=?) OR
                    (e.is_recurring=0 AND e.event_date=?)
                )
                ORDER BY e.event_time LIMIT 20""",
            (i, d)
        )
        result[str(i)] = _enrich(rows)
    return result
