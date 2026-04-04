import asyncio
import logging
import httpx
import config

logger = logging.getLogger(__name__)

# Kirov city bounding box — reject anything outside
KIROV_BBOX = {"lat_min": 58.3, "lat_max": 58.8, "lon_min": 49.3, "lon_max": 50.1}


def _in_kirov_bbox(lat: float, lon: float) -> bool:
    return (KIROV_BBOX["lat_min"] <= lat <= KIROV_BBOX["lat_max"]
            and KIROV_BBOX["lon_min"] <= lon <= KIROV_BBOX["lon_max"])


async def _nominatim_search(query: str) -> tuple[float, float, str] | None:
    """Single Nominatim lookup. Returns (lat, lon, display_name) or None."""
    headers = {"User-Agent": config.NOMINATIM_USER_AGENT}
    params = {
        "q": query,
        "format": "json",
        "limit": 1,
        "addressdetails": 0,
        "countrycodes": "ru",
        "viewbox": "49.0,58.8,50.3,58.4",
        "bounded": 1,
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(config.NOMINATIM_URL, params=params, headers=headers)
            response.raise_for_status()
            results = response.json()
        if not results:
            return None
        r = results[0]
        lat, lon = float(r["lat"]), float(r["lon"])
        if not _in_kirov_bbox(lat, lon):
            logger.warning("Geocode result outside Kirov bbox: %.4f,%.4f for %r", lat, lon, query)
            return None
        return lat, lon, r.get("display_name", query)
    except Exception:
        return None


async def geocode_address(address: str) -> tuple[float, float, str] | None:
    """
    Geocode text address via Nominatim (OpenStreetMap).
    Returns (lat, lon, display_name) or None if not found.

    Strategy:
    1. Try with default city prefix (if city not already in address).
    2. If not found, retry with the raw address (user may have specified their own city).
    """
    city = config.DEFAULT_CITY
    address = address.strip()

    # If address looks fully qualified (has a comma or is long), skip city prefix
    looks_qualified = "," in address or len(address.split()) >= 4
    city_already_in = city and city.lower() in address.lower()

    if city and not city_already_in and not looks_qualified:
        # Short local address like "ул. Ленина 5" — try with city prefix first
        result = await _nominatim_search(f"{city} {address}")
        if result:
            return result
        # Rate-limit pause before fallback
        await asyncio.sleep(1.1)

    # Try raw address as-is (covers full addresses and fallback)
    return await _nominatim_search(address)
