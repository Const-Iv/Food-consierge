import logging
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo, Update
from telegram.ext import Application, CommandHandler, ContextTypes
from bot.db.database import init_db
from bot.db.queries import get_venues_all
from bot.handlers.onboarding import get_onboarding_handler
from bot.handlers.recommend import get_recommend_handler, handle_menu_command, handle_save_settings
from bot.handlers.feedback import get_feedback_handler, get_visit_handler
from bot.handlers.admin import get_admin_handlers
from bot.handlers.history import get_history_handlers
from bot.handlers.safemode import get_safemode_handler
from bot.handlers.discovery import get_discovery_handlers
from bot.handlers.profile import handle_profile_command
from bot.services.notifications import send_proactive_notifications
import config

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


async def post_init(app):
    """Initialize DB on startup."""
    await init_db()
    venues = await get_venues_all()
    if venues:
        logger.info(f"Loaded {len(venues)} venues from DB")
    else:
        logger.warning("No venues in DB — seed data needed before bot can give recommendations")

    # Schedule proactive notifications
    if config.NOTIFICATION_ENABLED:
        from datetime import time as dt_time
        job_queue = app.job_queue
        if job_queue:
            async def notification_job(context):
                await send_proactive_notifications(context.bot)

            job_queue.run_daily(
                notification_job,
                time=dt_time(hour=config.NOTIFICATION_HOUR, minute=0),
                name="proactive_notifications",
            )
            logger.info(f"Proactive notifications scheduled at {config.NOTIFICATION_HOUR}:00")

            # Weekly affinity decay — runs every 7 days at 03:00
            from bot.services.affinity import decay_all_affinities

            async def decay_job(context):
                decayed = await decay_all_affinities(decay_factor=0.95, min_days_idle=30)
                logger.info(f"Affinity decay completed: {decayed} scores decayed")

            job_queue.run_repeating(
                decay_job,
                interval=7 * 24 * 3600,  # 7 days in seconds
                first=dt_time(3, 0),
                name="affinity_decay",
            )
            logger.info("Affinity decay job scheduled (weekly)")


async def handle_app_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send webapp button."""
    if config.WEBAPP_URL:
        await update.message.reply_text(
            "🍽 Тур Де Кафе — ваш персональный гастрономический консьерж:",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("Открыть приложение", web_app=WebAppInfo(url=config.WEBAPP_URL))
            ]]),
        )
    else:
        await update.message.reply_text("Веб-приложение ещё не настроено.")


def main():
    builder = (
        Application.builder()
        .token(config.TELEGRAM_TOKEN)
        .post_init(post_init)
    )

    # Disable job_queue when notifications are off (avoids Python 3.13 weakref issue)
    if not config.NOTIFICATION_ENABLED:
        builder = builder.job_queue(None)

    app = builder.build()

    # Order matters: onboarding catches /start, admin commands, then feedback/history callbacks, recommend catches text
    app.add_handler(get_onboarding_handler())
    for handler in get_admin_handlers():
        app.add_handler(handler)
    app.add_handler(get_feedback_handler())
    app.add_handler(get_visit_handler())
    for handler in get_history_handlers():
        app.add_handler(handler)
    app.add_handler(get_safemode_handler())
    for handler in get_discovery_handlers():
        app.add_handler(handler)
    app.add_handler(CommandHandler("profile", handle_profile_command))
    app.add_handler(CommandHandler("menu", handle_menu_command))
    app.add_handler(CommandHandler("app", handle_app_command))
    from telegram.ext import MessageHandler, filters
    app.add_handler(MessageHandler(
        filters.Regex(r"^(Сохранить настройки|Позже)$"),
        handle_save_settings,
    ))
    app.add_handler(get_recommend_handler())

    logger.info("Food Concierge bot started")
    app.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
