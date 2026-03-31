#!/usr/bin/env python3
"""
Enrich venues with Instagram and website by querying VK group info.
Uses VK public API (no token needed for public groups).
Falls back to Firecrawl scraping of VK page if API misses data.
"""
import asyncio
import logging
import os
import re
import sqlite3
from urllib.parse import urlparse

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("enrich_socials_vk")

DB = os.environ.get("DB_PATH", "food_concierge.db")
FIRECRAWL_API_KEY = os.environ.get("FIRECRAWL_API_KEY", "")
FIRECRAWL_BASE_URL = "https://api.firecrawl.dev/v1"
VK_API_VERSION = "5.199"
VK_TOKEN = os.environ.get("VK_ACCESS_TOKEN", "")

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

_VK_SCREEN_NAME_RE = re.compile(r'vk\.com/([a-zA-Z0-9_.]+)$')
_INSTAGRAM_RE = re.compile(r'(?:instagram\.com/|@)([a-zA-Z0-9_.]{2,30})')
_WEBSITE_SKIP = {
    "vk.com", "instagram.com", "t.me", "telegram.me", "facebook.com",
    "youtube.com", "youtu.be", "twitter.com", "x.com", "ok.ru",
    "tiktok.com", "whatsapp.com", "2gis.ru", "yandex.ru", "google.com",
    "tripadvisor.com", "tripadvisor.ru", "zoon.ru", "flamp.ru",
}


def _clean_website(url: str) -> str | None:
    if not url:
        return None
    url = url.strip()
    if not url.startswith("http"):
        url = "https://" + url
    try:
        parsed = urlparse(url)
        domain = parsed.netloc.lower().lstrip("www.")
        for skip in _WEBSITE_SKIP:
            if domain == skip or domain.endswith("." + skip):
                return None
        if not domain or "." not in domain:
            return None
        return url
    except Exception:
        return None


def _extract_instagram_from_text(text: str) -> str | None:
    """Find Instagram handle in description/links text."""
    # Explicit URL
    m = re.search(r'https?://(?:www\.)?instagram\.com/([a-zA-Z0-9_.]{2,30})/?', text)
    if m:
        handle = m.group(1)
        if handle.lower() not in ("p", "reel", "stories", "explore"):
            return f"https://instagram.com/{handle}"
    # @handle pattern near "instagram" keyword
    m = re.search(r'instagram[:\s@]*@?([a-zA-Z0-9_.]{2,30})', text, re.IGNORECASE)
    if m:
        handle = m.group(1).strip("@")
        if len(handle) >= 2:
            return f"https://instagram.com/{handle}"
    return None


# ── VK Public API ──────────────────────────────────────────────

async def vk_group_info(client: httpx.AsyncClient, screen_name: str) -> dict:
    """Get VK group info via API (requires token) or HTML scrape fallback."""
    # Method A: VK API with token
    if VK_TOKEN:
        params = {
            "group_id": screen_name,
            "fields": "description,site,links,contacts",
            "v": VK_API_VERSION,
            "access_token": VK_TOKEN,
        }
        try:
            resp = await client.get("https://api.vk.com/method/groups.getById",
                                    params=params, timeout=10)
            data = resp.json()
            if "error" not in data:
                groups = data.get("response", {}).get("groups", [])
                if groups:
                    return groups[0]
        except Exception as e:
            logger.debug("VK API error for %s: %s", screen_name, e)

    # Method B: parse public VK HTML page (no token needed)
    return await vk_group_from_html(client, screen_name)


async def vk_group_from_html(client: httpx.AsyncClient, screen_name: str) -> dict:
    """Extract group site/description from VK public HTML page."""
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        resp = await client.get(f"https://vk.com/{screen_name}",
                                headers=headers, timeout=15, follow_redirects=True)
        if resp.status_code != 200:
            return {}
        html = resp.text

        result = {}

        # site field embedded as JSON in page
        site_m = re.search(r'"site":"([^"]{4,200})"', html)
        if site_m:
            raw = site_m.group(1).replace("\\/", "/").strip()
            result["site"] = raw

        # description
        desc_m = re.search(r'"description":"([^"]{5,1000})"', html)
        if desc_m:
            result["description"] = desc_m.group(1).replace("\\n", "\n")

        return result
    except Exception as e:
        logger.debug("VK HTML parse error for %s: %s", screen_name, e)
        return {}


