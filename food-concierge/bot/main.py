import logging
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from telegram.ext import Application
from bot.db.database import init_db
from bot.db.queries import get_venues_all
from bot.handlers.onboarding import get_onboarding_handler
from bot.handlers.recommend import get_recommend_handler
from bot.handlers.feedback import get_feedback_handler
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


def main():
    app = (
        Application.builder()
        .token(config.TELEGRAM_TOKEN)
        .post_init(post_init)
        .build()
    )

    # Order matters: onboarding catches /start, feedback catches callbacks, recommend catches text
    app.add_handler(get_onboarding_handler())
    app.add_handler(get_feedback_handler())
    app.add_handler(get_recommend_handler())

    logger.info("Food Concierge bot started")
    app.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
