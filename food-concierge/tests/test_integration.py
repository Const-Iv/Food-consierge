"""
Integration tests: full pipeline end-to-end.
Verifies deterministic-first behavior.
"""
import json
import pytest
from unittest.mock import patch, AsyncMock


@pytest.fixture
async def db_setup(tmp_path, monkeypatch):
    import bot.db.database as _db
    db_file = tmp_path / "integration_test.db"
    monkeypatch.setenv("DB_PATH", str(db_file))
    _db._db_path = str(db_file)
    from bot.db.database import init_db
    await init_db()
    return str(db_file)


@pytest.mark.asyncio
async def test_parser_rule_based_no_ai(db_setup):
    """Structured input with 3+ signals: AI parser must NOT be called."""
    with patch("bot.services.request_parser._ai_parse", new_callable=AsyncMock) as mock_ai:
        from bot.services.request_parser import parse_request
        req = await parse_request(
            query_text="быстро без молочки до 800",  # 3 signals: time, dairy, budget
            lat=56.8, lon=60.6,
        )
        mock_ai.assert_not_called()
        assert req.parser_level_used in ("structured", "rule_based")
        assert req.budget_limit_rub == 800
        assert "no_dairy" in req.soft_exclusions


@pytest.mark.asyncio
async def test_soft_restriction_never_becomes_hard(db_setup):
    """'без молочки' must stay as soft_exclusion, never hard_allergen."""
    from bot.services.request_parser import parse_request
    req = await parse_request(query_text="без молочки", lat=56.8, lon=60.6)
    assert "no_dairy" not in req.hard_allergens
    assert "no_dairy" in req.soft_exclusions


@pytest.mark.asyncio
async def test_hard_allergen_from_text(db_setup):
    """'аллергия на орехи' must go to hard_allergens."""
    from bot.services.request_parser import parse_request
    req = await parse_request(query_text="аллергия на орехи", lat=56.8, lon=60.6)
    assert "no_nuts" in req.hard_allergens
    assert "no_nuts" not in req.soft_exclusions


@pytest.mark.asyncio
async def test_explainer_no_forbidden_phrases(db_setup):
    """Template explainer must never produce forbidden phrases."""
    from bot.services.explainer import build_explanation, FORBIDDEN_PHRASES
    from bot.services.ranking import ScoreBreakdown
    from bot.services.confidence import VenueConfidence, ConfidenceLevel

    venue = {"id": 1, "name": "Test", "avg_check": 700, "rating_2gis": 4.3}
    scores = ScoreBreakdown(
        distance=0.85, budget_fit=0.9, context_fit=0.7,
        menu_coverage=0.6, restriction_safety=0.95,
        preference_match=0.8, reliability=0.7,
        service_fit=0.8, personal_affinity=0.2,
    )
    confidence = VenueConfidence(
        venue_id=1, venue_name="Test", level=ConfidenceLevel.HIGH, score=0.85,
    )
    explanation = build_explanation(
        venue=venue, scores=scores, confidence=confidence,
        eta_minutes=8, relationship_type="new",
    )

    all_text = " ".join([explanation.short] + explanation.bullets + [explanation.risk_note or ""])
    for phrase in FORBIDDEN_PHRASES:
        assert phrase not in all_text.lower(), f"Forbidden phrase found: {phrase}"


@pytest.mark.asyncio
async def test_events_logged_after_recommendation(db_setup):
    """After run_recommendation, response_composed event must be logged."""
    import aiosqlite
    from bot.db.database import get_db_path

    # Seed a venue
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            """INSERT INTO venues (name, address, lat, lon, avg_check, dishes_json, is_active)
               VALUES (?, ?, ?, ?, ?, ?, 1)""",
            (
                "Тест Кафе", "ул. Тестовая 1", 56.8, 60.6, 600,
                json.dumps([{"name": "Борщ", "price": 350, "category": "Супы"}]),
            ),
        )
        await db.commit()

    with patch("bot.services.request_parser._ai_parse", new_callable=AsyncMock, return_value={}):
        from api.recommend import run_recommendation
        result = await run_recommendation(query="хочу поесть", lat=56.8, lon=60.6)

    # Give fire-and-forget tasks time to complete
    import asyncio
    await asyncio.sleep(0.1)

    from bot.db.events import get_events
    all_events = await get_events(limit=50)
    event_names = {e["event_name"] for e in all_events}
    assert "response_composed" in event_names
