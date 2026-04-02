from __future__ import annotations
import logging
import random
from telegram import Bot
from bot.db.queries import get_active_users_for_notification, get_user_top_venues, get_favorites

logger = logging.getLogger(__name__)

TEMPLATES = [
    "🍽 Привет! Сегодня отличный день для {cuisine}. Как насчёт {venue}?",
    "🌟 Давно не заходил в {venue} — может, сегодня? {address}",
    "💡 По твоим предпочтениям: {venue} — одно из твоих любимых мест. Напиши мне что хочешь поесть!",
]

GENERIC_TEMPLATES = [
    "🍴 Не знаешь, где поесть сегодня? Просто напиши мне — подберу!",
    "🔥 Напиши «хочу бургер» или «суши рядом» — и я найду лучшее место поблизости.",
]


async def build_notification(user: dict) -> str | None:
    user_id = user["id"]
    favs = await get_favorites(user_id)
    if favs:
        fav = random.choice(favs)
        return TEMPLATES[2].format(venue=fav["venue_name"])
    top = await get_user_top_venues(user_id, limit=3)
    if top:
        venue = random.choice(top)
        return TEMPLATES[1].format(venue=venue["name"], address=venue.get("address", ""))
    return random.choice(GENERIC_TEMPLATES)


async def send_proactive_notifications(bot: Bot):
    users = await get_active_users_for_notification(min_requests=2)
    sent = 0
    for user in users:
        try:
            message = await build_notification(user)
            if not message:
                continue
            platform_id = user.get("platform_id")
            if not platform_id:
                continue
            await bot.send_message(chat_id=int(platform_id), text=message)
            sent += 1
        except Exception as e:
            logger.warning(f"Failed to send notification to user {user['id']}: {e}")
    logger.info(f"Sent {sent} proactive notifications to {len(users)} eligible users")
