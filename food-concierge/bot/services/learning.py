from __future__ import annotations
import logging
from bot.db.queries import increment_venue_affinity, update_dish_affinity, get_venue_by_name
from bot.services.affinity import recalc_venue_affinity

logger = logging.getLogger(__name__)


async def process_feedback(user_id: int, venue_name: str, rating: int, matched_dishes: list[str] | None = None):
    """Called after user gives feedback. Updates venue and dish affinities."""
    await increment_venue_affinity(user_id, venue_name, rating)

    # Recalculate composite affinity score after updating signals
    venue = await get_venue_by_name(venue_name)
    if venue:
        new_score = await recalc_venue_affinity(user_id, venue["id"])
        logger.info(f"Updated venue affinity: user={user_id} venue={venue_name!r} rating={rating} score={new_score:.2f}")
    else:
        logger.info(f"Updated venue affinity: user={user_id} venue={venue_name!r} rating={rating} (venue not found for recalc)")

    if matched_dishes:
        for dish_name in matched_dishes:
            await update_dish_affinity(user_id, dish_name, cuisine="", rating=rating)
        logger.info(f"Updated dish affinity for {len(matched_dishes)} dishes")
