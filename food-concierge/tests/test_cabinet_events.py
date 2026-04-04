"""
Tests for event query functions (Task 7: Events/promos/discounts CRUD).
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


async def _seed_venue(db_path: str) -> int:
    """Insert a venue and return its id."""
    async with aiosqlite.connect(db_path) as db:
        cur = await db.execute(
            "INSERT INTO venues (name, address, is_active) VALUES (?, ?, 1)",
            ("Test Bistro", "ул. Тестовая, 1"),
        )
        venue_id = cur.lastrowid
        await db.commit()
    return venue_id


@pytest.mark.asyncio
async def test_create_event(tmp_db):
    """create_event inserts an event and returns a valid integer id."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_event, get_venue_events
    eid = await create_event(
        venue_id=venue_id,
        title="Живая музыка",
        description="Джаз",
        event_type="event",
        category="концерт",
        event_date="2026-04-10",
        event_time="19:00",
        price="500 руб",
        created_by=1,
    )
    assert eid > 0

    events = await get_venue_events(venue_id)
    assert len(events) == 1
    assert events[0]["title"] == "Живая музыка"


@pytest.mark.asyncio
async def test_update_event(tmp_db):
    """update_event modifies the event fields correctly."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_event, update_event, get_event_by_id
    eid = await create_event(
        venue_id=venue_id,
        title="Акция 10%",
        description="Скидка на всё меню",
        event_type="discount",
        category="скидки",
        event_date="2026-05-01",
        event_time="12:00",
        price="скидка 10%",
        created_by=1,
    )

    await update_event(
        eid,
        title="Акция 20%",
        price="скидка 20%",
        status="finished",
    )

    event = await get_event_by_id(eid)
    assert event is not None
    assert event["title"] == "Акция 20%"
    assert event["price"] == "скидка 20%"
    assert event["status"] == "finished"


@pytest.mark.asyncio
async def test_delete_event(tmp_db):
    """delete_event removes the event from the database."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_event, delete_event, get_event_by_id
    eid = await create_event(
        venue_id=venue_id,
        title="Временное мероприятие",
        description="",
        event_type="event",
        category="прочее",
        event_date="2026-06-01",
        event_time="",
        price="",
        created_by=1,
    )

    await delete_event(eid)
    event = await get_event_by_id(eid)
    assert event is None


@pytest.mark.asyncio
async def test_get_venue_events_empty(tmp_db):
    """get_venue_events returns empty list for a venue with no events."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import get_venue_events
    events = await get_venue_events(venue_id)
    assert events == []


@pytest.mark.asyncio
async def test_get_venue_events_type_filter(tmp_db):
    """get_venue_events filters events by type correctly."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_event, get_venue_events
    await create_event(
        venue_id=venue_id, title="Концерт", description="", event_type="event",
        category="музыка", event_date="2026-04-10", event_time="20:00",
        price="", created_by=1,
    )
    await create_event(
        venue_id=venue_id, title="Скидка на обед", description="", event_type="discount",
        category="скидки", event_date="2026-04-11", event_time="",
        price="15%", created_by=1,
    )
    await create_event(
        venue_id=venue_id, title="Бизнес-ланч", description="", event_type="lunch",
        category="ланч", event_date="2026-04-12", event_time="12:00",
        price="350 руб", created_by=1,
    )

    all_events = await get_venue_events(venue_id)
    assert len(all_events) == 3

    events_only = await get_venue_events(venue_id, event_type="event")
    assert len(events_only) == 1
    assert events_only[0]["title"] == "Концерт"

    discounts = await get_venue_events(venue_id, event_type="discount")
    assert len(discounts) == 1
    assert discounts[0]["title"] == "Скидка на обед"


@pytest.mark.asyncio
async def test_create_recurring_event(tmp_db):
    """create_event with is_recurring=True stores recurring flag correctly."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_event, get_event_by_id
    eid = await create_event(
        venue_id=venue_id,
        title="Джазовые вечера",
        description="Каждую пятницу",
        event_type="event",
        category="джаз",
        event_date="",
        event_time="20:00",
        price="вход свободный",
        created_by=1,
        is_recurring=True,
        day_of_week="4",  # Friday (0=Mon)
    )

    event = await get_event_by_id(eid)
    assert event is not None
    assert event["is_recurring"] == 1
    # day_of_week is stored as TEXT in venue_events (column is TEXT-compatible)
    assert str(event["day_of_week"]) == "4"


@pytest.mark.asyncio
async def test_event_source_is_cabinet(tmp_db):
    """create_event sets source='cabinet' for all cabinet-created events."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_event, get_event_by_id
    eid = await create_event(
        venue_id=venue_id,
        title="Акция",
        description="",
        event_type="promo",
        category="акция",
        event_date="2026-07-01",
        event_time="",
        price="",
        created_by=1,
    )

    event = await get_event_by_id(eid)
    assert event["source"] == "cabinet"


@pytest.mark.asyncio
async def test_event_denormalized_venue_fields(tmp_db):
    """create_event stores venue_name and venue_address from the venues table."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_event, get_event_by_id
    eid = await create_event(
        venue_id=venue_id,
        title="Тест",
        description="",
        event_type="event",
        category="прочее",
        event_date="2026-08-01",
        event_time="",
        price="",
        created_by=1,
    )

    event = await get_event_by_id(eid)
    assert event["venue_name"] == "Test Bistro"
    assert event["venue_address"] == "ул. Тестовая, 1"


@pytest.mark.asyncio
async def test_update_event_unknown_fields_ignored(tmp_db):
    """update_event silently ignores fields not in the allowed set."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_event, update_event, get_event_by_id
    eid = await create_event(
        venue_id=venue_id,
        title="Оригинал",
        description="",
        event_type="event",
        category="прочее",
        event_date="2026-09-01",
        event_time="",
        price="",
        created_by=1,
    )

    # Should not raise even with unknown kwargs
    await update_event(eid, title="Обновлено", nonexistent_column="boom")

    event = await get_event_by_id(eid)
    assert event["title"] == "Обновлено"
