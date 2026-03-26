import pytest
from bot.services.profiling import get_next_question, should_ask_question, PROFILE_QUESTIONS


def test_get_next_question_first():
    q = get_next_question(0)
    assert q is not None
    assert q["field"] == "spice_tolerance"


def test_get_next_question_all_asked():
    q = get_next_question(len(PROFILE_QUESTIONS))
    assert q is None


def test_should_ask_question_too_early():
    assert not should_ask_question(questions_asked=0, total_requests=2)


def test_should_ask_question_right_time():
    assert should_ask_question(questions_asked=0, total_requests=3)


def test_should_ask_question_second():
    assert should_ask_question(questions_asked=1, total_requests=6)


def test_should_ask_question_all_done():
    assert not should_ask_question(questions_asked=len(PROFILE_QUESTIONS), total_requests=100)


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
async def test_get_user_request_count(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, save_recommendation_request, get_user_request_count
    await init_db()
    user = await get_or_create_user_by_platform("telegram", "600", "prof_user")
    assert await get_user_request_count(user["id"]) == 0
    await save_recommendation_request(user["id"], "q1", 55.0, 37.0, None)
    await save_recommendation_request(user["id"], "q2", 55.0, 37.0, None)
    assert await get_user_request_count(user["id"]) == 2
