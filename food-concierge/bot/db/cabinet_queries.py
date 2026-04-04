"""
Auth query functions for the venue owner cabinet.

Password hashing uses bcrypt.  All functions are async and use the
shared aiosqlite connection pattern (get_db_path).
"""

import bcrypt
import aiosqlite
from datetime import datetime, timezone

from bot.db.database import get_db_path


async def register_venue_owner(email: str, password: str) -> int:
    """
    Create a new user with role='venue_owner' and a bcrypt-hashed password.

    Returns the new user's id.
    Raises ValueError if the email already exists.
    """
    email = email.strip().lower()
    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row

        # Check duplicate
        async with db.execute(
            "SELECT id FROM users WHERE email = ?", (email,)
        ) as cursor:
            if await cursor.fetchone():
                raise ValueError(f"Email already registered: {email}")

        cursor = await db.execute(
            "INSERT INTO users (email, password_hash, role) VALUES (?, ?, 'venue_owner')",
            (email, password_hash),
        )
        user_id = cursor.lastrowid
        await db.commit()
        return user_id


async def get_venue_owner_by_email(email: str) -> dict | None:
    """
    Fetch a user row by email.

    Returns a dict or None if not found.
    """
    email = email.strip().lower()
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def verify_venue_owner_password(email: str, password: str) -> dict | None:
    """
    Verify bcrypt password for the given email.

    Returns the user dict on success, None on failure (wrong password or
    email not found).
    """
    user = await get_venue_owner_by_email(email)
    if not user:
        return None
    stored_hash = user.get("password_hash")
    if not stored_hash:
        return None
    if not bcrypt.checkpw(password.encode(), stored_hash.encode()):
        return None
    return user


async def get_owned_venues(user_id: int) -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT v.id, v.name, v.address, v.venue_type, v.is_active,
                      v.cover_photo_url, vo.role as owner_role
               FROM venues v
               JOIN venue_owners vo ON vo.venue_id = v.id
               WHERE vo.user_id = ? AND vo.is_active = 1
               ORDER BY v.name""",
            (user_id,),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def search_venues_for_claim(query: str) -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT id, name, address, phone FROM venues
               WHERE is_active = 1 AND (name LIKE ? OR address LIKE ?)
               ORDER BY name LIMIT 20""",
            (f"%{query}%", f"%{query}%"),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def create_venue_ownership(user_id: int, venue_id: int, method: str = "sms") -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            """INSERT OR IGNORE INTO venue_owners (user_id, venue_id, verified_at, verification_method)
               VALUES (?, ?, ?, ?)""",
            (user_id, venue_id, datetime.now(timezone.utc).isoformat(), method),
        )
        await db.commit()
        return cursor.lastrowid


async def get_venue_phone(venue_id: int) -> str | None:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT phone FROM venues WHERE id = ?", (venue_id,)) as cur:
            row = await cur.fetchone()
    return row["phone"] if row else None
