"""
Standalone extractor — runs on the PostgreSQL server, outputs venues JSON to stdout.
No project imports needed.

Usage on server:
  python3 _extract_venues_pg.py --db-url postgresql://superpos:PASS@localhost/superpos \
    --org-ids 3 8 > venues_main.json

  python3 _extract_venues_pg.py --db-url postgresql://superpos:PASS@localhost/superpos \
    --org-ids 11 > venues_beget.json
"""
import argparse
import asyncio
import json
import sys

import asyncpg

VENUE_META = {
    3:  {"name": "KUB — Территория современного отдыха", "address": "Киров, ул. Горького, 5",
         "lat": 58.5988615, "lon": 49.6493970, "maps_url": "https://2gis.ru/kirov/firm/70000001060739548"},
    8:  {"name": "WAVE Night Club", "address": "Киров, ул. Ленина, 82",
         "lat": 58.6027505, "lon": 49.6814500, "maps_url": "https://2gis.ru/kirov/firm/70000001057793390"},
    11: {"name": "Нобель", "address": "Киров, ул. Воровского, 43",
         "lat": 58.5943919, "lon": 49.6663880, "maps_url": "https://2gis.ru/kirov/search/Нобель+Киров"},
}

EXCLUDE_PATTERNS = [
    "сотр", "сотруд", "оборуд", "мерч", "комплимент",
    "полуфабрикат", "банкетное", "доставка", "постное",
    "соусы/заправки", "кордиалы", " пф ", "овн",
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
WHERE p.org_id = $1 AND p.is_active = true AND p.price BETWEEN 100 AND 15000
ORDER BY c.name, p.sort_order, p.name
"""


def should_exclude(cat: str) -> bool:
    c = cat.lower()
    return any(p in c for p in EXCLUDE_PATTERNS)


def infer_cuisine(categories):
    cuisines = set()
    for cat in categories:
        c = cat.lower()
        for kw, cuisine in CATEGORY_CUISINE_MAP.items():
            if kw in c:
                cuisines.add(cuisine)
    return sorted(cuisines) or ["european"]


async def extract(db_url: str, org_ids: list[int]):
    conn = await asyncpg.connect(db_url)
    results = []
    try:
        for org_id in org_ids:
            meta = VENUE_META.get(org_id)
            if not meta:
                print(f"Unknown org_id {org_id}", file=sys.stderr)
                continue

            rows = await conn.fetch(PRODUCTS_QUERY, org_id)
            dishes = []
            categories = []

            for r in rows:
                cat = r["category_name"] or ""
                if should_exclude(cat):
                    continue
                categories.append(cat)
                if not r["name"] or not r["price"]:
                    continue
                dish = {"name": r["name"], "price": int(r["price"]), "tags": [], "allergens": [], "category": cat}
                if r["description"]:
                    dish["description"] = r["description"]
                if r["energy_amount"]:          dish["kcal"]      = round(float(r["energy_amount"]), 1)
                if r["proteins_amount"]:        dish["protein_g"] = round(float(r["proteins_amount"]), 1)
                if r["fat_amount"]:             dish["fat_g"]     = round(float(r["fat_amount"]), 1)
                if r["carbohydrates_amount"]:   dish["carbs_g"]   = round(float(r["carbohydrates_amount"]), 1)
                dishes.append(dish)

            cuisine_list = infer_cuisine(list(set(categories)))
            food_prices = [d["price"] for d in dishes if 150 < d["price"] < 5000]
            avg_check = int(sum(food_prices) / len(food_prices)) if food_prices else None

            results.append({
                **meta,
                "cuisine": cuisine_list,
                "avg_check": avg_check,
                "dishes": dishes,
            })
            print(f"Extracted {meta['name']}: {len(dishes)} dishes, avg_check={avg_check}", file=sys.stderr)
    finally:
        await conn.close()

    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db-url", required=True)
    parser.add_argument("--org-ids", nargs="+", type=int, required=True)
    args = parser.parse_args()
    asyncio.run(extract(args.db_url, args.org_ids))
