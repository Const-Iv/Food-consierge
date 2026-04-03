#!/usr/bin/env python3
"""
Weather service for Food Concierge.
Uses OpenMeteo API (free, no key needed) to get current weather for Kirov
and map it to recommendation tags.
"""
import asyncio
import logging
from dataclasses import dataclass, field
from typing import List

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("weather_service")

KIROV_LAT = 58.6035
KIROV_LON = 49.6680

OPENMETEO_URL = (
    "https://api.open-meteo.com/v1/forecast"
    f"?latitude={KIROV_LAT}&longitude={KIROV_LON}"
    "&current=temperature_2m,weather_code,wind_speed_10m"
    "&timezone=Europe/Moscow"
)

# WMO Weather interpretation codes
# https://open-meteo.com/en/docs#weathervariables
WMO_CODES = {
    0: "sunny",       # Clear sky
    1: "sunny",       # Mainly clear
    2: "cloudy",      # Partly cloudy
    3: "cloudy",      # Overcast
    45: "cloudy",     # Fog
    48: "cloudy",     # Depositing rime fog
    51: "rainy",      # Light drizzle
    53: "rainy",      # Moderate drizzle
    55: "rainy",      # Dense drizzle
    56: "rainy",      # Light freezing drizzle
    57: "rainy",      # Dense freezing drizzle
    61: "rainy",      # Slight rain
    63: "rainy",      # Moderate rain
    65: "rainy",      # Heavy rain
    66: "rainy",      # Light freezing rain
    67: "rainy",      # Heavy freezing rain
    71: "snowy",      # Slight snowfall
    73: "snowy",      # Moderate snowfall
    75: "snowy",      # Heavy snowfall
    77: "snowy",      # Snow grains
    80: "rainy",      # Slight rain showers
    81: "rainy",      # Moderate rain showers
    82: "rainy",      # Violent rain showers
    85: "snowy",      # Slight snow showers
    86: "snowy",      # Heavy snow showers
    95: "rainy",      # Thunderstorm
    96: "rainy",      # Thunderstorm with slight hail
    99: "rainy",      # Thunderstorm with heavy hail
}


@dataclass
class WeatherInfo:
    temperature: float
    weather_code: int
    condition: str  # sunny / cloudy / rainy / snowy
    wind_speed: float
    recommendation_tags: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "temperature": self.temperature,
            "weather_code": self.weather_code,
            "condition": self.condition,
            "wind_speed": self.wind_speed,
            "recommendation_tags": self.recommendation_tags,
        }


def _map_weather_to_tags(temperature: float, condition: str, wind_speed: float) -> List[str]:
    """Map weather conditions to restaurant recommendation tags."""
    tags: List[str] = []

    # Temperature-based
    if temperature > 15 and condition == "sunny":
        tags.extend(["терраса", "летняя веранда", "мороженое", "холодные напитки", "лимонады"])
    elif temperature > 15:
        tags.extend(["терраса", "летняя веранда", "холодные напитки"])

    if temperature < -5:
        tags.extend(["горячие напитки", "согревающая еда", "доставка", "глинтвейн"])
    elif temperature < 5:
        tags.extend(["горячие напитки", "супы", "тёплая атмосфера"])

    # Condition-based
    if condition == "rainy":
        tags.extend(["уютное место", "горячий суп", "доставка", "чай"])
    elif condition == "snowy":
        tags.extend(["уютная атмосфера", "сытная еда", "горячие напитки"])
    elif condition == "sunny" and temperature > 20:
        tags.extend(["салаты", "лёгкая еда"])

    # Wind-based
    if wind_speed > 10:
        tags.extend(["закрытая терраса", "внутри помещения"])

    # Deduplicate while preserving order
    seen = set()
    unique_tags = []
    for t in tags:
        if t not in seen:
            seen.add(t)
            unique_tags.append(t)

    return unique_tags


async def get_current_weather() -> WeatherInfo:
    """Fetch current weather for Kirov from OpenMeteo API."""
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(OPENMETEO_URL)
        resp.raise_for_status()
        data = resp.json()

    current = data["current"]
    temperature = current["temperature_2m"]
    weather_code = current["weather_code"]
    wind_speed = current["wind_speed_10m"]

    condition = WMO_CODES.get(weather_code, "cloudy")
    tags = _map_weather_to_tags(temperature, condition, wind_speed)

    return WeatherInfo(
        temperature=temperature,
        weather_code=weather_code,
        condition=condition,
        wind_speed=wind_speed,
        recommendation_tags=tags,
    )


async def main():
    """Test: fetch and display current weather."""
    weather = await get_current_weather()
    print(f"Киров — текущая погода:")
    print(f"  Температура: {weather.temperature}°C")
    print(f"  Условия: {weather.condition} (WMO code {weather.weather_code})")
    print(f"  Ветер: {weather.wind_speed} км/ч")
    print(f"  Рекомендательные теги: {', '.join(weather.recommendation_tags) or '(нет)'}")


if __name__ == "__main__":
    asyncio.run(main())
