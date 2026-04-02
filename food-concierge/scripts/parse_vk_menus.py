#!/usr/bin/env python3
"""
Parse menu photos from VK groups using Claude Vision.

For venues that have a VK group URL but no structured menu data,
this script:
1. Finds menu photo albums via VK API (title matches меню/прайс/цены)
2. Falls back to wall posts with photo attachments if albums yield < 3 dishes
3. Sends photos to Claude Vision to extract dishes (name, price, weight, КБЖУ)
4. Saves to venues.dishes_json

Usage:
  python scripts/parse_vk_menus.py [--venue-id ID] [--dry-run]

Env vars:
  VK_ACCESS_TOKEN    — VK service token (optional, increases rate limits)
  CLAUDE_PROXY_BASE_URL
  CLAUDE_PROXY_API_KEY
  CLAUDE_MODEL
  DB_PATH
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import sys
from datetime import datetime, timezone

import aiosqlite
import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

VK_TOKEN = os.environ.get("VK_ACCESS_TOKEN", "")
VK_API_VERSION = "5.199"
VK_API_BASE = "https://api.vk.com/method"

CLAUDE_URL = os.environ.get("CLAUDE_PROXY_BASE_URL", "https://console.kubn8n.store/api/v1/claude")
CLAUDE_KEY = os.environ.get("CLAUDE_PROXY_API_KEY", "")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-4-5-20251001")
# Vision model: Haiku is ~5x cheaper, uses OAuth in management console
# If OAuth expires → falls back to Sonnet via CLI. Override with CLAUDE_VISION_MODEL env var.
CLAUDE_VISION_MODEL = os.environ.get("CLAUDE_VISION_MODEL", "claude-haiku-4-5-20251001")
DB_PATH = os.environ.get("DB_PATH", "food_concierge.db")

SKIP_IF_HAS_DISHES = True
MAX_ALBUM_PHOTOS = 15
MAX_WALL_PHOTOS = 8
MIN_DISHES_FROM_ALBUMS = 3
MAX_CONSECUTIVE_EMPTY = 4  # Stop section early if this many photos in a row yield 0 dishes

_VK_SCREEN_NAME_RE = re.compile(r'vk\.com/([a-zA-Z0-9_.]+?)$')
_MENU_ALBUM_RE = re.compile(r'меню|прайс|цены|блюда|еда|food|price', re.IGNORECASE)
_MENU_WALL_RE = re.compile(r'меню|прайс|цены|блюда|новое меню|обновили меню', re.IGNORECASE)


def extract_screen_name(vk_url: str) -> str | None:
    """Extract screen_name from a VK group URL."""
    m = _VK_SCREEN_NAME_RE.search(vk_url.rstrip("/"))
    return m.group(1) if m else None


def is_menu_album(title: str) -> bool:
    """Return True if album title suggests it contains menu photos."""
    return bool(_MENU_ALBUM_RE.search(title))


def pick_photo_url(sizes: list[dict]) -> str | None:
    """Pick the best-quality photo URL from VK photo sizes list.
    Prefers s/v1/ URLs (no /impg/) — those work without VK session cookies.
    Falls back to impg URLs only if nothing else available.
    Within each group, picks type z > y > x > w, then largest by width.
    """
    valid = [s for s in sizes if s.get("url") and "type" in s]
    # Prefer URLs without /impg/ (newer CDN, no auth required)
    good = [s for s in valid if "/impg/" not in s["url"]]
    pool = good if good else valid
    by_type = {s["type"]: s["url"] for s in pool}
    for t in ("z", "y", "x", "w"):
        if t in by_type:
            return by_type[t]
    best = max(pool, key=lambda s: s.get("width", 0), default=None)
    return best["url"] if best else None


def dedup_dishes(dishes: list[dict]) -> list[dict]:
    """Remove duplicate dishes by name (case-insensitive, keep first occurrence)."""
    seen: set[str] = set()
    result = []
    for d in dishes:
        key = d.get("name", "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            result.append(d)
    return result


# ── VK API ──────────────────────────────────────────────────────────────────

def _vk_params(extra: dict) -> dict:
    params = {"v": VK_API_VERSION, **extra}
    if VK_TOKEN:
        params["access_token"] = VK_TOKEN
    return params


async def vk_get(client: httpx.AsyncClient, method: str, params: dict) -> dict:
    """Call VK API method. Returns response dict or {} on error."""
    try:
        resp = await client.get(
            f"{VK_API_BASE}/{method}",
            params=_vk_params(params),
            timeout=15,
        )
        data = resp.json()
        if "error" in data:
            print(f"  VK API error [{method}]: {data['error'].get('error_msg', data['error'])}")
            return {}
        return data.get("response", {})
    except Exception as e:
        print(f"  VK API exception [{method}]: {e}")
        return {}


async def resolve_group_id(client: httpx.AsyncClient, screen_name: str) -> int | None:
    """Resolve VK group screen_name to numeric group_id."""
    resp = await vk_get(client, "groups.getById", {"group_id": screen_name, "fields": "id"})
    await asyncio.sleep(0.35)
    groups = resp.get("groups", [])
    if not groups:
        return None
    return groups[0].get("id")


async def get_menu_album_photos(client: httpx.AsyncClient, group_id: int) -> list[str]:
    """Return photo URLs from albums whose title matches menu keywords."""
    resp = await vk_get(client, "photos.getAlbums", {
        "owner_id": -group_id,
        "need_system": 0,
    })
    await asyncio.sleep(0.35)
    albums = resp.get("items", [])
    menu_albums = [a for a in albums if is_menu_album(a.get("title", ""))]

    urls: list[str] = []
    for album in menu_albums:
        album_id = album["id"]
        photos_resp = await vk_get(client, "photos.get", {
            "owner_id": -group_id,
            "album_id": album_id,
            "photo_sizes": 1,
            "count": 200,
        })
        await asyncio.sleep(0.35)
        for photo in photos_resp.get("items", []):
            url = pick_photo_url(photo.get("sizes", []))
            if url:
                urls.append(url)
        if len(urls) >= MAX_ALBUM_PHOTOS:
            break

    return urls[:MAX_ALBUM_PHOTOS]


async def get_wall_photo_urls(client: httpx.AsyncClient, group_id: int) -> list[str]:
    """Return photo URLs from wall posts that look like menu announcements."""
    resp = await vk_get(client, "wall.get", {
        "owner_id": -group_id,
        "count": 100,
        "filter": "owner",
    })
    await asyncio.sleep(0.35)
    posts = resp.get("items", [])

    urls: list[str] = []
    for post in posts:
        text = post.get("text", "")
        attachments = post.get("attachments", [])
        photo_attachments = [a for a in attachments if a.get("type") == "photo"]
        if not photo_attachments:
            continue
        # Accept post if it mentions menu keywords OR has no text (photo-only)
        if text and not _MENU_WALL_RE.search(text):
            continue
        for att in photo_attachments:
            url = pick_photo_url((att.get("photo") or {}).get("sizes", []))
            if url:
                urls.append(url)
        if len(urls) >= MAX_WALL_PHOTOS:
            break

    return urls[:MAX_WALL_PHOTOS]


# ── Claude Vision ────────────────────────────────────────────────────────────

async def download_image_b64(client: httpx.AsyncClient, url: str) -> str | None:
    """Download image and return as base64 string."""
    try:
        resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        resp.raise_for_status()
        return base64.standard_b64encode(resp.content).decode()
    except Exception as e:
        print(f"  Download error: {e}")
        return None


async def extract_dishes_from_photo(venue_name: str, img_b64: str) -> list[dict]:
    """Send menu photo to Claude Vision, return list of dish dicts."""
    prompt = (
        f"Это фото страницы меню ресторана «{venue_name}». "
        "Верни JSON объект с двумя полями:\n"
        '1. "items" — массив позиций: '
        '[{"name": "название", "price": цена_числом, "category": "категория", '
        '"weight_g": граммы_числом_или_null, "kcal": ккал_числом_или_null, '
        '"protein_g": белки_г_или_null, "fat_g": жиры_г_или_null, '
        '"carbs_g": углеводы_г_или_null, "tags": [], "allergens": []}]\n'
        '2. "page_tags" — массив строк: названия разделов на этой странице.\n'
        "Если видны граммы/вес — запиши в weight_g числом (только цифра, без единиц). Иначе null.\n"
        "Если видна таблица КБЖУ — заполни kcal, protein_g, fat_g, carbs_g. Иначе null.\n"
        "Если цен несколько — возьми максимальную. "
        "Если цена не видна — не включай позицию. "
        "Верни ТОЛЬКО JSON объект, без пояснений."
    )

    for attempt in range(5):
        try:
            async with httpx.AsyncClient(timeout=360) as fresh:
                resp = await fresh.post(
                    f"{CLAUDE_URL}/chat-vision",
                    headers={"X-Claude-Key": CLAUDE_KEY},
                    json={
                        "prompt": prompt,
                        "images": [{"data": img_b64, "media_type": "image/jpeg"}],
                        "model": CLAUDE_VISION_MODEL,
                        "max_tokens": 4000,
                    },
                )
            if resp.status_code in (500, 502, 503, 429):
                wait = 30 * (attempt + 1)
                print(f"  Retry {attempt+1}/5 (HTTP {resp.status_code}, wait {wait}s)")
                await asyncio.sleep(wait)
                continue
            resp.raise_for_status()
            break
        except Exception as e:
            if attempt < 4:
                wait = 10 * (attempt + 1)
                print(f"  Retry {attempt+1}/5 ({type(e).__name__}: {e}, wait {wait}s)")
                await asyncio.sleep(wait)
            else:
                print(f"  Vision failed after 5 attempts ({type(e).__name__}: {e})")
                return []

    if resp.status_code not in range(200, 300):
        print(f"  All Vision retries exhausted (HTTP {resp.status_code}), skipping photo")
        return []

    data = resp.json()
    text = data.get("content", "").strip()
    if not text:
        return []
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    try:
        result = json.loads(text)
        items = result.get("items", [])
        return [i for i in items if isinstance(i, dict) and i.get("name") and i.get("price")]
    except json.JSONDecodeError:
        print(f"  JSON parse error: {text[:100]}")
        return []


# ── DB + orchestration ───────────────────────────────────────────────────────

async def get_pinned_photo_urls(client: httpx.AsyncClient, group_id: int) -> list[str]:
    """Return photo URLs from the pinned wall post (if it has photos)."""
    resp = await vk_get(client, "wall.get", {
        "owner_id": -group_id,
        "count": 1,
        "filter": "owner",
    })
    await asyncio.sleep(0.35)
    posts = resp.get("items", [])
    urls: list[str] = []
    for post in posts:
        if not post.get("marked_as_ads") and post.get("attachments"):
            for att in post["attachments"]:
                if att.get("type") == "photo":
                    url = pick_photo_url((att.get("photo") or {}).get("sizes", []))
                    if url:
                        urls.append(url)
    return urls


async def get_known_album_photos(client: httpx.AsyncClient, group_id: int, album_ids: list[str]) -> list[str]:
    """Fetch photos from specific album IDs (discovered by agent recon)."""
    urls: list[str] = []
    for album_id in album_ids:
        resp = await vk_get(client, "photos.get", {
            "owner_id": -group_id,
            "album_id": album_id,
            "photo_sizes": 1,
            "count": 200,
        })
        await asyncio.sleep(0.35)
        for photo in resp.get("items", []):
            url = pick_photo_url(photo.get("sizes", []))
            if url:
                urls.append(url)
        if len(urls) >= MAX_ALBUM_PHOTOS:
            break
    return urls[:MAX_ALBUM_PHOTOS]


async def process_venue(
    venue_id: int,
    venue_name: str,
    vk_url: str,
    tags_json: str | None = None,
    dry_run: bool = False,
) -> bool:
    """Process one venue: find VK menu photos, extract dishes, save to DB.
    Returns True if dishes were found and saved.
    """
    screen_name = extract_screen_name(vk_url)
    if not screen_name:
        print(f"  [{venue_id}] {venue_name}: cannot parse screen_name from {vk_url}")
        return False

    # Load pre-discovered album info from tags_json
    try:
        tags = json.loads(tags_json) if tags_json else {}
    except Exception:
        tags = {}
    known_album_ids = [a for a in [
        tags.get("vk_menu_album_id"),
        tags.get("vk_menu_album2_id"),
    ] if a]
    known_group_id: int | None = int(tags["vk_group_id"]) if tags.get("vk_group_id") else None

    print(f"\n[{venue_id}] {venue_name} (@{screen_name})"
          + (f" [known albums: {known_album_ids}]" if known_album_ids else ""))

    async with httpx.AsyncClient(timeout=20, verify=False) as client:
        group_id = known_group_id or await resolve_group_id(client, screen_name)
        if not group_id:
            print(f"  Cannot resolve group_id for @{screen_name}")
            return False

        all_dishes: list[dict] = []

        async def _scan_photos(label: str, urls: list[str]) -> list[dict]:
            """Process photo URLs, stop early if MAX_CONSECUTIVE_EMPTY blanks in a row."""
            found: list[dict] = []
            consecutive_empty = 0
            for i, url in enumerate(urls):
                print(f"  {label} {i+1}/{len(urls)}: {url.split('/')[-1][:60]}")
                img_b64 = await download_image_b64(client, url)
                if not img_b64:
                    consecutive_empty += 1
                else:
                    dishes = await extract_dishes_from_photo(venue_name, img_b64)
                    print(f"    → {len(dishes)} items")
                    found.extend(dishes)
                    if dishes:
                        consecutive_empty = 0
                    else:
                        consecutive_empty += 1
                await asyncio.sleep(1)
                if consecutive_empty >= MAX_CONSECUTIVE_EMPTY and i >= MAX_CONSECUTIVE_EMPTY - 1:
                    print(f"  Early stop: {consecutive_empty} photos in a row with 0 dishes")
                    break
            return found

        # Step 0: use pre-discovered album IDs (from agent recon)
        if known_album_ids:
            album_urls = await get_known_album_photos(client, group_id, known_album_ids)
            print(f"  Known album(s): {len(album_urls)} photos")
            all_dishes = await _scan_photos("Known album photo", album_urls)

            all_dishes = dedup_dishes(all_dishes)
            print(f"  Total unique dishes: {len(all_dishes)}")
            if all_dishes:
                if not dry_run:
                    await _save_dishes(venue_id, vk_url, all_dishes)
                    print(f"  Saved {len(all_dishes)} dishes")
                else:
                    print("  DRY RUN — not saving")
                return True
            # Fall through to normal flow if known album yielded nothing

        # Step A: albums (by title regex)
        album_urls = await get_menu_album_photos(client, group_id)
        print(f"  Albums: {len(album_urls)} menu photos")

        all_dishes: list[dict] = []
        all_dishes = await _scan_photos("Album photo", album_urls)

        # Step B: wall posts (fallback if albums yielded too few dishes)
        if len(all_dishes) < MIN_DISHES_FROM_ALBUMS:
            wall_urls = await get_wall_photo_urls(client, group_id)
            print(f"  Wall: {len(wall_urls)} photo(s) to try")
            wall_dishes = await _scan_photos("Wall photo", wall_urls)
            all_dishes.extend(wall_dishes)

    all_dishes = dedup_dishes(all_dishes)
    print(f"  Total unique dishes: {len(all_dishes)}")

    if not all_dishes:
        return False

    if dry_run:
        print(f"  DRY RUN — not saving")
        return True

    await _save_dishes(venue_id, vk_url, all_dishes)
    print(f"  Saved {len(all_dishes)} dishes")
    return True


async def _save_dishes(venue_id: int, vk_url: str, dishes: list[dict]) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        await db.execute("PRAGMA busy_timeout = 10000")
        try:
            await db.execute("ALTER TABLE venues ADD COLUMN menu_updated_at TEXT")
        except Exception:
            pass
        await db.execute(
            "UPDATE venues SET dishes_json=?, menu_source_url=?, menu_updated_at=? WHERE id=?",
            (json.dumps(dishes, ensure_ascii=False), vk_url, now_iso, venue_id),
        )
        await db.commit()


async def main() -> None:
    dry_run = "--dry-run" in sys.argv
    target_id: int | None = None
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--venue-id" and i + 1 < len(args):
            target_id = int(args[i + 1])
            i += 2
        else:
            i += 1

    if dry_run:
        print("DRY RUN — no DB writes")

    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA busy_timeout = 10000")

        if target_id is not None:
            rows = await db.execute_fetchall(
                "SELECT id, name, vk, tags_json FROM venues WHERE id=? AND vk IS NOT NULL",
                (target_id,),
            )
        elif SKIP_IF_HAS_DISHES:
            rows = await db.execute_fetchall(
                "SELECT id, name, vk, tags_json FROM venues "
                "WHERE vk IS NOT NULL "
                "AND (dishes_json IS NULL OR dishes_json = '[]') "
                "AND is_active = 1 "
                "ORDER BY id"
            )
        else:
            rows = await db.execute_fetchall(
                "SELECT id, name, vk, tags_json FROM venues WHERE vk IS NOT NULL AND is_active = 1 ORDER BY id"
            )

    print(f"Venues to process: {len(rows)}")
    stats = {"success": 0, "no_dishes": 0, "error": 0}

    for row in rows:
        try:
            ok = await process_venue(row[0], row[1], row[2], tags_json=row[3], dry_run=dry_run)
            if ok:
                stats["success"] += 1
            else:
                stats["no_dishes"] += 1
        except Exception as e:
            print(f"  ERROR [{row[0]}] {row[1]}: {e}")
            stats["error"] += 1

    print(f"\n=== ИТОГ ===")
    print(f"Успешно:    {stats['success']}")
    print(f"Нет блюд:   {stats['no_dishes']}")
    print(f"Ошибки:     {stats['error']}")


if __name__ == "__main__":
    asyncio.run(main())
