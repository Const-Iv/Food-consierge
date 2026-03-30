import pytest
import sys
import os
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def make_update(text=None, location=None, user_id=999):
    update = MagicMock()
    update.effective_user.id = user_id
    update.effective_user.username = "testuser"
    update.message.text = text
    update.message.location = location
    update.message.reply_text = AsyncMock()
    return update


def make_context(user_data=None):
    ctx = MagicMock()
    ctx.user_data = user_data or {}
    return ctx


@pytest.mark.asyncio
async def test_handle_food_request_shows_home_and_work_when_saved():
    """Location prompt shows Home and Work buttons when saved."""
    from bot.handlers.recommend import handle_food_request

    user = {
        "id": 1,
        "onboarding_done": 1,
        "is_guest": 0,
        "home_lat": 55.7,
        "home_lon": 37.6,
        "home_address": "Арбат, Москва",
        "work_lat": 55.75,
        "work_lon": 37.62,
        "work_address": "Охотный ряд",
    }

    with patch("bot.handlers.recommend.get_user_by_platform", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = user
        update = make_update(text="хочу суши")
        ctx = make_context()
        await handle_food_request(update, ctx)

    # Should have been called (asking for location)
    assert update.message.reply_text.called
    # Check that reply_markup contains home/work options
    call_kwargs = update.message.reply_text.call_args
    markup = call_kwargs[1].get("reply_markup") if call_kwargs[1] else None
    if markup:
        # keyboard rows should contain home/work buttons
        all_buttons = [btn for row in markup.keyboard for btn in row]
        button_texts = [b if isinstance(b, str) else b.text for b in all_buttons]
        assert any("дома" in t or "работе" in t for t in button_texts)


@pytest.mark.asyncio
async def test_handle_food_request_no_saved_buttons_when_empty():
    """Location prompt shows no Home/Work buttons when not saved."""
    from bot.handlers.recommend import handle_food_request

    user = {
        "id": 2,
        "onboarding_done": 1,
        "is_guest": 1,
        "home_lat": None,
        "home_lon": None,
        "home_address": None,
        "work_lat": None,
        "work_lon": None,
        "work_address": None,
    }

    with patch("bot.handlers.recommend.get_user_by_platform", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = user
        update = make_update(text="что поесть рядом")
        ctx = make_context()
        await handle_food_request(update, ctx)

    assert update.message.reply_text.called
    call_kwargs = update.message.reply_text.call_args
    markup = call_kwargs[1].get("reply_markup") if call_kwargs[1] else None
    if markup:
        all_buttons = [btn for row in markup.keyboard for btn in row]
        button_texts = [b if isinstance(b, str) else b.text for b in all_buttons]
        assert not any("дома" in t for t in button_texts)
        assert not any("работе" in t for t in button_texts)


@pytest.mark.asyncio
async def test_guest_user_allowed_through_onboarding_check():
    """Guest users (is_guest=1, onboarding_done=1) can make requests."""
    from bot.handlers.recommend import handle_food_request, WAIT_LOCATION

    user = {
        "id": 3,
        "onboarding_done": 1,
        "is_guest": 1,
        "home_lat": None,
        "home_lon": None,
        "home_address": None,
        "work_lat": None,
        "work_lon": None,
        "work_address": None,
    }

    with patch("bot.handlers.recommend.get_user_by_platform", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = user
        update = make_update(text="что поесть рядом")
        ctx = make_context()
        result = await handle_food_request(update, ctx)

    # Should NOT block the guest user — should ask for location
    assert result == WAIT_LOCATION
