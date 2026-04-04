"""Working hours helpers for venue open/close status."""

from datetime import datetime, timezone, timedelta

import aiosqlite
from bot.db.database import get_db_path

_MSK = timezone(timedelta(hours=3))
_DAY_LABELS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


async def fetch_venue_hours(venue_id: int) -> list[dict] | None:
    """Fetch working hours rows for a venue. Returns None if no data."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT weekday, open_time, close_time, is_closed "
            "FROM venue_hours WHERE venue_id = ? ORDER BY weekday",
            (venue_id,),
        ) as cur:
            rows = await cur.fetchall()
    if not rows:
        return None
    return [dict(r) for r in rows]


def format_working_hours(rows: list[dict]) -> list[dict]:
    """Convert DB rows into [{day, hours}, ...] for all 7 days."""
    by_day: dict[int, dict] = {r["weekday"]: r for r in rows}
    result = []
    for wd in range(7):
        label = _DAY_LABELS[wd]
        row = by_day.get(wd)
        if not row or row.get("is_closed"):
            result.append({"day": label, "hours": "выходной"})
        else:
            open_t = str(row["open_time"] or "")[:5]
            close_t = str(row["close_time"] or "")[:5]
            result.append({"day": label, "hours": f"{open_t}\u2013{close_t}"})
    return result


def compute_is_open_now(rows: list[dict] | None) -> bool | None:
    """Check if venue is open right now (Moscow/Kirov TZ = UTC+3)."""
    if not rows:
        return None
    now = datetime.now(_MSK)
    weekday = now.weekday()  # 0=Mon
    row = next((r for r in rows if r["weekday"] == weekday), None)
    if not row or row.get("is_closed"):
        return False
    try:
        open_parts = str(row["open_time"]).split(":")
        close_parts = str(row["close_time"]).split(":")
        open_minutes = int(open_parts[0]) * 60 + int(open_parts[1])
        close_minutes = int(close_parts[0]) * 60 + int(close_parts[1])
        now_minutes = now.hour * 60 + now.minute
        if close_minutes <= open_minutes:
            # Overnight: e.g. 18:00-02:00
            return now_minutes >= open_minutes or now_minutes < close_minutes
        return open_minutes <= now_minutes < close_minutes
    except (ValueError, IndexError):
        return None
