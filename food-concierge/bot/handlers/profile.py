import logging
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import ContextTypes, ConversationHandler, CommandHandler, MessageHandler, filters
from bot.db.queries import get_user_by_platform, update_user_profile
from bot.services.profiling import PROFILE_QUESTIONS, get_next_question

logger = logging.getLogger(__name__)

WAIT_PROFILE_ANSWER = 0


async def handle_profile_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show current profile. /profile"""
    tg_user = update.effective_user
    user = await get_user_by_platform("telegram", str(tg_user.id))
    if not user:
        await update.message.reply_text("Сначала пройди онбординг: /start")
        return

    import json
    cuisines = json.loads(user.get("preferred_cuisines") or "[]")
    restrictions = json.loads(user.get("restrictions") or "[]")

    lines = ["👤 **Твой профиль:**\n"]
    lines.append(f"🍴 Кухни: {', '.join(cuisines) if cuisines else 'любые'}")
    lines.append(f"⚠️ Ограничения: {', '.join(restrictions) if restrictions else 'нет'}")
    lines.append(f"💰 Бюджет: {user.get('budget_min', 0)}–{user.get('budget_max', 2000)}р")
    lines.append(f"🏠 Дом: {user.get('home_address') or 'не задан'}")

    if user.get("spice_tolerance"):
        labels = {"mild": "не острое", "medium": "средне", "hot": "острое"}
        lines.append(f"🌶 Острота: {labels.get(user['spice_tolerance'], user['spice_tolerance'])}")
    if user.get("health_goal"):
        labels = {"protein": "больше белка", "low_carb": "меньше углеводов", "balanced": "сбалансированно"}
        lines.append(f"🎯 Цель: {labels.get(user['health_goal'], user['health_goal'])}")
    if user.get("service_pref"):
        labels = {"dine_in": "в заведении", "takeaway": "с собой", "delivery": "доставка"}
        lines.append(f"🍽 Формат: {labels.get(user['service_pref'], user['service_pref'])}")

    discovery = user.get("discovery_pref", "balanced")
    labels = {"more_new": "больше новых мест", "more_familiar": "больше знакомых", "balanced": "баланс"}
    lines.append(f"🔍 Открытия: {labels.get(discovery, discovery)}")

    safe = "включён" if user.get("safe_mode") else "выключен"
    lines.append(f"🛡 Безопасный режим: {safe}")

    lines.append("\nКоманды: /editprofile, /discovery, /safemode")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def start_profile_question(update_or_query, context: ContextTypes.DEFAULT_TYPE, user: dict):
    """Trigger a profiling question after a recommendation (called from recommend handler)."""
    questions_asked = user.get("profile_questions_asked", 0) or 0
    question = get_next_question(questions_asked)
    if not question:
        return

    context.user_data["profiling_field"] = question["field"]
    context.user_data["profiling_map"] = question["map"]
    context.user_data["profiling_user_id"] = user["id"]
    context.user_data["profiling_questions_asked"] = questions_asked

    reply_markup = ReplyKeyboardMarkup(question["options"], resize_keyboard=True, one_time_keyboard=True)

    if hasattr(update_or_query, "message") and update_or_query.message:
        await update_or_query.message.reply_text(
            f"💡 Быстрый вопрос для лучших рекомендаций:\n\n{question['question']}",
            reply_markup=reply_markup,
        )
    return True


async def handle_profile_answer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle answer to a profiling question."""
    field = context.user_data.get("profiling_field")
    mapping = context.user_data.get("profiling_map", {})
    user_id = context.user_data.get("profiling_user_id")
    questions_asked = context.user_data.get("profiling_questions_asked", 0)

    if not field or not user_id:
        return ConversationHandler.END

    value = mapping.get(update.message.text)
    updates = {"profile_questions_asked": questions_asked + 1}
    if value is not None:
        updates[field] = value

    await update_user_profile(user_id, **updates)

    # Clean up
    for key in ["profiling_field", "profiling_map", "profiling_user_id", "profiling_questions_asked"]:
        context.user_data.pop(key, None)

    await update.message.reply_text("Спасибо! Учту в следующих рекомендациях 👍", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END
