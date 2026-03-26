import asyncio
import os
import pytest
import pytest_asyncio


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("TELEGRAM_TOKEN", "dummy")
    monkeypatch.setenv("CLAUDE_PROXY_API_KEY", "dummy")
    # Patch config.DB_PATH directly (it's evaluated at import time)
    import config
    monkeypatch.setattr(config, "DB_PATH", db_path)
    # Reset the module-level _db_path so init_db() picks up the new path
    import bot.db.database as db_module
    monkeypatch.setattr(db_module, "_db_path", None)
    return db_path


@pytest.mark.asyncio
async def test_upsert_and_get_user(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import upsert_user, get_user

    await init_db()
    await upsert_user(
        telegram_id=123,
        username="testuser",
        preferred_cuisines='["asian"]',
        restrictions='["no_dairy"]',
        budget_min=500,
        budget_max=1200,
        home_lat=55.73,
        home_lon=37.62,
        home_address="Москва, Арбат",
        onboarding_done=1,
    )
    user = await get_user(123)
    assert user is not None
    assert user["telegram_id"] == 123
    assert user["onboarding_done"] == 1
    assert user["home_lat"] == 55.73
    assert user["username"] == "testuser"


@pytest.mark.asyncio
async def test_get_user_returns_none_for_unknown(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_user

    await init_db()
    user = await get_user(99999)
    assert user is None


@pytest.mark.asyncio
async def test_get_venues_all_returns_list(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_venues_all

    await init_db()
    venues = await get_venues_all()
    assert isinstance(venues, list)


@pytest.mark.asyncio
async def test_save_feedback(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import save_feedback
    import aiosqlite

    await init_db()
    await save_feedback(
        telegram_id=123,
        venue_name="Test Cafe",
        rating=1,
        request_text="хочу суши",
    )
    async with aiosqlite.connect(tmp_db) as db:
        async with db.execute("SELECT * FROM feedback_events") as cursor:
            rows = await cursor.fetchall()
    assert len(rows) == 1
    assert rows[0][2] == "Test Cafe"
    assert rows[0][3] == 1
