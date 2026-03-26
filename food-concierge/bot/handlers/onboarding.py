import json
import logging
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from telegram.ext import (
    ContextTypes, ConversationHandler, CommandHandler,
    MessageHandler, filters,
)
from bot.db.queries import get_or_create_user_by_platform, update_user_phone, update_user_profile
from bot.services.geocoder import geocode_address

logger = logging.getLogger(__name__)

# ConversationHandler states
STEP_PHONE, STEP_CUISINE, STEP_RESTRICTIONS, STEP_BUDGET, STEP_HOME, STEP_HOME_CONFIRM = range(6)

CUISINE_OPTIONS = [
    ["🍜 Азиатская", "🍕 Итальянская"],
    ["🥩 Русская/Европейская", "🍣 Японская"],
    ["🌮 Мексиканская", "🥗 Любая"],
]

RESTRICTION_OPTIONS = [
    ["🥛 Без лактозы", "🌾 Без глютена"],
    ["🥦 Вегетарианство", "🌱 Веганство"],
    ["❌ Нет ограничений"],
]

BUDGET_OPTIONS = [
    ["💰 до 500р", "💰💰 500–1000р"],
    ["💰💰💰 1000–2000р", "💎 от 2000р"],
]

CUISINE_MAP = {
    "🍜 Азиатская": "asian",
    "🍕 Итальянская": "italian",
    "🥩 Русская/Европейская": "russian",
    "🍣 Японская": "japanese",
    "🌮 Мексиканская": "mexican",
    "🥗 Любая": "any",
}

RESTRICTION_MAP = {
    "🥛 Без лактозы": "no_dairy",
    "🌾 Без глютена": "no_gluten",
    "🥦 Вегетарианство": "vegetarian",
    "🌱 Веганство": "vegan",
    "❌ Нет ограничений": "none",
}

BUDGET_MAP = {
    "💰 до 500р": (0, 500),
    "💰💰 500–1000р": (500, 1000),
    "💰💰💰 1000–2000р": (1000, 2000),
    "💎 от 2000р": (2000, 9999),
}


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    tg_user = update.effective_user

    # Create/find user record by Telegram platform
    user = await get_or_create_user_by_platform(
        platform="telegram",
        platform_id=str(tg_user.id),
        username=tg_user.username,
    )
    context.user_data["user_id"] = user["id"]
    context.user_data["cuisines"] = []

    # If already onboarded, skip to done
    if user.get("onboarding_done"):
        await update.message.reply_text(
            f"С возвращением! 👋\nПросто напиши что хочешь поесть.",
            reply_markup=ReplyKeyboardRemove(),
        )
        return ConversationHandler.END

    # Request phone number
    phone_button = KeyboardButton("📱 Поделиться номером телефона", request_contact=True)
    reply_markup = ReplyKeyboardMarkup(
        [[phone_button]], resize_keyboard=True, one_time_keyboard=True
    )
    await update.message.reply_text(
        f"Привет, {tg_user.first_name}! 👋\n\n"
        "Я помогу быстро выбрать где поесть.\n\n"
        "Сначала поделись номером телефона — это нужно чтобы твой профиль работал на любой платформе.",
        reply_markup=reply_markup,
    )
    return STEP_PHONE


