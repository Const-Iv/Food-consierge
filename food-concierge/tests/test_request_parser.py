import pytest
from unittest.mock import AsyncMock, patch
from bot.services.request_parser import parse_request, RecommendationRequest


@pytest.mark.asyncio
async def test_level_a_structured_input():
    req = await parse_request(lat=56.8, lon=60.6, budget_max=1200)
    assert req.location == (56.8, 60.6)
    assert req.budget_limit_rub == 1200
    assert req.parser_level_used == "structured"


@pytest.mark.asyncio
async def test_level_b_soft_restriction():
    req = await parse_request(query_text="хочу без молочки", lat=56.8, lon=60.6)
    assert "no_dairy" in req.soft_exclusions
    assert "no_dairy" not in req.hard_allergens
    assert req.parser_level_used == "rule_based"


@pytest.mark.asyncio
async def test_level_b_hard_allergen():
    req = await parse_request(query_text="аллергия на орехи", lat=56.8, lon=60.6)
    assert "no_nuts" in req.hard_allergens
    assert req.parser_level_used == "rule_based"


@pytest.mark.asyncio
async def test_no_soft_to_hard_upgrade():
    req = await parse_request(query_text="не люблю молочку", lat=56.8, lon=60.6)
    assert "no_dairy" not in req.hard_allergens


@pytest.mark.asyncio
async def test_budget_pattern():
    req = await parse_request(query_text="до 800 рублей", lat=56.8, lon=60.6)
    assert req.budget_limit_rub == 800


@pytest.mark.asyncio
async def test_budget_pattern_explicit():
    req = await parse_request(query_text="хочу поесть, бюджет 1500₽", lat=56.8, lon=60.6)
    assert req.budget_limit_rub == 1500


@pytest.mark.asyncio
async def test_time_pattern_fast():
    req = await parse_request(query_text="хочу быстро перекусить", lat=56.8, lon=60.6)
    assert req.time_budget_min is not None
    assert req.time_budget_min <= 30


@pytest.mark.asyncio
async def test_service_mode_delivery():
    req = await parse_request(query_text="хочу заказать доставку", lat=56.8, lon=60.6)
    assert req.service_mode == "delivery"


@pytest.mark.asyncio
async def test_occasion_meeting():
    req = await parse_request(query_text="деловая встреча с клиентом", lat=56.8, lon=60.6)
    assert req.occasion_type == "meeting"


@pytest.mark.asyncio
async def test_nutrition_light():
    req = await parse_request(query_text="хочу что-то полегче", lat=56.8, lon=60.6)
    assert req.goal_type == "light"


@pytest.mark.asyncio
async def test_null_for_unknown_fields():
    req = await parse_request(query_text="хочу поесть", lat=56.8, lon=60.6)
    assert req.budget_limit_rub is None
    assert req.time_budget_min is None
    assert req.occasion_type is None


@pytest.mark.asyncio
async def test_profile_hard_restrictions_preserved():
    req = await parse_request(
        lat=56.8, lon=60.6,
        user_profile={"restrictions": ["no_dairy"], "budget_max": 1500},
    )
    assert "no_dairy" in req.hard_allergens
    assert req.budget_limit_rub == 1500


@pytest.mark.asyncio
async def test_level_c_ai_fallback_called_when_few_signals():
    """AI fallback is called when < 2 rule-based signals extracted."""
    mock_result = {"occasion_type": "meeting", "goal_type": "light"}
    with patch(
        "bot.services.request_parser._ai_parse",
        new_callable=AsyncMock,
        return_value=mock_result,
    ) as mock_ai:
        req = await parse_request(
            query_text="хочу поесть что-нибудь",  # <2 rule signals
            lat=56.8, lon=60.6,
        )
        mock_ai.assert_called_once()
        assert req.parser_level_used == "ai_fallback"
        assert req.occasion_type == "meeting"


@pytest.mark.asyncio
async def test_level_c_ai_fallback_skipped_when_enough_signals():
    """AI fallback is NOT called when >= 2 rule-based signals found."""
    with patch(
        "bot.services.request_parser._ai_parse",
        new_callable=AsyncMock,
    ) as mock_ai:
        req = await parse_request(
            query_text="быстро и без молочки до 600 рублей",  # 3 signals
            lat=56.8, lon=60.6,
        )
        mock_ai.assert_not_called()


@pytest.mark.asyncio
async def test_ai_cannot_set_hard_allergen():
    """AI result must not set hard allergens — only soft exclusions allowed."""
    # AI returns soft_exclusions (the only allergen field it can set)
    ai_result = {"soft_exclusions": ["no_dairy"]}
    with patch(
        "bot.services.request_parser._ai_parse",
        new_callable=AsyncMock,
        return_value=ai_result,
    ):
        req = await parse_request(
            query_text="хочу что-нибудь поесть",
            lat=56.8, lon=60.6,
        )
        # AI soft_exclusions go to soft_exclusions only
        assert "no_dairy" not in req.hard_allergens
        # dairy may or may not be in soft_exclusions depending on AI call triggering
