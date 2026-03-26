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
async def test_get_user_role_default(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, get_user_role
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "300", "role_user")
    role = await get_user_role(user["id"])
    assert role == "user"


@pytest.mark.asyncio
async def test_set_and_get_role(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, get_user_role, set_user_role
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "301", "admin_user")
    await set_user_role(user["id"], "admin")
    role = await get_user_role(user["id"])
    assert role == "admin"


@pytest.mark.asyncio
async def test_feedback_stats(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, save_feedback, get_feedback_stats
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "302", "stats_user")
    await save_feedback(user["id"], "Cafe1", 1, "good")
    await save_feedback(user["id"], "Cafe2", -1, "bad")
    await save_feedback(user["id"], "Cafe3", 1, "great")
    stats = await get_feedback_stats()
    assert stats[1] == 2
    assert stats[-1] == 1
