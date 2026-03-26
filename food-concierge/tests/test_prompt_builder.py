from bot.services.prompt_builder import build_system_prompt, build_user_context


def test_system_prompt_not_empty():
    prompt = build_system_prompt()
    assert len(prompt) > 100
    assert "Food Concierge" in prompt
    assert "ограничения" in prompt.lower()


def test_system_prompt_contains_format():
    prompt = build_system_prompt()
    assert "Вариант 1" in prompt
    assert "Вариант 2" in prompt
    assert "бюджет" in prompt.lower()


def test_user_context_contains_profile():
    context = build_user_context(
        cuisines=["asian", "italian"],
        restrictions=["no_dairy"],
        budget_min=500,
        budget_max=1200,
        venues_text="🍽️ Тест Кафе (0.5 км)\n   Средний чек: ~700р",
        user_query="хочу суши",
    )
    assert "asian" in context
    assert "no_dairy" in context
    assert "500" in context
    assert "1200" in context
    assert "Тест Кафе" in context
    assert "хочу суши" in context


def test_user_context_empty_cuisines():
    context = build_user_context(
        cuisines=[],
        restrictions=[],
        budget_min=0,
        budget_max=2000,
        venues_text="...",
        user_query="что-нибудь",
    )
    assert "любые" in context
    assert "нет" in context
