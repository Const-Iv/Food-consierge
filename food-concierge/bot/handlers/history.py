import json
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, CommandHandler, CallbackQueryHandler
from bot.db.queries import (
    get_user_by_platform, get_user_history, get_favorites,
    save_favorite, remove_favorite,
)

logger = logging.getLogger(__name__)


async def handle_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_user = update.effective_user
    user = await get_user_by_platform("telegram", str(tg_user.id))
    if not user:
        await update.message.reply_text("Сначала пройди онбординг: /start")
        return
    history = await get_user_history(user["id"], limit=10)
    if not history:
        await update.message.reply_text("У тебя пока нет истории запросов. Напиши что хочешь поесть!")
        return
    lines = ["📋 **Последние запросы:**\n"]
    for i, h in enumerate(history, 1):
        query = h.get("query_text", "—")
        created = h.get("created_at", "")[:16]
        lines.append(f"{i}. _{created}_ — {query}")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def handle_favorites(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_user = update.effective_user
    user = await get_user_by_platform("telegram", str(tg_user.id))
    if not user:
        await update.message.reply_text("Сначала пройди онбординг: /start")
        return
    favs = await get_favorites(user["id"])
    if not favs:
        await update.message.reply_text(
            "У тебя пока нет сохранённых мест.\nПосле рекомендации нажми ⭐ чтобы сохранить."
        )
        return
    lines = ["⭐ **Сохранённые места:**\n"]
    for f in favs:
        name = f["venue_name"]
        address = f.get("address") or ""
        avg_check = f.get("avg_check") or ""
        rating = f.get("rating_2gis") or ""
        line = f"• **{name}**"
        if address:
            line += f"\n  📍 {address}"
        if avg_check:
            line += f" · ~{avg_check}р"
        if rating:
            line += f" · ⭐{rating}"
        lines.append(line)
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🗑 Очистить избранное", callback_data="clear_favorites")]
    ])
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown", reply_markup=keyboard)


async def handle_save_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    tg_user = update.effective_user
    user = await get_user_by_platform("telegram", str(tg_user.id))
    if not user:
        return

    if data.startswith("save_"):
        venue_name = data[5:]
        await save_favorite(user["id"], venue_name)
        await query.answer("⭐ Сохранено в избранное!")
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("💔 Убрать", callback_data=f"unsave_{venue_name}"),
                InlineKeyboardButton("👍 Помогло", callback_data="feedback_good"),
                InlineKeyboardButton("👎 Не то", callback_data="feedback_bad"),
            ]
        ])
        await query.edit_message_reply_markup(reply_markup=keyboard)

    elif data.startswith("unsave_"):
        venue_name = data[7:]
        await remove_favorite(user["id"], venue_name)
        await query.answer("Убрано из избранного")
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("⭐ Сохранить", callback_data=f"save_{venue_name}"),
                InlineKeyboardButton("👍 Помогло", callback_data="feedback_good"),
                InlineKeyboardButton("👎 Не то", callback_data="feedback_bad"),
            ]
        ])
        await query.edit_message_reply_markup(reply_markup=keyboard)

    elif data == "clear_favorites":
        favs = await get_favorites(user["id"])
        for f in favs:
            await remove_favorite(user["id"], f["venue_name"])
        await query.edit_message_text("Избранное очищено.")


def get_history_handlers() -> list:
    return [
        CommandHandler("history", handle_history),
        CommandHandler("favorites", handle_favorites),
        CallbackQueryHandler(handle_save_callback, pattern="^(save_|unsave_|clear_favorites)"),
    ]
