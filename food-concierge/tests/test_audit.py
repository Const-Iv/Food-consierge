import json
import pytest
import aiosqlite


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
async def test_log_audit_creates_entry(tmp_db):
    from bot.db.database import init_db
    from bot.db.audit import log_audit

    await init_db()

    await log_audit(
        action="edit",
        entity_type="venue",
        entity_id=42,
        old_value={"name": "Old Name"},
        new_value={"name": "New Name"},
        reason="Testing",
        actor="admin",
    )

    async with aiosqlite.connect(tmp_db) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM audit_log WHERE entity_id = 42") as cur:
            row = await cur.fetchone()

    assert row is not None
    assert row["action"] == "edit"
    assert row["entity_type"] == "venue"
    assert row["entity_id"] == 42
    assert json.loads(row["old_value"]) == {"name": "Old Name"}
    assert json.loads(row["new_value"]) == {"name": "New Name"}
    assert row["reason"] == "Testing"
    assert row["actor"] == "admin"


@pytest.mark.asyncio
async def test_log_audit_with_none_values(tmp_db):
    from bot.db.database import init_db
    from bot.db.audit import log_audit

    await init_db()

    await log_audit(
        action="suppress",
        entity_type="dish",
        entity_id=7,
    )

    async with aiosqlite.connect(tmp_db) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM audit_log WHERE entity_id = 7") as cur:
            row = await cur.fetchone()

    assert row is not None
    assert row["action"] == "suppress"
    assert row["old_value"] is None
    assert row["new_value"] is None
    assert row["actor"] == "system"
