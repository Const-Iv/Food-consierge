"""
Weather API endpoint for Food Concierge.
Returns current weather in Kirov + recommendation context tags.
"""
import logging

from fastapi import APIRouter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/weather", tags=["weather"])


@router.get("")
async def current_weather():
    """Returns current weather + recommendation context."""
    from scripts.weather_service import get_current_weather

    try:
        weather = await get_current_weather()
        return {
            "status": "ok",
            "weather": weather.to_dict(),
        }
    except Exception as e:
        logger.error(f"Weather API error: {e}")
        return {
            "status": "error",
            "error": str(e),
            "weather": None,
        }