async def scrape_vk_page(client: httpx.AsyncClient, vk_url: str) -> str | None:
    """Scrape VK group page via Firecrawl."""
    if not FIRECRAWL_API_KEY:
        return None
    try:
        resp = await client.post(
            f"{FIRECRAWL_BASE_URL}/scrape",
            headers={"Authorization": f"Bearer {FIRECRAWL_API_KEY}",
                     "Content-Type": "application/json"},
            json={"url": vk_url, "formats": ["markdown"]},
            timeout=45,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        if not data.get("success"):
            return None
        return data.get("data", {}).get("markdown")
    except Exception as e:
        logger.debug("Firecrawl error: %s", e)
        return None


def parse_from_vk_markdown(md: str) -> dict:
    """Extract instagram and website from Firecrawl VK page markdown."""
    result = {}
    ig = _extract_instagram_from_text(md)
    if ig:
        result["instagram"] = ig
    # Website: look for explicit site link that's not social
    m = re.search(r'https?://(?!(?:.*\.)?(?:vk\.com|instagram\.com|t\.me|telegram|facebook|youtube|twitter|ok\.ru|tiktok|2gis|yandex|google))[a-zA-Z0-9][-a-zA-Z0-9.]*\.[a-z]{2,}[^\s\)\"\']*', md)
    if m:
        url = _clean_website(m.group(0).rstrip(".,;!?)"))
        if url:
            result["website"] = url
    return result


# ── Main ──────────────────────────────────────────────────────

async def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Venues with VK but missing instagram or website
    cur.execute("""
        SELECT id, name, vk, instagram, website
        FROM venues
        WHERE is_active = 1
          AND vk IS NOT NULL
          AND (instagram IS NULL OR website IS NULL)
        ORDER BY id
    """)
    venues = [dict(v) for v in cur.fetchall()]
    total = len(venues)
    logger.info("Venues with VK to enrich: %d", total)

    enriched = 0
    counts = {"instagram": 0, "website": 0}
    api_hits = 0
    scrape_hits = 0

    async with httpx.AsyncClient(timeout=15) as client:
        for i, v in enumerate(venues, 1):
            vk_url = v["vk"]
            name = v["name"]
            logger.info("[%d/%d] %s — %s", i, total, name, vk_url)

            m = _VK_SCREEN_NAME_RE.search(vk_url)
            if not m:
                logger.warning("  Can't extract screen_name from %s", vk_url)
                continue
            screen_name = m.group(1)

            found = {}

            # Method 1: VK API
            group = await vk_group_info(client, screen_name)
            if group:
                api_hits += 1

                # Website
                site = group.get("site", "").strip()
                if site and not v["website"]:
                    cleaned = _clean_website(site)
                    if cleaned:
                        found["website"] = cleaned

                # Instagram from description
                desc = group.get("description", "")
                if desc and not v["instagram"]:
                    ig = _extract_instagram_from_text(desc)
                    if ig:
                        found["instagram"] = ig

                # Instagram from links array
                if not found.get("instagram") and not v["instagram"]:
                    for link in group.get("links", []):
                        url = link.get("url", "")
                        title = link.get("title", "")
                        desc_link = link.get("desc", "")
                        if "instagram" in url.lower():
                            ig_m = re.search(r'instagram\.com/([a-zA-Z0-9_.]+)', url)
                            if ig_m:
                                found["instagram"] = f"https://instagram.com/{ig_m.group(1)}"
                                break
                        if "instagram" in title.lower() or "instagram" in desc_link.lower():
                            ig = _extract_instagram_from_text(url or desc_link)
                            if ig:
                                found["instagram"] = ig
                                break

            # Method 2: Firecrawl scrape if still missing
            still_missing = (not found.get("instagram") and not v["instagram"]) or \
                            (not found.get("website") and not v["website"])
            if still_missing and FIRECRAWL_API_KEY:
                md = await scrape_vk_page(client, vk_url)
                if md:
                    scraped = parse_from_vk_markdown(md)
                    if scraped.get("instagram") and not found.get("instagram") and not v["instagram"]:
                        found["instagram"] = scraped["instagram"]
                    if scraped.get("website") and not found.get("website") and not v["website"]:
                        found["website"] = scraped["website"]
                    if scraped:
                        scrape_hits += 1
                await asyncio.sleep(0.5)

            if not found:
                logger.info("  Nothing found")
                await asyncio.sleep(0.2)
                continue

            # Update DB
            updates = []
            params = []
            for field in ("instagram", "website"):
                if field in found:
                    updates.append(f"{field} = ?")
                    params.append(found[field])
                    counts[field] += 1

            if updates:
                params.append(v["id"])
                cur.execute(f"UPDATE venues SET {', '.join(updates)} WHERE id = ?", params)
                enriched += 1
                logger.info("  Found: %s", found)

            if enriched % 20 == 0 and enriched > 0:
                conn.commit()

            await asyncio.sleep(0.2)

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
    logger.info("Enriched: %d venues (API hits: %d, Scrape hits: %d)", enriched, api_hits, scrape_hits)
    logger.info("  Instagram: +%d (total %d/%d)", counts["instagram"], has_ig, total_venues)
    logger.info("  Website:   +%d (total %d/%d)", counts["website"], has_web, total_venues)


if __name__ == "__main__":
    asyncio.run(main())
