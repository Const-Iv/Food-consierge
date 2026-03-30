import aiosqlite
import config

_db_path: str = None


async def init_db():
    global _db_path
    import os
    _db_path = os.environ.get("DB_PATH") or config.DB_PATH
    async with aiosqlite.connect(_db_path) as db:
        from bot.db.models import CREATE_TABLES_SQL, MIGRATIONS_SQL
        await db.executescript(CREATE_TABLES_SQL)
        for migration in MIGRATIONS_SQL:
            try:
                await db.execute(migration)
            except Exception:
                pass  # Column already exists
        await db.commit()


def get_db_path() -> str:
    return _db_path or config.DB_PATH
