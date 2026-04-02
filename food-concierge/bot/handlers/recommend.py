import json
import logging
import time
from dataclasses import asdict

from telegram import Update, KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.constants import ParseMode
from telegram.ext import (
    ContextTypes, ConversationHandler, MessageHandler,
    CommandHandler, filters,
)
from bot.db.queries import (
    get_user_by_platform, get_venues_all,
    save_recommendation_request, save_recommendation_response,
    save_recommendation_candidate, get_user_affinities,
    get_user_affinity_map,
)
from bot.services.experiment import get_experiment_variants
from bot.services.scenario import get_scenario_weights
from bot.services.venue_filter import detect_dog_request, is_venue_valid
from bot.services.confidence import calculate_confidence
from bot.services.composer import compose_recommendations, RecommendationCard
from bot.services.menu_options import generate_menu_options, format_menu_options_text
from bot.services.prompt_builder import build_structured_system_prompt, build_structured_user_context
from bot.services.claude_client import get_recommendation
from bot.services.geocoder import geocode_address
from bot.services.dish_intelligence import collect_exact_match_candidates, merge_restrictions
from bot.db.events import log_event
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

    buttons = [[KeyboardButton("📍 Моя геолокация", request_location=True)]]
    saved_row = []
    if user.get("home_address"):
        saved_row.append("🏠 Я дома")
    if user.get("work_address"):
        saved_row.append("💼 Я на работе")
    if saved_row:
        buttons.insert(0, saved_row)
    buttons.append(["✏️ Указать место"])

    reply_markup = ReplyKeyboardMarkup(buttons, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text(
        "Где ты сейчас находишься?",
        reply_markup=reply_markup,
    )
    return WAIT_LOCATION


async def run_recommendation_pipeline(
    update: Update, context: ContextTypes.DEFAULT_TYPE, lat: float, lon: float
) -> int:
    """Run the full recommendation pipeline for a resolved (lat, lon) position.

    Assumes context.user_data["user_db"] and context.user_data["food_query"] are already set.
    Returns ConversationHandler.END on all paths.
    """
    user = context.user_data.get("user_db")
    if not user:
        await update.message.reply_text("Что-то пошло не так. Попробуй ещё раз.", reply_markup=ReplyKeyboardRemove())
        return ConversationHandler.END

    # 2. Get venues and user data
    all_venues = await get_venues_all()
    food_query = context.user_data.get("food_query", "посоветуй что поесть")
    restrictions = json.loads(user.get("restrictions") or "[]")

    valid = [v for v in all_venues if is_venue_valid(v)]

    if not valid:
        await log_event("empty_response", user_id=user["id"], payload={"query": food_query, "lat": lat, "lon": lon})
        fallback_markup = ReplyKeyboardMarkup(
            [["Без лимита бюджета"], ["Любая кухня"]],
            resize_keyboard=True,
            one_time_keyboard=True,
        )
        await update.message.reply_text(
            "Рядом не нашлось сильных вариантов под твой запрос.\n\nПопробуй упростить запрос или нажми кнопку ниже.",
            reply_markup=fallback_markup,
        )
        return ConversationHandler.END

    # 3. Get user affinities
    affinities_list = await get_user_affinities(user["id"])
    affinities = {a["venue_id"]: a for a in affinities_list}

    # 3b. Load A/B experiment variants
    experiment_variants = await get_experiment_variants(user["id"])

    # 3c. Detect scenario and get tuned weights
    scenario_weights, scenario_label = get_scenario_weights(food_query)

    # 4. Strict exact-match search across nearby -> extended -> broader pools
    context_flags = {"dog_friendly": detect_dog_request(food_query), "experiments": experiment_variants}
    exact_result = collect_exact_match_candidates(
        venues=valid,
        user_lat=lat,
        user_lon=lon,
        user=user,
        query=food_query,
        context_flags=context_flags,
        affinities=affinities,
        weights=scenario_weights,
    )
    scored = exact_result.scored_venues
    restrictions = merge_restrictions(restrictions, exact_result.intent)

    # 5. CONFIDENCE assessment for top candidates
    confidences = {}
    for sv in scored[:10]:
        conf = calculate_confidence(sv.venue, restrictions, sv.matched_dishes)
        confidences[sv.venue["id"]] = conf

    # 6. COMPOSE recommendation cards (familiar/new balance)
    discovery_pref = user.get("discovery_pref") or "balanced"
    cards = compose_recommendations(scored[:10], confidences, food_query, discovery_pref=discovery_pref)

    if not cards:
        await log_event("empty_response", user_id=user["id"], payload={"query": food_query, "lat": lat, "lon": lon})
        await update.message.reply_text(
            "Точного совпадения по запросу не нашлось. Попробуй уточнить блюдо или диету."
        )
        return ConversationHandler.END

    # 7. GENERATE menu options for each card
    for card in cards:
        dishes_raw = card.venue.get("dishes_json") or "[]"
        try:
            dishes = json.loads(dishes_raw)
        except Exception:
            dishes = []
        options = generate_menu_options(
            dishes,
            restrictions,
            user.get("budget_max") or 2000,
            card.matched_dishes,
            exact_result.intent,
        )
        card.menu_options = [
            {
                "role": o.role,
                "role_label": o.role_label,
                "items": [{"name": i.dish_name, "price": i.price} for i in o.items],
                "total_price": o.total_price,
            }
            for o in options
        ]

    # 8. CLAUDE enrichment (personal insights only)
    claude_start = time.monotonic()
    try:
        cards_for_claude = [
            {
                "venue_name": c.venue["name"],
                "score": c.total_score,
                "fit_bullets": c.fit_bullets,
                "matched_dishes": [d.get("name", "") for d in c.matched_dishes[:3]],
                "menu_options": c.menu_options,
            }
            for c in cards
        ]
        enrichment = await get_recommendation(
            system_prompt=build_structured_system_prompt(),
            user_context=build_structured_user_context(cards_for_claude, user, food_query),
        )
        # Try to parse Claude's JSON response and merge insights
        try:
            insights = json.loads(enrichment)
            if isinstance(insights, list):
                if len(insights) != len(cards):
                    logger.warning(f"Claude returned {len(insights)} insights for {len(cards)} cards")
                for card, insight in zip(cards, insights):
                    if isinstance(insight, dict):
                        if insight.get("why_bullets"):
                            card.fit_bullets = insight["why_bullets"]
                        if insight.get("personal_note"):
                            card.fit_explanation = insight["personal_note"]
        except json.JSONDecodeError:
            pass  # Use pre-computed fit_bullets if Claude fails
    except Exception as e:
        logger.error(f"Claude enrichment error: {e}")
        # Graceful fallback — cards already have fit_bullets from composer
    claude_latency_ms = int((time.monotonic() - claude_start) * 1000)

    # 9. SAVE recommendation snapshot
    context_snapshot = {
        "cuisines": json.loads(user.get("preferred_cuisines") or "[]"),
        "restrictions": restrictions,
        "budget_max": user.get("budget_max"),
        "venue_count": len(all_venues),
        "valid_count": len(valid),
        "scenario": scenario_label,
        "search_stage": exact_result.search_stage,
        "query_intent": exact_result.intent.as_dict(),
        "exact_match_count": exact_result.exact_match_count,
        **context_flags,
    }
    request_id = await save_recommendation_request(
        user["id"], food_query, lat, lon, json.dumps(context_snapshot, ensure_ascii=False),
    )

    # Save all candidates with full score breakdown
    for i, sv in enumerate(scored[:10]):
        await save_recommendation_candidate(
            request_id, sv.venue["id"], i + 1, sv.total_score,
            json.dumps(asdict(sv.scores) if hasattr(sv.scores, '__dataclass_fields__') else {}),
            1 if any(c.venue["id"] == sv.venue["id"] for c in cards) else 0,
            sv.rejection_reason,
        )

    # 10. FORMAT and send response
    response_text, card_keyboards = format_cards_response(cards)

    cards_json = json.dumps(
        [
            {
                "venue_name": c.venue["name"],
                "relationship": c.relationship_type,
                "score": c.total_score,
                "search_stage": c.search_stage,
                "matched_dishes": c.matched_dishes[:3],
                "menu_options": c.menu_options,
            }
            for c in cards
        ],
        ensure_ascii=False,
    )
    await save_recommendation_response(request_id, cards_json, config.CLAUDE_MODEL, claude_latency_ms)

    # Log recommendation event
    await log_event(
        "recommendation_shown",
        user_id=user["id"],
        payload={
            "cards_count": len(cards),
            "query": food_query,
            "lat": lat,
            "lon": lon,
        },
    )

    # Save context for feedback / learning pipeline
    context.user_data["last_venues"] = [c.venue["name"] for c in cards]
    context.user_data["last_matched_dishes"] = []
    for c in cards:
        for d in c.matched_dishes:
            context.user_data["last_matched_dishes"].append(d.get("name", "") if isinstance(d, dict) else "")
    first_venue_id = cards[0].venue["id"] if cards else 0
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⭐ Сохранить", callback_data=f"save_{first_venue_id}"),
            InlineKeyboardButton("\U0001f44d Помогло", callback_data="feedback_good"),
            InlineKeyboardButton("\U0001f44e Не то", callback_data="feedback_bad"),
        ]
    ])
    await update.message.reply_text(response_text, reply_markup=keyboard)

    # Send individual CTA buttons for each card
    for i, card_keyboard in enumerate(card_keyboards):
        if card_keyboard.inline_keyboard:  # Only send if there are buttons
            venue_name = cards[i].venue.get("name", "?")
            await update.message.reply_text(
                f"🔗 {venue_name}:",
                reply_markup=card_keyboard,
            )

    # Extended-stage notice
    if exact_result.search_stage in {"extended", "broader_pool"}:
        await log_event(
            "degraded_response",
            user_id=user["id"],
            payload={"search_stage": exact_result.search_stage, "query": food_query},
        )
        await update.message.reply_text(
            "Для точных совпадений пришлось расширить поиск за пределы ближайших мест."
        )

    # Soft-conversion for guest users
    if user.get("is_guest"):
        await update.message.reply_text(
            "Сохранить ваши предпочтения для более точных рекомендаций?\n"
            "Сервис запомнит ограничения — не нужно вводить каждый раз заново.",
            reply_markup=ReplyKeyboardMarkup(
                [["Сохранить настройки", "Позже"]],
                resize_keyboard=True,
                one_time_keyboard=True,
            ),
        )

    return ConversationHandler.END


