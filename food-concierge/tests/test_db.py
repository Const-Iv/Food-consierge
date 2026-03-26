import pytest
import aiosqlite


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    import sys
    db_path = str(tmp_path / "test.db")
    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("TELEGRAM_TOKEN", "dummy")
    monkeypatch.setenv("CLAUDE_PROXY_API_KEY", "dummy")
    # Remove cached config so it re-reads env vars on next import
    sys.modules.pop("config", None)
    import config
    monkeypatch.setattr(config, "DB_PATH", db_path)
    # Also patch database module's own reference to config
    import bot.db.database as db_module
    monkeypatch.setattr(db_module, "config", config)
    db_module._db_path = None
    return db_path


@pytest.mark.asyncio
async def test_get_or_create_user_by_platform_creates_new(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform

    await init_db()
    user = await get_or_create_user_by_platform("telegram", "123456", "testuser")
    assert user["id"] is not None
    assert user["username"] == "testuser"
    assert user["onboarding_done"] == 0


@pytest.mark.asyncio
async def test_get_or_create_user_by_platform_returns_existing(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform

    await init_db()
    user1 = await get_or_create_user_by_platform("telegram", "999", "alice")
    user2 = await get_or_create_user_by_platform("telegram", "999", "alice")
    assert user1["id"] == user2["id"]


@pytest.mark.asyncio
async def test_get_user_by_platform_returns_none_for_unknown(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_user_by_platform

    await init_db()
    user = await get_user_by_platform("telegram", "nonexistent")
    assert user is None


@pytest.mark.asyncio
async def test_update_user_phone(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, update_user_phone, get_user_by_platform

    await init_db()
    user = await get_or_create_user_by_platform("telegram", "777", "bob")
    await update_user_phone(user["id"], "+79991234567")
    updated = await get_user_by_platform("telegram", "777")
    assert updated["phone"] == "+79991234567"


@pytest.mark.asyncio
async def test_update_user_profile(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, update_user_profile, get_user_by_platform

    await init_db()
    user = await get_or_create_user_by_platform("telegram", "555", "carol")
    await update_user_profile(
        user["id"],
        preferred_cuisines='["asian"]',
        restrictions='["no_dairy"]',
        budget_min=500,
        budget_max=1200,
        home_lat=55.73,
        home_lon=37.62,
        home_address="Москва, Арбат",
        onboarding_done=1,
    )
    updated = await get_user_by_platform("telegram", "555")
    assert updated["onboarding_done"] == 1
    assert updated["home_lat"] == 55.73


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
    from bot.db.queries import get_or_create_user_by_platform, save_feedback

    await init_db()
    user = await get_or_create_user_by_platform("telegram", "111", "dan")
    await save_feedback(user["id"], "Test Cafe", 1, "хочу суши")

    async with aiosqlite.connect(tmp_db) as db:
        async with db.execute("SELECT * FROM feedback_events") as cursor:
            rows = await cursor.fetchall()
    assert len(rows) == 1
    assert rows[0][2] == "Test Cafe"
    assert rows[0][3] == 1
