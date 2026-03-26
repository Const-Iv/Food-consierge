import json
import logging
from telegram import Update, KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes, ConversationHandler, MessageHandler,
    CommandHandler, filters,
)
from bot.db.queries import get_user_by_platform, get_venues_all
from bot.services.venue_filter import filter_venues_by_radius, format_venues_for_prompt, search_dishes, detect_dog_request
from bot.services.prompt_builder import build_system_prompt, build_user_context
from bot.services.claude_client import get_recommendation
from bot.services.geocoder import geocode_address
import config

logger = logging.getLogger(__name__)

WAIT_LOCATION = 1


async def handle_food_request(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    tg_user = update.effective_user
    user = await get_user_by_platform("telegram", str(tg_user.id))

    if not user or not user.get("onboarding_done"):
        await update.message.reply_text(
            "Сначала давай настроим профиль — напиши /start"
        )
        return ConversationHandler.END

    context.user_data["food_query"] = update.message.text
    context.user_data["user_db"] = user

    location_button = KeyboardButton("📍 Моя геолокация", request_location=True)
    reply_markup = ReplyKeyboardMarkup(
        [[location_button], ["🏠 Я дома"]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await update.message.reply_text(
        "Где ты сейчас находишься?",
        reply_markup=reply_markup,
    )
    return WAIT_LOCATION


async def handle_location(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = context.user_data.get("user_db")
    if not user:
        await update.message.reply_text("Что-то пошло не так. Попробуй ещё раз.", reply_markup=ReplyKeyboardRemove())
        return ConversationHandler.END

    # Resolve coordinates
    if update.message.location:
        lat = update.message.location.latitude
        lon = update.message.location.longitude
    elif update.message.text == "🏠 Я дома":
        lat = user.get("home_lat")
        lon = user.get("home_lon")
        if not lat or not lon:
            await update.message.reply_text(
                "Адрес дома не сохранён. Напиши адрес текстом или запусти /start заново.",
                reply_markup=ReplyKeyboardRemove(),
            )
            return ConversationHandler.END
    else:
        await update.message.reply_text("🔍 Ищу адрес...", reply_markup=ReplyKeyboardRemove())
        result = await geocode_address(update.message.text)
        if not result:
            location_button = KeyboardButton("📍 Моя геолокация", request_location=True)
            reply_markup = ReplyKeyboardMarkup(
                [[location_button], ["🏠 Я дома"]],
                resize_keyboard=True,
                one_time_keyboard=True,
            )
            await update.message.reply_text(
                "Не нашёл адрес 😔 Попробуй написать точнее или отправь геолокацию.",
                reply_markup=reply_markup,
            )
            return WAIT_LOCATION
        lat, lon, _ = result

    await update.message.reply_text("🔍 Подбираю варианты рядом...", reply_markup=ReplyKeyboardRemove())

    # Get and filter venues
    all_venues = await get_venues_all()
    nearby = filter_venues_by_radius(all_venues, lat, lon, config.VENUE_RADIUS_KM)

    if not nearby:
        await update.message.reply_text(
            f"В радиусе {config.VENUE_RADIUS_KM} км нет ресторанов в нашей базе.\n"
            "Попробуй другой адрес или расширь область поиска."
        )
        return ConversationHandler.END

    # Build Claude context
    cuisines = json.loads(user.get("preferred_cuisines") or "[]")
    restrictions = json.loads(user.get("restrictions") or "[]")
    food_query = context.user_data.get("food_query", "посоветуй что поесть")
    budget_max = user.get("budget_max", 2000)

    # RAG: find relevant dishes per venue, re-rank by relevance
    ranked = search_dishes(nearby[:20], food_query, budget_max=budget_max)
    venues_text = format_venues_for_prompt(ranked[:5])

    user_context = build_user_context(
        cuisines=cuisines,
        restrictions=restrictions,
        budget_min=user.get("budget_min", 0),
        budget_max=budget_max,
        venues_text=venues_text,
        user_query=food_query,
        context_flags={"dog_friendly": detect_dog_request(food_query)},
    )

    # Call Claude
    try:
        response = await get_recommendation(
            system_prompt=build_system_prompt(),
            user_context=user_context,
        )
    except Exception as e:
        logger.error(f"Claude error: {e}")
        await update.message.reply_text(
            "Ой, что-то пошло не так 😔 Попробуй ещё раз через минуту."
        )
        return ConversationHandler.END

    # Save context for feedback
    context.user_data["last_venues"] = [v["name"] for v in nearby[:3]]

    # Send response with feedback buttons
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("👍 Помогло", callback_data="feedback_good"),
            InlineKeyboardButton("👎 Не то", callback_data="feedback_bad"),
        ]
    ])
    await update.message.reply_text(response, reply_markup=keyboard)
    return ConversationHandler.END


def get_recommend_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            MessageHandler(filters.TEXT & ~filters.COMMAND, handle_food_request)
        ],
        states={
            WAIT_LOCATION: [
                MessageHandler(filters.LOCATION, handle_location),
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_location),
            ],
        },
        fallbacks=[CommandHandler("start", lambda u, c: ConversationHandler.END)],
    )
