import logging
from telegram import Update
from telegram.ext import ContextTypes, CommandHandler
from bot.db.queries import (
    get_user_by_platform, get_user_role, set_user_role,
    get_all_users_count, get_venue_count, get_feedback_stats,
)
import config

logger = logging.getLogger(__name__)


def _is_admin(telegram_id: int) -> bool:
    return telegram_id in config.ADMIN_TELEGRAM_IDS


async def _check_role(update: Update, required_role: str = "admin") -> dict | None:
    tg_user = update.effective_user
    if not tg_user:
        return None
    if _is_admin(tg_user.id):
        user = await get_user_by_platform("telegram", str(tg_user.id))
        if user and await get_user_role(user["id"]) != "admin":
            await set_user_role(user["id"], "admin")
        return user
    user = await get_user_by_platform("telegram", str(tg_user.id))
    if not user:
        await update.message.reply_text("Сначала пройди онбординг: /start")
        return None
    role = await get_user_role(user["id"])
    role_hierarchy = {"user": 0, "moderator": 1, "admin": 2}
    if role_hierarchy.get(role, 0) < role_hierarchy.get(required_role, 0):
        await update.message.reply_text("У тебя нет прав для этой команды.")
        return None
    return user


async def handle_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = await _check_role(update, "admin")
    if not user:
        return
    users_count = await get_all_users_count()
    venues_count = await get_venue_count()
    feedback = await get_feedback_stats()
    positive = feedback.get(1, 0)
    negative = feedback.get(-1, 0)
    total_fb = positive + negative
    text = (
        f"📊 **Статистика бота**\n\n"
        f"👥 Пользователей: {users_count}\n"
        f"🏪 Заведений: {venues_count}\n"
        f"📝 Отзывов: {total_fb}\n"
        f"  👍 Положительных: {positive}\n"
        f"  👎 Отрицательных: {negative}\n"
    )
    if total_fb > 0:
        text += f"  📈 Satisfaction: {positive / total_fb * 100:.0f}%\n"
    await update.message.reply_text(text, parse_mode="Markdown")


async def handle_set_role(update: Update, context: ContextTypes.DEFAULT_TYPE):
    admin = await _check_role(update, "admin")
    if not admin:
        return
    args = context.args
    if not args or len(args) < 2:
        await update.message.reply_text("Использование: /setrole <telegram_id> <user|moderator|admin>")
        return
    platform_id, role = args[0], args[1]
    if role not in ("user", "moderator", "admin"):
        await update.message.reply_text("Роль должна быть: user, moderator или admin")
        return
    target = await get_user_by_platform("telegram", platform_id)
    if not target:
        await update.message.reply_text(f"Пользователь с telegram_id={platform_id} не найден.")
        return
    await set_user_role(target["id"], role)
    await update.message.reply_text(f"Роль пользователя {target.get('username', platform_id)} изменена на {role}.")


async def handle_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    admin = await _check_role(update, "admin")
    if not admin:
        return
    if not context.args:
        await update.message.reply_text("Использование: /broadcast <текст сообщения>")
        return
    message = " ".join(context.args)
    await update.message.reply_text(f"📢 Broadcast (stub): {message[:100]}...")


def get_admin_handlers() -> list[CommandHandler]:
    return [
        CommandHandler("stats", handle_stats),
        CommandHandler("setrole", handle_set_role),
        CommandHandler("broadcast", handle_broadcast),
    ]
