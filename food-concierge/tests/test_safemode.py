import pytest
import json
from bot.services.safe_filter import (
    has_strict_restrictions,
    get_confidence_thresholds,
    filter_by_confidence,
    apply_safe_mode,
    SAFE_MODE_VENUE_CONFIDENCE,
    NORMAL_VENUE_CONFIDENCE,
)


def test_has_strict_restrictions_true():
    user = {"restrictions": json.dumps(["no_dairy", "vegetarian"])}
    assert has_strict_restrictions(user) is True


def test_has_strict_restrictions_false():
    user = {"restrictions": json.dumps(["vegetarian"])}
    assert has_strict_restrictions(user) is False


def test_has_strict_restrictions_empty():
    user = {"restrictions": "[]"}
    assert has_strict_restrictions(user) is False


def test_confidence_thresholds_normal():
    user = {"restrictions": "[]", "safe_mode": 0}
    vt, dt = get_confidence_thresholds(user)
    assert vt == NORMAL_VENUE_CONFIDENCE


def test_confidence_thresholds_safe_mode():
    user = {"restrictions": "[]", "safe_mode": 1}
    vt, dt = get_confidence_thresholds(user)
    assert vt == SAFE_MODE_VENUE_CONFIDENCE


def test_confidence_thresholds_strict_restrictions():
    user = {"restrictions": json.dumps(["no_dairy"]), "safe_mode": 0}
    vt, dt = get_confidence_thresholds(user)
    assert vt == SAFE_MODE_VENUE_CONFIDENCE


def test_filter_by_confidence_removes_low():
    venues = [
        {"name": "Good", "confidence": 0.8, "matched_dishes": [{"name": "d1", "confidence": 0.9}]},
        {"name": "Bad", "confidence": 0.3, "matched_dishes": [{"name": "d2", "confidence": 0.9}]},
    ]
    result = filter_by_confidence(venues, 0.65, 0.75)
    assert len(result) == 1
    assert result[0]["name"] == "Good"


def test_filter_by_confidence_removes_low_dish():
    venues = [
        {"name": "Mixed", "confidence": 0.8, "matched_dishes": [
            {"name": "safe", "confidence": 0.9},
            {"name": "risky", "confidence": 0.5},
        ]},
    ]
    result = filter_by_confidence(venues, 0.65, 0.75)
    assert len(result) == 1
    assert len(result[0]["matched_dishes"]) == 1
    assert result[0]["matched_dishes"][0]["name"] == "safe"


def test_apply_safe_mode_returns_risk_note():
    venues = [
        {"name": "Good", "confidence": 0.8, "matched_dishes": []},
        {"name": "Bad", "confidence": 0.3, "matched_dishes": []},
    ]
    user = {"safe_mode": 1, "restrictions": "[]"}
    filtered, note = apply_safe_mode(venues, user)
    assert len(filtered) == 1
    assert note is not None
    assert "1 заведений" in note


def test_apply_safe_mode_no_filter_normal():
    venues = [
        {"name": "A", "confidence": 0.8, "matched_dishes": []},
        {"name": "B", "confidence": 0.6, "matched_dishes": []},
    ]
    user = {"safe_mode": 0, "restrictions": "[]"}
    filtered, note = apply_safe_mode(venues, user)
    assert len(filtered) == 2
    assert note is None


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
async def test_safemode_toggle(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, update_user_profile, get_user_by_platform
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "700", "safe_user")
    # Default safe_mode should be falsy
    assert not user.get("safe_mode")
    # Toggle on
    await update_user_profile(user["id"], safe_mode=1)
    updated = await get_user_by_platform("telegram", "700")
    assert updated["safe_mode"] == 1
    # Toggle off
    await update_user_profile(user["id"], safe_mode=0)
    updated = await get_user_by_platform("telegram", "700")
    assert updated["safe_mode"] == 0
