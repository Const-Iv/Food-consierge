import aiosqlite
from bot.db.database import get_db_path


async def upsert_user(telegram_id: int, **kwargs):
    fields = ["telegram_id"] + list(kwargs.keys())
    placeholders = ",".join(["?"] * len(fields))
    updates = ",".join(f"{k}=excluded.{k}" for k in kwargs.keys())
    values = [telegram_id] + list(kwargs.values())
    sql = (
        f"INSERT INTO users ({','.join(fields)}) VALUES ({placeholders}) "
        f"ON CONFLICT(telegram_id) DO UPDATE SET {updates}"
    )
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(sql, values)
        await db.commit()


async def get_user(telegram_id: int) -> dict | None:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def get_venues_all() -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM venues WHERE is_active = 1"
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def save_feedback(telegram_id: int, venue_name: str, rating: int, request_text: str):
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO feedback_events (telegram_id, venue_name, rating, request_text) "
            "VALUES (?, ?, ?, ?)",
            (telegram_id, venue_name, rating, request_text),
        )
        await db.commit()
