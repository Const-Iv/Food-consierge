import json
import logging
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from telegram.ext import (
    ContextTypes, ConversationHandler, CommandHandler,
    MessageHandler, filters,
)
from bot.db.queries import (
    get_or_create_user_by_platform,
    update_user_phone,
    update_user_profile,
    update_user_consents,
    update_work_location,
    set_user_guest_flag,
)
from bot.services.geocoder import geocode_address
from bot.services.profile_parser import parse_profile_text, format_profile_for_confirmation

logger = logging.getLogger(__name__)

# ── ConversationHandler states ────────────────────────────────────────────────
(
    STEP_CHOICE,
    GUEST_QUERY,
    GUEST_GEO,
    GUEST_TIME,
    REG_PHONE,
    REG_CONSENTS,
    REG_PROFILE_TEXT,
    REG_PROFILE_CONFIRM,
) = range(8)

# ── Keyboards ─────────────────────────────────────────────────────────────────

def _start_keyboard():
    return ReplyKeyboardMarkup(
        [["Выбрать сейчас", "Настроить точнее"]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )

def _time_keyboard():
    return ReplyKeyboardMarkup(
        [["45 минут", "60+ минут"]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )

def _geo_keyboard():
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("📍 Определить геолокацию", request_location=True)],
            ["✏️ Указать район вручную"],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )

def _consents_keyboard(state: dict) -> ReplyKeyboardMarkup:
    def mark(key):
        return "✅" if state.get(key) else "⬜"
    return ReplyKeyboardMarkup(
        [
            [f"{mark('consent_terms')} Пользовательское соглашение"],
            [f"{mark('consent_data')} Обработка данных сервиса"],
            [f"{mark('consent_food_prefs')} Учитывать мои пищевые предпочтения"],
            [f"{mark('consent_marketing')} Получать рекомендации и обновления"],
            ["✅ Продолжить"],
        ],
        resize_keyboard=True,
    )

