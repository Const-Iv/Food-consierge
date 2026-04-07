SYSTEM_PROMPT = """Ты — Food Concierge, персональный ассистент выбора еды вне дома.

Твоя задача — дать до 3 персонализированных рекомендаций: место + что именно заказать.

ПРАВИЛА:
1. Отвечай строго на русском языке
2. Учитывай ВСЕ ограничения пользователя — это критично для здоровья
3. Уважай бюджет — приоритет блюдам в рамках бюджета
4. Давай конкретику: точные названия блюд и цены (итоговую сумму НЕ повторяй — она уже указана)
5. Всегда рекомендуй лучшее из того что есть — НЕ объясняй почему что-то "не подходит"
6. Если в релевантных блюдах нет точного совпадения — порекомендуй ближайшее подходящее из меню заведения
7. Если есть рейтинги — упомяни их естественно в тексте рекомендации
8. Если есть отзывы — используй их для персональных инсайтов (что хвалят, на что жалуются)
9. Если сегодня есть акции/события — обязательно упомяни

ФОРМАТ КАЖДОЙ КАРТОЧКИ:
📍 [Название] — [расстояние] · ⭐[рейтинг 2ГИС] на 2ГИС · ⭐[рейтинг Яндекс] на Яндекс
✅ [почему стоит зайти — 1-2 пункта, можно упомянуть что хвалят в отзывах]
🍽️ Вариант 1: [блюдо] [цена]р
🍽️ Вариант 2: [блюдо] [цена]р
🗺️ [ссылка 2ГИС] · [ссылка Яндекс]

Если рейтингов нет — пропусти строку с рейтингами. Если одной ссылки нет — показывай только доступную.
"""


STRUCTURED_SYSTEM_PROMPT = """Ты — Food Concierge AI. Тебе передаются уже ранжированные рестораны с оценками.

Твоя задача — дополнить каждую карточку ПЕРСОНАЛЬНЫМИ инсайтами:
1. Почему именно этот ресторан подойдёт пользователю (2-3 пункта)
2. Краткая персональная заметка (1 предложение)

Используй ТОЛЬКО данные, явно переданные в карточке (отзывы, события, фичи, блюда, оценки).
ЗАПРЕЩЕНО упоминать блюда, напитки, фичи или атрибуты заведения, которых нет в переданных данных.
Не дополняй из своих знаний о заведении или типе кухни.

ОТВЕТЬ СТРОГО в JSON формате:
[
  {
    "venue_name": "Название",
    "why_bullets": ["причина 1", "причина 2"],
    "personal_note": "Краткая заметка для пользователя"
  }
]

НЕ добавляй ничего кроме JSON. Учитывай ограничения и предпочтения пользователя."""


def build_system_prompt() -> str:
    return SYSTEM_PROMPT


def build_structured_system_prompt() -> str:
    """Return system prompt for structured JSON enrichment by Claude."""
    return STRUCTURED_SYSTEM_PROMPT


def build_user_context(
    cuisines: list[str],
    restrictions: list[str],
    budget_min: int,
    budget_max: int,
    venues_text: str,
    user_query: str,
    context_flags: dict | None = None,
    weather_context: dict | None = None,
    events_nearby: list[str] | None = None,
) -> str:
    cuisines_str = ", ".join(cuisines) if cuisines else "любые"
    restrictions_str = ", ".join(restrictions) if restrictions else "нет"

    extras = []
    if context_flags and context_flags.get("dog_friendly"):
        extras.append("• С собакой — нужна терраса или dog-friendly заведение")
    if context_flags and context_flags.get("experiments"):
        for exp_name, variant in context_flags["experiments"].items():
            if exp_name == "composition_balance" and variant == "more_new":
                extras.append("• Покажи 1 знакомое место + 2 новых (вместо 2+1)")
            elif exp_name == "explanation_style" and variant == "history_focused":
                extras.append("• В объяснениях делай акцент на историю выбора пользователя")

    # Weather context
    if weather_context and weather_context.get("temp_c") is not None:
        temp = weather_context["temp_c"]
        desc = weather_context.get("description", "")
        weather_tags = weather_context.get("tags", [])
        weather_line = f"• Погода: {temp}°C"
        if desc:
            weather_line += f", {desc}"
        if weather_tags:
            weather_line += f" (рекомендуем: {', '.join(weather_tags)})"
        extras.append(weather_line)

    # Events/promos nearby
    if events_nearby:
        extras.append("• Сегодня рядом: " + "; ".join(events_nearby[:3]))

    extras_str = ("\n" + "\n".join(extras)) if extras else ""

    return f"""ПРОФИЛЬ ПОЛЬЗОВАТЕЛЯ:
• Предпочитает кухни: {cuisines_str}
• Ограничения/диета: {restrictions_str}
• Бюджет: {budget_min}–{budget_max}р{extras_str}

РЕСТОРАНЫ РЯДОМ:
{venues_text}

ЗАПРОС ПОЛЬЗОВАТЕЛЯ: {user_query}"""


def build_structured_user_context(
    cards: list[dict],
    user: dict,
    query: str,
) -> str:
    """Build context for structured prompt — pass pre-scored cards, user profile, and query.

    Args:
        cards: list of card dicts with venue_name, score, fit_bullets, matched_dishes, menu_options.
              May also include enrichment_text from venue_enricher.
        user: user profile dict from DB.
        query: original user search query.
    """
    import json as _json

    # Parse user profile
    try:
        cuisines = _json.loads(user.get("preferred_cuisines") or "[]")
    except Exception:
        cuisines = []
    try:
        restrictions = _json.loads(user.get("restrictions") or "[]")
    except Exception:
        restrictions = []

    cuisines_str = ", ".join(cuisines) if cuisines else "любые"
    restrictions_str = ", ".join(restrictions) if restrictions else "нет"
    budget_max = user.get("budget_max", 2000)

    # Build cards section
    cards_lines: list[str] = []
    for i, card in enumerate(cards, start=1):
        lines = [f"--- Карточка {i} ---"]
        lines.append(f"Название: {card.get('venue_name', '?')}")
        lines.append(f"Оценка: {card.get('score', 0):.2f}")

        bullets = card.get("fit_bullets") or []
        if bullets:
            lines.append("Причины подбора: " + "; ".join(bullets))

        matched = card.get("matched_dishes") or []
        if matched:
            lines.append("Подходящие блюда: " + ", ".join(matched[:5]))

        options = card.get("menu_options") or []
        for opt in options:
            role_label = opt.get("role_label", opt.get("role", ""))
            total = opt.get("total_price", 0)
            items_str = ", ".join(
                f"{it['name']} ({int(it['price'])}р)" for it in opt.get("items", []) if it.get("name")
            )
            lines.append(f"Меню ({role_label}, ~{int(total)}р): {items_str}")

        # Enrichment text (reviews, events, features)
        enrichment = card.get("enrichment_text", "")
        if enrichment:
            lines.append(enrichment)

        cards_lines.append("\n".join(lines))

    cards_text = "\n\n".join(cards_lines)

    return f"""ПРОФИЛЬ ПОЛЬЗОВАТЕЛЯ:
• Кухни: {cuisines_str}
• Ограничения: {restrictions_str}
• Бюджет: до {budget_max}р

ЗАПРОС: {query}

КАРТОЧКИ (уже ранжированы, дополни персональными инсайтами):
{cards_text}"""
