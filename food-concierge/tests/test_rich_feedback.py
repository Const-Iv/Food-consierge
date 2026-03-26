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
async def test_save_rich_feedback_positive(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, save_rich_feedback
    import aiosqlite
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "800", "fb_user")
    await save_rich_feedback(user["id"], "TestCafe", 1, "query", "positive", None)
    async with aiosqlite.connect(tmp_db) as db:
        async with db.execute("SELECT feedback_type FROM feedback_events WHERE user_id = ?", (user["id"],)) as c:
            row = await c.fetchone()
            assert row[0] == "positive"


@pytest.mark.asyncio
async def test_save_rich_feedback_negative_with_detail(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, save_rich_feedback
    import aiosqlite
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "801", "fb_user2")
    await save_rich_feedback(user["id"], "BadCafe", -1, "query", "negative", "too expensive")
    async with aiosqlite.connect(tmp_db) as db:
        async with db.execute("SELECT feedback_type, detail FROM feedback_events WHERE user_id = ?", (user["id"],)) as c:
            row = await c.fetchone()
            assert row[0] == "negative"
            assert row[1] == "too expensive"


@pytest.mark.asyncio
async def test_save_rich_feedback_backward_compat(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, save_rich_feedback, save_feedback
    import aiosqlite
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "802", "compat_user")
    # Old-style feedback still works
    await save_feedback(user["id"], "OldCafe", 1, "old query")
    # New-style also works
    await save_rich_feedback(user["id"], "NewCafe", -1, "new query", "negative", "far")
    async with aiosqlite.connect(tmp_db) as db:
        async with db.execute("SELECT COUNT(*) FROM feedback_events WHERE user_id = ?", (user["id"],)) as c:
            count = (await c.fetchone())[0]
            assert count == 2
