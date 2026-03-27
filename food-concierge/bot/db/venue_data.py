"""CRUD operations for venue_channels and venue_hours tables."""

from datetime import datetime

import aiosqlite
from bot.db.database import get_db_path


async def get_venue_channels(venue_id: int) -> list[dict]:
    """Get all active channels for a venue."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM venue_channels WHERE venue_id = ? AND is_active = 1 "
            "ORDER BY is_primary DESC, channel_type",
            (venue_id,),
        ) as cursor:
            return [dict(r) for r in await cursor.fetchall()]


async def set_primary_cta(venue_id: int, channel_type: str, url: str):
    """Set a channel as the primary CTA for a venue.

    Creates the channel if it doesn't exist, marks it as primary,
    and demotes any other primary channel for the same venue.
    """
    async with aiosqlite.connect(get_db_path()) as db:
        # Demote existing primary channels
        await db.execute(
            "UPDATE venue_channels SET is_primary = 0 WHERE venue_id = ? AND is_primary = 1",
            (venue_id,),
        )
        # Upsert the new primary channel
        await db.execute(
            "INSERT INTO venue_channels (venue_id, channel_type, channel_url, is_primary, is_active, updated_at) "
            "VALUES (?, ?, ?, 1, 1, CURRENT_TIMESTAMP) "
            "ON CONFLICT DO NOTHING",
            (venue_id, channel_type, url),
        )
        # In case row already exists, update it
        await db.execute(
            "UPDATE venue_channels SET channel_url = ?, is_primary = 1, is_active = 1, "
            "updated_at = CURRENT_TIMESTAMP "
            "WHERE venue_id = ? AND channel_type = ?",
            (url, venue_id, channel_type),
        )
        await db.commit()


async def get_venue_hours(venue_id: int) -> list[dict]:
    """Get operating hours for a venue (all 7 weekdays)."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM venue_hours WHERE venue_id = ? ORDER BY weekday",
            (venue_id,),
        ) as cursor:
            return [dict(r) for r in await cursor.fetchall()]


async def set_venue_hours(venue_id: int, hours: list[dict]):
    """Set operating hours for a venue.

    Each dict in hours must have: weekday (0=Mon..6=Sun), open_time, close_time.
    Optional: is_closed (int), special_rules (str).
    """
    async with aiosqlite.connect(get_db_path()) as db:
        for h in hours:
            await db.execute(
                "INSERT INTO venue_hours (venue_id, weekday, open_time, close_time, is_closed, special_rules) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(venue_id, weekday) DO UPDATE SET "
                "open_time = excluded.open_time, close_time = excluded.close_time, "
                "is_closed = excluded.is_closed, special_rules = excluded.special_rules",
                (
                    venue_id,
                    h["weekday"],
                    h.get("open_time"),
                    h.get("close_time"),
                    h.get("is_closed", 0),
                    h.get("special_rules"),
                ),
            )
        await db.commit()


async def is_venue_open_now(venue_id: int) -> bool:
    """Check if a venue is currently open based on venue_hours.

    Returns True if no hours data is stored (assume open).
    Uses current local time and weekday (0=Monday).
    """
    now = datetime.now()
    weekday = now.weekday()  # 0=Monday
    current_time = now.strftime("%H:%M")

    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM venue_hours WHERE venue_id = ? AND weekday = ?",
            (venue_id, weekday),
        ) as cursor:
            row = await cursor.fetchone()

        if row is None:
            return True  # No hours data — assume open

        row = dict(row)
        if row.get("is_closed"):
            return False

        open_time = row.get("open_time")
        close_time = row.get("close_time")

        if not open_time or not close_time:
            return True  # Incomplete data — assume open

        # Handle overnight hours (e.g., 22:00 - 04:00)
        if close_time <= open_time:
            return current_time >= open_time or current_time < close_time
        else:
            return open_time <= current_time < close_time
