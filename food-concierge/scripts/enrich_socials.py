#!/usr/bin/env python3
"""
Enrich venues with social media links by scraping their 2GIS pages.
Extracts: Instagram, VK, Telegram, website.
Two strategies:
  1. Direct firm page fetch (for venues with firm_id in maps_url)
  2. Search-based discovery (for venues without firm_id — searches by name+address)
Also fixes maps_url to proper firm links when discovered via search.
"""
import asyncio
import logging
import os
import re
import sqlite3
from urllib.parse import quote, urlparse

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("enrich_socials")

DB = os.environ.get("DB_PATH", "food_concierge.db")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9",
}

# ── Regex ──────────────────────────────────────────────────────
_FIRM_ID_RE = re.compile(r'/firm/(\d+)')
_INSTAGRAM_RE = re.compile(r'https?://(?:www\.)?instagram\.com/([a-zA-Z0-9_.]{2,30})/?')
_VK_RE = re.compile(r'https?://vk\.com/([a-zA-Z0-9_.]{2,30})/?')
_TELEGRAM_RE = re.compile(r'https?://(?:t\.me|telegram\.me)/([a-zA-Z0-9_]{2,32})/?')

# 2GIS embeds destination URLs in JSON data with typed keys — most reliable source
_2GIS_LINK_RE = re.compile(
    r'"(?:website|instagram|vk|vkontakte|facebook|telegram|tiktok|ok|odnoklassniki|youtube|twitter)","value":"(http://link\.2gis\.ru/[^"]+)"'
)
# Fallback: any link.2gis.ru redirect value regardless of key
_2GIS_ANY_LINK_RE = re.compile(r'"value":"(http://link\.2gis\.ru/[^"]+)"')

_IG_SKIP = {"p", "reel", "stories", "explore", "accounts", "about", "directory"}
_VK_SKIP = {"away", "share", "wall", "photo", "video", "app", "dev", "js", "images"}
_TG_SKIP = {"share", "proxy", "socks", "joinchat", "addstickers", "iv"}

_WEBSITE_SKIP_DOMAINS = {
    "vk.com", "instagram.com", "t.me", "telegram.me", "facebook.com",
    "youtube.com", "youtu.be", "twitter.com", "x.com", "ok.ru",
    "tiktok.com", "whatsapp.com", "2gis.ru", "yandex.ru", "google.com",
    "tripadvisor.com", "tripadvisor.ru", "zoon.ru", "flamp.ru",
    "taplink.cc", "taplink.ru",
    "jsdelivr.net", "unpkg.com", "cdnjs.cloudflare.com", "static.2gis.ru",
    "maps.api.2gis.ru", "tile.api.2gis.ru", "a.2gis.ru",
}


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


