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
async def test_discovery_pref_default(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "900", "disc_user")
    # discovery_pref defaults to 'balanced' (or None before migration)
    pref = user.get("discovery_pref")
    assert pref is None or pref == "balanced"


@pytest.mark.asyncio
async def test_discovery_pref_update(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, update_user_profile, get_user_by_platform
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "901", "disc_user2")
    await update_user_profile(user["id"], discovery_pref="more_new")
    updated = await get_user_by_platform("telegram", "901")
    assert updated["discovery_pref"] == "more_new"


@pytest.mark.asyncio
async def test_discovery_pref_toggle(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, update_user_profile, get_user_by_platform
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "902", "toggle_user")
    await update_user_profile(user["id"], discovery_pref="more_familiar")
    u = await get_user_by_platform("telegram", "902")
    assert u["discovery_pref"] == "more_familiar"
    await update_user_profile(user["id"], discovery_pref="balanced")
    u = await get_user_by_platform("telegram", "902")
    assert u["discovery_pref"] == "balanced"


def test_discovery_options_valid():
    from bot.handlers.discovery import DISCOVERY_OPTIONS, DISCOVERY_LABELS
    for key, (label, value) in DISCOVERY_OPTIONS.items():
        assert value in DISCOVERY_LABELS
