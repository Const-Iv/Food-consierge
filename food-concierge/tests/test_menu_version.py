"""Tests for menu versioning service."""

import pytest
import sys
from datetime import datetime, timezone, timedelta


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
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


DISHES_V1 = [
    {"name": "Борщ", "price": 350, "description": "Классический"},
    {"name": "Пельмени", "price": 280, "description": "Домашние"},
]

DISHES_V2 = [
    {"name": "Борщ", "price": 400, "description": "Классический"},   # price changed
    {"name": "Пельмени", "price": 280, "description": "Домашние"},   # unchanged
    {"name": "Солянка", "price": 320, "description": "Сборная"},     # added
]


@pytest.mark.asyncio
async def test_import_first_version(tmp_db):
    from bot.db.database import init_db
    from bot.services.menu_version import import_menu_version, get_menu_history

    await init_db()

    import aiosqlite
    async with aiosqlite.connect(tmp_db) as db:
        await db.execute(
            "INSERT INTO venues (name, address) VALUES ('Тест Кафе', 'ул. Тестовая, 1')"
        )
        await db.commit()
        async with db.execute("SELECT last_insert_rowid()") as cur:
            venue_id = (await cur.fetchone())[0]

    menu_id = await import_menu_version(venue_id, DISHES_V1, source="parsed")

    assert menu_id is not None
    assert menu_id > 0

    history = await get_menu_history(venue_id)
    assert len(history) == 1
    assert history[0]["version"] == 1
    assert history[0]["dish_count"] == 2
    assert history[0]["is_current"] is True
    assert history[0]["checksum"] is not None
    assert history[0]["diff"]["old_menu_id"] is None  # first version — no previous


@pytest.mark.asyncio
async def test_import_generates_diff(tmp_db):
    from bot.db.database import init_db
    from bot.services.menu_version import import_menu_version, get_menu_history

    await init_db()

    import aiosqlite
    async with aiosqlite.connect(tmp_db) as db:
        await db.execute(
            "INSERT INTO venues (name, address) VALUES ('Тест Кафе 2', 'ул. Тестовая, 2')"
        )
        await db.commit()
        async with db.execute("SELECT last_insert_rowid()") as cur:
            venue_id = (await cur.fetchone())[0]

    v1_id = await import_menu_version(venue_id, DISHES_V1, source="parsed")
    v2_id = await import_menu_version(venue_id, DISHES_V2, source="parsed")

    assert v2_id != v1_id

    history = await get_menu_history(venue_id)
    assert len(history) == 2

    v2_entry = history[1]
    assert v2_entry["version"] == 2
    assert v2_entry["is_current"] is True
    assert v2_entry["dish_count"] == 3

    diff = v2_entry["diff"]
    assert diff["old_menu_id"] == v1_id

    added_names = [d["name"] for d in diff["added"]]
    assert "Солянка" in added_names

    assert len(diff["removed"]) == 0

    changed_names = [c["name"] for c in diff["changed"]]
    assert "Борщ" in changed_names

    # v1 should now be not current
    v1_entry = history[0]
    assert v1_entry["is_current"] is False


@pytest.mark.asyncio
async def test_skip_duplicate_import(tmp_db):
    from bot.db.database import init_db
    from bot.services.menu_version import import_menu_version, get_menu_history

    await init_db()

    import aiosqlite
    async with aiosqlite.connect(tmp_db) as db:
        await db.execute(
            "INSERT INTO venues (name, address) VALUES ('Тест Кафе 3', 'ул. Тестовая, 3')"
        )
        await db.commit()
        async with db.execute("SELECT last_insert_rowid()") as cur:
            venue_id = (await cur.fetchone())[0]

    v1_id = await import_menu_version(venue_id, DISHES_V1, source="parsed")
    # Import same dishes again — should return the same menu_id
    v1_dup_id = await import_menu_version(venue_id, DISHES_V1, source="parsed")

    assert v1_id == v1_dup_id

    history = await get_menu_history(venue_id)
    # Only one version in DB
    assert len(history) == 1


def test_freshness_score():
    from bot.services.menu_version import get_freshness_score

    # Fresh (now) → 1.0
    fresh = get_freshness_score(datetime.now(timezone.utc))
    assert abs(fresh - 1.0) < 0.01

    # 45 days old → ~0.5
    half_old = get_freshness_score(
        datetime.now(timezone.utc) - timedelta(days=45)
    )
    assert abs(half_old - 0.5) < 0.02

    # 90 days old → 0.0
    stale = get_freshness_score(
        datetime.now(timezone.utc) - timedelta(days=90)
    )
    assert stale == 0.0

    # Beyond 90 days → clamped to 0.0
    very_old = get_freshness_score(
        datetime.now(timezone.utc) - timedelta(days=120)
    )
    assert very_old == 0.0