async def step_phone_text_fallback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle case where user types text instead of sharing contact."""
    phone_button = KeyboardButton("📱 Поделиться номером телефона", request_contact=True)
    reply_markup = ReplyKeyboardMarkup(
        [[phone_button]], resize_keyboard=True, one_time_keyboard=True
    )
    await update.message.reply_text(
        "Пожалуйста, используй кнопку ниже чтобы поделиться номером телефона 👇",
        reply_markup=reply_markup,
    )
    return STEP_PHONE


async def step_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    contact = update.message.contact
    if not contact:
        await update.message.reply_text("Пожалуйста, используй кнопку чтобы поделиться номером.")
        return STEP_PHONE

    phone = contact.phone_number
    # Normalize: ensure starts with +
    if not phone.startswith("+"):
        phone = "+" + phone

    user_id = context.user_data["user_id"]
    await update_user_phone(user_id, phone)

    reply_markup = ReplyKeyboardMarkup(CUISINE_OPTIONS, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text(
        "Отлично! Теперь пара вопросов о предпочтениях.\n\n"
        "Какую кухню предпочитаешь?",
        reply_markup=reply_markup,
    )
    return STEP_CUISINE


async def step_cuisine(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text
    cuisine = CUISINE_MAP.get(text, text)
    context.user_data["cuisines"].append(cuisine)

    reply_markup = ReplyKeyboardMarkup(RESTRICTION_OPTIONS, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text(
        "Есть ли ограничения в питании?",
        reply_markup=reply_markup,
    )
    return STEP_RESTRICTIONS


async def step_restrictions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text
    restriction = RESTRICTION_MAP.get(text, "none")
    context.user_data["restriction"] = restriction

    reply_markup = ReplyKeyboardMarkup(BUDGET_OPTIONS, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text(
        "Средний бюджет на еду?",
        reply_markup=reply_markup,
    )
    return STEP_BUDGET


async def step_budget(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text
    budget_min, budget_max = BUDGET_MAP.get(text, (500, 1500))
    context.user_data["budget_min"] = budget_min
    context.user_data["budget_max"] = budget_max

    location_button = KeyboardButton("📍 Отправить геолокацию", request_location=True)
    reply_markup = ReplyKeyboardMarkup(
        [[location_button]], resize_keyboard=True, one_time_keyboard=True
    )
    await update.message.reply_text(
        "Последний шаг! Где ты живёшь?\n\n"
        "Отправь геолокацию или напиши адрес текстом (например: Москва, Арбат)",
        reply_markup=reply_markup,
    )
    return STEP_HOME


async def step_home(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.message.location:
        lat = update.message.location.latitude
        lon = update.message.location.longitude
        context.user_data["home_lat"] = lat
        context.user_data["home_lon"] = lon
        context.user_data["home_address"] = f"{lat:.4f}, {lon:.4f}"
        return await _confirm_home(update, context)

    address = update.message.text.strip()
    await update.message.reply_text("🔍 Ищу адрес...", reply_markup=ReplyKeyboardRemove())

    result = await geocode_address(address)
    if not result:
        location_button = KeyboardButton("📍 Отправить геолокацию", request_location=True)
        reply_markup = ReplyKeyboardMarkup([[location_button]], resize_keyboard=True)
        await update.message.reply_text(
            "Не смог найти этот адрес 😔 Попробуй точнее или отправь геолокацию.",
            reply_markup=reply_markup,
        )
        return STEP_HOME

    lat, lon, display = result
    context.user_data["home_lat"] = lat
    context.user_data["home_lon"] = lon
    context.user_data["home_address"] = display
    return await _confirm_home(update, context)


async def _confirm_home(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    display = context.user_data["home_address"]
    reply_markup = ReplyKeyboardMarkup(
        [["✅ Да, верно", "❌ Нет, исправить"]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await update.message.reply_text(
        f"Нашёл: {display}\n\nВсё верно?",
        reply_markup=reply_markup,
    )
    return STEP_HOME_CONFIRM


async def step_home_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text

    if "Нет" in text:
        location_button = KeyboardButton("📍 Отправить геолокацию", request_location=True)
        reply_markup = ReplyKeyboardMarkup([[location_button]], resize_keyboard=True)
        await update.message.reply_text(
            "Попробуй ещё раз — напиши адрес или отправь геолокацию:",
            reply_markup=reply_markup,
        )
        return STEP_HOME

    # Save profile to DB
    ud = context.user_data
    restriction = ud.get("restriction", "none")
    restrictions = [] if restriction == "none" else [restriction]

    await update_user_profile(
        ud["user_id"],
        preferred_cuisines=json.dumps(ud.get("cuisines", []), ensure_ascii=False),
        restrictions=json.dumps(restrictions, ensure_ascii=False),
        budget_min=ud.get("budget_min", 500),
        budget_max=ud.get("budget_max", 1500),
        home_lat=ud.get("home_lat"),
        home_lon=ud.get("home_lon"),
        home_address=ud.get("home_address", ""),
        onboarding_done=1,
    )

    await update.message.reply_text(
        "🎉 Готово! Профиль настроен.\n\n"
        "Теперь напиши что хочешь поесть:\n"
        "Например: «хочу суши за 1000р» или «что-нибудь лёгкое без молочки»",
        reply_markup=ReplyKeyboardRemove(),
    )
    return ConversationHandler.END


def get_onboarding_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            STEP_PHONE: [
                MessageHandler(filters.CONTACT, step_phone),
                MessageHandler(filters.TEXT & ~filters.COMMAND, step_phone_text_fallback),
            ],
            STEP_CUISINE: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_cuisine)],
            STEP_RESTRICTIONS: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_restrictions)],
            STEP_BUDGET: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_budget)],
            STEP_HOME: [
                MessageHandler(filters.LOCATION, step_home),
                MessageHandler(filters.TEXT & ~filters.COMMAND, step_home),
            ],
            STEP_HOME_CONFIRM: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_home_confirm)],
        },
        fallbacks=[CommandHandler("start", start)],
        allow_reentry=True,
    )
