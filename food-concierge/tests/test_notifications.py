import pytest


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    import sys
    db_path = str(tmp_path / "test.db")
    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("TELEGRAM_TOKEN", "dummy")
    monkeypatch.setenv("CLAUDE_PROXY_API_KEY", "dummy")
    sys.modules.pop("config", None)
    import config
    monkeypatch.setattr(config, "DB_PATH", db_path)
    import bot.db.database as db_module
    monkeypatch.setattr(db_module, "config", config)
    db_module._db_path = None
    return db_path


@pytest.mark.asyncio
async def test_build_notification_generic(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform
    from bot.services.notifications import build_notification
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "500", "notif_user")
    msg = await build_notification(user)
    assert msg is not None
    assert len(msg) > 10


@pytest.mark.asyncio
async def test_build_notification_with_favorites(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, save_favorite
    from bot.services.notifications import build_notification
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "501", "fav_notif")
    await save_favorite(user["id"], "Любимая Пиццерия")
    msg = await build_notification(user)
    assert "Любимая Пиццерия" in msg


@pytest.mark.asyncio
async def test_get_active_users_for_notification(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import (
        get_or_create_user_by_platform, update_user_profile,
        save_recommendation_request, get_active_users_for_notification,
    )
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "502", "active_user")
    await update_user_profile(user["id"], onboarding_done=1)
    await save_recommendation_request(user["id"], "query1", 55.0, 37.0, None)
    await save_recommendation_request(user["id"], "query2", 55.0, 37.0, None)
    eligible = await get_active_users_for_notification(min_requests=2)
    assert len(eligible) == 1
    assert eligible[0]["id"] == user["id"]


@pytest.mark.asyncio
async def test_inactive_user_not_eligible(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import (
        get_or_create_user_by_platform, save_recommendation_request,
        get_active_users_for_notification,
    )
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "503", "inactive")
    await save_recommendation_request(user["id"], "query1", 55.0, 37.0, None)
    eligible = await get_active_users_for_notification(min_requests=2)
    assert len(eligible) == 0
