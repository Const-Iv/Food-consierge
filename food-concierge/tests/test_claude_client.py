import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.fixture(autouse=True)
def set_env(monkeypatch):
    monkeypatch.setenv("TELEGRAM_TOKEN", "dummy")
    monkeypatch.setenv("CLAUDE_PROXY_API_KEY", "test-key-123")


@pytest.mark.asyncio
async def test_get_recommendation_returns_text():
    mock_content = MagicMock()
    mock_content.text = "Вот 3 рекомендации для вас..."

    mock_message = MagicMock()
    mock_message.content = [mock_content]

    mock_client_instance = AsyncMock()
    mock_client_instance.messages = AsyncMock()
    mock_client_instance.messages.create = AsyncMock(return_value=mock_message)

    with patch("anthropic.AsyncAnthropic") as mock_cls:
        mock_cls.return_value = mock_client_instance
        from bot.services.claude_client import get_recommendation
        result = await get_recommendation(
            system_prompt="Ты ассистент",
            user_context="Профиль: без ограничений\nРестораны: Кафе — 0.5 км",
        )

    assert "рекомендации" in result.lower()
    mock_client_instance.messages.create.assert_called_once()


@pytest.mark.asyncio
async def test_get_recommendation_passes_correct_params():
    mock_content = MagicMock()
    mock_content.text = "Ответ"

    mock_message = MagicMock()
    mock_message.content = [mock_content]

    mock_client_instance = AsyncMock()
    mock_client_instance.messages = AsyncMock()
    mock_client_instance.messages.create = AsyncMock(return_value=mock_message)

    with patch("anthropic.AsyncAnthropic") as mock_cls:
        mock_cls.return_value = mock_client_instance
        from bot.services.claude_client import get_recommendation
        await get_recommendation("system", "context")

    call_kwargs = mock_client_instance.messages.create.call_args.kwargs
    assert call_kwargs["max_tokens"] == 2000
    assert call_kwargs["system"] == "system"
    assert call_kwargs["messages"][0]["content"] == "context"
