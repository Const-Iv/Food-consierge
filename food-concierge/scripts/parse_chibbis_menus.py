#!/usr/bin/env python3
"""
Parse menus from Chibbis.ru for all Kirov restaurants.
Extracts dish names, prices, weights, and categories.
Saves to food_concierge.db venues.dishes_json.
"""
import asyncio
import json
import logging
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.services.parser.firecrawl import scrape

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("chibbis")

DB_PATH = os.environ.get("DB_PATH", "data/food_concierge.db")

# Dish pattern: "Name PRICE ₽" or "Name WEIGHT г"
# Chibbis format in markdown: dish name on one line, then "NNN ₽" price, then "NNN г" weight
_DISH_RE = re.compile(
    r'!\[.*?\]\(https://scdn\.chibbis\.ru/.*?\)\s*'    # image
    r'(?:(\d[\d\s]*)\s*₽)?\s*'                          # optional price with ₽
    r'(.*?)\s+'                                          # dish name
    r'(\d[\d\s,.]*)\s*(?:г|кг|мл|л)\b',                 # weight
    re.DOTALL
)

# Simpler pattern: "NAME PRICE ₽" on separate lines
_SIMPLE_DISH_RE = re.compile(
    r'^(.+?)\s+(\d[\d\s]*)\s*₽\s*$',
    re.MULTILINE
)

# Weight pattern
_WEIGHT_RE = re.compile(r'(\d[\d\s,.]*)\s*(?:г|кг|мл|л)')

# Category headers - markdown sections
_CATEGORY_RE = re.compile(r'^(?:#{1,3}\s+)?([А-ЯA-Z][а-яА-Яa-zA-Z\s-]{2,40})$', re.MULTILINE)


def parse_chibbis_menu(markdown: str) -> list[dict]:
    """Parse Chibbis restaurant menu page markdown into dish list."""
    dishes = []
    seen = set()

    # Split into blocks by images (each dish has an image)
    blocks = re.split(r'(?=!\[)', markdown)

    current_category = None

    for block in blocks:
        # Check for category headers before the image
        cat_match = _CATEGORY_RE.search(block[:200])
        if cat_match:
            candidate = cat_match.group(1).strip()
            # Filter out non-category strings
            if len(candidate) > 2 and candidate not in (
                "Найти", "Меню", "Зарегистрируйтесь", "О заведении",
                "Указать адрес доставки", "Бесплатная доставка",
            ):
                current_category = candidate

        # Find price + name pattern
        # Chibbis format: image, then "PRICE ₽", then "NAME WEIGHT г"
        # Or: image, then "PRICE![Баллы]...", then "NAME WEIGHT г"

        # Extract price (number followed by ₽ or before ![Баллы])
        price_match = re.search(r'(\d[\d\s]*)\s*₽', block)
        price = None
        if price_match:
            price_str = price_match.group(1).replace(" ", "").replace("\xa0", "")
            try:
                price = int(price_str)
            except ValueError:
                pass

        # Extract dish name + weight: "Name NNN г"
        # Usually the last meaningful line before next block
        lines = [l.strip() for l in block.split('\n') if l.strip()]

        dish_name = None
        weight = None

        for line in lines:
            # Skip image lines, price-only lines, UI elements
            if line.startswith('![') or line.startswith('[') or line.startswith('http'):
                continue
            if re.match(r'^\d+\s*₽?$', line) or '![Баллы]' in line:
                continue
            if line in ("Меню", "Найти", "О заведении"):
                continue

            # Look for "Name WEIGHT г/кг/мл"
            w_match = _WEIGHT_RE.search(line)
            if w_match:
                name_part = line[:w_match.start()].strip()
                if name_part and len(name_part) > 1:
                    dish_name = name_part
                    weight_str = w_match.group(1).replace(" ", "").replace(",", ".")
                    try:
                        weight = float(weight_str)
                    except ValueError:
                        weight = None
                    break

            # Fallback: line with price at end "Name 590 ₽"
            pm = re.match(r'^(.{3,60}?)\s+(\d+)\s*₽', line)
            if pm:
                dish_name = pm.group(1).strip()
                if price is None:
                    price = int(pm.group(2))
                break

        if dish_name and dish_name not in seen and len(dish_name) > 2:
            # Skip junk entries
            junk = ("Бесплатная доставка", "Указать адрес", "принимает заказы",
                    "время доставки", "Зарегистрируйтесь", "блюдо бесплатно",
                    "+1 блюдо")
            if any(j in dish_name for j in junk):
                continue
            # Skip Chibbis bonus items (points, not real price)
            if price and price > 0:
                seen.add(dish_name)
                dishes.append({
                    "name": dish_name,
                    "price": price,
                    "weight_g": weight,
                    "category": current_category,
                })

    return dishes


