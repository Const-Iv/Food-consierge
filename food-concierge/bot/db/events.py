from __future__ import annotations
import json
import aiosqlite
from bot.db.database import get_db_path


async def log_event(
    event_name: str,
    user_id: int | None = None,
    request_id: int | None = None,
    response_id: int | None = None,
    venue_id: int | None = None,
    platform: str = "telegram",
    payload: dict | None = None,
) -> None:
    payload_str = json.dumps(payload, ensure_ascii=False) if payload else None
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO events (event_name, user_id, request_id, response_id, venue_id, platform, payload) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (event_name, user_id, request_id, response_id, venue_id, platform, payload_str),
        )
        await db.commit()


async def get_events(
    event_name: str | None = None,
    user_id: int | None = None,
    days: int | None = None,
    limit: int = 100,
) -> list[dict]:
    conditions = []
    params = []
    if event_name:
        conditions.append("event_name = ?")
        params.append(event_name)
    if user_id:
        conditions.append("user_id = ?")
        params.append(user_id)
    if days:
        conditions.append("event_time > datetime('now', ?)")
        params.append(f"-{days} days")

    where = " AND ".join(conditions) if conditions else "1=1"
    params.append(limit)

    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            f"SELECT * FROM events WHERE {where} ORDER BY event_time DESC LIMIT ?",
            params,
        ) as cursor:
            return [dict(r) for r in await cursor.fetchall()]


async def get_event_counts(days: int = 7) -> dict[str, int]:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT event_name, COUNT(*) FROM events "
            "WHERE event_time > datetime('now', ?) GROUP BY event_name",
            (f"-{days} days",),
        ) as cursor:
            return {row[0]: row[1] for row in await cursor.fetchall()}
