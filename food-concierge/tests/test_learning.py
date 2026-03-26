import json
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
async def test_positive_feedback_increases_affinity(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, upsert_venue, increment_venue_affinity, get_user_affinity_map
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "100", "tester")
    await upsert_venue("TestCafe", "addr", 55.0, 37.0, "italian", 800, None, "", "[]")
    await increment_venue_affinity(user["id"], "TestCafe", rating=1)
    amap = await get_user_affinity_map(user["id"])
    assert len(amap) == 1
    assert list(amap.values())[0] > 0


@pytest.mark.asyncio
async def test_negative_feedback_decreases_affinity(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, upsert_venue, increment_venue_affinity, get_user_affinity_map
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "101", "tester2")
    await upsert_venue("BadCafe", "addr2", 55.0, 37.0, "russian", 500, None, "", "[]")
    await increment_venue_affinity(user["id"], "BadCafe", rating=-1)
    amap = await get_user_affinity_map(user["id"])
    assert list(amap.values())[0] < 0


@pytest.mark.asyncio
async def test_affinity_score_clamped_at_minus_one(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, upsert_venue, increment_venue_affinity, get_user_affinity_map
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "102", "tester3")
    await upsert_venue("WorstCafe", "addr3", 55.0, 37.0, "fast", 300, None, "", "[]")
    for _ in range(10):
        await increment_venue_affinity(user["id"], "WorstCafe", rating=-1)
    amap = await get_user_affinity_map(user["id"])
    assert list(amap.values())[0] >= -1.0


@pytest.mark.asyncio
async def test_search_dishes_with_affinity_boost():
    from bot.services.venue_filter import search_dishes
    venues = [
        {"id": 1, "name": "Fav", "distance_km": 1.0, "dishes_json": json.dumps([{"name": "Паста", "price": 500, "category": "Итальянская"}])},
        {"id": 2, "name": "New", "distance_km": 0.5, "dishes_json": json.dumps([{"name": "Паста карбонара", "price": 600, "category": "Итальянская"}])},
    ]
    result_with_aff = search_dishes(venues, "паста", affinity_map={1: 5.0, 2: -1.0})
    assert result_with_aff[0]["name"] == "Fav"
