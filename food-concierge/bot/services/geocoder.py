import httpx
import config


async def geocode_address(address: str) -> tuple[float, float, str] | None:
    """
    Geocode text address via Nominatim (OpenStreetMap).
    Returns (lat, lon, display_name) or None if not found.
    """
    # Prepend default city if user didn't specify one
    city = config.DEFAULT_CITY
    if city and city.lower() not in address.lower():
        address = f"{city} {address}"

    params = {
        "q": address,
        "format": "json",
        "limit": 1,
        "addressdetails": 0,
    }
    headers = {"User-Agent": config.NOMINATIM_USER_AGENT}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(config.NOMINATIM_URL, params=params, headers=headers)
            response.raise_for_status()
            results = response.json()

        if not results:
            return None

        r = results[0]
        return float(r["lat"]), float(r["lon"]), r.get("display_name", address)

    except Exception:
        return None