def parse_chibbis_menu_simple(markdown: str) -> list[dict]:
    """
    Simple line-by-line parser as fallback.
    Used when primary parser yields < 5 dishes (e.g. restaurant has no images per dish).
    Pattern: "Dish name NNN г\\nNNN ₽" or "Dish name\\nNNN ₽\\nNNN г"
    """
    dishes = []
    seen = set()
    lines = markdown.split('\n')
    current_category = None
    junk = (
        "Бесплатная доставка", "Указать адрес", "принимает заказы",
        "Зарегистрируйтесь", "+1 блюдо", "Меню", "Найти",
        "О заведении", "время доставки", "блюдо бесплатно",
    )
    i = 0
    while i < len(lines):
        line = lines[i].strip()

        # Detect category headers (markdown ## or standalone capitalized lines)
        hdr_match = re.match(r'^#{1,3}\s+(.+)', line)
        if hdr_match:
            current_category = hdr_match.group(1).strip()
            i += 1
            continue

        # Skip empty lines, image refs, URLs, markdown links
        if not line or line.startswith('!') or line.startswith('http') or line.startswith('['):
            i += 1
            continue

        # Try to find price on current line
        price = None
        dish_name = None
        price_m = re.search(r'(\d+)\s*₽', line)
        if price_m:
            price = int(price_m.group(1))
            dish_name = line[:price_m.start()].strip()
        elif i + 1 < len(lines):
            # Price on next line
            next_price_m = re.match(r'^(\d+)\s*₽', lines[i + 1].strip())
            if next_price_m:
                price = int(next_price_m.group(1))
                dish_name = line
                i += 1  # skip price line

        if price and 50 < price < 10000 and dish_name:
            dish_name = dish_name.strip()
            # Strip weight suffix if present: "Название 300 г"
            dish_name = re.sub(r'\s+\d[\d\s,.]*\s*(?:г|кг|мл|л)\s*$', '', dish_name).strip()
            if len(dish_name) > 2 and dish_name not in seen:
                if not any(j in dish_name for j in junk):
                    seen.add(dish_name)
                    dishes.append({"name": dish_name, "price": price, "category": current_category})

        i += 1
    return dishes


def extract_restaurant_info(markdown: str) -> dict:
    """Extract delivery info and rating from restaurant page."""
    info = {}

    # Rating: "95%• 4 681 отзыв"
    rating_m = re.search(r'(\d+)%\s*[•·]\s*([\d\s]+)\s*отзыв', markdown)
    if rating_m:
        info["approval_pct"] = int(rating_m.group(1))
        info["review_count"] = int(rating_m.group(2).replace(" ", ""))

    # Delivery time: "~ 60 мин время доставки"
    time_m = re.search(r'~?\s*(\d+)\s*мин\s*время доставки', markdown)
    if time_m:
        info["delivery_time_min"] = int(time_m.group(1))

    # Min order: "Бесплатная доставка от 800 ₽"
    min_m = re.search(r'(?:от|от\s+)(\d+)\s*₽', markdown)
    if min_m:
        info["min_order"] = int(min_m.group(1))

    # Categories/tags: "Шашлыки", "Грузинские блюда", etc.
    tags_m = re.findall(
        r'\[(Шашлыки|Грузинские блюда|Готовые блюда|Пицца|Суши|Роллы|Бургеры|'
        r'Шаурма|Десерты|Выпечка|Салаты|Супы|Паста|Вок|Лапша|Корейские блюда|'
        r'Японская кухня|Китайская кухня|Хинкали|Хачапури|Осетинские пироги|'
        r'Комбо|Сеты|Завтраки)\]',
        markdown
    )
    if tags_m:
        info["cuisine_tags"] = list(set(tags_m))

    return info


