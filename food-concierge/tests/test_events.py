import pytest
import json
from bot.db.events import log_event, get_events, get_event_counts

@pytest.fixture
async def db(tmp_path):
    import aiosqlite
    db_path = str(tmp_path / "test.db")
    async with aiosqlite.connect(db_path) as conn:
        await conn.executescript("""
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
            CREATE INDEX idx_events_name_time ON events(event_name, event_time);
        """)
        await conn.commit()
    return db_path

@pytest.mark.asyncio
async def test_log_event(db, monkeypatch):
    monkeypatch.setattr("bot.db.events.get_db_path", lambda: db)
    await log_event("recommendation_shown", user_id=1, payload={"cards_count": 3})
    events = await get_events(event_name="recommendation_shown")
    assert len(events) == 1
    assert events[0]["user_id"] == 1
    assert json.loads(events[0]["payload"])["cards_count"] == 3

@pytest.mark.asyncio
async def test_get_event_counts(db, monkeypatch):
    monkeypatch.setattr("bot.db.events.get_db_path", lambda: db)
    await log_event("recommendation_shown", user_id=1)
    await log_event("recommendation_shown", user_id=2)
    await log_event("cta_clicked", user_id=1)
    counts = await get_event_counts(days=7)
    assert counts["recommendation_shown"] == 2
    assert counts["cta_clicked"] == 1

@pytest.mark.asyncio
async def test_log_event_no_payload(db, monkeypatch):
    monkeypatch.setattr("bot.db.events.get_db_path", lambda: db)
    await log_event("onboarding_completed", user_id=5)
    events = await get_events(event_name="onboarding_completed")
    assert len(events) == 1
    assert events[0]["payload"] is None
