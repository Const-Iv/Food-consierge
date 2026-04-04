import pytest
import aiosqlite

@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("TELEGRAM_TOKEN", "dummy")
    monkeypatch.setenv("CLAUDE_PROXY_API_KEY", "dummy")
    import importlib
    import bot.db.database as db_mod
    importlib.reload(db_mod)
    return db_path

@pytest.mark.asyncio
async def test_venue_owners_table_exists(tmp_db):
    from bot.db.database import init_db
    await init_db()
    async with aiosqlite.connect(tmp_db) as db:
        async with db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='venue_owners'"
        ) as cur:
            row = await cur.fetchone()
    assert row is not None

@pytest.mark.asyncio
async def test_venue_integrations_table_exists(tmp_db):
    from bot.db.database import init_db
    await init_db()
    async with aiosqlite.connect(tmp_db) as db:
        async with db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='venue_integrations'"
        ) as cur:
            row = await cur.fetchone()
    assert row is not None
