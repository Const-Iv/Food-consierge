#!/usr/bin/env python3
"""
Parse Yandex Eda (eda.yandex.ru) for delivery restaurants and darkstores in a city.
Uses Firecrawl to scrape the catalog pages.
"""
import asyncio
import json
import logging
import os
import re
import sys
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.services.parser.firecrawl import scrape
from bot.db.database import init_db, get_db_path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("parse_yandex_eda")

# Yandex Eda catalog pages for Kirov
YANDEX_EDA_BASE = "https://eda.yandex.ru"
CATALOG_URLS = [
    "/kirov/restaurants",           # All restaurants
    "/kirov/shops",                 # Darkstores / shops
]

# Additional category pages
CATEGORY_URLS = [
    "/kirov/restaurants?category=pizza",
    "/kirov/restaurants?category=sushi",
    "/kirov/restaurants?category=burgers",
    "/kirov/restaurants?category=asian",
    "/kirov/restaurants?category=georgian",
    "/kirov/restaurants?category=fast-food",
    "/kirov/restaurants?category=bakery",
    "/kirov/restaurants?category=healthy",
    "/kirov/restaurants?category=coffee",
]

# Parse restaurant card from markdown
# Pattern: [Name](link) ... delivery time ... rating
_NAME_LINK_RE = re.compile(r'\[([^\]]{2,60})\]\(/kirov/restaurant/([a-z0-9_-]+)\)')
_SHOP_LINK_RE = re.compile(r'\[([^\]]{2,60})\]\(/kirov/shop/([a-z0-9_-]+)\)')
_RATING_RE = re.compile(r'(\d[.,]\d)\s*(?:★|⭐|\*)')
_DELIVERY_TIME_RE = re.compile(r'(\d+)\s*[-–]\s*(\d+)\s*мин')
_PRICE_CAT_RE = re.compile(r'[₽$€]{1,3}')


def parse_restaurants_from_markdown(markdown: str, is_shop: bool = False) -> list[dict]:
    """Extract restaurant/shop dicts from Yandex Eda catalog markdown."""
    venues = []
    seen_slugs = set()

    pattern = _SHOP_LINK_RE if is_shop else _NAME_LINK_RE
    matches = list(pattern.finditer(markdown))

    for idx, m in enumerate(matches):
        name = m.group(1).strip()
        slug = m.group(2)

        if slug in seen_slugs:
            continue
        seen_slugs.add(slug)

        # Skip navigation/UI elements
        if len(name) < 2 or name in ('Ещё', 'Показать ещё', 'Все'):
            continue

        # Get context block after this match
        block_end = matches[idx + 1].start() if idx + 1 < len(matches) else m.end() + 1500
        block = markdown[m.end():block_end][:1000]

        # Rating
        rating_m = _RATING_RE.search(block)
        rating = float(rating_m.group(1).replace(',', '.')) if rating_m else None

        # Delivery time
        time_m = _DELIVERY_TIME_RE.search(block)
        delivery_time = f"{time_m.group(1)}-{time_m.group(2)} мин" if time_m else None

        path_prefix = "shop" if is_shop else "restaurant"
        venue_url = f"{YANDEX_EDA_BASE}/kirov/{path_prefix}/{slug}"

        venues.append({
            "name": name,
            "slug": slug,
            "yandex_eda_url": venue_url,
            "rating_yandex": rating,
            "delivery_time": delivery_time,
            "venue_type": "darkstore" if is_shop else "delivery",
            "is_shop": is_shop,
        })

    return venues


async def scrape_catalog(url: str, is_shop: bool = False) -> list[dict]:
    """Scrape a single Yandex Eda catalog page."""
    full_url = YANDEX_EDA_BASE + url if url.startswith('/') else url
    logger.info("Scraping: %s", full_url)

    markdown = await scrape(full_url)
    if not markdown:
        logger.warning("Empty response for %s", full_url)
        return []

    venues = parse_restaurants_from_markdown(markdown, is_shop=is_shop)
    logger.info("Found %d venues on %s", len(venues), url)
    return venues


