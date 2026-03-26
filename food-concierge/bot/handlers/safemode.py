import logging
from telegram import Update
from telegram.ext import ContextTypes, CommandHandler
from bot.db.queries import get_user_by_platform, update_user_profile

logger = logging.getLogger(__name__)


async def handle_safemode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/safemode — toggle safe mode on/off."""
    tg_user = update.effective_user
    user = await get_user_by_platform("telegram", str(tg_user.id))
    if not user:
        await update.message.reply_text("Сначала пройди онбординг: /start")
        return

    current = user.get("safe_mode", 0) or 0
    new_val = 0 if current else 1
    await update_user_profile(user["id"], safe_mode=new_val)

    if new_val:
        await update.message.reply_text(
            "🛡 **Безопасный режим включён**\n\n"
            "Теперь я буду рекомендовать только заведения с высокой уверенностью "
            "по составу блюд и аллергенам.\n\n"
            "Для отключения: /safemode",
            parse_mode="Markdown",
        )
    else:
        await update.message.reply_text(
            "🔓 Безопасный режим выключен.\n"
            "Теперь показываю все подходящие заведения.\n\n"
            "Для включения: /safemode",
        )


def get_safemode_handler() -> CommandHandler:
    return CommandHandler("safemode", handle_safemode)
