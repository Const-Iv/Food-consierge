import json
import math

DOG_KEYWORDS = ["с собакой", "с питомцем", "с псом", "собака", "пёс", "пес", "собак"]


def detect_dog_request(query: str) -> bool:
    """Return True if query mentions bringing a dog."""
    q = query.lower()
    return any(kw in q for kw in DOG_KEYWORDS)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance between two geo points in kilometers."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def filter_venues_by_radius(
    venues: list[dict], user_lat: float, user_lon: float, radius_km: float
) -> list[dict]:
    """Return venues within radius, sorted by distance ascending."""
    result = []
    for v in venues:
        if v.get("lat") is None or v.get("lon") is None:
            continue
        dist = haversine_km(user_lat, user_lon, v["lat"], v["lon"])
        if dist <= radius_km:
            result.append({**v, "distance_km": round(dist, 2)})
    return sorted(result, key=lambda x: x["distance_km"])


def format_venues_for_prompt(venues: list[dict]) -> str:
    """Format venue list for injection into Claude prompt."""
    lines = []
    for v in venues:
        dishes = []
        try:
            dishes = json.loads(v.get("dishes_json") or "[]")
        except (json.JSONDecodeError, TypeError):
            pass

        lines.append(f"\n🍽️ {v['name']} ({v.get('distance_km', '?')} км)")
        lines.append(f"   Адрес: {v.get('address', '—')}")
        lines.append(f"   Средний чек: ~{v.get('avg_check', '?')}р")
        if v.get("phone"):
            lines.append(f"   Тел: {v['phone']}")
        if v.get("maps_url"):
            lines.append(f"   Карты: {v['maps_url']}")

        if dishes:
            lines.append("   Меню:")
            for d in dishes[:8]:
                tags = ", ".join(d.get("tags", []))
                allergens = ", ".join(d.get("allergens", []))
                line = f"     • {d['name']} — {d.get('price', '?')}р"
                if tags:
                    line += f" [{tags}]"
                if allergens:
                    line += f" (аллергены: {allergens})"
                lines.append(line)

    return "\n".join(lines)
