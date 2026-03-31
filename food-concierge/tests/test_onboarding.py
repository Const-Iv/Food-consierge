import pytest
import sys
import os
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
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


def make_update(text=None, contact=None, location=None, user_id=12345, username="testuser"):
    update = MagicMock()
    update.effective_user.id = user_id
    update.effective_user.username = username
    update.effective_user.first_name = "Test"
    update.message.text = text
    update.message.contact = contact
    update.message.location = location
    update.message.reply_text = AsyncMock()
    return update


def make_context(user_data=None):
    ctx = MagicMock()
    ctx.user_data = user_data or {}
    return ctx


@pytest.mark.asyncio
async def test_start_shows_dual_buttons():
    """New users see two paths: guest and register."""
    from bot.handlers.onboarding import start, STEP_CHOICE

    with patch("bot.handlers.onboarding.get_or_create_user_by_platform", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = {"id": 1, "onboarding_done": 0, "is_guest": 1}
        update = make_update()
        ctx = make_context()
        result = await start(update, ctx)

    assert result == STEP_CHOICE
    call_text = update.message.reply_text.call_args[0][0]
    assert "Выбрать сейчас" in call_text or "сейчас" in call_text.lower()


@pytest.mark.asyncio
async def test_start_returning_user_skips_onboarding():
    """Returning users (onboarding_done=1) skip straight to END."""
    from bot.handlers.onboarding import start
    from telegram.ext import ConversationHandler

    with patch("bot.handlers.onboarding.get_or_create_user_by_platform", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = {"id": 1, "onboarding_done": 1, "is_guest": 0}
        update = make_update()
        ctx = make_context()
        result = await start(update, ctx)

    assert result == ConversationHandler.END


@pytest.mark.asyncio
async def test_guest_choice_leads_to_query_screen():
    """Choosing 'Выбрать сейчас' leads to GUEST_QUERY state."""
    from bot.handlers.onboarding import step_choice, GUEST_QUERY

    update = make_update(text="Выбрать сейчас")
    ctx = make_context({"user_id": 1})
    result = await step_choice(update, ctx)

    assert result == GUEST_QUERY


@pytest.mark.asyncio
async def test_register_choice_leads_to_phone():
    """Choosing 'Настроить точнее' leads to REG_PHONE state."""
    from bot.handlers.onboarding import step_choice, REG_PHONE

    update = make_update(text="Настроить точнее")
    ctx = make_context({"user_id": 1})
    result = await step_choice(update, ctx)

    assert result == REG_PHONE


@pytest.mark.asyncio
async def test_consents_blocks_without_mandatory():
    """Proceeding without mandatory consents keeps user on consent screen."""
    from bot.handlers.onboarding import step_consents_toggle, REG_CONSENTS

    update = make_update(text="✅ Продолжить")
    ctx = make_context({"user_id": 1, "consent_terms": 0, "consent_data": 0})
    result = await step_consents_toggle(update, ctx)

    assert result == REG_CONSENTS
    call_text = update.message.reply_text.call_args[0][0]
    assert "обязательн" in call_text.lower() or "необходимо" in call_text.lower()


@pytest.mark.asyncio
async def test_profile_confirm_all_correct_saves_profile():
    """'Всё верно' on confirmation screen saves profile and ends onboarding."""
    from bot.handlers.onboarding import step_profile_confirm
    from telegram.ext import ConversationHandler

    parsed = MagicMock()
    parsed.restrictions = ["no_dairy"]
    parsed.cuisines = ["italian"]
    parsed.work_address = None
    parsed.home_address = None
    parsed.trusted_venues = []
    parsed.notes = None

    update = make_update(text="Всё верно ✓")
    ctx = make_context({"user_id": 1, "parsed_profile": parsed})

    with patch("bot.handlers.onboarding.update_user_profile", new_callable=AsyncMock):
        with patch("bot.handlers.onboarding.set_user_guest_flag", new_callable=AsyncMock):
            result = await step_profile_confirm(update, ctx)

    assert result == ConversationHandler.END


@pytest.mark.asyncio
async def test_profile_notes_saved_on_confirm(tmp_db):
    """profile_notes must contain the raw free-text entered by the user."""
    from unittest.mock import AsyncMock, MagicMock, patch
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, get_user_by_id

    await init_db()
    user = await get_or_create_user_by_platform("telegram", "42", "tester")

    update = MagicMock()
    update.message.text = "Всё верно ✓"
    update.message.reply_text = AsyncMock()
    context = MagicMock()
    context.user_data = {
        "user_id": user["id"],
        "raw_profile_text": "Не ем молочку и морепродукты, работаю у Адмиралтейства",
        "parsed_profile": None,
    }

    from bot.handlers.onboarding import step_profile_confirm
    with patch("bot.handlers.onboarding.set_user_guest_flag", new_callable=AsyncMock):
        with patch("bot.handlers.onboarding.update_user_profile", new_callable=AsyncMock) as mock_upd:
            await step_profile_confirm(update, context)

    # Check profile_notes was passed
    calls_kwargs = [call.kwargs for call in mock_upd.call_args_list]
    calls_flat = {k: v for d in calls_kwargs for k, v in d.items()}
    assert "profile_notes" in calls_flat
    assert calls_flat["profile_notes"] == "Не ем молочку и морепродукты, работаю у Адмиралтейства"