def parse_socials(html: str) -> dict:
    result = {}

    # ── Step 1: labeled 2GIS redirect links (most reliable) ──────────────
    # These come from typed JSON fields: "website","value":"link.2gis.ru/...?http://actual"
    labeled_dests = []
    for m in _2GIS_LINK_RE.finditer(html):
        dest = _extract_destination(m.group(1))
        if dest:
            labeled_dests.append(dest)

    for dest in labeled_dests:
        domain = _domain(dest)
        if not domain:
            continue
        if "instagram.com" in domain and "instagram" not in result:
            ig_m = re.search(r'instagram\.com/([a-zA-Z0-9_.]{2,30})', dest)
            if ig_m and ig_m.group(1).lower() not in _IG_SKIP:
                result["instagram"] = f"https://instagram.com/{ig_m.group(1)}"
        elif domain in ("vk.com",) and "vk" not in result:
            vk_m = re.search(r'vk\.com/([a-zA-Z0-9_.]{2,30})', dest)
            if vk_m and vk_m.group(1).lower() not in _VK_SKIP:
                result["vk"] = f"https://vk.com/{vk_m.group(1)}"
        elif domain in ("t.me", "telegram.me") and "telegram" not in result:
            tg_m = re.search(r'(?:t\.me|telegram\.me)/([a-zA-Z0-9_]{2,32})', dest)
            if tg_m and tg_m.group(1).lower() not in _TG_SKIP:
                result["telegram"] = f"https://t.me/{tg_m.group(1)}"
        elif "website" not in result:
            # Only accept as website if domain is not a known social/CDN/aggregator
            skip = any(domain == s or domain.endswith("." + s) for s in _WEBSITE_SKIP_DOMAINS)
            if not skip and "." in domain:
                result["website"] = dest

    # ── Step 2: any link.2gis.ru redirect (fallback for Instagram/VK/Telegram) ──
    if not all(k in result for k in ("instagram", "vk", "telegram")):
        for m in _2GIS_ANY_LINK_RE.finditer(html):
            dest = _extract_destination(m.group(1))
            if not dest:
                continue
            domain = _domain(dest)
            if "instagram.com" in domain and "instagram" not in result:
                ig_m = re.search(r'instagram\.com/([a-zA-Z0-9_.]{2,30})', dest)
                if ig_m and ig_m.group(1).lower() not in _IG_SKIP:
                    result["instagram"] = f"https://instagram.com/{ig_m.group(1)}"
            elif domain == "vk.com" and "vk" not in result:
                vk_m = re.search(r'vk\.com/([a-zA-Z0-9_.]{2,30})', dest)
                if vk_m and vk_m.group(1).lower() not in _VK_SKIP:
                    result["vk"] = f"https://vk.com/{vk_m.group(1)}"
            elif domain in ("t.me", "telegram.me") and "telegram" not in result:
                tg_m = re.search(r'(?:t\.me|telegram\.me)/([a-zA-Z0-9_]{2,32})', dest)
                if tg_m and tg_m.group(1).lower() not in _TG_SKIP:
                    result["telegram"] = f"https://t.me/{tg_m.group(1)}"

    # ── Step 3: direct Instagram/VK/Telegram URLs in raw HTML (final fallback) ──
    # website is intentionally NOT extracted here — direct hrefs are unreliable
    if "instagram" not in result:
        ig_m = _INSTAGRAM_RE.search(html)
        if ig_m and ig_m.group(1).lower() not in _IG_SKIP:
            result["instagram"] = f"https://instagram.com/{ig_m.group(1)}"
    if "vk" not in result:
        vk_m = _VK_RE.search(html)
        if vk_m and vk_m.group(1).lower() not in _VK_SKIP:
            result["vk"] = f"https://vk.com/{vk_m.group(1)}"
    if "telegram" not in result:
        tg_m = _TELEGRAM_RE.search(html)
        if tg_m and tg_m.group(1).lower() not in _TG_SKIP:
            result["telegram"] = f"https://t.me/{tg_m.group(1)}"

    return result


async def fetch_page(client: httpx.AsyncClient, url: str) -> tuple[str | None, int]:
    """Fetch page. Returns (html, status_code)."""
    try:
        resp = await client.get(url, headers=HEADERS, follow_redirects=True)
        if len(resp.text) > 1000:
            return resp.text, resp.status_code
        return None, resp.status_code
    except Exception as e:
        logger.debug("HTTP error: %s", e)
    return None, 0


async def search_and_parse(client: httpx.AsyncClient, name: str, address: str) -> tuple[dict, str | None]:
    """Search 2GIS by name+address, return (socials_dict, firm_url_or_None)."""
    query = f"{name} Киров {address}" if address else f"{name} Киров"
    search_url = f"https://2gis.ru/kirov/search/{quote(query)}"
    html, _ = await fetch_page(client, search_url)
    if not html:
        return {}, None

    # Extract firm IDs from search results
    firms = list(dict.fromkeys(_FIRM_ID_RE.findall(html)))
    if not firms:
        # Try parsing socials directly from search results page
        return parse_socials(html), None

    # Fetch the first firm page for socials
    firm_url = f"https://2gis.ru/kirov/firm/{firms[0]}"
    firm_html, _ = await fetch_page(client, firm_url)
    if firm_html:
        socials = parse_socials(firm_html)
        # Also check search page (sometimes has links not on firm page)
        search_socials = parse_socials(html)
        for k, v in search_socials.items():
            socials.setdefault(k, v)
        return socials, firm_url

    return parse_socials(html), firm_url


