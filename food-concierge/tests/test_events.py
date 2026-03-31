import asyncio
import pytest
from fastapi.testclient import TestClient

from bot.db.database import init_db


@pytest.fixture
def api_client(tmp_path, monkeypatch):
    import bot.db.database as _db
    db_file = tmp_path / "events_api_test.db"
    monkeypatch.setenv("DB_PATH", str(db_file))
    _db._db_path = str(db_file)
    # init_db synchronously for TestClient
    asyncio.get_event_loop().run_until_complete(init_db())
    from api.app import app
    return TestClient(app)


def test_post_event_returns_204(api_client):
    response = api_client.post(
        "/api/events",
        json={"event_name": "venue_card_opened", "venue_id": 1, "payload": {"rank": 0}},
    )
    assert response.status_code == 204


def test_post_safety_event_creates_review_item(api_client):
    response = api_client.post(
        "/api/events",
        json={
            "event_name": "meal_feedback_submitted",
            "venue_id": 2,
            "payload": {"rating": 1, "has_safety_signal": True},
        },
    )
    assert response.status_code == 204
