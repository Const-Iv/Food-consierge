"""
One-time import of venues (KUB, WAVE, Nobel) with full menu into Food Concierge.
All three use menu_products table with direct КБЖУ columns.

  KUB + WAVE: main server (141.105.69.250), org_id 3 and 8
  Nobel: beget (5.35.89.94), org_id 11

Usage:
  # KUB + WAVE:
  SUPERPOS_DB_URL=postgresql://superpos:YNIkyyelWlXyXgLjnDuHVPWWKP4awKS9@141.105.69.250:PGPORT/superpos \
  DB_PATH=food_concierge.db python scripts/import_superpos_venues.py --org kub wave

  # Nobel (requires SSH tunnel first):
  #   ssh -N -L 5433:wellca-db:5432 beget &
  SUPERPOS_BEGET_DB_URL=postgresql://superpos:YNIkyyelWlXyXgLjnDuHVPWWKP4awKS9@localhost:5433/superpos \
  DB_PATH=food_concierge.db python scripts/import_superpos_venues.py --org nobel

  # All at once (both DB URLs must be set):
  python scripts/import_superpos_venues.py
"""
import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncpg

import config  # noqa: F401 — loads env
from bot.db.database import init_db
from bot.db.queries import upsert_venue

SUPERPOS_DB_URL = os.environ.get("SUPERPOS_DB_URL")
SUPERPOS_BEGET_DB_URL = os.environ.get("SUPERPOS_BEGET_DB_URL")

VENUE_META = {
    "kub": {
        "name": "KUB — Территория современного отдыха",
        "address": "Киров, ул. Горького, 5",
        "lat": 58.5988615,
        "lon": 49.6493970,
        "maps_url": "https://2gis.ru/kirov/firm/70000001060739548",
        "org_id": 3,
        "db": "main",
    },
    "wave": {
        "name": "WAVE Night Club",
        "address": "Киров, ул. Ленина, 82",
        "lat": 58.6027505,
        "lon": 49.6814500,
        "maps_url": "https://2gis.ru/kirov/firm/70000001057793390",
        "org_id": 8,
        "db": "main",
    },
    "nobel": {
        "name": "Нобель",
        "address": "Киров, ул. Воровского, 43",
        "lat": 58.5943919,
        "lon": 49.6663880,
        "maps_url": "https://2gis.ru/kirov/search/Нобель+Киров",
        "org_id": 11,
        "db": "beget",
    },
}

# Category patterns to skip (staff, equipment, internal)
EXCLUDE_PATTERNS = [
    "сотр", "сотруд", "оборуд", "мерч", "комплимент",
    "полуфабрикат", "^пф$", " пф ", "овн",
    "доставка", "постное", "банкетное",  # banket = pre-order, not walk-in
    "соусы/заправки", "кордиалы", "ягодные и фруктовые",
]

CATEGORY_CUISINE_MAP = {
    "суши": "japanese", "роллы": "japanese",
    "wok": "asian", "паназиатск": "asian",
    "паста": "italian", "пицца": "italian",
    "бургер": "european", "хот дог": "european",
    "горячее": "european", "стейк": "european",
    "салат": "european", "закуск": "european",
    "поке": "asian", "суп": "european",
    "завтрак": "european", "десерт": "european",
    "шашлык": "russian", "обед": "russian",
}

PRODUCTS_QUERY = """
SELECT p.name, p.description, p.price,
       p.energy_amount, p.proteins_amount, p.fat_amount, p.carbohydrates_amount,
       c.name AS category_name
FROM menu_products p
LEFT JOIN menu_categories c ON c.id = p.category_id
WHERE p.org_id = $1
  AND p.is_active = true
  AND p.price BETWEEN 100 AND 15000
ORDER BY c.name, p.sort_order, p.name
"""


def should_exclude(category: str) -> bool:
    cat = category.lower()
    return any(pat in cat for pat in EXCLUDE_PATTERNS)


