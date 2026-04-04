"""
Tests for integration query functions (Task 8: POS integrations and delivery links).
"""
import json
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


async def _seed_venue(db_path: str) -> int:
    async with aiosqlite.connect(db_path) as db:
        cur = await db.execute(
            "INSERT INTO venues (name, address, is_active) VALUES (?, ?, 1)",
            ("Test Bistro", "ул. Тестовая, 1"),
        )
        venue_id = cur.lastrowid
        await db.commit()
    return venue_id


@pytest.mark.asyncio
async def test_upsert_integration_insert(tmp_db):
    """upsert_integration inserts a new row and returns a valid id."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import upsert_integration, get_venue_integrations
    config = json.dumps({"api_login": "test", "org_id": "123"})
    int_id = await upsert_integration(venue_id, "iiko", config, "daily")
    assert int_id > 0

    rows = await get_venue_integrations(venue_id)
    assert len(rows) == 1
    assert rows[0]["type"] == "iiko"
    assert rows[0]["sync_interval"] == "daily"


@pytest.mark.asyncio
async def test_upsert_integration_update(tmp_db):
    """upsert_integration updates an existing row instead of duplicating."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import upsert_integration, get_venue_integrations
    config1 = json.dumps({"api_login": "old", "org_id": "111"})
    id1 = await upsert_integration(venue_id, "iiko", config1, "daily")

    config2 = json.dumps({"api_login": "new", "org_id": "222"})
    id2 = await upsert_integration(venue_id, "iiko", config2, "hourly")

    # Same row updated — returned id should match
    assert id1 == id2

    rows = await get_venue_integrations(venue_id)
    assert len(rows) == 1
    saved_config = json.loads(rows[0]["config_json"])
    assert saved_config["api_login"] == "new"
    assert rows[0]["sync_interval"] == "hourly"


@pytest.mark.asyncio
async def test_delete_integration(tmp_db):
    """delete_integration removes the row from the database."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import upsert_integration, delete_integration, get_venue_integrations
    config = json.dumps({"api_key": "sk-secret"})
    int_id = await upsert_integration(venue_id, "sbis", config, "manual")

    await delete_integration(int_id)
    rows = await get_venue_integrations(venue_id)
    assert rows == []


@pytest.mark.asyncio
async def test_update_delivery_links(tmp_db):
    """update_delivery_links persists the JSON in venues.delivery_links_json."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import update_delivery_links, get_venue_for_edit
    links = [{"name": "Яндекс Еда", "url": "https://eda.yandex.ru/restaurant/test"}]
    links_json = json.dumps(links, ensure_ascii=False)
    await update_delivery_links(venue_id, links_json)

    venue = await get_venue_for_edit(venue_id)
    assert venue is not None
    saved = json.loads(venue["delivery_links_json"])
    assert saved[0]["name"] == "Яндекс Еда"


@pytest.mark.asyncio
async def test_get_venue_integrations_empty(tmp_db):
    """get_venue_integrations returns an empty list when no integrations exist."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import get_venue_integrations
    rows = await get_venue_integrations(venue_id)
    assert rows == []


@pytest.mark.asyncio
async def test_multiple_pos_types(tmp_db):
    """Different integration types are stored independently."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import upsert_integration, get_venue_integrations
    await upsert_integration(venue_id, "iiko", json.dumps({"api_login": "a", "org_id": "1"}), "daily")
    await upsert_integration(venue_id, "sbis", json.dumps({"api_key": "sk-x"}), "hourly")

    rows = await get_venue_integrations(venue_id)
    assert len(rows) == 2
    types = {r["type"] for r in rows}
    assert types == {"iiko", "sbis"}
