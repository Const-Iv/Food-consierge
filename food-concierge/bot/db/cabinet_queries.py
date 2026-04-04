"""
Auth query functions for the venue owner cabinet.

Password hashing uses bcrypt.  All functions are async and use the
shared aiosqlite connection pattern (get_db_path).
"""

import bcrypt
import aiosqlite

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
