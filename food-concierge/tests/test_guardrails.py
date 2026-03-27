import pytest
import aiosqlite
from bot.services.guardrails import calculate_guardrails, check_guardrails, THRESHOLDS


@pytest.fixture
async def db(tmp_path):
    db_path = str(tmp_path / "test.db")
    async with aiosqlite.connect(db_path) as conn:
        await conn.executescript("""
            CREATE TABLE feedback_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                venue_name TEXT,
                rating INTEGER,
                request_text TEXT,
                feedback_type TEXT,
                detail TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_name TEXT NOT NULL,
                event_time DATETIME DEFAULT CURRENT_TIMESTAMP,
                user_id INTEGER,
                request_id INTEGER,
                response_id INTEGER,
                venue_id INTEGER,
                platform TEXT DEFAULT 'telegram',
                payload TEXT
            );
            CREATE TABLE venues (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                address TEXT,
                phone TEXT,
                maps_url TEXT,
                yandex_maps_url TEXT,
                dishes_json TEXT,
                is_active INTEGER DEFAULT 1,
                UNIQUE(name, address)
            );
            CREATE TABLE menus (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                venue_id INTEGER,
                is_current INTEGER DEFAULT 1,
                fetched_at DATETIME
            );
        """)
        await conn.commit()
    return db_path


@pytest.mark.asyncio
async def test_all_guardrails_ok_empty_db(db, monkeypatch):
    monkeypatch.setattr("bot.services.guardrails.get_db_path", lambda: db)
    result = await calculate_guardrails(7)
    assert len(result) == 5
    for name, info in result.items():
        assert info["is_ok"] is True
        assert info["value"] == 0.0


@pytest.mark.asyncio
async def test_safety_complaint_breach(db, monkeypatch):
    monkeypatch.setattr("bot.services.guardrails.get_db_path", lambda: db)
    async with aiosqlite.connect(db) as conn:
        # 2 safety complaints out of 10 total = 20% > 1% threshold
        for i in range(8):
            await conn.execute(
                "INSERT INTO feedback_events (user_id, venue_name, rating, feedback_type) VALUES (?, 'Venue', 1, 'positive')",
                (i,),
            )
        for i in range(2):
            await conn.execute(
                "INSERT INTO feedback_events (user_id, venue_name, rating, feedback_type) VALUES (?, 'Venue', -1, 'safety')",
                (100 + i,),
            )
        await conn.commit()
    result = await calculate_guardrails(7)
    assert result["safety_complaint_rate"]["is_ok"] is False
    assert result["safety_complaint_rate"]["value"] == 0.2


@pytest.mark.asyncio
async def test_degraded_response_breach(db, monkeypatch):
    monkeypatch.setattr("bot.services.guardrails.get_db_path", lambda: db)
    async with aiosqlite.connect(db) as conn:
        # 5 degraded out of 10 total = 50% > 15%
        for _ in range(5):
            await conn.execute(
                "INSERT INTO events (event_name, user_id) VALUES ('recommendation_shown', 1)"
            )
        for _ in range(5):
            await conn.execute(
                "INSERT INTO events (event_name, user_id) VALUES ('degraded_response', 1)"
            )
        await conn.commit()
    result = await calculate_guardrails(7)
    assert result["degraded_response_rate"]["is_ok"] is False
    assert result["degraded_response_rate"]["value"] == 0.5


@pytest.mark.asyncio
async def test_broken_cta_breach(db, monkeypatch):
    monkeypatch.setattr("bot.services.guardrails.get_db_path", lambda: db)
    async with aiosqlite.connect(db) as conn:
        # 5 venues without any CTA out of 5 = 100%
        for i in range(5):
            await conn.execute(
                "INSERT INTO venues (name, address) VALUES (?, ?)",
                (f"Venue {i}", f"Addr {i}"),
            )
        await conn.commit()
    result = await calculate_guardrails(7)
    assert result["broken_cta_rate"]["is_ok"] is False
    assert result["broken_cta_rate"]["value"] == 1.0


@pytest.mark.asyncio
async def test_check_guardrails_returns_breached(db, monkeypatch):
    monkeypatch.setattr("bot.services.guardrails.get_db_path", lambda: db)
    async with aiosqlite.connect(db) as conn:
        for i in range(5):
            await conn.execute(
                "INSERT INTO venues (name, address) VALUES (?, ?)",
                (f"Venue {i}", f"Addr {i}"),
            )
        await conn.commit()
    breached = await check_guardrails(7)
    names = [b["name"] for b in breached]
    assert "broken_cta_rate" in names
    assert "outdated_menu_rate" in names


@pytest.mark.asyncio
async def test_no_breaches_with_good_data(db, monkeypatch):
    monkeypatch.setattr("bot.services.guardrails.get_db_path", lambda: db)
    async with aiosqlite.connect(db) as conn:
        # Add venues with CTAs and menus
        for i in range(5):
            await conn.execute(
                "INSERT INTO venues (name, address, phone, dishes_json) VALUES (?, ?, ?, ?)",
                (f"Venue {i}", f"Addr {i}", "+7-900-000-0000", '[{"name":"Soup"}]'),
            )
        # Add good events
        for _ in range(10):
            await conn.execute(
                "INSERT INTO events (event_name, user_id) VALUES ('recommendation_shown', 1)"
            )
        await conn.commit()
    breached = await check_guardrails(7)
    assert len(breached) == 0
