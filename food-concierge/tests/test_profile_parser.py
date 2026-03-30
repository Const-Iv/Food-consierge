import pytest
import sys
import os
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


from bot.services.profile_parser import parse_profile_text, ParsedProfile, format_profile_for_confirmation


@pytest.mark.asyncio
async def test_parse_dairy_and_seafood_restriction():
    mock_response = '{"restrictions": ["no_dairy", "no_seafood"], "cuisines": [], "work_address": null, "home_address": null, "trusted_venues": [], "notes": null}'
    with patch("bot.services.profile_parser.call_claude", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = mock_response
        result = await parse_profile_text("Не ем молочку и морепродукты")
    assert isinstance(result, ParsedProfile)
    assert "no_dairy" in result.restrictions
    assert "no_seafood" in result.restrictions


@pytest.mark.asyncio
async def test_parse_work_address():
    mock_response = '{"restrictions": [], "cuisines": [], "work_address": "Адмиралтейство, СПБ", "home_address": null, "trusted_venues": [], "notes": null}'
    with patch("bot.services.profile_parser.call_claude", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = mock_response
        result = await parse_profile_text("Работаю рядом с Адмиралтейством в СПБ")
    assert result.work_address == "Адмиралтейство, СПБ"


@pytest.mark.asyncio
async def test_parse_trusted_venues():
    mock_response = '{"restrictions": [], "cuisines": [], "work_address": null, "home_address": null, "trusted_venues": ["Новиков Ресторан"], "notes": null}'
    with patch("bot.services.profile_parser.call_claude", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = mock_response
        result = await parse_profile_text("Доверяю ресторанам Новикова")
    assert "Новиков Ресторан" in result.trusted_venues


def test_format_profile_for_confirmation_restrictions():
    profile = ParsedProfile(
        restrictions=["no_dairy", "no_seafood"],
        cuisines=["italian"],
        work_address="Арбат, Москва",
        home_address=None,
        trusted_venues=[],
        notes=None,
    )
    text = format_profile_for_confirmation(profile)
    assert "без молочки" in text.lower() or "молочк" in text.lower()
    assert "Арбат" in text


def test_format_profile_empty():
    profile = ParsedProfile(
        restrictions=[],
        cuisines=[],
        work_address=None,
        home_address=None,
        trusted_venues=[],
        notes=None,
    )
    text = format_profile_for_confirmation(profile)
    assert len(text) > 0


@pytest.mark.asyncio
async def test_parse_returns_empty_profile_on_bad_response():
    """Claude returning garbage should return empty ParsedProfile, not raise."""
    with patch("bot.services.profile_parser.call_claude", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = "Это не JSON, а мусор"
        result = await parse_profile_text("какой-то текст")
    assert isinstance(result, ParsedProfile)
    assert result.restrictions == []
    assert result.cuisines == []
