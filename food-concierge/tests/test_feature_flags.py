import pytest
import aiosqlite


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


@pytest.fixture(autouse=True)
def clear_cache():
    """Clear the feature flags cache before each test."""
    from bot.services.feature_flags import invalidate_cache
    invalidate_cache()
    yield
    invalidate_cache()


@pytest.mark.asyncio
async def test_get_all_flags_seeds_defaults(tmp_db):
    from bot.db.database import init_db
    from bot.services.feature_flags import get_all_flags

    await init_db()
    flags = await get_all_flags()

    names = {f["name"] for f in flags}
    assert "response_target_count" in names
    assert "venue_radius_primary_km" in names
    assert len(flags) >= 9


@pytest.mark.asyncio
async def test_get_flag_returns_value(tmp_db):
    from bot.db.database import init_db
    from bot.services.feature_flags import get_all_flags, get_flag

    await init_db()
    await get_all_flags()  # seed defaults

    val = await get_flag("response_target_count")
    assert val == "3"


@pytest.mark.asyncio
async def test_get_flag_returns_default_for_unknown(tmp_db):
    from bot.db.database import init_db
    from bot.services.feature_flags import get_flag

    await init_db()

    val = await get_flag("nonexistent_flag", "fallback")
    assert val == "fallback"


@pytest.mark.asyncio
async def test_set_flag_updates_value(tmp_db):
    from bot.db.database import init_db
    from bot.services.feature_flags import get_all_flags, set_flag, get_flag, invalidate_cache

    await init_db()
    await get_all_flags()  # seed

    await set_flag("response_target_count", "5")

    # Should return from cache
    assert await get_flag("response_target_count") == "5"

    # Clear cache and re-read from DB
    invalidate_cache()
    assert await get_flag("response_target_count") == "5"


@pytest.mark.asyncio
async def test_get_flag_float(tmp_db):
    from bot.db.database import init_db
    from bot.services.feature_flags import get_all_flags, get_flag_float

    await init_db()
    await get_all_flags()  # seed

    val = await get_flag_float("venue_radius_primary_km")
    assert val == 2.0


@pytest.mark.asyncio
async def test_get_flag_bool(tmp_db):
    from bot.db.database import init_db
    from bot.services.feature_flags import get_all_flags, get_flag_bool

    await init_db()
    await get_all_flags()  # seed

    val = await get_flag_bool("allow_2_results_fallback")
    assert val is True


@pytest.mark.asyncio
async def test_cache_invalidation(tmp_db):
    from bot.db.database import init_db
    from bot.services.feature_flags import get_flag, set_flag, invalidate_cache, _cache

    await init_db()

    await set_flag("test_flag", "abc")
    assert "test_flag" in _cache

    invalidate_cache()
    assert "test_flag" not in _cache

    # Should re-fetch from DB
    val = await get_flag("test_flag")
    assert val == "abc"
