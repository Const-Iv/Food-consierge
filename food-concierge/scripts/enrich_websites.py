#!/usr/bin/env python3
"""
Enrich venues with website and Instagram by parsing 2GIS firm page embedded JS data.
2GIS embeds social/website links as:
  "value":"http://link.2gis.ru/...?http://actual-destination-url"
No API key required — plain HTTP scraping.
"""
import asyncio
import logging
import os
import re
import sqlite3
from urllib.parse import urlparse

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("enrich_websites")

DB = os.environ.get("DB_PATH", "food_concierge.db")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9",
}

_FIRM_ID_RE = re.compile(r'/firm/(\d+)')

# 2GIS embeds destination URLs after "?" in their tracking redirect links
_2GIS_LINK_RE = re.compile(
    r'"(?:website|instagram|vk|vkontakte|facebook|telegram|tiktok|ok|odnoklassniki|youtube|twitter)","value":"(http://link\.2gis\.ru/[^"]+)"'
)
# Also capture any link.2gis.ru value regardless of key
_2GIS_ANY_LINK_RE = re.compile(r'"value":"(http://link\.2gis\.ru/[^"]+)"')

_WEBSITE_SKIP_DOMAINS = {
    "vk.com", "instagram.com", "t.me", "telegram.me", "facebook.com",
    "youtube.com", "youtu.be", "twitter.com", "x.com", "ok.ru",
    "tiktok.com", "whatsapp.com", "2gis.ru", "yandex.ru", "google.com",
    "tripadvisor.com", "tripadvisor.ru", "zoon.ru", "flamp.ru",
    "taplink.cc", "taplink.ru",
}

_IG_SKIP = {"p", "reel", "stories", "explore", "accounts", "about", "directory"}


def _domain(url: str) -> str:
    try:
        return urlparse(url).netloc.lower().lstrip("www.")
    except Exception:
        return ""


def _extract_destination(link2gis_url: str) -> str | None:
    """Extract actual destination URL from 2GIS redirect link.
    Format: http://link.2gis.ru/...?http://actual-url
    """
    if "?" not in link2gis_url:
        return None
    dest = link2gis_url.split("?", 1)[1]
    if not dest.startswith("http"):
        return None
    return dest.strip()


def classify_url(url: str) -> tuple[str | None, str | None]:
    """Return (field_name, normalized_url) or (None, None) if not useful."""
    domain = _domain(url)
    if not domain:
        return None, None

    # Instagram
    if "instagram.com" in domain:
        m = re.search(r'instagram\.com/([a-zA-Z0-9_.]{2,30})', url)
        if m and m.group(1).lower() not in _IG_SKIP:
            return "instagram", f"https://instagram.com/{m.group(1)}"
        return None, None

    # VK
    if domain == "vk.com" or domain.endswith(".vk.com"):
        m = re.search(r'vk\.com/([a-zA-Z0-9_.]{2,30})', url)
        skip_vk = {"away", "share", "wall", "photo", "video", "app", "dev", "js", "images"}
        if m and m.group(1).lower() not in skip_vk:
            return "vk", f"https://vk.com/{m.group(1)}"
        return None, None

    # Telegram
    if domain in ("t.me", "telegram.me"):
        return "telegram", url

    # Website — skip known social/aggregator domains
    for skip in _WEBSITE_SKIP_DOMAINS:
        if domain == skip or domain.endswith("." + skip):
            return None, None

    if "." not in domain:
        return None, None

    return "website", url


def parse_socials_from_html(html: str) -> dict:
    """Extract social/website links from 2GIS firm page HTML."""
    result = {}

    # Find all 2GIS tracking links and extract destinations
    destinations = []

    # Labelled links (e.g., "website","value":"link.2gis.ru...")
    for m in _2GIS_LINK_RE.finditer(html):
        dest = _extract_destination(m.group(1))
        if dest:
            destinations.append(dest)

    # All link.2gis.ru values as fallback
    for m in _2GIS_ANY_LINK_RE.finditer(html):
        dest = _extract_destination(m.group(1))
        if dest:
            destinations.append(dest)

    # Also look for direct instagram.com URLs not behind redirect
    for m in re.finditer(r'https?://(?:www\.)?instagram\.com/([a-zA-Z0-9_.]{2,30})/?', html):
        handle = m.group(1)
        if handle.lower() not in _IG_SKIP:
            destinations.append(f"https://instagram.com/{handle}")

    for dest in destinations:
        field, norm = classify_url(dest)
        if field and norm and field not in result:
            result[field] = norm

    return result


async def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Venues missing website or instagram, with a firm_id in maps_url
    cur.execute("""
        SELECT id, name, maps_url, instagram, vk, telegram, website
        FROM venues
        WHERE is_active = 1
          AND maps_url IS NOT NULL
          AND (website IS NULL OR instagram IS NULL)
        ORDER BY id
    """)
    venues = [dict(v) for v in cur.fetchall()]
    total = len(venues)
    logger.info("Venues to enrich: %d", total)

    enriched = 0
    counts = {"instagram": 0, "website": 0}

    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=20) as client:
        for i, v in enumerate(venues, 1):
            maps_url = v["maps_url"] or ""
            firm_m = _FIRM_ID_RE.search(maps_url)
            if not firm_m:
                logger.debug("[%d/%d] %s — no firm_id, skipping", i, total, v["name"])
                continue

            firm_id = firm_m.group(1)
            firm_url = f"https://2gis.ru/kirov/firm/{firm_id}"
            logger.info("[%d/%d] %s", i, total, v["name"])

            try:
                resp = await client.get(firm_url, timeout=20)
                if resp.status_code != 200 or len(resp.text) < 5000:
                    logger.info("  Bad response: %d", resp.status_code)
                    await asyncio.sleep(0.5)
                    continue
                html = resp.text
            except Exception as e:
                logger.warning("  Fetch error: %s", e)
                await asyncio.sleep(1)
                continue

            socials = parse_socials_from_html(html)

            # Don't overwrite existing fields
            for field in ("instagram", "vk", "telegram", "website"):
                if v[field]:
                    socials.pop(field, None)

            # Only keep what we're missing
            socials = {k: val for k, val in socials.items() if k in ("instagram", "website")}

            if not socials:
                logger.info("  Nothing new")
                await asyncio.sleep(0.3)
                continue

            # Update DB
            updates = []
            params = []
            for field in ("instagram", "website"):
                if field in socials:
                    updates.append(f"{field} = ?")
                    params.append(socials[field])
                    counts[field] += 1

            if updates:
                params.append(v["id"])
                cur.execute(f"UPDATE venues SET {', '.join(updates)} WHERE id = ?", params)
                enriched += 1
                logger.info("  Found: %s", socials)

            if enriched % 20 == 0 and enriched > 0:
                conn.commit()

            await asyncio.sleep(0.5)

    conn.commit()

    # Stats
    cur.execute("SELECT COUNT(*) FROM venues WHERE is_active = 1")
    total_venues = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM venues WHERE instagram IS NOT NULL AND is_active=1")
    has_ig = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM venues WHERE website IS NOT NULL AND is_active=1")
    has_web = cur.fetchone()[0]
    conn.close()

    logger.info("=== DONE ===")
    logger.info("Enriched: %d venues", enriched)
    logger.info("  Instagram: +%d (total %d/%d)", counts["instagram"], has_ig, total_venues)
    logger.info("  Website:   +%d (total %d/%d)", counts["website"], has_web, total_venues)


if __name__ == "__main__":
    asyncio.run(main())
