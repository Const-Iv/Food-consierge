import pytest
import aiosqlite
from bot.db.venue_data import (
    get_venue_channels,
    set_primary_cta,
    get_venue_hours,
    set_venue_hours,
    is_venue_open_now,
)


@pytest.fixture
async def db(tmp_path):
    db_path = str(tmp_path / "test.db")
    async with aiosqlite.connect(db_path) as conn:
        await conn.executescript("""
            CREATE TABLE venues (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                address TEXT,
                is_active INTEGER DEFAULT 1,
                UNIQUE(name, address)
            );
            CREATE TABLE venue_channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                venue_id INTEGER NOT NULL REFERENCES venues(id),
                channel_type TEXT NOT NULL,
                channel_url TEXT,
                is_primary INTEGER DEFAULT 0,
                is_active INTEGER DEFAULT 1,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE venue_hours (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                venue_id INTEGER NOT NULL REFERENCES venues(id),
                weekday INTEGER NOT NULL,
                open_time TEXT,
                close_time TEXT,
                is_closed INTEGER DEFAULT 0,
                special_rules TEXT,
                UNIQUE(venue_id, weekday)
            );
            INSERT INTO venues (name, address) VALUES ('Test Cafe', 'Main St 1');
        """)
        await conn.commit()
    return db_path


@pytest.mark.asyncio
async def test_set_and_get_channels(db, monkeypatch):
    monkeypatch.setattr("bot.db.venue_data.get_db_path", lambda: db)
    await set_primary_cta(1, "phone", "+7-900-123-4567")
    channels = await get_venue_channels(1)
    assert len(channels) == 1
    assert channels[0]["channel_type"] == "phone"
    assert channels[0]["channel_url"] == "+7-900-123-4567"
    assert channels[0]["is_primary"] == 1


@pytest.mark.asyncio
async def test_set_primary_demotes_old(db, monkeypatch):
    monkeypatch.setattr("bot.db.venue_data.get_db_path", lambda: db)
    await set_primary_cta(1, "phone", "+7-900-123-4567")
    await set_primary_cta(1, "telegram", "https://t.me/testcafe")
    channels = await get_venue_channels(1)
    primaries = [c for c in channels if c["is_primary"] == 1]
    assert len(primaries) == 1
    assert primaries[0]["channel_type"] == "telegram"


@pytest.mark.asyncio
async def test_set_and_get_hours(db, monkeypatch):
    monkeypatch.setattr("bot.db.venue_data.get_db_path", lambda: db)
    hours = [
        {"weekday": 0, "open_time": "09:00", "close_time": "22:00"},
        {"weekday": 1, "open_time": "09:00", "close_time": "22:00"},
        {"weekday": 6, "open_time": "10:00", "close_time": "23:00", "is_closed": 0},
    ]
    await set_venue_hours(1, hours)
    result = await get_venue_hours(1)
    assert len(result) == 3
    assert result[0]["weekday"] == 0
    assert result[0]["open_time"] == "09:00"


@pytest.mark.asyncio
async def test_set_hours_upsert(db, monkeypatch):
    monkeypatch.setattr("bot.db.venue_data.get_db_path", lambda: db)
    await set_venue_hours(1, [{"weekday": 0, "open_time": "09:00", "close_time": "22:00"}])
    await set_venue_hours(1, [{"weekday": 0, "open_time": "10:00", "close_time": "23:00"}])
    result = await get_venue_hours(1)
    assert len(result) == 1
    assert result[0]["open_time"] == "10:00"


@pytest.mark.asyncio
async def test_closed_day(db, monkeypatch):
    monkeypatch.setattr("bot.db.venue_data.get_db_path", lambda: db)
    from datetime import datetime
    now = datetime.now()
    weekday = now.weekday()
    await set_venue_hours(1, [{"weekday": weekday, "is_closed": 1}])
    assert await is_venue_open_now(1) is False


@pytest.mark.asyncio
async def test_no_hours_assume_open(db, monkeypatch):
    monkeypatch.setattr("bot.db.venue_data.get_db_path", lambda: db)
    assert await is_venue_open_now(1) is True


@pytest.mark.asyncio
async def test_open_during_hours(db, monkeypatch):
    monkeypatch.setattr("bot.db.venue_data.get_db_path", lambda: db)
    from datetime import datetime
    now = datetime.now()
    weekday = now.weekday()
    # Set hours that cover the current time
    await set_venue_hours(1, [{"weekday": weekday, "open_time": "00:00", "close_time": "23:59"}])
    assert await is_venue_open_now(1) is True


@pytest.mark.asyncio
async def test_closed_outside_hours(db, monkeypatch):
    monkeypatch.setattr("bot.db.venue_data.get_db_path", lambda: db)
    from datetime import datetime
    now = datetime.now()
    weekday = now.weekday()
    current_hour = now.hour
    # Set hours that DON'T cover the current time
    if current_hour < 12:
        await set_venue_hours(1, [{"weekday": weekday, "open_time": "18:00", "close_time": "23:00"}])
    else:
        await set_venue_hours(1, [{"weekday": weekday, "open_time": "01:00", "close_time": "05:00"}])
    assert await is_venue_open_now(1) is False
