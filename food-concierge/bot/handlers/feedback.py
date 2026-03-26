import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, CallbackQueryHandler
from bot.db.queries import get_user_by_platform, save_rich_feedback
from bot.services.learning import process_feedback
from bot.db.events import log_event

logger = logging.getLogger(__name__)

# Negative feedback reasons
NEGATIVE_REASONS = {
    "neg_price": "💰 Дорого",
    "neg_taste": "😐 Не по вкусу",
    "neg_far": "📍 Далеко",
    "neg_menu": "📋 Меню не то",
    "neg_restrictions": "⚠️ Не учли ограничения",
    "neg_other": "🤷 Другое",
}

# Positive follow-up
POSITIVE_FOLLOWUP = {
    "pos_visited": "✅ Сходил туда",
    "pos_will_go": "🚶 Собираюсь сходить",
    "pos_saved": "📌 Сохраню на потом",
}


async def handle_feedback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data
    tg_user = update.effective_user

    user = await get_user_by_platform("telegram", str(tg_user.id))
    if not user:
        return

    venues = context.user_data.get("last_venues", [])
    venue_name = venues[0] if venues else "unknown"
    food_query = context.user_data.get("food_query", "")
    matched_dishes = context.user_data.get("last_matched_dishes", [])

    if data == "feedback_good":
        # Save positive feedback
        await save_rich_feedback(user["id"], venue_name, 1, food_query, feedback_type="positive")
        await process_feedback(user["id"], venue_name, rating=1, matched_dishes=matched_dishes)
        await log_event(
            "feedback_submitted",
            user_id=user["id"],
            venue_id=None,
            payload={"rating": 1, "venue_name": venue_name},
        )

        # Ask follow-up
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(v, callback_data=k)
                for k, v in list(POSITIVE_FOLLOWUP.items())[:2]
            ],
            [
                InlineKeyboardButton(v, callback_data=k)
                for k, v in list(POSITIVE_FOLLOWUP.items())[2:]
            ],
        ])
        await query.edit_message_reply_markup(reply_markup=keyboard)

    elif data == "feedback_bad":
        # Ask for reason
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(v, callback_data=k)
                for k, v in list(NEGATIVE_REASONS.items())[:3]
            ],
            [
                InlineKeyboardButton(v, callback_data=k)
                for k, v in list(NEGATIVE_REASONS.items())[3:]
            ],
        ])
        await query.edit_message_reply_markup(reply_markup=keyboard)

    elif data.startswith("neg_"):
        # Save negative feedback with reason
        reason = NEGATIVE_REASONS.get(data, data)
        await save_rich_feedback(user["id"], venue_name, -1, food_query, feedback_type="negative", detail=reason)
        await process_feedback(user["id"], venue_name, rating=-1, matched_dishes=matched_dishes)
        await log_event(
            "feedback_submitted",
            user_id=user["id"],
            venue_id=None,
            payload={"rating": -1, "venue_name": venue_name, "reason": reason},
        )
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(f"Понял — {reason.lower()}. Учту в следующий раз!")

    elif data.startswith("pos_"):
        # Save positive follow-up detail
        detail = POSITIVE_FOLLOWUP.get(data, data)
        await save_rich_feedback(user["id"], venue_name, 1, food_query, feedback_type="positive_detail", detail=detail)
        await query.edit_message_reply_markup(reply_markup=None)
        if data == "pos_visited":
            await query.message.reply_text("Класс! Приятного аппетита! 🍽")
        elif data == "pos_will_go":
            await query.message.reply_text("Отлично, приятного вечера! 🌟")
        else:
            await query.message.reply_text("Сохранил! Напиши когда решишь куда пойти 👍")


def get_feedback_handler() -> CallbackQueryHandler:
    return CallbackQueryHandler(handle_feedback, pattern="^(feedback_|neg_|pos_)")


async def handle_visit_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data.startswith("visit_yes_"):
        venue_id = int(data.split("_")[2])
        tg_user = update.effective_user
        user = await get_user_by_platform("telegram", str(tg_user.id))
        if user:
            from bot.services.affinity import update_affinity_from_visit
            await update_affinity_from_visit(user["id"], venue_id)
            await log_event("visit_confirmed", user_id=user["id"], venue_id=venue_id)
        await query.edit_message_text("Отлично, учту! Приятного аппетита!")
    else:
        await query.edit_message_text("Понял, спасибо за ответ!")


def get_visit_handler():
    return CallbackQueryHandler(handle_visit_confirm, pattern="^visit_")
