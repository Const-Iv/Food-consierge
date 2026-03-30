import asyncio
import pytest
import aiosqlite
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bot.db.models import CREATE_TABLES_SQL, MIGRATIONS_SQL
from bot.db.database import init_db


@pytest.mark.asyncio
async def test_users_table_has_new_fields(tmp_path):
    db_path = str(tmp_path / "test.db")
    os.environ["DB_PATH"] = db_path
    try:
        await init_db()

        async with aiosqlite.connect(db_path) as db:
            async with db.execute("PRAGMA table_info(users)") as cursor:
                columns = {row[1] async for row in cursor}

        assert "work_lat" in columns
        assert "work_lon" in columns
        assert "work_address" in columns
        assert "consent_terms" in columns
        assert "consent_data" in columns
        assert "consent_food_prefs" in columns
        assert "consent_marketing" in columns
        assert "is_guest" in columns
    finally:
        os.environ.pop("DB_PATH", None)
