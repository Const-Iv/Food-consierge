"""
One-time import of SuperPos venues (KUB, WAVE) with full menu into Food Concierge.
Includes КБЖУ from nutrition_info, cuisine from category names.

Usage:
  cd food-concierge
  SUPERPOS_DB_URL=postgresql://user:pass@5.35.89.94/wavebot \
  DB_PATH=food_concierge.db \
  python scripts/import_superpos_venues.py

Nobel and other venues not in SuperPos — add manually via scripts/add_venue_manual.py
or directly insert into the DB.
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncpg

import config  # noqa: F401 — loads env
from bot.db.database import init_db
from bot.db.queries import upsert_venue

SUPERPOS_DB_URL = os.environ["SUPERPOS_DB_URL"]

# qrmenu uses TEXT org_id codes
# qrmenu TEXT org_id codes — run scripts/discover_orgs.py to list all available
ORG_CODES = ("kub", "wave")
# Nobel is in WellCa (beget) — find its org_code via discover_orgs.py, then add here:
# ORG_CODES = ("kub", "wave", "nobel")  # or whatever code Nobel uses

VENUE_KNOWN_COORDS = {
    "kub":   {"lat": 58.5988615, "lon": 49.6493970, "address": "Киров, ул. Горького, 5"},
    "wave":  {"lat": 58.6027505, "lon": 49.6814500, "address": "Киров, ул. Ленина, 82"},
    "nobel": {"lat": 58.5943919, "lon": 49.6663880, "address": "Киров, ул. Воровского, 43"},
}

VENUE_MAPS_URLS = {
    "kub":   "https://2gis.ru/kirov/firm/70000001060739548",
    "wave":  "https://2gis.ru/kirov/firm/70000001057793390",
    "nobel": "https://2gis.ru/kirov/search/Нобель+Киров",
}

VENUES_QUERY = """
SELECT id, org_id, name, description
FROM qrmenu_restaurants
WHERE org_id = ANY($1) AND is_active = 1
"""

PRODUCTS_QUERY = """
SELECT
    p.id,
    p.name,
    p.description,
    p.price,
    p.nutrition_info,
    p.is_available,
    c.name AS category_name
FROM qrmenu_menu_products p
LEFT JOIN qrmenu_menu_categories c ON c.id = p.category_id
WHERE p.restaurant_id = $1
  AND p.is_available = 1
  AND p.price > 0
