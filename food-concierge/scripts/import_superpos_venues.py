"""
One-time import of venues (KUB, WAVE, Nobel) with full menu into Food Concierge.
Includes КБЖУ. Handles two different PostgreSQL databases:
  - KUB + WAVE: main server (qrmenu_menu_products table)
  - Nobel: beget/WellCa (menu_products table, direct КБЖУ columns)

Usage:
  # For KUB + WAVE (main server):
  SUPERPOS_DB_URL=postgresql://superpos:PASS@141.105.69.250:PORT/superpos \
  DB_PATH=food_concierge.db python scripts/import_superpos_venues.py --org kub wave

  # For Nobel (beget — requires SSH tunnel first):
  # ssh -N -L 5433:wellca-db:5432 beget &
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

# Venue metadata (coordinates verified via Nominatim)
VENUE_META = {
    "kub": {
        "name": "KUB — Территория современного отдыха",
        "address": "Киров, ул. Горького, 5",
        "lat": 58.5988615,
        "lon": 49.6493970,
        "maps_url": "https://2gis.ru/kirov/firm/70000001060739548",
        "org_id_int": 3,       # guests.org_id (INTEGER) on main server
        "qrmenu_org_code": "kub",  # qrmenu_*.org_id (TEXT)
    },
    "wave": {
        "name": "WAVE Night Club",
        "address": "Киров, ул. Ленина, 82",
        "lat": 58.6027505,
        "lon": 49.6814500,
        "maps_url": "https://2gis.ru/kirov/firm/70000001057793390",
        "org_id_int": 8,
        "qrmenu_org_code": "wave",
    },
    "nobel": {
        "name": "Нобель",
        "address": "Киров, ул. Воровского, 43",
        "lat": 58.5943919,
        "lon": 49.6663880,
        "maps_url": "https://2gis.ru/kirov/search/Нобель+Киров",
        "org_id_int": 11,      # organizations.id on beget
        "qrmenu_org_code": None,  # no qrmenu, uses menu_products directly
    },
}

# Category patterns to EXCLUDE (staff, internal, non-food)
EXCLUDE_CATEGORY_PATTERNS = [
    "сотр", "сотруд",        # staff orders
    "оборуд",                # equipment
    "мерч",                  # merch
    " пф",  "^пф$",          # полуфабрикаты
    "овн",                   # internal code
    "комплимент",            # freebies
    "постное",               # lent special
    "доставка",              # delivery-only items
    "полуфабрикат",
    "соусы/заправки",        # condiments (not standalone dishes)
    "кордиалы",
    "ягодные и фруктовые",   # bar syrups
]

# Category → cuisine mapping for FC
CATEGORY_CUISINE_MAP = {
    "суши": "japanese", "роллы": "japanese",
    "wok": "asian", "паназиатск": "asian",
    "паста": "italian", "пицца": "italian",
    "бургер": "european", "горячее": "european",
    "стейк": "european", "мясо": "european",
    "салат": "european", "закуск": "european",
    "суп": "european", "завтрак": "european",
    "десерт": "european", "шашлык": "russian",
    "русск": "russian", "обед": "russian",
}


def should_exclude_category(category_name: str) -> bool:
    name_lower = category_name.lower()
    return any(pat in name_lower for pat in EXCLUDE_CATEGORY_PATTERNS)


def infer_cuisine(category_names: list[str]) -> list[str]:
    cuisines = set()
    for cat in category_names:
        cat_lower = cat.lower()
        for keyword, cuisine in CATEGORY_CUISINE_MAP.items():
            if keyword in cat_lower:
                cuisines.add(cuisine)
    return sorted(cuisines) or ["european"]


def build_dish_qrmenu(row) -> dict | None:
    """Build dish from qrmenu_menu_products row (KUB/WAVE)."""
    name = row["name"]
    price = row["price"]
    if not name or not price:
        return None

    dish = {"name": name, "price": int(price), "tags": [], "allergens": []}

    if row.get("description"):
        dish["description"] = row["description"]

    # nutrition_info is JSONB in qrmenu table
    ni = row.get("nutrition_info") or {}
    if isinstance(ni, str):
        import json as _json
        try:
            ni = _json.loads(ni)
        except Exception:
            ni = {}

    kcal = ni.get("calories") or ni.get("energy") or ni.get("kcal")
    prot = ni.get("proteins") or ni.get("protein")
    fat  = ni.get("fats") or ni.get("fat")
    carb = ni.get("carbohydrates") or ni.get("carbs")

    if kcal:  dish["kcal"]      = round(float(kcal), 1)
    if prot:  dish["protein_g"] = round(float(prot), 1)
    if fat:   dish["fat_g"]     = round(float(fat), 1)
    if carb:  dish["carbs_g"]   = round(float(carb), 1)

    return dish


def build_dish_iiko(row) -> dict | None:
    """Build dish from menu_products row (Nobel/beget — direct КБЖУ columns)."""
    name = row["name"]
    price = row["price"]
    if not name or not price:
        return None

    dish = {"name": name, "price": int(price), "tags": [], "allergens": []}

    if row.get("description"):
        dish["description"] = row["description"]

    # Direct КБЖУ columns
    if row.get("energy_amount"):      dish["kcal"]      = round(float(row["energy_amount"]), 1)
    if row.get("proteins_amount"):    dish["protein_g"] = round(float(row["proteins_amount"]), 1)
    if row.get("fat_amount"):         dish["fat_g"]     = round(float(row["fat_amount"]), 1)
    if row.get("carbohydrates_amount"): dish["carbs_g"] = round(float(row["carbohydrates_amount"]), 1)

    return dish


# ---------------------------------------------------------------------------
# KUB / WAVE import (qrmenu_menu_products)
# ---------------------------------------------------------------------------

QRMENU_VENUES_QUERY = """
SELECT id, org_id, name FROM qrmenu_restaurants
WHERE org_id = $1 AND is_active = true
"""

QRMENU_PRODUCTS_QUERY = """
SELECT p.name, p.description, p.price, p.nutrition_info, c.name AS category_name
FROM qrmenu_menu_products p
LEFT JOIN qrmenu_menu_categories c ON c.id = p.category_id
WHERE p.restaurant_id = $1 AND p.is_available = true AND p.price > 0
ORDER BY c.sort_order, p.sort_order
"""

QRMENU_PRODUCTS_BY_ORG_QUERY = """
SELECT p.name, p.description, p.price, p.nutrition_info, c.name AS category_name
FROM qrmenu_menu_products p
LEFT JOIN qrmenu_menu_categories c ON c.id = p.category_id
WHERE p.org_id = $1 AND p.is_available = true AND p.price > 0
ORDER BY c.sort_order, p.sort_order
"""


async def import_qrmenu_venue(conn: asyncpg.Connection, org_key: str) -> None:
    meta = VENUE_META[org_key]
    org_code = meta["qrmenu_org_code"]

    # Try to get restaurant id
    rest_rows = await conn.fetch(QRMENU_VENUES_QUERY, org_code)

    dishes = []
    category_names = []

    if rest_rows:
        products = await conn.fetch(QRMENU_PRODUCTS_QUERY, rest_rows[0]["id"])
    else:
        # Fallback: query by org_id TEXT directly
        products = await conn.fetch(QRMENU_PRODUCTS_BY_ORG_QUERY, org_code)

    for p in products:
        cat = p.get("category_name") or ""
        if should_exclude_category(cat):
            continue
        category_names.append(cat)
        dish = build_dish_qrmenu(p)
        if dish:
            dishes.append(dish)

    cuisine_list = infer_cuisine(list(set(category_names)))
    food_prices = [d["price"] for d in dishes if 100 < d["price"] < 5000]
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


# ---------------------------------------------------------------------------
# Nobel import (menu_products from beget)
# ---------------------------------------------------------------------------

NOBEL_PRODUCTS_QUERY = """
SELECT p.name, p.description, p.price,
       p.energy_amount, p.proteins_amount, p.fat_amount, p.carbohydrates_amount,
       c.name AS category_name
