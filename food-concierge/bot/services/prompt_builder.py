SYSTEM_PROMPT = """Ты — Food Concierge, персональный ассистент выбора еды вне дома.

Твоя задача — дать до 3 персонализированных рекомендаций: место + что именно заказать.

ПРАВИЛА:
1. Отвечай строго на русском языке
2. Учитывай ВСЕ ограничения пользователя — это критично для здоровья
3. Уважай бюджет — приоритет блюдам в рамках бюджета
4. Давай конкретику: точные названия блюд, цены, итоговая сумма
5. Всегда рекомендуй лучшее из того что есть — НЕ объясняй почему что-то "не подходит"
6. Если в релевантных блюдах нет точного совпадения — порекомендуй ближайшее подходящее из меню заведения

ФОРМАТ КАЖДОЙ КАРТОЧКИ:
📍 [Название] — [расстояние]
✅ [почему стоит зайти — 1-2 пункта]
🍽️ Вариант 1: [блюдо] [цена]р
🍽️ Вариант 2: [блюдо] [цена]р
🗺️ [ссылка на карты]
"""


def build_system_prompt() -> str:
    return SYSTEM_PROMPT


def build_user_context(
    cuisines: list[str],
    restrictions: list[str],
    budget_min: int,
    budget_max: int,
    venues_text: str,
    user_query: str,
    context_flags: dict | None = None,
) -> str:
    cuisines_str = ", ".join(cuisines) if cuisines else "любые"
    restrictions_str = ", ".join(restrictions) if restrictions else "нет"

    extras = []
    if context_flags and context_flags.get("dog_friendly"):
        extras.append("• С собакой — нужна терраса или dog-friendly заведение")
    extras_str = ("\n" + "\n".join(extras)) if extras else ""

    return f"""ПРОФИЛЬ ПОЛЬЗОВАТЕЛЯ:
• Предпочитает кухни: {cuisines_str}
• Ограничения/диета: {restrictions_str}
• Бюджет: {budget_min}–{budget_max}р{extras_str}

РЕСТОРАНЫ РЯДОМ:
{venues_text}

ЗАПРОС ПОЛЬЗОВАТЕЛЯ: {user_query}"""
