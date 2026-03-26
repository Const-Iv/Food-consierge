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
async def test_create_and_assign_experiment(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, create_experiment
    from bot.services.experiment import get_experiment_variants
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "200", "exp_user")
    await create_experiment("test_exp", "Test", json.dumps(["control", "variant_a"]), 100)
    variants = await get_experiment_variants(user["id"])
    assert "test_exp" in variants
    assert variants["test_exp"] in ("control", "variant_a")


@pytest.mark.asyncio
async def test_experiment_assignment_is_sticky(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, create_experiment
    from bot.services.experiment import get_experiment_variants
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "201", "sticky_user")
    await create_experiment("sticky_exp", "Sticky", json.dumps(["a", "b"]), 100)
    v1 = await get_experiment_variants(user["id"])
    v2 = await get_experiment_variants(user["id"])
    assert v1["sticky_exp"] == v2["sticky_exp"]


@pytest.mark.asyncio
async def test_experiment_respects_traffic_pct(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, create_experiment
    from bot.services.experiment import get_experiment_variants
    await init_db()
    await create_experiment("low_traffic", "Low", json.dumps(["a", "b"]), traffic_pct=0)
    user = await get_or_create_user_by_platform("telegram", "202", "no_exp")
    variants = await get_experiment_variants(user["id"])
    assert "low_traffic" not in variants


@pytest.mark.asyncio
async def test_deterministic_variant_assignment():
    from bot.services.experiment import _deterministic_variant
    v1 = _deterministic_variant(1, "exp", ["a", "b"])
    v2 = _deterministic_variant(1, "exp", ["a", "b"])
    assert v1 == v2
    results = set()
    for uid in range(100):
        results.add(_deterministic_variant(uid, "exp", ["a", "b"]))
    assert len(results) == 2
