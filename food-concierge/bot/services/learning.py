import logging
from bot.db.queries import increment_venue_affinity, update_dish_affinity

logger = logging.getLogger(__name__)


async def process_feedback(user_id: int, venue_name: str, rating: int, matched_dishes: list[str] | None = None):
    """Called after user gives feedback. Updates venue and dish affinities."""
    await increment_venue_affinity(user_id, venue_name, rating)
    logger.info(f"Updated venue affinity: user={user_id} venue={venue_name!r} rating={rating}")
    if matched_dishes:
        for dish_name in matched_dishes:
            await update_dish_affinity(user_id, dish_name, cuisine="", rating=rating)
        logger.info(f"Updated dish affinity for {len(matched_dishes)} dishes")