FROM menu_products p
LEFT JOIN menu_categories c ON c.id = p.category_id
WHERE p.org_id = $1
  AND p.is_active = true
  AND p.price BETWEEN 100 AND 15000
ORDER BY c.name, p.name
"""


async def import_nobel_venue(conn: asyncpg.Connection) -> None:
    meta = VENUE_META["nobel"]
    products = await conn.fetch(NOBEL_PRODUCTS_QUERY, meta["org_id_int"])

    dishes = []
    category_names = []

    for p in products:
        cat = p.get("category_name") or ""
        if should_exclude_category(cat):
            continue
        category_names.append(cat)
        dish = build_dish_iiko(p)
        if dish:
            dishes.append(dish)

    cuisine_list = infer_cuisine(list(set(category_names)))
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


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main(orgs: list[str]) -> None:
    await init_db()

    qrmenu_orgs = [o for o in orgs if o in ("kub", "wave")]
    nobel_requested = "nobel" in orgs

    if qrmenu_orgs:
        if not SUPERPOS_DB_URL:
            print("ERROR: SUPERPOS_DB_URL not set (needed for kub/wave)")
            sys.exit(1)
        conn = await asyncpg.connect(SUPERPOS_DB_URL)
        try:
            print(f"Importing from main server: {qrmenu_orgs}")
            for org_key in qrmenu_orgs:
                await import_qrmenu_venue(conn, org_key)
        finally:
            await conn.close()

    if nobel_requested:
        if not SUPERPOS_BEGET_DB_URL:
            print(
                "ERROR: SUPERPOS_BEGET_DB_URL not set (needed for nobel)\n"
                "  Setup SSH tunnel first:\n"
                "    ssh -N -L 5433:wellca-db:5432 beget &\n"
                "  Then set:\n"
                "    SUPERPOS_BEGET_DB_URL=postgresql://superpos:YNIkyyelWlXyXgLjnDuHVPWWKP4awKS9@localhost:5433/superpos"
            )
            sys.exit(1)
        conn = await asyncpg.connect(SUPERPOS_BEGET_DB_URL)
        try:
            print("Importing Nobel from beget:")
            await import_nobel_venue(conn)
        finally:
            await conn.close()

    print("\nDone.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--org", nargs="+", choices=["kub", "wave", "nobel"],
        default=["kub", "wave", "nobel"],
        help="Which venues to import (default: all)",
    )
    args = parser.parse_args()
    asyncio.run(main(args.org))
