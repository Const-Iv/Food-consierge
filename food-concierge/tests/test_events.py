import json
import pytest
from bot.db.events import log_event, get_events
from bot.db.database import init_db


@pytest.fixture(autouse=True)
async def setup_db(tmp_path, monkeypatch):
    import bot.db.database as _db
    db_file = tmp_path / "test.db"
    monkeypatch.setenv("DB_PATH", str(db_file))
    _db._db_path = str(db_file)
    await init_db()


@pytest.mark.asyncio
async def test_log_event_basic():
    await log_event("test_event", venue_id=42, payload={"reason": "test"})
    events = await get_events(event_name="test_event")
    assert len(events) == 1
    assert events[0]["venue_id"] == 42


@pytest.mark.asyncio
async def test_log_candidate_filtered_out():
    await log_event(
        "candidate_filtered_out",
        venue_id=10,
        payload={"reason": "allergen_risk"},
    )
    events = await get_events(event_name="candidate_filtered_out")
    assert len(events) == 1
    payload = json.loads(events[0]["payload"])
    assert payload["reason"] == "allergen_risk"


@pytest.mark.asyncio
async def test_log_candidate_scored():
    await log_event(
        "candidate_scored",
        venue_id=5,
        payload={"total_score": 0.82, "breakdown": {"distance": 0.9}},
    )
    events = await get_events(event_name="candidate_scored")
    assert len(events) == 1