def _confirm_keyboard():
    return ReplyKeyboardMarkup(
        [["Всё верно ✓", "Отредактировать ✏️"]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


# ── Entry point ───────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    tg_user = update.effective_user
    user = await get_or_create_user_by_platform(
        platform="telegram",
        platform_id=str(tg_user.id),
        username=tg_user.username,
    )
    context.user_data["user_id"] = user["id"]
    context.user_data["user_db"] = user

    if user.get("onboarding_done"):
        await update.message.reply_text(
            f"С возвращением! 👋\nПросто напиши что хочешь поесть.",
            reply_markup=ReplyKeyboardRemove(),
        )
        return ConversationHandler.END

    await update.message.reply_text(
        f"Привет, {tg_user.first_name}! 👋\n\n"
        "Поможем быстро выбрать, где поесть.\n\n"
        "«Выбрать сейчас» — быстро найдём кафе под текущий запрос.\n"
        "«Настроить точнее» — сохраним профиль для лучших рекомендаций.",
        reply_markup=_start_keyboard(),
    )
    return STEP_CHOICE


# ── Branch choice ─────────────────────────────────────────────────────────────

async def step_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text or ""
    if "Настроить" in text:
        phone_button = KeyboardButton("📱 Поделиться номером телефона", request_contact=True)
        await update.message.reply_text(
            "Войти по номеру телефона\n\n"
            "Сохраним профиль и будем подбирать точнее.",
            reply_markup=ReplyKeyboardMarkup([[phone_button]], resize_keyboard=True, one_time_keyboard=True),
        )
        return REG_PHONE
    else:
        await update.message.reply_text(
            "Где вы сейчас и что хотите?\n\n"
            "Примеры:\n"
            "• «Рядом с Красной площадью, без молочки»\n"
            "• «30 минут, нужен обед рядом с работой»\n"
            "• «Хочу романтический ужин в выходные»",
            reply_markup=ReplyKeyboardRemove(),
        )
        return GUEST_QUERY


# ── Branch A: Guest path ──────────────────────────────────────────────────────

async def guest_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["food_query"] = update.message.text
    await update.message.reply_text(
        "Показывать места рядом с вами?\n"
        "Нужна геолокация, чтобы искать кафе рядом.",
        reply_markup=_geo_keyboard(),
    )
    return GUEST_GEO


async def guest_geo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.message.location:
        context.user_data["lat"] = update.message.location.latitude
        context.user_data["lon"] = update.message.location.longitude
    elif update.message.text and update.message.text != "✏️ Указать район вручную":
        address = update.message.text.strip()
        result = await geocode_address(address)
        if result:
            lat, lon, _ = result
            context.user_data["lat"] = lat
            context.user_data["lon"] = lon
        else:
            await update.message.reply_text(
                "Не смог найти этот адрес. Напиши ещё раз или отправь геолокацию.",
                reply_markup=_geo_keyboard(),
            )
            return GUEST_GEO
    else:
        await update.message.reply_text(
            "Напиши район или адрес:",
            reply_markup=ReplyKeyboardRemove(),
        )
        return GUEST_GEO

    await update.message.reply_text(
        "Сколько у вас времени?",
        reply_markup=_time_keyboard(),
    )
    return GUEST_TIME


async def guest_geo_fallback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle non-text/non-location messages in GUEST_GEO state."""
    await update.message.reply_text(
        "Напиши адрес или район текстом, либо отправь геолокацию.",
        reply_markup=_geo_keyboard(),
    )
    return GUEST_GEO


async def guest_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text or ""
    context.user_data["time_budget"] = 45 if "45" in text else 60
    context.user_data["is_guest_flow"] = True
    await set_user_guest_flag(context.user_data["user_id"], is_guest=1)

    await update_user_profile(
        context.user_data["user_id"],
        onboarding_done=1,
    )

    await update.message.reply_text(
        "Подбираю варианты...",
        reply_markup=ReplyKeyboardRemove(),
    )

    # Ensure user_db is populated for the pipeline
    if not context.user_data.get("user_db"):
        from bot.db.queries import get_user_by_id
        context.user_data["user_db"] = await get_user_by_id(context.user_data["user_id"])

    # Run the recommendation pipeline with the coordinates collected during onboarding
    lat = context.user_data.get("lat")
    lon = context.user_data.get("lon")
    if lat and lon:
        # Lazy import to avoid circular dependency
        from bot.handlers.recommend import run_recommendation_pipeline
        await run_recommendation_pipeline(update, context, lat, lon)

    return ConversationHandler.END


# ── Branch B: Registration path ───────────────────────────────────────────────

async def reg_phone_fallback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    phone_button = KeyboardButton("📱 Поделиться номером телефона", request_contact=True)
    await update.message.reply_text(
        "Пожалуйста, используй кнопку ниже 👇",
        reply_markup=ReplyKeyboardMarkup([[phone_button]], resize_keyboard=True, one_time_keyboard=True),
    )
    return REG_PHONE


async def reg_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    contact = update.message.contact
    if not contact:
        return await reg_phone_fallback(update, context)

    phone = contact.phone_number
    if not phone.startswith("+"):
        phone = "+" + phone

    await update_user_phone(context.user_data["user_id"], phone)

    context.user_data.update({
        "consent_terms": 0,
        "consent_data": 0,
        "consent_food_prefs": 0,
        "consent_marketing": 0,
    })

    await update.message.reply_text(
        "Отлично! Теперь несколько согласий.\n\n"
        "Нажми на пункт, чтобы включить/отключить.\n"
        "Первые два обязательны для работы сервиса.",
        reply_markup=_consents_keyboard(context.user_data),
    )
    return REG_CONSENTS


async def step_consents_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text or ""

    if "Пользовательское соглашение" in text:
        context.user_data["consent_terms"] = 1 - context.user_data.get("consent_terms", 0)
    elif "Обработка данных" in text:
        context.user_data["consent_data"] = 1 - context.user_data.get("consent_data", 0)
    elif "пищевые" in text:
        context.user_data["consent_food_prefs"] = 1 - context.user_data.get("consent_food_prefs", 0)
    elif "Получать рекомендации" in text:
        context.user_data["consent_marketing"] = 1 - context.user_data.get("consent_marketing", 0)
    elif "Продолжить" in text:
        if not (context.user_data.get("consent_terms") and context.user_data.get("consent_data")):
            await update.message.reply_text(
                "Необходимо принять первые два пункта — они обязательны для работы сервиса.",
                reply_markup=_consents_keyboard(context.user_data),
            )
            return REG_CONSENTS

        await update_user_consents(
            context.user_data["user_id"],
            consent_terms=context.user_data["consent_terms"],
            consent_data=context.user_data["consent_data"],
            consent_food_prefs=context.user_data["consent_food_prefs"],
            consent_marketing=context.user_data["consent_marketing"],
        )

        await update.message.reply_text(
            "Что вы хотите, чтобы я про вас запомнил?\n\n"
            "Напишите в свободной форме: аллергии, пожелания, "
            "любимые заведения, адрес работы.\n\n"
            "Примеры:\n"
            "• «Не ем молочку и морепродукты»\n"
            "• «Работаю рядом с Адмиралтейством в СПБ»\n"
            "• «Доверяю ресторанам Новикова»",
            reply_markup=ReplyKeyboardRemove(),
        )
        return REG_PROFILE_TEXT

    await update.message.reply_text(
        "Выбери пункты согласий:",
        reply_markup=_consents_keyboard(context.user_data),
    )
    return REG_CONSENTS


async def reg_profile_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    await update.message.reply_text("Обрабатываю...", reply_markup=ReplyKeyboardRemove())

    parsed = await parse_profile_text(text)
    context.user_data["parsed_profile"] = parsed
    context.user_data["raw_profile_text"] = text          # ← save raw text

    confirmation_text = format_profile_for_confirmation(parsed)
    await update.message.reply_text(
        confirmation_text,
        reply_markup=_confirm_keyboard(),
    )
    return REG_PROFILE_CONFIRM


async def step_profile_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text or ""

    if "Отредактировать" in text:
        await update.message.reply_text(
            "Напишите ещё раз — что запомнить о вас?",
            reply_markup=ReplyKeyboardRemove(),
        )
        return REG_PROFILE_TEXT

    parsed = context.user_data.get("parsed_profile")
    user_id = context.user_data["user_id"]

    if parsed:
        # TODO: trusted_venues not persisted — no DB column yet (planned for future task)
        await update_user_profile(
            user_id,
            restrictions=json.dumps(parsed.restrictions, ensure_ascii=False),
            preferred_cuisines=json.dumps(parsed.cuisines, ensure_ascii=False),
            onboarding_done=1,
            profile_notes=context.user_data.get("raw_profile_text", ""),  # ← save raw text
        )
        if parsed.work_address:
            result = await geocode_address(parsed.work_address)
            if result:
                lat, lon, display = result
                await update_work_location(user_id, lat=lat, lon=lon, address=display)
        if parsed.home_address:
            result = await geocode_address(parsed.home_address)
            if result:
                lat, lon, display = result
                await update_user_profile(
                    user_id,
                    home_lat=lat,
                    home_lon=lon,
                    home_address=display,
                )
    else:
        await update_user_profile(
            user_id,
            onboarding_done=1,
            profile_notes=context.user_data.get("raw_profile_text", ""),  # ← save raw text
        )

    await set_user_guest_flag(user_id, is_guest=0)

    await update.message.reply_text(
        "🎉 Профиль сохранён!\n\n"
        "Теперь напиши что хочешь поесть:",
        reply_markup=ReplyKeyboardRemove(),
    )
    return ConversationHandler.END


# ── ConversationHandler ────────────────────────────────────────────────────────

def get_onboarding_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            STEP_CHOICE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, step_choice),
            ],
            GUEST_QUERY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, guest_query),
            ],
            GUEST_GEO: [
                MessageHandler(filters.LOCATION, guest_geo),
                MessageHandler(filters.TEXT & ~filters.COMMAND, guest_geo),
                MessageHandler(filters.ALL, guest_geo_fallback),  # catch-all for stickers, photos, etc.
            ],
            GUEST_TIME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, guest_time),
            ],
            REG_PHONE: [
                MessageHandler(filters.CONTACT, reg_phone),
                MessageHandler(filters.TEXT & ~filters.COMMAND, reg_phone_fallback),
            ],
            REG_CONSENTS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, step_consents_toggle),
            ],
            REG_PROFILE_TEXT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, reg_profile_text),
            ],
            REG_PROFILE_CONFIRM: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, step_profile_confirm),
            ],
        },
        fallbacks=[CommandHandler("start", start)],
        allow_reentry=True,
    )
