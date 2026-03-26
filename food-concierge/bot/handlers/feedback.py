import logging
from telegram import Update
from telegram.ext import ContextTypes, CallbackQueryHandler
from bot.db.queries import get_user_by_platform, save_feedback
from bot.services.learning import process_feedback

logger = logging.getLogger(__name__)


async def handle_feedback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data
    tg_user = update.effective_user

    # Get user from DB
    user = await get_user_by_platform("telegram", str(tg_user.id))
    if not user:
        return

    rating = 1 if data == "feedback_good" else -1
    venues = context.user_data.get("last_venues", [])
    venue_name = venues[0] if venues else "unknown"
    food_query = context.user_data.get("food_query", "")

    await save_feedback(
        user_id=user["id"],
        venue_name=venue_name,
        rating=rating,
        request_text=food_query,
    )

    matched_dishes = context.user_data.get("last_matched_dishes", [])
    await process_feedback(user_id=user["id"], venue_name=venue_name, rating=rating, matched_dishes=matched_dishes)

    # Remove inline keyboard and respond
    await query.edit_message_reply_markup(reply_markup=None)

    if rating == 1:
        await query.message.reply_text("Отлично! Приятного аппетита 🍽️")
    else:
        await query.message.reply_text(
            "Жаль 😔 Напиши что именно не подошло — учту в следующий раз."
        )


def get_feedback_handler() -> CallbackQueryHandler:
    return CallbackQueryHandler(handle_feedback, pattern="^feedback_")
