"""
Tests for stats query functions (Task 9: Statistics dashboard).
"""
import pytest
import aiosqlite


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("TELEGRAM_TOKEN", "dummy")
    monkeypatch.setenv("CLAUDE_PROXY_API_KEY", "dummy")
    import importlib
    import bot.db.database as db_mod
    importlib.reload(db_mod)
    return db_path


async def _seed_venue(db_path: str) -> int:
    async with aiosqlite.connect(db_path) as db:
        cur = await db.execute(
            "INSERT INTO venues (name, address, is_active) VALUES (?, ?, 1)",
            ("Test Bistro", "ул. Тестовая, 1"),
        )
        venue_id = cur.lastrowid
        await db.commit()
    return venue_id


@pytest.mark.asyncio
async def test_venue_stats_empty(tmp_db):
    """get_venue_stats returns zeros when there is no data."""
    from bot.db.database import init_db
    await init_db()

    async with aiosqlite.connect(tmp_db) as db:
        await db.execute("INSERT INTO venues (name, is_active) VALUES ('Test', 1)")
        await db.commit()

    from bot.db.cabinet_queries import get_venue_stats
    stats = await get_venue_stats(1, "week")
    assert stats["recommendations"] == 0
    assert stats["views"] == 0
    assert stats["clicks"] == 0
    assert stats["visits"] == 0
    assert stats["avg_rank"] is None


@pytest.mark.asyncio
async def test_venue_stats_with_data(tmp_db):
    """get_venue_stats counts recommendations, views, clicks and visits correctly."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    async with aiosqlite.connect(tmp_db) as db:
        # Insert a recommendation request + 2 candidates for this venue
        cur = await db.execute(
            "INSERT INTO recommendation_requests (user_id, query_text) VALUES (NULL, 'пицца')"
        )
        req_id = cur.lastrowid

        await db.execute(
            "INSERT INTO recommendation_candidates (request_id, venue_id, rank) VALUES (?, ?, 1)",
            (req_id, venue_id),
        )
        await db.execute(
            "INSERT INTO recommendation_candidates (request_id, venue_id, rank) VALUES (?, ?, 2)",
            (req_id, venue_id),
        )

        # Insert a venue_detail_view event
        await db.execute(
            "INSERT INTO events (event_name, venue_id) VALUES ('venue_detail_view', ?)",
            (venue_id,),
        )

        # Insert a link_click event
        await db.execute(
            "INSERT INTO events (event_name, venue_id) VALUES ('link_click', ?)",
            (venue_id,),
        )

        # Insert a confirmed visit
        await db.execute(
            "INSERT INTO venue_intents (venue_id, survey_result) VALUES (?, 'visited')",
            (venue_id,),
        )

        await db.commit()

    from bot.db.cabinet_queries import get_venue_stats
    stats = await get_venue_stats(venue_id, "week")

    assert stats["recommendations"] == 2
    assert stats["views"] == 1
    assert stats["clicks"] == 1
    assert stats["visits"] == 1
    assert stats["avg_rank"] is not None


@pytest.mark.asyncio
async def test_venue_stats_daily_empty(tmp_db):
    """get_venue_stats_daily returns empty lists when there is no data."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import get_venue_stats_daily
    daily = await get_venue_stats_daily(venue_id, "week")
    assert daily["recommendations"] == []
    assert daily["views"] == []


@pytest.mark.asyncio
async def test_get_venue_reviews_empty(tmp_db):
    """get_venue_reviews returns empty list when there are no reviews."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import get_venue_reviews
    reviews = await get_venue_reviews(venue_id)
    assert reviews == []


@pytest.mark.asyncio
async def test_get_venue_reviews_with_data(tmp_db):
    """get_venue_reviews returns rows that have comment or rating."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    async with aiosqlite.connect(tmp_db) as db:
        # row with comment only
        await db.execute(
            "INSERT INTO venue_intents (venue_id, comment) VALUES (?, ?)",
            (venue_id, "Отличное место!"),
        )
        # row with rating only
        await db.execute(
            "INSERT INTO venue_intents (venue_id, rating) VALUES (?, ?)",
            (venue_id, 5),
        )
        # row with neither — should NOT appear
        await db.execute(
            "INSERT INTO venue_intents (venue_id, survey_result) VALUES (?, 'visited')",
            (venue_id,),
        )
        await db.commit()

    from bot.db.cabinet_queries import get_venue_reviews
    reviews = await get_venue_reviews(venue_id)
    assert len(reviews) == 2


@pytest.mark.asyncio
async def test_get_venue_top_queries(tmp_db):
    """get_venue_top_queries returns queries sorted by frequency."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    async with aiosqlite.connect(tmp_db) as db:
        for query, count in [("пицца", 3), ("суши", 1), ("бургер", 2)]:
            for _ in range(count):
                cur = await db.execute(
                    "INSERT INTO recommendation_requests (query_text) VALUES (?)", (query,)
                )
                req_id = cur.lastrowid
                await db.execute(
                    "INSERT INTO recommendation_candidates (request_id, venue_id) VALUES (?, ?)",
                    (req_id, venue_id),
                )
        await db.commit()

    from bot.db.cabinet_queries import get_venue_top_queries
    top = await get_venue_top_queries(venue_id, limit=10)
    assert len(top) == 3
    assert top[0]["query"] == "пицца"
    assert top[0]["count"] == 3
    assert top[1]["query"] == "бургер"
    assert top[1]["count"] == 2


@pytest.mark.asyncio
async def test_period_today_filters_correctly(tmp_db):
    """get_venue_stats with period='today' excludes old records."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    async with aiosqlite.connect(tmp_db) as db:
        # Insert an event with an old timestamp (8 days ago)
        await db.execute(
            "INSERT INTO events (event_name, venue_id, event_time) "
            "VALUES ('venue_detail_view', ?, datetime('now', '-8 days'))",
            (venue_id,),
        )
        # Insert a fresh event (today)
        await db.execute(
            "INSERT INTO events (event_name, venue_id) VALUES ('venue_detail_view', ?)",
            (venue_id,),
        )
        await db.commit()

    from bot.db.cabinet_queries import get_venue_stats
    stats_today = await get_venue_stats(venue_id, "today")
    assert stats_today["views"] == 1  # only the fresh one

    stats_week = await get_venue_stats(venue_id, "week")
    assert stats_week["views"] == 1  # old one still excluded (8 days > 7)

    stats_month = await get_venue_stats(venue_id, "month")
    assert stats_month["views"] == 2  # both included within 30 days
