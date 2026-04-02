from __future__ import annotations
import logging
from telegram import Update
from telegram.ext import ContextTypes, CommandHandler
from bot.db.queries import (
    get_user_by_platform, get_user_role, set_user_role,
    get_all_users_count, get_venue_count, get_feedback_stats,
    get_cohort_metrics, create_incident, get_open_incidents, close_incident,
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


async def handle_metrics(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin command: /metrics — show cohort metrics."""
    user = await _check_role(update, "moderator")
    if not user:
        return

    m = await get_cohort_metrics()
    req_by_time = m.get("requests_by_time", {})
    fb = m.get("feedback", {})
    pos = fb.get(1, 0)
    neg = fb.get(-1, 0)
    total_fb = pos + neg

    text = "📊 **Метрики по когортам**\n\n"
    text += "**Запросы по времени:**\n"
    for cohort in ["morning", "lunch", "dinner", "night"]:
        emoji = {"morning": "🌅", "lunch": "☀️", "dinner": "🌆", "night": "🌙"}.get(cohort, "")
        text += f"  {emoji} {cohort}: {req_by_time.get(cohort, 0)}\n"

    text += f"\n**WAU (7 дней):** {m.get('wau', 0)}\n"
    text += f"**Avg latency:** {m.get('avg_latency_ms', 0)}ms\n"
    text += f"**Favorites:** {m.get('total_favorites', 0)}\n"

    if total_fb > 0:
        text += f"\n**Feedback:** 👍{pos} / 👎{neg} ({pos/total_fb*100:.0f}% positive)\n"

    await update.message.reply_text(text, parse_mode="Markdown")


async def handle_incidents(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin command: /incidents — list open incidents."""
    user = await _check_role(update, "moderator")
    if not user:
        return

    incidents = await get_open_incidents()
    if not incidents:
        await update.message.reply_text("✅ Нет открытых инцидентов.\n\nСоздать: /incident <tag> <описание>")
        return

    lines = ["🚨 **Открытые инциденты:**\n"]
    for inc in incidents:
        lines.append(f"#{inc['id']} [{inc['tag']}] {inc.get('description', '')[:80]}")
        lines.append(f"  📅 {inc['created_at'][:16]}")
    lines.append("\nЗакрыть: /close_incident <id>")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def handle_create_incident(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin command: /incident <tag> <description>"""
    user = await _check_role(update, "moderator")
    if not user:
        return

    args = context.args
    if not args or len(args) < 2:
        await update.message.reply_text(
            "Использование: /incident <тег> <описание>\n\n"
            "Теги: bad_data, bad_ranking, safety, broken_cta, stale_menu, other"
        )
        return

    tag = args[0]
    description = " ".join(args[1:])
    inc_id = await create_incident(user["id"], None, tag, description)
    await update.message.reply_text(f"🚨 Инцидент #{inc_id} создан: [{tag}] {description[:100]}")


async def handle_close_incident(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin command: /close_incident <id>"""
    user = await _check_role(update, "admin")
    if not user:
        return

    if not context.args:
        await update.message.reply_text("Использование: /close_incident <id>")
        return

    try:
        inc_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("ID должен быть числом.")
        return

    await close_incident(inc_id)
    await update.message.reply_text(f"✅ Инцидент #{inc_id} закрыт.")


def get_admin_handlers() -> list[CommandHandler]:
    return [
        CommandHandler("stats", handle_stats),
        CommandHandler("setrole", handle_set_role),
        CommandHandler("broadcast", handle_broadcast),
        CommandHandler("metrics", handle_metrics),
        CommandHandler("incidents", handle_incidents),
        CommandHandler("incident", handle_create_incident),
        CommandHandler("close_incident", handle_close_incident),
    ]
