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


async def _setup_tables(db_path: str):
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            "CREATE TABLE IF NOT EXISTS events ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "event_name TEXT NOT NULL, "
            "event_time DATETIME DEFAULT CURRENT_TIMESTAMP, "
            "user_id INTEGER, "
            "request_id INTEGER, "
            "response_id INTEGER, "
            "venue_id INTEGER, "
            "platform TEXT DEFAULT 'telegram', "
            "payload TEXT)"
        )
        await db.execute(
            "CREATE TABLE IF NOT EXISTS feedback_events ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "user_id INTEGER, "
            "venue_name TEXT, "
            "rating INTEGER, "
            "request_text TEXT, "
            "created_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
        await db.commit()


async def _insert_event(db_path: str, event_name: str, user_id: int = None):
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            "INSERT INTO events (event_name, user_id) VALUES (?, ?)",
            (event_name, user_id),
        )
        await db.commit()


async def _insert_feedback(db_path: str, rating: int, user_id: int = None):
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            "INSERT INTO feedback_events (user_id, venue_name, rating) VALUES (?, ?, ?)",
            (user_id, "Test Venue", rating),
        )
        await db.commit()


@pytest.mark.asyncio
async def test_acceptance_rate_empty(tmp_db):
    import bot.db.database as db_module
    db_module._db_path = tmp_db
    await _setup_tables(tmp_db)

    from bot.services.metrics_calc import calculate_acceptance_rate
    rate = await calculate_acceptance_rate()
    assert rate == 0.0


@pytest.mark.asyncio
async def test_acceptance_rate_calculation(tmp_db):
    import bot.db.database as db_module
    db_module._db_path = tmp_db
    await _setup_tables(tmp_db)

    # 3 sessions (recommendation_shown), 2 cta_clicked
    for _ in range(3):
        await _insert_event(tmp_db, "recommendation_shown", user_id=1)
    for _ in range(2):
        await _insert_event(tmp_db, "cta_clicked", user_id=1)

    from bot.services.metrics_calc import calculate_acceptance_rate
    rate = await calculate_acceptance_rate()
    assert rate == round(2 / 3, 4)


@pytest.mark.asyncio
async def test_degraded_rate_calculation(tmp_db):
    import bot.db.database as db_module
    db_module._db_path = tmp_db
    await _setup_tables(tmp_db)

    # 4 total sessions: 3 recommendation_shown + 1 degraded_response
    for _ in range(3):
        await _insert_event(tmp_db, "recommendation_shown", user_id=1)
    await _insert_event(tmp_db, "degraded_response", user_id=2)

    from bot.services.metrics_calc import calculate_degraded_rate
    rate = await calculate_degraded_rate()
    # degraded_response counts both as a session and as a degraded event
    # total_sessions = 4, degraded = 1
    assert rate == round(1 / 4, 4)


@pytest.mark.asyncio
async def test_positive_fit_rate(tmp_db):
    import bot.db.database as db_module
    db_module._db_path = tmp_db
    await _setup_tables(tmp_db)

    # 3 positive (rating=1), 1 negative (rating=-1)
    for _ in range(3):
        await _insert_feedback(tmp_db, rating=1, user_id=1)
    await _insert_feedback(tmp_db, rating=-1, user_id=2)

    from bot.services.metrics_calc import calculate_positive_fit_rate
    rate = await calculate_positive_fit_rate()
    assert rate == round(3 / 4, 4)


@pytest.mark.asyncio
async def test_positive_fit_rate_empty(tmp_db):
    import bot.db.database as db_module
    db_module._db_path = tmp_db
    await _setup_tables(tmp_db)

    from bot.services.metrics_calc import calculate_positive_fit_rate
    rate = await calculate_positive_fit_rate()
    assert rate == 0.0


@pytest.mark.asyncio
async def test_rqi_is_float_between_0_and_1(tmp_db):
    import bot.db.database as db_module
    db_module._db_path = tmp_db
    await _setup_tables(tmp_db)

    # Insert mixed data
    for _ in range(5):
        await _insert_event(tmp_db, "recommendation_shown", user_id=1)
    for _ in range(3):
        await _insert_event(tmp_db, "cta_clicked", user_id=1)
    for _ in range(2):
        await _insert_event(tmp_db, "venue_selected", user_id=1)
    await _insert_event(tmp_db, "degraded_response", user_id=2)
    for _ in range(4):
        await _insert_feedback(tmp_db, rating=1, user_id=1)
    await _insert_feedback(tmp_db, rating=-1, user_id=2)

    from bot.services.metrics_calc import calculate_rqi
    rqi = await calculate_rqi()
    assert isinstance(rqi, float)
    assert 0.0 <= rqi <= 1.0


@pytest.mark.asyncio
async def test_rqi_empty_db_returns_zero(tmp_db):
    import bot.db.database as db_module
    db_module._db_path = tmp_db
    await _setup_tables(tmp_db)

    from bot.services.metrics_calc import calculate_rqi
    rqi = await calculate_rqi()
    assert rqi == 0.0


@pytest.mark.asyncio
async def test_get_wau(tmp_db):
    import bot.db.database as db_module
    db_module._db_path = tmp_db
    await _setup_tables(tmp_db)

    await _insert_event(tmp_db, "recommendation_shown", user_id=1)
    await _insert_event(tmp_db, "recommendation_shown", user_id=1)
    await _insert_event(tmp_db, "recommendation_shown", user_id=2)
    await _insert_event(tmp_db, "recommendation_shown", user_id=None)

    from bot.services.metrics_calc import get_wau
    wau = await get_wau()
    assert wau == 2  # user_id=None excluded


@pytest.mark.asyncio
async def test_get_dashboard_metrics_keys(tmp_db):
    import bot.db.database as db_module
    db_module._db_path = tmp_db
    await _setup_tables(tmp_db)

    from bot.services.metrics_calc import get_dashboard_metrics
    metrics = await get_dashboard_metrics()
    expected_keys = {"wau", "acceptance_rate", "venue_selection_rate",
                     "degraded_rate", "positive_fit_rate", "rqi", "period_days"}
    assert set(metrics.keys()) == expected_keys
    assert metrics["period_days"] == 7
