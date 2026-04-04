"""
Tests for venue card query functions (Tasks 4 & 5).
"""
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
async def test_get_venue_for_edit(tmp_db):
    from bot.db.database import init_db
    await init_db()
    async with aiosqlite.connect(tmp_db) as db:
        await db.execute(
            "INSERT INTO venues (name, address, is_active) VALUES (?, ?, 1)",
            ("Test Cafe", "ул. Тестовая 1"),
        )
        await db.commit()
    from bot.db.cabinet_queries import get_venue_for_edit
    venue = await get_venue_for_edit(1)
    assert venue is not None
    assert venue["name"] == "Test Cafe"


@pytest.mark.asyncio
async def test_update_venue_card(tmp_db):
    from bot.db.database import init_db
    await init_db()
    async with aiosqlite.connect(tmp_db) as db:
        await db.execute(
            "INSERT INTO venues (name, address, is_active) VALUES (?, ?, 1)",
            ("Old Name", "Old Address"),
        )
        await db.commit()
    from bot.db.cabinet_queries import update_venue_card, get_venue_for_edit
    await update_venue_card(1, name="New Name", address="New Address", phone="+79001234567")
    venue = await get_venue_for_edit(1)
    assert venue["name"] == "New Name"
    assert venue["address"] == "New Address"
    assert venue["phone"] == "+79001234567"


@pytest.mark.asyncio
async def test_update_venue_card_ignored_unknown_fields(tmp_db):
    """Unknown field names must be silently ignored, not cause SQL errors."""
    from bot.db.database import init_db
    await init_db()
    async with aiosqlite.connect(tmp_db) as db:
        await db.execute(
            "INSERT INTO venues (name, address, is_active) VALUES (?, ?, 1)",
            ("Stable", "Addr"),
        )
        await db.commit()
    from bot.db.cabinet_queries import update_venue_card, get_venue_for_edit
    await update_venue_card(1, name="Stable2", nonexistent_field="boom")
    venue = await get_venue_for_edit(1)
    assert venue["name"] == "Stable2"


@pytest.mark.asyncio
async def test_get_venue_hours_empty(tmp_db):
    from bot.db.database import init_db
    await init_db()
    async with aiosqlite.connect(tmp_db) as db:
        await db.execute(
            "INSERT INTO venues (name, address, is_active) VALUES (?, ?, 1)",
            ("Hourless", "Nowhere"),
        )
        await db.commit()
    from bot.db.cabinet_queries import get_venue_hours
    hours = await get_venue_hours(1)
    assert hours == []


@pytest.mark.asyncio
async def test_upsert_venue_hours(tmp_db):
    from bot.db.database import init_db
    await init_db()
    async with aiosqlite.connect(tmp_db) as db:
        await db.execute(
            "INSERT INTO venues (name, address, is_active) VALUES (?, ?, 1)",
            ("Clock Cafe", "Time St"),
        )
        await db.commit()
    from bot.db.cabinet_queries import upsert_venue_hours, get_venue_hours

    hours_in = [
        {"weekday": i, "open_time": "09:00", "close_time": "22:00", "is_closed": 0}
        for i in range(7)
    ]
    await upsert_venue_hours(1, hours_in)
    hours_out = await get_venue_hours(1)
    assert len(hours_out) == 7
    assert hours_out[0]["open_time"] == "09:00"
    assert hours_out[6]["close_time"] == "22:00"


@pytest.mark.asyncio
async def test_upsert_venue_hours_replaces(tmp_db):
    """upsert_venue_hours should replace all existing rows for the venue."""
    from bot.db.database import init_db
    await init_db()
    async with aiosqlite.connect(tmp_db) as db:
        await db.execute(
            "INSERT INTO venues (name, address, is_active) VALUES (?, ?, 1)",
            ("Replace Cafe", "Test"),
        )
        await db.commit()
    from bot.db.cabinet_queries import upsert_venue_hours, get_venue_hours

    first = [{"weekday": i, "open_time": "10:00", "close_time": "20:00", "is_closed": 0} for i in range(7)]
    await upsert_venue_hours(1, first)

    second = [{"weekday": i, "open_time": "11:00", "close_time": "23:00", "is_closed": 0} for i in range(7)]
    await upsert_venue_hours(1, second)

    hours_out = await get_venue_hours(1)
    assert len(hours_out) == 7
    assert hours_out[0]["open_time"] == "11:00"


@pytest.mark.asyncio
async def test_get_venue_for_edit_not_found(tmp_db):
    from bot.db.database import init_db
    await init_db()
    from bot.db.cabinet_queries import get_venue_for_edit
    venue = await get_venue_for_edit(9999)
    assert venue is None
