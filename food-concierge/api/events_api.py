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


def _sort_by_next_occurrence(rows: list, today_dow: int, today_str: str) -> list:
    """Sort events by their next occurrence: upcoming fixed events and recurring mixed chronologically."""
    def days_until(r) -> int:
        if r.get("is_recurring") == 1 and r.get("day_of_week") is not None:
            diff = (r["day_of_week"] - today_dow) % 7
            return diff if diff > 0 else 7
        elif r.get("event_date"):
            try:
                from datetime import date as date_cls
                d = date_cls.fromisoformat(r["event_date"])
                t = date_cls.fromisoformat(today_str)
                return max(0, (d - t).days)
            except ValueError:
                return 999
        return 500
    return sorted(rows, key=days_until)


@router.get("")
async def list_events(
    type: str = None,
    venue_id: int = None,
    category: str = None,
    categories: str = None,
    day_of_week: int = None,
    date: str = None,
    include_past: bool = False,
    limit: int = Query(50, le=200),
):
    now = datetime.utcnow() + timedelta(hours=3)
    today_str = now.strftime("%Y-%m-%d")
    today_dow = now.weekday()
    conditions = ["e.is_active=1", "e.category != 'lunch'"]
    params = []
    if not include_past and not date:
        conditions.append("(e.is_recurring=1 OR e.event_date IS NULL OR e.event_date >= ?)")
        params.append(today_str)
    if type and type != "all":
        conditions.append("e.type=?")
        params.append(type)
    if venue_id:
        conditions.append("e.venue_id=?")
        params.append(venue_id)
    if category:
        conditions.append("e.category=?")
        params.append(category)
    if categories:
        cat_list = [c.strip() for c in categories.split(",") if c.strip()]
        if cat_list:
            ph = ",".join(["?"] * len(cat_list))
            conditions.append(f"e.category IN ({ph})")
            params.extend(cat_list)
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
            WHERE {where} AND LENGTH(TRIM(COALESCE(e.title,''))) > 15
            LIMIT ?""",
        tuple(params + [limit])
    )
    return _sort_by_next_occurrence(_enrich(rows), today_dow, today_str)


@router.get("/today")
async def today_events():
    now = datetime.utcnow() + timedelta(hours=3)
    today_str = now.strftime("%Y-%m-%d")
    dow = now.weekday()
    rows = await _query(
        """SELECT e.*, v.name as venue_name, v.address as venue_address,
                  v.lat as venue_lat, v.lon as venue_lon
            FROM venue_events e LEFT JOIN venues v ON v.id=e.venue_id
            WHERE e.is_active=1 AND e.category != 'lunch'
              AND LENGTH(TRIM(COALESCE(e.title,''))) > 15 AND (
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
                WHERE e.is_active=1 AND e.category != 'lunch'
                  AND LENGTH(TRIM(COALESCE(e.title,''))) > 15 AND (
                    (e.is_recurring=1 AND e.day_of_week=?) OR
                    (e.is_recurring=0 AND e.event_date=?)
                )
                ORDER BY e.event_time LIMIT 20""",
            (i, d)
        )
        result[str(i)] = _enrich(rows)
    return result


# ── City events (all Kirov events incl. non-venue) ────────────────────────────

@router.get("/city")
async def city_events(limit: int = Query(100, le=300)):
    """All Kirov events — venue events + city aggregator events, sorted by date."""
    now = datetime.utcnow() + timedelta(hours=3)
    today_str = now.strftime("%Y-%m-%d")
    rows = await _query(
        """SELECT e.*,
               COALESCE(v.name, e.venue_name_raw) as venue_name,
               v.address as venue_address,
               v.lat as venue_lat, v.lon as venue_lon
            FROM venue_events e LEFT JOIN venues v ON v.id=e.venue_id
            WHERE e.is_active=1
              AND e.type='event'
              AND e.category != 'lunch'
              AND LENGTH(TRIM(COALESCE(e.title,''))) > 15
              AND (
                  e.event_date >= ?
                  OR (e.is_recurring=1 AND e.source != 'vk_city')
              )
            LIMIT ?""",
        (today_str, limit)
    )
    today_dow = now.weekday()
    return _sort_by_next_occurrence(_enrich(rows), today_dow, today_str)


# ── Interests ─────────────────────────────────────────────────────────────────

INTEREST_META = {
    "music": {"label": "Музыка и концерты", "icon": "music_note"},
    "cooking": {"label": "Кулинария и дегустации", "icon": "cooking"},
    "nightlife": {"label": "Ночная жизнь", "icon": "nightlife"},
    "family": {"label": "Семья и дети", "icon": "family_restroom"},
    "sport": {"label": "Спорт", "icon": "sports_bar"},
    "food_deals": {"label": "Еда и скидки", "icon": "local_offer"},
    "culture": {"label": "Интеллектуальные", "icon": "psychology"},
}


@router.get("/interests")
async def list_interests():
    """Available interest categories with counts."""
    rows = await _query(
        "SELECT interest_tags, COUNT(*) as cnt FROM venue_events WHERE is_active=1 GROUP BY interest_tags ORDER BY cnt DESC"
    )
    result = []
    for r in rows:
        tag = r["interest_tags"]
        meta = INTEREST_META.get(tag, {"label": tag, "icon": "category"})
        result.append({"key": tag, "count": r["cnt"], **meta})
    return result


@router.get("/by-interest/{interest}")
async def events_by_interest(interest: str, limit: int = Query(20, le=100)):
    """Get events filtered by interest tag."""
    now = datetime.utcnow() + timedelta(hours=3)
    today_str = now.strftime("%Y-%m-%d")
    rows = await _query(
        """SELECT e.*, v.name as venue_name, v.address as venue_address
            FROM venue_events e LEFT JOIN venues v ON v.id=e.venue_id
            WHERE e.is_active=1 AND e.interest_tags=? AND e.category != 'lunch'
              AND (e.is_recurring=1 OR e.event_date IS NULL OR e.event_date >= ?)
            LIMIT ?""",
        (interest, today_str, limit)
    )
    today_dow = now.weekday()
    return _sort_by_next_occurrence(_enrich(rows), today_dow, today_str)


# ── Subscriptions ─────────────────────────────────────────────────────────────

@router.get("/subscriptions")
async def get_subscriptions(user_id: int = Query(...)):
    """Get user's venue subscriptions."""
    rows = await _query(
        """SELECT s.*, v.name as venue_name, v.cuisine, v.address
            FROM user_venue_subscriptions s
            JOIN venues v ON v.id = s.venue_id
            WHERE s.user_id = ?
            ORDER BY s.created_at DESC""",
        (user_id,)
    )
    return rows


@router.post("/subscribe")
async def subscribe(user_id: int = Query(...), venue_id: int = Query(...)):
    """Subscribe user to venue notifications."""
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO user_venue_subscriptions (user_id, venue_id) VALUES (?, ?)",
            (user_id, venue_id)
        )
        await db.commit()
    return {"ok": True}