ORDER BY c.sort_order, p.sort_order
"""


# Map iiko category names → FC cuisine tags
CATEGORY_CUISINE_MAP = {
    "суши": "japanese",
    "роллы": "japanese",
    "wok": "asian",
    "паназиатская": "asian",
    "паста": "italian",
    "пицца": "italian",
    "бургер": "european",
    "русская": "russian",
    "горячее": "russian",
    "салаты": "european",
    "завтрак": "european",
    "стейк": "european",
    "шашлык": "russian",
    "hookah": None,  # кальян — не еда
    "кальян": None,
    "напитки": None,
    "коктейли": None,
    "алкоголь": None,
    "десерты": None,
    "соусы": None,
    "хлеб": None,
    "доп": None,
}


def parse_nutrition(nutrition_info) -> dict:
    """Extract kcal, protein_g, fat_g, carbs_g from nutrition_info JSON."""
    if not nutrition_info:
        return {}
    try:
        if isinstance(nutrition_info, str):
            data = json.loads(nutrition_info)
        else:
            data = dict(nutrition_info)

        result = {}
        # SuperPos stores: calories/energy, proteins, fats, carbohydrates/carbs
        kcal = data.get("calories") or data.get("energy") or data.get("kcal")
        prot = data.get("proteins") or data.get("protein")
        fat = data.get("fats") or data.get("fat")
        carbs = data.get("carbohydrates") or data.get("carbs")

        if kcal is not None:
            result["kcal"] = round(float(kcal), 1)
        if prot is not None:
            result["protein_g"] = round(float(prot), 1)
        if fat is not None:
            result["fat_g"] = round(float(fat), 1)
        if carbs is not None:
            result["carbs_g"] = round(float(carbs), 1)
        return result
    except Exception:
        return {}


def infer_cuisine_from_categories(category_names: list[str]) -> list[str]:
    """Map category names to FC cuisine types."""
    cuisines = set()
    for cat in category_names:
        cat_lower = cat.lower()
        for keyword, cuisine in CATEGORY_CUISINE_MAP.items():
            if keyword in cat_lower and cuisine:
                cuisines.add(cuisine)
    return sorted(cuisines) or ["european"]


def build_dish(row) -> dict | None:
    """Convert SuperPos product row to FC dish dict."""
    name = row["name"]
    price = row["price"]
    if not name or not price:
        return None

    dish = {
        "name": name,
        "price": int(price),
        "tags": [],
        "allergens": [],
    }

    # Description as hint (optional)
    if row.get("description"):
        dish["description"] = row["description"]

    # КБЖУ
    nutrition = parse_nutrition(row.get("nutrition_info"))
    dish.update(nutrition)

    return dish


async def geocode_fallback(address: str):
    """Geocode address via Nominatim if no known coords."""
    import httpx
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": address, "format": "json", "limit": 1},
                headers={"User-Agent": config.NOMINATIM_USER_AGENT},
            )
            data = resp.json()
            if data:
                return float(data[0]["lat"]), float(data[0]["lon"])
    except Exception as e:
        print(f"  [warn] geocode failed for '{address}': {e}")
    return None, None


async def import_venue(conn: asyncpg.Connection, venue_row) -> None:
    org_id_code = venue_row["org_id"]  # 'kub' or 'wave'
    restaurant_id = venue_row["id"]
    name = venue_row["name"]

    # Coordinates
    known = VENUE_KNOWN_COORDS.get(org_id_code, {})
    lat = known.get("lat")
    lon = known.get("lon")
    address = known.get("address", name)

    if not lat:
        lat, lon = await geocode_fallback(address)

    maps_url = VENUE_MAPS_URLS.get(org_id_code, "")

    # Fetch products
    products = await conn.fetch(PRODUCTS_QUERY, restaurant_id)

    dishes = []
    category_names = []
    for p in products:
        if p.get("category_name"):
            category_names.append(p["category_name"])
        dish = build_dish(p)
        if dish:
            dishes.append(dish)

    cuisine_list = infer_cuisine_from_categories(list(set(category_names)))

    # avg_check from dishes (median-ish: mean of main courses)
    food_prices = [d["price"] for d in dishes if d["price"] > 100]
    avg_check = int(sum(food_prices) / len(food_prices)) if food_prices else None

    venue_id = await upsert_venue(
        name=name,
        address=address,
        lat=lat,
        lon=lon,
        cuisine=json.dumps(cuisine_list, ensure_ascii=False),
        avg_check=avg_check,
        phone=None,
        maps_url=maps_url,
        dishes_json=json.dumps(dishes, ensure_ascii=False),
    )

    print(
        f"  ✓ {name} ({org_id_code}) — {len(dishes)} блюд, "
        f"кухня: {cuisine_list}, чек: ~{avg_check}р, venue_id={venue_id}"
    )


async def main():
    await init_db()

    conn = await asyncpg.connect(SUPERPOS_DB_URL)
    try:
        venues = await conn.fetch(VENUES_QUERY, list(ORG_CODES))
        print(f"Found {len(venues)} active restaurants in SuperPos ({', '.join(ORG_CODES)})\n")

        for venue_row in venues:
            await import_venue(conn, venue_row)
    finally:
        await conn.close()

    print(
        "\nDone! If lat/lon are wrong, update VENUE_KNOWN_COORDS "
        "in this script and re-run."
    )
    print(
        "Nobel and other venues not in SuperPos — add manually "
        "to the DB or run a separate seed script."
    )


if __name__ == "__main__":
    asyncio.run(main())