async def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Ensure columns exist
    for col in ("instagram", "vk", "telegram", "website"):
        try:
            cur.execute(f"ALTER TABLE venues ADD COLUMN {col} TEXT")
        except sqlite3.OperationalError:
            pass
    conn.commit()

    # ALL active venues missing any social link
    cur.execute("""
        SELECT id, name, address, maps_url, instagram, vk, telegram, website
        FROM venues
        WHERE is_active = 1
        ORDER BY id
    """)
    all_venues = [dict(v) for v in cur.fetchall()]
    # Filter to those missing at least one social field
    venues = [v for v in all_venues if not all([v["instagram"], v["vk"], v["telegram"], v["website"]])]

    total = len(venues)
    logger.info("Venues to check: %d / %d active", total, len(all_venues))

    enriched = 0
    counts = {"instagram": 0, "vk": 0, "telegram": 0, "website": 0}

    async with httpx.AsyncClient(timeout=20) as client:
        for i, v in enumerate(venues, 1):
            vid = v["id"]
            name = v["name"]
            maps_url = v["maps_url"] or ""
            logger.info("[%d/%d] %s", i, total, name)

            has_firm_id = bool(_FIRM_ID_RE.search(maps_url))

            socials = {}
            new_firm_url = None

            if has_firm_id:
                html, status = await fetch_page(client, maps_url)
                if html and status == 200:
                    socials = parse_socials(html)

            # Fallback to search if no firm_id, dead page, or no socials found
            if not socials:
                logger.info("  Searching 2GIS...")
                socials, new_firm_url = await search_and_parse(client, name, v["address"] or "")
                await asyncio.sleep(0.5)

            # Merge with existing (don't overwrite what's already there)
            for field in ("instagram", "vk", "telegram", "website"):
                if v[field]:
                    socials.pop(field, None)

            if not socials and not new_firm_url:
                logger.info("  Nothing new found")
                await asyncio.sleep(0.5)
                continue

            # Build update
            updates = []
            params = []
            for field in ("instagram", "vk", "telegram", "website"):
                if field in socials:
                    updates.append(f"{field} = ?")
                    params.append(socials[field])
                    counts[field] += 1

            # Fix maps_url if we found a proper firm link
            if new_firm_url and not has_firm_id:
                updates.append("maps_url = ?")
                params.append(new_firm_url)
                logger.info("  Fixed maps_url -> %s", new_firm_url)

            if updates:
                params.append(vid)
                cur.execute(f"UPDATE venues SET {', '.join(updates)} WHERE id = ?", params)
                enriched += 1
                logger.info("  Socials: %s", {k: v for k, v in socials.items()})

            if enriched % 10 == 0 and enriched > 0:
                conn.commit()

            await asyncio.sleep(0.5)

    conn.commit()

    # Stats
    cur.execute("SELECT COUNT(*) FROM venues WHERE is_active = 1")
    total_venues = cur.fetchone()[0]
    stats = {}
    for field in ("instagram", "vk", "telegram", "website"):
        cur.execute(f"SELECT COUNT(*) FROM venues WHERE {field} IS NOT NULL AND is_active = 1")
        stats[field] = cur.fetchone()[0]

    # Show final state
    cur.execute("SELECT name, instagram, vk, telegram, website FROM venues WHERE is_active = 1")
    logger.info("")
    logger.info("=== FINAL STATE ===")
    for r in cur.fetchall():
        r = dict(r)
        name = r.pop("name")
        filled = {k: v for k, v in r.items() if v}
        logger.info("  %s: %s", name, filled if filled else "(none)")

    conn.close()

    logger.info("")
    logger.info("=== SUMMARY ===")
    logger.info("Enriched: %d venues", enriched)
    logger.info("  Instagram: +%d (total %d/%d)", counts["instagram"], stats["instagram"], total_venues)
    logger.info("  VK:        +%d (total %d/%d)", counts["vk"], stats["vk"], total_venues)
    logger.info("  Telegram:  +%d (total %d/%d)", counts["telegram"], stats["telegram"], total_venues)
    logger.info("  Website:   +%d (total %d/%d)", counts["website"], stats["website"], total_venues)


if __name__ == "__main__":
    asyncio.run(main())
