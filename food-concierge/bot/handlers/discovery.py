import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, CommandHandler, CallbackQueryHandler
from bot.db.queries import get_user_by_platform, update_user_profile

logger = logging.getLogger(__name__)

DISCOVERY_OPTIONS = {
    "disc_more_new": ("🔍 Больше новых мест", "more_new"),
    "disc_balanced": ("⚖️ Баланс", "balanced"),
    "disc_more_familiar": ("🏠 Больше знакомых", "more_familiar"),
}

DISCOVERY_LABELS = {
    "more_new": "🔍 Больше новых мест",
    "balanced": "⚖️ Баланс нового и знакомого",
    "more_familiar": "🏠 Больше знакомых мест",
}


async def handle_discovery_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/discovery — set familiar/new preference."""
    tg_user = update.effective_user
    user = await get_user_by_platform("telegram", str(tg_user.id))
    if not user:
        await update.message.reply_text("Сначала пройди онбординг: /start")
        return

    current = user.get("discovery_pref", "balanced") or "balanced"
    current_label = DISCOVERY_LABELS.get(current, current)

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(label, callback_data=key)]
        for key, (label, _) in DISCOVERY_OPTIONS.items()
    ])
    await update.message.reply_text(
        f"Текущая настройка: **{current_label}**\n\n"
        "Как подбирать заведения?",
        reply_markup=keyboard,
        parse_mode="Markdown",
    )


async def handle_discovery_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    tg_user = update.effective_user
    user = await get_user_by_platform("telegram", str(tg_user.id))
    if not user:
        return

    data = query.data
    if data not in DISCOVERY_OPTIONS:
        return

    label, value = DISCOVERY_OPTIONS[data]
    await update_user_profile(user["id"], discovery_pref=value)

    await query.edit_message_text(
        f"Настройка изменена: **{label}**\n\n"
        "Это повлияет на следующие рекомендации.",
        parse_mode="Markdown",
    )


def get_discovery_handlers() -> list:
    return [
        CommandHandler("discovery", handle_discovery_command),
        CallbackQueryHandler(handle_discovery_callback, pattern="^disc_"),
    ]
