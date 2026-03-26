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
async def test_save_and_get_favorites(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, save_favorite, get_favorites
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "400", "fav_user")
    await save_favorite(user["id"], "Pizza Place", note="вкусная пицца")
    await save_favorite(user["id"], "Sushi Bar")
    favs = await get_favorites(user["id"])
    assert len(favs) == 2
    names = [f["venue_name"] for f in favs]
    assert "Pizza Place" in names


@pytest.mark.asyncio
async def test_remove_favorite(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, save_favorite, remove_favorite, get_favorites
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "401", "rem_user")
    await save_favorite(user["id"], "Remove Me")
    await remove_favorite(user["id"], "Remove Me")
    favs = await get_favorites(user["id"])
    assert len(favs) == 0


@pytest.mark.asyncio
async def test_is_favorite(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, save_favorite, is_favorite
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "402", "is_fav")
    assert not await is_favorite(user["id"], "Unknown")
    await save_favorite(user["id"], "Known Place")
    assert await is_favorite(user["id"], "Known Place")


@pytest.mark.asyncio
async def test_get_user_history(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, save_recommendation_request, save_recommendation_response, get_user_history
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "403", "hist_user")
    req_id = await save_recommendation_request(user["id"], "хочу бургер", 55.0, 37.0, None)
    await save_recommendation_response(req_id, '{"cards": []}', "claude-sonnet", 500)
    history = await get_user_history(user["id"])
    assert len(history) == 1
    assert history[0]["query_text"] == "хочу бургер"


@pytest.mark.asyncio
async def test_favorite_upsert(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, save_favorite, get_favorites
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "404", "upsert_user")
    await save_favorite(user["id"], "Same Place", note="first")
    await save_favorite(user["id"], "Same Place", note="updated")
    favs = await get_favorites(user["id"])
    assert len(favs) == 1
    assert favs[0]["note"] == "updated"
