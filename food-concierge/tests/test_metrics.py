import pytest


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    import sys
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


@pytest.mark.asyncio
async def test_cohort_metrics_empty(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_cohort_metrics
    await init_db()
    m = await get_cohort_metrics()
    assert isinstance(m, dict)
    assert "requests_by_time" in m
    assert "wau" in m
    assert m["wau"] == 0


@pytest.mark.asyncio
async def test_cohort_metrics_with_data(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import (
        get_or_create_user_by_platform, save_recommendation_request,
        save_recommendation_response, save_feedback, get_cohort_metrics,
    )
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "1000", "metrics_user")
    req_id = await save_recommendation_request(user["id"], "query", 55.0, 37.0, None)
    await save_recommendation_response(req_id, "{}", "claude", 350)
    await save_feedback(user["id"], "Cafe", 1, "query")

    m = await get_cohort_metrics()
    assert m["wau"] >= 1
    assert m["avg_latency_ms"] > 0
    total_requests = sum(m["requests_by_time"].values())
    assert total_requests >= 1


@pytest.mark.asyncio
async def test_create_and_close_incident(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import (
        get_or_create_user_by_platform, create_incident,
        get_open_incidents, close_incident,
    )
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "1001", "inc_user")
    inc_id = await create_incident(user["id"], None, "bad_data", "Wrong menu at venue X")

    incidents = await get_open_incidents()
    assert len(incidents) == 1
    assert incidents[0]["tag"] == "bad_data"

    await close_incident(inc_id)
    incidents = await get_open_incidents()
    assert len(incidents) == 0


@pytest.mark.asyncio
async def test_incident_with_request_id(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import (
        get_or_create_user_by_platform, save_recommendation_request,
        create_incident, get_open_incidents,
    )
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "1002", "inc_user2")
    req_id = await save_recommendation_request(user["id"], "bad rec", 55.0, 37.0, None)
    inc_id = await create_incident(user["id"], req_id, "bad_ranking", "Irrelevant results")

    incidents = await get_open_incidents()
    assert incidents[0]["request_id"] == req_id