async def handle_location(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = context.user_data.get("user_db")
    if not user:
        await update.message.reply_text("Что-то пошло не так. Попробуй ещё раз.", reply_markup=ReplyKeyboardRemove())
        return ConversationHandler.END

    # 1. Resolve coordinates (existing logic)
    logger.info(f"handle_location: has_location={bool(update.message.location)}, text={update.message.text!r}")
    if update.message.location:
        lat = update.message.location.latitude
        lon = update.message.location.longitude
        logger.info(f"GPS location received: lat={lat}, lon={lon}")
    elif update.message.text == "\U0001f3e0 Я дома":
        lat = user.get("home_lat")
        lon = user.get("home_lon")
        if not lat or not lon:
            await update.message.reply_text(
                "Адрес дома не сохранён. Напиши адрес текстом или запусти /start заново.",
                reply_markup=ReplyKeyboardRemove(),
            )
            return ConversationHandler.END
    elif update.message.text == "💼 Я на работе":
        lat = user.get("work_lat")
        lon = user.get("work_lon")
        if not lat or not lon:
            await update.message.reply_text(
                "Адрес работы не сохранён. Напиши адрес текстом.",
                reply_markup=ReplyKeyboardRemove(),
            )
            return WAIT_LOCATION
        logger.info(f"Using saved work location: lat={lat}, lon={lon}")
    elif update.message.text == "✏️ Указать место":
        await update.message.reply_text(
            "Напиши адрес или район:",
            reply_markup=ReplyKeyboardRemove(),
        )
        return WAIT_LOCATION
    else:
        await update.message.reply_text("\U0001f50d Ищу адрес...", reply_markup=ReplyKeyboardRemove())
        result = await geocode_address(update.message.text)
        if not result:
            retry_buttons = [[KeyboardButton("📍 Моя геолокация", request_location=True)]]
            retry_saved = []
            if user.get("home_address"):
                retry_saved.append("🏠 Я дома")
            if user.get("work_address"):
                retry_saved.append("💼 Я на работе")
            if retry_saved:
                retry_buttons.insert(0, retry_saved)
            retry_buttons.append(["✏️ Указать место"])
            reply_markup = ReplyKeyboardMarkup(retry_buttons, resize_keyboard=True, one_time_keyboard=True)
            await update.message.reply_text(
                "Не нашёл адрес \U0001f614 Попробуй написать точнее или отправь геолокацию.",
                reply_markup=reply_markup,
            )
            return WAIT_LOCATION
        lat, lon, _ = result

    await update.message.reply_text("\U0001f50d Подбираю варианты рядом...", reply_markup=ReplyKeyboardRemove())

    return await run_recommendation_pipeline(update, context, lat, lon)


def format_cards_response(cards: list[RecommendationCard]) -> tuple[str, list[InlineKeyboardMarkup]]:
    """Format recommendation cards for Telegram messages.

    Returns:
        (combined_text, keyboards) where keyboards is a list of InlineKeyboardMarkup for each card
    """
    blocks: list[str] = []
    keyboards: list[InlineKeyboardMarkup] = []

    for card in cards:
        venue = card.venue
        name = venue.get("name", "?")

        # Header line: name, distance, ETA, rating
        header_parts = [f"\U0001f4cd {name} — {card.distance_km:.1f} км"]
        if card.eta_minutes:
            header_parts.append(f"~{card.eta_minutes} мин")
        r2gis = venue.get("rating_2gis")
        r_ya = venue.get("rating_yandex")
        if r2gis:
            header_parts.append(f"\u2b50{r2gis} на 2\u0413\u0418\u0421")
        if r_ya:
            header_parts.append(f"\u2b50{r_ya} на \u042f\u043d\u0434\u0435\u043a\u0441")

        header = " \u00b7 ".join(header_parts)

        # Relationship label
        rel_line = f"\u2705 {card.relationship_label}"

        # Fit bullets
        bullet_lines = []
        for b in card.fit_bullets:
            bullet_lines.append(f"\u2022 {b}")

        matched_lines = []
        for dish in card.matched_dishes[:3]:
            name = dish.get("name", "?")
            price = dish.get("price")
            reasons = ", ".join(dish.get("match_reasons", [])[:2])
            suffix = f" — {int(price)}р" if price else ""
            if reasons:
                matched_lines.append(f"\u2022 {name}{suffix} ({reasons})")
            else:
                matched_lines.append(f"\u2022 {name}{suffix}")

        # Menu options
        menu_lines = []
        for idx, opt in enumerate(card.menu_options, start=1):
            role_label = opt.get("role_label", opt.get("role", ""))
            total = opt.get("total_price", 0)
            menu_lines.append(f"\n\U0001f37d\ufe0f Вариант {idx} \u2014 {role_label} (~{int(total)}\u0440):")
            for item in opt.get("items", []):
                item_name = item.get("name", "?")
                price = item.get("price", 0)
                price_str = f" \u2014 {int(price)}\u0440" if price else ""
                menu_lines.append(f"  \u2022 {item_name}{price_str}")

        # Risk note
        risk_line = ""
        if card.risk_note:
            risk_line = f"\n{card.risk_note}"

        # Contact info (text display only)
        contact_parts = []
        if card.phone:
            contact_parts.append(f"\U0001f4de {card.phone}")
        if card.url_2gis:
            contact_parts.append(f"\U0001f5fa\ufe0f 2\u0413\u0418\u0421: {card.url_2gis}")
        if card.url_yandex:
            contact_parts.append(f"\U0001f5fa\ufe0f \u042f\u043d\u0434\u0435\u043a\u0441: {card.url_yandex}")
        if card.maps_url and not card.url_2gis and not card.url_yandex:
            contact_parts.append(f"\U0001f5fa\ufe0f \u041a\u0430\u0440\u0442\u0430: {card.maps_url}")
        contact_line = "\n".join(contact_parts) if contact_parts else ""

        # Assemble block
        lines = [header, rel_line]
        if bullet_lines:
            lines.extend(bullet_lines)
        if matched_lines:
            lines.append("\n🔎 Найдено по запросу:")
            lines.extend(matched_lines)
        if menu_lines:
            lines.extend(menu_lines)
        if risk_line:
            lines.append(risk_line)
        if contact_line:
            lines.append(contact_line)

        blocks.append("\n".join(lines))

        # Build CTA buttons for this card
        cta_buttons = []
        if card.url_2gis:
            cta_buttons.append(InlineKeyboardButton("Открыть в 2ГИС", url=card.url_2gis))
        if card.url_yandex:
            cta_buttons.append(InlineKeyboardButton("Яндекс Карты", url=card.url_yandex))
        if card.phone:
            cta_buttons.append(InlineKeyboardButton("📞 Позвонить", url=f"tel:{card.phone}"))

        # Create keyboard for this card (buttons in single row if 2-3, otherwise wrapped)
        if cta_buttons:
            if len(cta_buttons) <= 3:
                keyboards.append(InlineKeyboardMarkup([cta_buttons]))
            else:
                # Wrap if more than 3 buttons (shouldn't happen, but safe)
                keyboards.append(InlineKeyboardMarkup([cta_buttons[:2], cta_buttons[2:]]))
        else:
            keyboards.append(InlineKeyboardMarkup([]))

    separator = "\n\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\n"
    combined_text = separator.join(blocks)
    return combined_text, keyboards


async def handle_menu_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /menu [название или раздел]
    Sends menu photos for a venue. If a keyword is given (e.g. "бургеры"),
    tries to find matching pages by their tags.
    """
    args = " ".join(context.args).strip().lower() if context.args else ""

    all_venues = await get_venues_all()
    # Find venue by name match
    venue = None
    if args:
        for v in all_venues:
            if args in v["name"].lower():
                venue = v
                break

    if not venue:
        # Show list of venues with menu photos
        names = [v["name"] for v in all_venues if v.get("menu_photos_json")]
        if names:
            await update.message.reply_text(
                "Укажи название заведения:\n" + "\n".join(f"• {n}" for n in names[:15]) +
                "\n\nПример: /menu Мореско"
            )
        else:
            await update.message.reply_text("Фото меню пока не загружены.")
        return

    photos_raw = venue.get("menu_photos_json")
    if not photos_raw:
        await update.message.reply_text(f"Фото меню для «{venue['name']}» не загружены.")
        return

    try:
        photo_entries = json.loads(photos_raw)
    except Exception:
        await update.message.reply_text("Ошибка загрузки фото меню.")
        return

    # Filter by keyword tags if args given
    filtered = photo_entries
    if args:
        tagged = [p for p in photo_entries if any(args in t.lower() for t in p.get("tags", []))]
        if tagged:
            filtered = tagged

    if not filtered:
        await update.message.reply_text(f"Фото меню для «{venue['name']}» не найдены.")
        return

    # Send up to 10 photos as media group
    urls = [p["url"] if isinstance(p, dict) else p for p in filtered[:10]]
    caption = f"📋 Меню «{venue['name']}»"
    if args and filtered != photo_entries:
        caption += f" — раздел «{args}»"

    try:
        if len(urls) == 1:
            await update.message.reply_photo(photo=urls[0], caption=caption)
        else:
            media = [InputMediaPhoto(media=url) for url in urls]
            media[0] = InputMediaPhoto(media=urls[0], caption=caption)
            await update.message.reply_media_group(media=media)
    except Exception as e:
        logger.error(f"Menu photo send error: {e}")
        await update.message.reply_text(
            f"Не удалось отправить фото. Прямые ссылки:\n" +
            "\n".join(urls[:5])
        )


async def handle_save_settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle soft-conversion response from guest users."""
    if update.message.text == "Сохранить настройки":
        user_db = context.user_data.get("user_db", {})
        user_id = user_db.get("id") if user_db else None
        if user_id:
            from bot.db.queries import update_user_profile
            await update_user_profile(user_id, onboarding_done=0)
        await update.message.reply_text(
            "Отлично! Напишите /start — настроим профиль за пару минут.",
            reply_markup=ReplyKeyboardRemove(),
        )
        return
    # "Позже" — acknowledge
    await update.message.reply_text(
        "Хорошо! Напиши запрос в любое время.",
        reply_markup=ReplyKeyboardRemove(),
    )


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
