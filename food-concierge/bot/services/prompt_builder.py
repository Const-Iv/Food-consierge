SYSTEM_PROMPT = """Ты — Food Concierge, персональный ассистент выбора еды вне дома.

Твоя задача — дать ровно 3 персонализированные рекомендации: место + что именно заказать.

ПРАВИЛА:
1. Отвечай строго на русском языке
2. Учитывай ВСЕ ограничения пользователя — это критично для здоровья
3. Уважай бюджет — не предлагай блюда выше указанного максимума
4. Давай конкретику: точные названия блюд из меню, цены, итоговая сумма

ФОРМАТ КАЖДОЙ КАРТОЧКИ (3 штуки):
📍 [Название места] — [расстояние]
✅ Почему подходит:
  • [причина 1]
  • [причина 2]
🍽️ Вариант 1: [блюдо] [цена] + [блюдо] [цена] = [итого]р
🍽️ Вариант 2: [блюдо] [цена] = [итого]р
⚠️ Риск: [если есть неопределённость по аллергенам или составу — предупреди]
📞 [телефон] | 🗺️ [ссылка на карты]

Если подходящих мест меньше 3 — дай столько сколько есть и объясни почему остальные не подходят.
Если ни одно место не подходит — честно скажи об этом и объясни причину.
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