def infer_cuisine(categories: list[str]) -> list[str]:
    cuisines = set()
    for cat in categories:
        cat_lower = cat.lower()
        for kw, cuisine in CATEGORY_CUISINE_MAP.items():
            if kw in cat_lower:
                cuisines.add(cuisine)
    return sorted(cuisines) or ["european"]


def build_dish(row) -> dict | None:
    name = row["name"]
    price = row["price"]
    if not name or not price:
        return None

    dish = {"name": name, "price": int(price), "tags": [], "allergens": []}

    if row.get("description"):
        dish["description"] = row["description"]

    if row.get("energy_amount"):          dish["kcal"]      = round(float(row["energy_amount"]), 1)
    if row.get("proteins_amount"):        dish["protein_g"] = round(float(row["proteins_amount"]), 1)
    if row.get("fat_amount"):             dish["fat_g"]     = round(float(row["fat_amount"]), 1)
    if row.get("carbohydrates_amount"):   dish["carbs_g"]   = round(float(row["carbohydrates_amount"]), 1)

    return dish


async def import_venue(conn: asyncpg.Connection, org_key: str) -> None:
    meta = VENUE_META[org_key]
    products = await conn.fetch(PRODUCTS_QUERY, meta["org_id"])

    dishes = []
    categories = []

    for p in products:
        cat = p.get("category_name") or ""
        if should_exclude(cat):
            continue
        categories.append(cat)
        dish = build_dish(p)
        if dish:
            dishes.append(dish)

    cuisine_list = infer_cuisine(list(set(categories)))
    food_prices = [d["price"] for d in dishes if 150 < d["price"] < 5000]
    avg_check = int(sum(food_prices) / len(food_prices)) if food_prices else None

    venue_id = await upsert_venue(
        name=meta["name"],
        address=meta["address"],
        lat=meta["lat"],
        lon=meta["lon"],
        cuisine=json.dumps(cuisine_list, ensure_ascii=False),
        avg_check=avg_check,
        phone=None,
        maps_url=meta["maps_url"],
        dishes_json=json.dumps(dishes, ensure_ascii=False),
    )
    print(f"  ✓ {meta['name']} — {len(dishes)} блюд, кухня: {cuisine_list}, чек: ~{avg_check}р, id={venue_id}")


async def main(orgs: list[str]) -> None:
    await init_db()

    main_orgs = [o for o in orgs if VENUE_META[o]["db"] == "main"]
    beget_orgs = [o for o in orgs if VENUE_META[o]["db"] == "beget"]

    if main_orgs:
        if not SUPERPOS_DB_URL:
            print("ERROR: SUPERPOS_DB_URL not set (needed for kub/wave)")
            sys.exit(1)
        conn = await asyncpg.connect(SUPERPOS_DB_URL)
        try:
            print(f"Main server ({', '.join(main_orgs)}):")
            for org_key in main_orgs:
                await import_venue(conn, org_key)
        finally:
            await conn.close()

    if beget_orgs:
        if not SUPERPOS_BEGET_DB_URL:
            print(
                "ERROR: SUPERPOS_BEGET_DB_URL not set\n"
                "  Setup SSH tunnel:\n"
                "    ssh -N -L 5433:wellca-db:5432 beget &\n"
                "  Then: SUPERPOS_BEGET_DB_URL=postgresql://superpos:"
                "YNIkyyelWlXyXgLjnDuHVPWWKP4awKS9@localhost:5433/superpos"
            )
            sys.exit(1)
        conn = await asyncpg.connect(SUPERPOS_BEGET_DB_URL)
        try:
            print(f"Beget ({', '.join(beget_orgs)}):")
            for org_key in beget_orgs:
                await import_venue(conn, org_key)
        finally:
            await conn.close()

    print("\nDone.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--org", nargs="+", choices=list(VENUE_META.keys()),
        default=list(VENUE_META.keys()),
    )
    args = parser.parse_args()
    asyncio.run(main(args.org))