@router.post("/unsubscribe")
async def unsubscribe(user_id: int = Query(...), venue_id: int = Query(...)):
    """Unsubscribe user from venue."""
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "DELETE FROM user_venue_subscriptions WHERE user_id=? AND venue_id=?",
            (user_id, venue_id)
        )
        await db.commit()
    return {"ok": True}


@router.get("/feed")
async def personalized_feed(user_id: int = Query(...), limit: int = Query(20, le=100)):
    """Personalized event feed based on user interests and subscriptions."""
    # Get user interests
    interests = await _query(
        "SELECT interest FROM user_interests WHERE user_id=?", (user_id,)
    )
    # Get subscribed venues
    subs = await _query(
        "SELECT venue_id FROM user_venue_subscriptions WHERE user_id=?", (user_id,)
    )

    conditions = ["e.is_active=1"]
    params = []

    interest_list = [r["interest"] for r in interests]
    sub_ids = [r["venue_id"] for r in subs]

    if interest_list or sub_ids:
        parts = []
        if interest_list:
            ph = ",".join(["?"] * len(interest_list))
            parts.append(f"e.interest_tags IN ({ph})")
            params.extend(interest_list)
        if sub_ids:
            ph = ",".join(["?"] * len(sub_ids))
            parts.append(f"e.venue_id IN ({ph})")
            params.extend(sub_ids)
        conditions.append(f"({' OR '.join(parts)})")

    now = datetime.utcnow() + timedelta(hours=3)
    today_str = now.strftime("%Y-%m-%d")
    conditions.append("(e.is_recurring=1 OR e.event_date IS NULL OR e.event_date >= ?)")
    params.append(today_str)

    where = " AND ".join(conditions)
    rows = await _query(
        f"""SELECT e.*, v.name as venue_name, v.address as venue_address
            FROM venue_events e LEFT JOIN venues v ON v.id=e.venue_id
            WHERE {where}
            ORDER BY COALESCE(e.event_date, '2099-12-31') ASC LIMIT ?""",
        tuple(params + [limit])
    )
    return {"events": _enrich(rows), "interests": interest_list, "subscriptions": sub_ids}
