import aiosqlite
from bot.db.database import get_db_path


async def get_or_create_user_by_platform(platform: str, platform_id: str, username: str = None) -> dict:
    """
    Find user by platform+platform_id, create if not exists.
    Returns user dict with internal id.
    """
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row

        # Check if platform mapping exists
        async with db.execute(
            "SELECT u.* FROM users u "
            "JOIN user_platforms up ON up.user_id = u.id "
            "WHERE up.platform = ? AND up.platform_id = ?",
            (platform, platform_id),
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return dict(row)

        # Create new user
        async with db.execute(
            "INSERT INTO users (username) VALUES (?) RETURNING id",
            (username,),
        ) as cursor:
            new_row = await cursor.fetchone()
            user_id = new_row[0]

        # Create platform mapping
        await db.execute(
            "INSERT INTO user_platforms (user_id, platform, platform_id, username) VALUES (?, ?, ?, ?)",
            (user_id, platform, platform_id, username),
        )
        await db.commit()

        async with db.execute("SELECT * FROM users WHERE id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row)


async def get_user_by_platform(platform: str, platform_id: str) -> dict | None:
    """Get user by platform identifier. Returns None if not found."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT u.* FROM users u "
            "JOIN user_platforms up ON up.user_id = u.id "
            "WHERE up.platform = ? AND up.platform_id = ?",
            (platform, platform_id),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def update_user_phone(user_id: int, phone: str):
    """Save verified phone number for user."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET phone = ? WHERE id = ?",
            (phone, user_id),
        )
        await db.commit()


async def update_user_profile(user_id: int, **kwargs):
    """Update user profile fields."""
    if not kwargs:
        return
    fields = ", ".join(f"{k} = ?" for k in kwargs.keys())
    values = list(kwargs.values()) + [user_id]
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(f"UPDATE users SET {fields} WHERE id = ?", values)
        await db.commit()


async def get_venues_all() -> list[dict]:
    """Get all active venues."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM venues WHERE is_active = 1") as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def save_feedback(user_id: int, venue_name: str, rating: int, request_text: str):
    """Save user feedback after meal."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO feedback_events (user_id, venue_name, rating, request_text) VALUES (?, ?, ?, ?)",
            (user_id, venue_name, rating, request_text),
        )
        await db.commit()
