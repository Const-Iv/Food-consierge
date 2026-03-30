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
async def test_update_user_consents(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, update_user_consents, get_user_by_id

    await init_db()
    user = await get_or_create_user_by_platform("telegram", "111", "testuser")
    await update_user_consents(
        user["id"],
        consent_terms=1,
        consent_data=1,
        consent_food_prefs=1,
        consent_marketing=0,
    )
    updated = await get_user_by_id(user["id"])
    assert updated["consent_terms"] == 1
    assert updated["consent_data"] == 1
    assert updated["consent_food_prefs"] == 1
    assert updated["consent_marketing"] == 0


@pytest.mark.asyncio
async def test_update_work_location(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, update_work_location, get_user_by_id

    await init_db()
    user = await get_or_create_user_by_platform("telegram", "222", "testuser2")
    await update_work_location(user["id"], lat=55.75, lon=37.62, address="Москва, Арбат")
    updated = await get_user_by_id(user["id"])
    assert updated["work_lat"] == 55.75
    assert updated["work_lon"] == 37.62
    assert updated["work_address"] == "Москва, Арбат"


@pytest.mark.asyncio
async def test_set_user_guest_flag(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, set_user_guest_flag, get_user_by_id

    await init_db()
    user = await get_or_create_user_by_platform("telegram", "333", "testuser3")
    assert user["is_guest"] == 1
    await set_user_guest_flag(user["id"], is_guest=0)
    updated = await get_user_by_id(user["id"])
    assert updated["is_guest"] == 0
