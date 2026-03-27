#!/usr/bin/env python3
"""
Auto-classify venues by type and enrich tags.
Venue types: restaurant, cafe, bar, fastfood, delivery, darkstore, bakery, canteen, shop
"""
import json
import re
import sqlite3
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB_PATH = os.environ.get("DB_PATH", "data/food_concierge.db")

# Classification rules: (pattern, venue_type) — first match wins
TYPE_RULES = [
    # Delivery-only / darkstores
    (r'\b(Самокат|Яндекс Лавка|Лавка|СберМаркет|Delivery Club)\b', 'delivery'),
    (r'\b(Даркстор|darkstore)\b', 'darkstore'),
    # Bakery / pastry
    (r'\b(Пекар|пекар|Кондитер|кондитер|Торт|торт|Сладо|Выпечка|выпечка)\b', 'bakery'),
    # Bars
    (r'\b(Бар|бар|Паб|паб|Bar|Pub|BeerShop|Бильярд|Men.s club)\b', 'bar'),
    # Canteens
    (r'\b(Столовая|столовая|Буфет|буфет|Большая столовая|СПК)\b', 'canteen'),
    # Fast food
    (r'\b(Шаурма|шаурма|Бургер|бургер|Додо|Фастфуд|фастфуд|Блин|блин|Чебурек|Шаулинь|Buzzolls|Хлебное Ухо|Минутка)\b', 'fastfood'),
    (r'\b(Суши Wok|Wok)\b', 'fastfood'),
    # Cafes (lower check, less formal)
    (r'\b(Кафе|кафе|Кофейня|кофейня|Coffee|coffee|Simply Coffee|Зерно|Лампа)\b', 'cafe'),
    # Shops (food stores, not restaurants)
    (r'\b(Магазин|магазин|Маркет|маркет|Рынок|рынок|Сырзавод|Miko Market)\b', 'shop'),
]

# If avg_check helps disambiguate
def classify_by_check(avg_check):
    if avg_check and avg_check <= 300:
        return 'canteen'
    if avg_check and avg_check <= 500:
        return 'fastfood'
    return None

# If cuisine helps
RESTAURANT_CUISINES = {
    'Грузинская кухня', 'Итальянская кухня', 'Средиземноморская кухня',
    'Европейская кухня', 'Американская кухня', 'Паназиатская кухня',
    'Китайская кухня', 'Кавказская кухня', 'Восточная кухня',
    'Французская кухня', 'Корейская кухня',
}


def classify_venue(name, cuisine, avg_check):
    """Return venue_type string."""
    # Rule-based on name
    for pattern, vtype in TYPE_RULES:
        if re.search(pattern, name):
            return vtype

    # Cuisine-based: fine dining cuisines → restaurant
    if cuisine in RESTAURANT_CUISINES:
        return 'restaurant'

    # Check-based
    if avg_check:
        if avg_check >= 1000:
            return 'restaurant'
        if avg_check <= 300:
            return 'canteen'
        if avg_check <= 500:
            return 'fastfood'
        return 'cafe'  # 500-1000

    # Japanese food with decent check → restaurant
    if cuisine and 'Японская' in cuisine:
        return 'cafe'

    # Russian cuisine could be canteen or restaurant
    if cuisine and 'Русская' in cuisine:
        return 'cafe'  # default for ambiguous russian cuisine

    # Default
    return 'cafe'


def enrich_tags(name, tags, venue_type):
    """Add dine_in flag and refine delivery/takeaway based on type."""
    if venue_type in ('delivery', 'darkstore'):
        tags['dine_in'] = False
        tags['delivery'] = True
        tags['takeaway'] = tags.get('takeaway', False)
    elif venue_type == 'shop':
        tags['dine_in'] = False
        tags['delivery'] = tags.get('delivery', False)
        tags['takeaway'] = True
    else:
        tags['dine_in'] = True
        # Keep existing delivery flag from 2GIS

    return tags


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Add venue_type column if missing
    cols = [row[1] for row in cur.execute("PRAGMA table_info(venues)")]
    if 'venue_type' not in cols:
        cur.execute("ALTER TABLE venues ADD COLUMN venue_type TEXT")
        print("Added venue_type column")

    cur.execute("SELECT id, name, cuisine, avg_check, tags_json FROM venues")
    rows = cur.fetchall()

    stats = {}
    for row in rows:
        vid = row['id']
        name = row['name']
        cuisine = row['cuisine']
        avg_check = row['avg_check']
        tags_raw = row['tags_json'] or '{}'

        try:
            tags = json.loads(tags_raw)
        except json.JSONDecodeError:
            tags = {}

        vtype = classify_venue(name, cuisine, avg_check)
        tags = enrich_tags(name, tags, vtype)

        stats[vtype] = stats.get(vtype, 0) + 1

        cur.execute(
            "UPDATE venues SET venue_type = ?, tags_json = ? WHERE id = ?",
            (vtype, json.dumps(tags, ensure_ascii=False), vid),
        )

    conn.commit()
    conn.close()

    print(f"\nClassified {len(rows)} venues:")
    for vtype, count in sorted(stats.items(), key=lambda x: -x[1]):
        print(f"  {vtype:12s}: {count}")


if __name__ == "__main__":
    main()