async def scrape_restaurant_menu(slug: str) -> tuple[list[dict], dict]:
    """Scrape a single restaurant menu from Chibbis. Returns (dishes, info)."""
    url = f"https://chibbis.ru/kirov/restaurant/{slug}/menu"
    logger.info("Scraping: %s", slug)

    markdown = await scrape(url)
    if not markdown:
        logger.warning("Empty: %s", slug)
        return [], {}

    dishes = parse_chibbis_menu(markdown)
    if len(dishes) < 5:
        logger.info("  %s: primary parser got %d dishes, trying fallback", slug, len(dishes))
        fallback = parse_chibbis_menu_simple(markdown)
        if len(fallback) > len(dishes):
            logger.info("  %s: fallback got %d dishes (using fallback)", slug, len(fallback))
            dishes = fallback

    info = extract_restaurant_info(markdown)

    logger.info("  %s: %d dishes, info=%s", slug, len(dishes), info)
    return dishes, info


async def main():
    # Get all chibbis venues from DB
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("SELECT id, name, tags_json FROM venues WHERE tags_json LIKE '%chibbis%'")
    venues = cur.fetchall()
    logger.info("Found %d Chibbis venues in DB", len(venues))

    total_dishes = 0
    updated = 0

    for venue in venues:
        tags = json.loads(venue["tags_json"]) if venue["tags_json"] else {}
        chibbis_url = tags.get("chibbis_url", "")
        slug = chibbis_url.split("/restaurant/")[-1].split("/")[0] if "/restaurant/" in chibbis_url else None

        if not slug:
            logger.warning("No slug for venue %s", venue["name"])
            continue

        dishes, info = await scrape_restaurant_menu(slug)

        if dishes:
            dishes_json = json.dumps(dishes, ensure_ascii=False)

            # Update tags with delivery info
            if info.get("delivery_time_min"):
                tags["delivery_time"] = f"~{info['delivery_time_min']} мин"
            if info.get("min_order"):
                tags["min_delivery_order"] = info["min_order"]
            if info.get("approval_pct"):
                tags["chibbis_rating"] = f"{info['approval_pct']}%"
            if info.get("review_count"):
                tags["chibbis_reviews"] = info["review_count"]
            if info.get("cuisine_tags"):
                tags["cuisine_tags"] = info["cuisine_tags"]

            tags["takeaway"] = True  # all Chibbis have takeaway option

            now_iso = datetime.now(timezone.utc).isoformat()
            # Delivery prices go to delivery_dishes_json, NOT dishes_json
            # dishes_json is reserved for physical menu sources (2GIS photos, VK)
            cur.execute(
                "UPDATE venues SET delivery_dishes_json = ?, tags_json = ?, menu_updated_at = ? WHERE id = ?",
                (
                    dishes_json,
                    json.dumps(tags, ensure_ascii=False),
                    now_iso,
                    venue["id"],
                ),
            )
            updated += 1
            total_dishes += len(dishes)

        # Rate limit
        await asyncio.sleep(0.5)

    conn.commit()

    cur.execute("SELECT COUNT(*) FROM venues WHERE dishes_json IS NOT NULL AND dishes_json != '[]'")
    with_menu = cur.fetchone()[0]
    conn.close()

    logger.info("=== DONE ===")
    logger.info("Updated: %d venues", updated)
    logger.info("Total dishes parsed: %d", total_dishes)
    logger.info("Venues with menu: %d", with_menu)


if __name__ == "__main__":
    asyncio.run(main())