async def save_venues(venues: list[dict]):
    """Save parsed Yandex Eda venues to DB."""
    import aiosqlite
    db_path = get_db_path()

    saved = 0
    skipped = 0

    async with aiosqlite.connect(db_path) as db:
        for v in venues:
            name = v["name"]
            # Use Yandex Eda URL as address proxy (no physical address from catalog)
            # Check if venue already exists by name (fuzzy)
            async with db.execute(
                "SELECT id, name FROM venues WHERE name = ? OR name LIKE ?",
                (name, f"%{name}%")
            ) as cur:
                existing = await cur.fetchone()

            if existing:
                # Update existing venue with Yandex Eda info
                tags_update = {}
                async with db.execute("SELECT tags_json, venue_type FROM venues WHERE id = ?", (existing[0],)) as cur:
                    row = await cur.fetchone()
                    try:
                        tags_update = json.loads(row[0]) if row[0] else {}
                    except json.JSONDecodeError:
                        tags_update = {}

                tags_update["delivery"] = True
                tags_update["yandex_eda"] = True
                if v.get("delivery_time"):
                    tags_update["delivery_time"] = v["delivery_time"]

                await db.execute(
                    "UPDATE venues SET tags_json = ?, rating_yandex = COALESCE(?, rating_yandex), yandex_eda_url = COALESCE(?, yandex_eda_url) WHERE id = ?",
                    (json.dumps(tags_update, ensure_ascii=False), v.get("rating_yandex"), v.get("yandex_eda_url"), existing[0]),
                )
                skipped += 1
                logger.info("Updated existing: %s (id=%d)", name, existing[0])
            else:
                # Insert new delivery-only venue
                tags = {
                    "delivery": True,
                    "takeaway": False,
                    "dine_in": not v.get("is_shop", False),
                    "wifi": False,
                    "yandex_eda": True,
                }
                if v.get("delivery_time"):
                    tags["delivery_time"] = v["delivery_time"]

                yandex_maps_url = f"https://yandex.ru/maps/?text={quote(name + ' Киров')}"

                await db.execute(
                    """INSERT OR IGNORE INTO venues
                    (name, address, venue_type, tags_json, rating_yandex, yandex_maps_url, yandex_eda_url, is_active)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1)""",
                    (
                        name,
                        "Киров (доставка)",  # placeholder address
                        v["venue_type"],
                        json.dumps(tags, ensure_ascii=False),
                        v.get("rating_yandex"),
                        yandex_maps_url,
                        v.get("yandex_eda_url"),
                    ),
                )
                saved += 1
                logger.info("Saved new: %s (type=%s)", name, v["venue_type"])

        await db.commit()

    return saved, skipped


async def main():
    await init_db()

    import aiosqlite
    db_path = get_db_path()
    async with aiosqlite.connect(db_path) as db:
        async with db.execute("SELECT COUNT(*) FROM venues") as cur:
            count_before = (await cur.fetchone())[0]

    logger.info("Venues before: %d", count_before)

    all_venues = []
    seen_slugs = set()

    # Scrape restaurant catalog
    for url in CATALOG_URLS:
        is_shop = "shop" in url
        venues = await scrape_catalog(url, is_shop=is_shop)
        for v in venues:
            if v["slug"] not in seen_slugs:
                seen_slugs.add(v["slug"])
                all_venues.append(v)

    # Scrape category pages
    for url in CATEGORY_URLS:
        venues = await scrape_catalog(url, is_shop=False)
        for v in venues:
            if v["slug"] not in seen_slugs:
                seen_slugs.add(v["slug"])
                all_venues.append(v)

    logger.info("Total unique from Yandex Eda: %d", len(all_venues))

    saved, updated = await save_venues(all_venues)

    async with aiosqlite.connect(db_path) as db:
        async with db.execute("SELECT COUNT(*) FROM venues") as cur:
            count_after = (await cur.fetchone())[0]

    logger.info("=== DONE ===")
    logger.info("New venues saved: %d", saved)
    logger.info("Existing updated: %d", updated)
    logger.info("Total in DB: %d", count_after)


if __name__ == "__main__":
    asyncio.run(main())
