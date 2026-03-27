import pytest
import json
import aiosqlite
from bot.services.launch_readiness import check_readiness, LAUNCH_CRITERIA


@pytest.fixture
async def db(tmp_path):
    db_path = str(tmp_path / "test.db")
    async with aiosqlite.connect(db_path) as conn:
        await conn.executescript("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT,
                onboarding_done INTEGER DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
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
            CREATE TABLE recommendation_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                query_text TEXT,
                lat REAL,
                lon REAL,
                context_json TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE recommendation_responses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id INTEGER,
                cards_json TEXT,
                model_used TEXT,
                latency_ms INTEGER,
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
async def test_empty_db_all_fail(db, monkeypatch):
    monkeypatch.setattr("bot.services.launch_readiness.get_db_path", lambda: db)
    result = await check_readiness()
    assert "catalog" in result
    assert "recommendations" in result
    assert "ux" in result
    assert "risk" in result
    # Catalog min_venues should fail (0 < 300)
    assert result["catalog"]["min_venues"]["passed"] is False
    assert result["catalog"]["min_venues"]["value"] == 0


@pytest.mark.asyncio
async def test_catalog_passes_with_enough_data(db, monkeypatch):
    monkeypatch.setattr("bot.services.launch_readiness.get_db_path", lambda: db)
    async with aiosqlite.connect(db) as conn:
        for i in range(300):
            await conn.execute(
                "INSERT INTO venues (name, address, phone, maps_url, dishes_json) VALUES (?, ?, ?, ?, ?)",
                (f"Venue {i}", f"Addr {i}", "+7-900-000-0000", "https://maps.example.com", '[{"name":"Soup"}]'),
            )
        await conn.commit()
    result = await check_readiness()
    cat = result["catalog"]
    assert cat["min_venues"]["passed"] is True
    assert cat["menu_coverage_pct"]["passed"] is True
    assert cat["cta_coverage_pct"]["passed"] is True
    assert cat["phone_coverage_pct"]["passed"] is True


@pytest.mark.asyncio
async def test_recommendation_quality(db, monkeypatch):
    monkeypatch.setattr("bot.services.launch_readiness.get_db_path", lambda: db)
    async with aiosqlite.connect(db) as conn:
        # 10 requests, each with 3-card response
        for i in range(10):
            await conn.execute(
                "INSERT INTO recommendation_requests (user_id, query_text) VALUES (1, 'test')"
            )
            cards = json.dumps([{"v": 1}, {"v": 2}, {"v": 3}])
            await conn.execute(
                "INSERT INTO recommendation_responses (request_id, cards_json) VALUES (?, ?)",
                (i + 1, cards),
            )
            await conn.execute(
                "INSERT INTO events (event_name, user_id) VALUES ('recommendation_shown', 1)"
            )
        await conn.commit()
    result = await check_readiness()
    recs = result["recommendations"]
    assert recs["three_cards_pct"]["value"] == 100.0
    assert recs["three_cards_pct"]["passed"] is True
    assert recs["two_cards_pct"]["passed"] is True
    assert recs["low_confidence_pct"]["passed"] is True


@pytest.mark.asyncio
async def test_risk_safety_complaints(db, monkeypatch):
    monkeypatch.setattr("bot.services.launch_readiness.get_db_path", lambda: db)
    async with aiosqlite.connect(db) as conn:
        await conn.execute(
            "INSERT INTO feedback_events (user_id, venue_name, rating, feedback_type) "
            "VALUES (1, 'Bad Place', -1, 'safety')"
        )
        await conn.commit()
    result = await check_readiness()
    assert result["risk"]["safety_complaints"]["passed"] is False
    assert result["risk"]["safety_complaints"]["value"] == 1


@pytest.mark.asyncio
async def test_ux_onboarding(db, monkeypatch):
    monkeypatch.setattr("bot.services.launch_readiness.get_db_path", lambda: db)
    async with aiosqlite.connect(db) as conn:
        for i in range(10):
            await conn.execute(
                "INSERT INTO users (username, onboarding_done) VALUES (?, ?)",
                (f"user{i}", 1 if i < 5 else 0),
            )
        await conn.commit()
    result = await check_readiness()
    assert result["ux"]["onboarding_completion_pct"]["value"] == 50.0
    assert result["ux"]["onboarding_completion_pct"]["passed"] is True  # target 40%
