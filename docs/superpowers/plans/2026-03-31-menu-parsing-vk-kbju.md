# Menu Parsing: VK Source + КБЖУ Extraction

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend 2GIS photo menu Vision prompt to extract weight/КБЖУ, and add VK group photos as fallback menu source for venues without structured menu data.

**Architecture:** Two independent changes — (1) widen the Vision prompt schema in the existing `parse_photo_menus.py`, (2) new standalone script `parse_vk_menus.py` that reads venues with `vk IS NOT NULL AND dishes_json empty`, calls VK API to find menu albums/wall posts, downloads photos, and runs them through the same Claude Vision endpoint.

**Tech Stack:** Python 3.11, httpx, aiosqlite, VK API v5.199, Claude Vision proxy (`/chat-vision`), existing `CLAUDE_PROXY_*` env vars.

---

## File Map

| File | Action | Responsibility |
|------|--------|---------------|
| `scripts/parse_photo_menus.py` | Modify | Widen `extract_dishes_from_photo` prompt to include weight_g + КБЖУ |
| `scripts/parse_vk_menus.py` | Create | New script: VK album + wall → Vision → dishes_json |
| `tests/test_parse_vk_menus.py` | Create | Unit tests for pure functions in new script |

---

## Task 1: Extend Vision prompt in `parse_photo_menus.py`

**Files:**
- Modify: `food-concierge/scripts/parse_photo_menus.py:187-198`

- [ ] **Step 1: Replace the prompt string inside `extract_dishes_from_photo`**

Find the current prompt block (lines ~187-198) and replace:

```python
    prompt = (
        f"Это фото страницы меню ресторана «{venue_name}». "
        "Верни JSON объект с двумя полями:\n"
        '1. "items" — массив позиций: '
        '[{"name": "название", "price": цена_числом, "category": "категория", '
        '"weight_g": граммы_числом_или_null, "kcal": ккал_числом_или_null, '
        '"protein_g": белки_г_или_null, "fat_g": жиры_г_или_null, '
        '"carbs_g": углеводы_г_или_null, "tags": [], "allergens": []}]\n'
        '2. "page_tags" — массив строк: названия разделов/категорий видимых на этой странице '
        '(например ["Горячие блюда", "Бургеры", "Паста"]). '
        "Используй конкретные названия блюдовых разделов, не общие слова.\n"
        "Если видны граммы/вес — запиши в weight_g числом (только цифра, без единиц). "
        "Если видна таблица КБЖУ — заполни kcal, protein_g, fat_g, carbs_g. Иначе null.\n"
        "Если цен несколько (размер/порция) — возьми максимальную. "
        "Если цена не видна — не включай позицию в items. "
        "Верни ТОЛЬКО JSON объект, без пояснений."
    )
```

- [ ] **Step 2: Run script in dry-run mode to verify prompt compiles**

```bash
cd food-concierge
python -c "from scripts.parse_photo_menus import extract_dishes_from_photo; print('OK')"
```

Expected: `OK` (no import errors)

- [ ] **Step 3: Commit**

```bash
git add food-concierge/scripts/parse_photo_menus.py
git commit -m "feat: extend Vision prompt with weight_g and КБЖУ fields"
```

---

## Task 2: Create `parse_vk_menus.py` — core functions + tests

**Files:**
- Create: `food-concierge/scripts/parse_vk_menus.py`
- Create: `food-concierge/tests/test_parse_vk_menus.py`

- [ ] **Step 1: Write failing tests for pure functions**

Create `food-concierge/tests/test_parse_vk_menus.py`:

```python
"""Tests for pure helper functions in parse_vk_menus."""
import pytest


def test_extract_screen_name_plain():
    from scripts.parse_vk_menus import extract_screen_name
    assert extract_screen_name("https://vk.com/myrestaurant") == "myrestaurant"


def test_extract_screen_name_trailing_slash():
    from scripts.parse_vk_menus import extract_screen_name
    assert extract_screen_name("https://vk.com/myrestaurant/") == "myrestaurant"


def test_extract_screen_name_invalid():
    from scripts.parse_vk_menus import extract_screen_name
    assert extract_screen_name("https://instagram.com/foo") is None


def test_is_menu_album_match():
    from scripts.parse_vk_menus import is_menu_album
    assert is_menu_album("Меню 2024") is True
    assert is_menu_album("Наше меню") is True
    assert is_menu_album("ПРАЙС") is True
    assert is_menu_album("Цены на блюда") is True
    assert is_menu_album("Фотографии заведения") is False
    assert is_menu_album("Команда") is False


def test_pick_photo_url_prefers_z():
    from scripts.parse_vk_menus import pick_photo_url
    sizes = [
        {"type": "s", "url": "http://s.jpg", "width": 75},
        {"type": "z", "url": "http://z.jpg", "width": 2560},
        {"type": "y", "url": "http://y.jpg", "width": 807},
    ]
    assert pick_photo_url(sizes) == "http://z.jpg"


def test_pick_photo_url_falls_back_to_y():
    from scripts.parse_vk_menus import pick_photo_url
    sizes = [
        {"type": "s", "url": "http://s.jpg", "width": 75},
        {"type": "y", "url": "http://y.jpg", "width": 807},
    ]
    assert pick_photo_url(sizes) == "http://y.jpg"


def test_pick_photo_url_fallback_largest():
    from scripts.parse_vk_menus import pick_photo_url
    sizes = [
        {"type": "m", "url": "http://m.jpg", "width": 130},
        {"type": "x", "url": "http://x.jpg", "width": 604},
    ]
    assert pick_photo_url(sizes) == "http://x.jpg"


def test_dedup_dishes_by_name():
    from scripts.parse_vk_menus import dedup_dishes
    dishes = [
        {"name": "Борщ", "price": 250},
        {"name": "Пицца Маргарита", "price": 400},
        {"name": "Борщ", "price": 260},   # duplicate — keep first
    ]
    result = dedup_dishes(dishes)
    assert len(result) == 2
    assert result[0]["name"] == "Борщ"
    assert result[0]["price"] == 250


def test_dedup_dishes_empty():
    from scripts.parse_vk_menus import dedup_dishes
    assert dedup_dishes([]) == []
```

- [ ] **Step 2: Run tests — expect ImportError (script doesn't exist yet)**

```bash
cd food-concierge
pytest tests/test_parse_vk_menus.py -v 2>&1 | head -20
```

Expected: `ModuleNotFoundError` or `ImportError` for `scripts.parse_vk_menus`

- [ ] **Step 3: Create `scripts/parse_vk_menus.py` with pure helper functions**

```python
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
import asyncio
import base64
import json
import os
import re
import sys
import urllib.request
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
DB_PATH = os.environ.get("DB_PATH", "food_concierge.db")

SKIP_IF_HAS_DISHES = True
MAX_ALBUM_PHOTOS = 20   # max photos to process per album
MAX_WALL_PHOTOS = 20    # max photo attachments to process from wall
MIN_DISHES_FROM_ALBUMS = 3  # if albums yield fewer — also try wall

_VK_SCREEN_NAME_RE = re.compile(r'vk\.com/([a-zA-Z0-9_.]+?)/?$')
_MENU_ALBUM_RE = re.compile(r'меню|прайс|цены|блюда|food|price', re.IGNORECASE)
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
    Prefers type 'z' (2560px), then 'y' (807px), then largest by width.
    """
    by_type = {s["type"]: s["url"] for s in sizes if s.get("url")}
    if "z" in by_type:
        return by_type["z"]
    if "y" in by_type:
        return by_type["y"]
    # Fallback: pick by max width
    best = max(sizes, key=lambda s: s.get("width", 0), default=None)
    return best["url"] if best and best.get("url") else None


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
```

- [ ] **Step 4: Run tests — helpers should pass**

```bash
cd food-concierge
pytest tests/test_parse_vk_menus.py -v
```

Expected: all 8 tests PASS

- [ ] **Step 5: Commit**

```bash
git add food-concierge/scripts/parse_vk_menus.py food-concierge/tests/test_parse_vk_menus.py
git commit -m "feat: parse_vk_menus — helper functions with tests"
```

---

## Task 3: Add VK API calls + Vision extraction to `parse_vk_menus.py`

**Files:**
- Modify: `food-concierge/scripts/parse_vk_menus.py`

- [ ] **Step 1: Append VK API functions to the script**

Add after the helper functions at the end of `parse_vk_menus.py`:

```python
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
            url = pick_photo_url(att["photo"].get("sizes", []))
            if url:
                urls.append(url)
        if len(urls) >= MAX_WALL_PHOTOS:
            break

    return urls[:MAX_WALL_PHOTOS]


# ── Claude Vision ────────────────────────────────────────────────────────────

def download_image_b64(url: str) -> str | None:
    """Download image and return as base64 string."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return base64.standard_b64encode(r.read()).decode()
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
        "Если видны граммы/вес — запиши в weight_g числом. "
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
                        "model": CLAUDE_MODEL,
                        "max_tokens": 2000,
                    },
                )
            if resp.status_code in (500, 502, 503, 429):
                wait = 30 * (attempt + 1)
                print(f"  Retry {attempt+1}/5 (HTTP {resp.status_code}, wait {wait}s)")
                await asyncio.sleep(wait)
                continue
            resp.raise_for_status()
            break
        except (httpx.ReadError, httpx.RemoteProtocolError, httpx.ReadTimeout) as e:
            if attempt < 4:
                wait = 10 * (attempt + 1)
                print(f"  Retry {attempt+1}/5 ({type(e).__name__}, wait {wait}s)")
                await asyncio.sleep(wait)
            else:
                raise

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
```

- [ ] **Step 2: Append `process_venue` and `main` functions**

```python
# ── DB + orchestration ───────────────────────────────────────────────────────

async def process_venue(
    venue_id: int,
    venue_name: str,
    vk_url: str,
    dry_run: bool = False,
) -> bool:
    """Process one venue: find VK menu photos, extract dishes, save to DB.
    Returns True if dishes were found and saved.
    """
    screen_name = extract_screen_name(vk_url)
    if not screen_name:
        print(f"  [{venue_id}] {venue_name}: cannot parse screen_name from {vk_url}")
        return False

    print(f"\n[{venue_id}] {venue_name} (@{screen_name})")

    async with httpx.AsyncClient(timeout=20) as client:
        group_id = await resolve_group_id(client, screen_name)
        if not group_id:
            print(f"  Cannot resolve group_id for @{screen_name}")
            return False

        # Step A: albums
        album_urls = await get_menu_album_photos(client, group_id)
        print(f"  Albums: {len(album_urls)} menu photos")

        all_dishes: list[dict] = []
        for i, url in enumerate(album_urls):
            print(f"  Album photo {i+1}/{len(album_urls)}: {url.split('/')[-1]}")
            img_b64 = download_image_b64(url)
            if not img_b64:
                continue
            dishes = await extract_dishes_from_photo(venue_name, img_b64)
            print(f"    → {len(dishes)} items")
            all_dishes.extend(dishes)
            await asyncio.sleep(1)

        # Step B: wall posts (fallback if albums yielded too few dishes)
        if len(all_dishes) < MIN_DISHES_FROM_ALBUMS:
            wall_urls = await get_wall_photo_urls(client, group_id)
            print(f"  Wall: {len(wall_urls)} photo(s) to try")
            for i, url in enumerate(wall_urls):
                print(f"  Wall photo {i+1}/{len(wall_urls)}: {url.split('/')[-1]}")
                img_b64 = download_image_b64(url)
                if not img_b64:
                    continue
                dishes = await extract_dishes_from_photo(venue_name, img_b64)
                print(f"    → {len(dishes)} items")
                all_dishes.extend(dishes)
                await asyncio.sleep(1)

    all_dishes = dedup_dishes(all_dishes)
    print(f"  Total unique dishes: {len(all_dishes)}")

    if not all_dishes:
        return False

    if dry_run:
        print(f"  DRY RUN — not saving")
        return True

    now_iso = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        await db.execute("PRAGMA busy_timeout = 10000")
        await db.execute(
            "UPDATE venues SET dishes_json=?, menu_source_url=?, menu_updated_at=? WHERE id=?",
            (json.dumps(all_dishes, ensure_ascii=False), vk_url, now_iso, venue_id),
        )
        await db.commit()

    print(f"  Saved {len(all_dishes)} dishes")
    return True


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
                "SELECT id, name, vk FROM venues WHERE id=? AND vk IS NOT NULL",
                (target_id,),
            )
        elif SKIP_IF_HAS_DISHES:
            rows = await db.execute_fetchall(
                "SELECT id, name, vk FROM venues "
                "WHERE vk IS NOT NULL "
                "AND (dishes_json IS NULL OR dishes_json = '[]') "
                "AND is_active = 1 "
                "ORDER BY id"
            )
        else:
            rows = await db.execute_fetchall(
                "SELECT id, name, vk FROM venues WHERE vk IS NOT NULL AND is_active = 1 ORDER BY id"
            )

    print(f"Venues to process: {len(rows)}")
    stats = {"success": 0, "no_dishes": 0, "error": 0}

    for row in rows:
        try:
            ok = await process_venue(row[0], row[1], row[2], dry_run=dry_run)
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
```

- [ ] **Step 3: Run import check**

```bash
cd food-concierge
python -c "from scripts.parse_vk_menus import process_venue, main, extract_screen_name; print('OK')"
```

Expected: `OK`

- [ ] **Step 4: Run all tests**

```bash
cd food-concierge
pytest tests/test_parse_vk_menus.py -v
```

Expected: all 8 tests PASS

- [ ] **Step 5: Smoke test with dry-run on a known venue**

Find a venue with a VK URL in the DB:

```bash
cd food-concierge
python -c "
import sqlite3, json, os
db = os.environ.get('DB_PATH', 'food_concierge.db')
conn = sqlite3.connect(db)
rows = conn.execute('SELECT id, name, vk FROM venues WHERE vk IS NOT NULL LIMIT 3').fetchall()
for r in rows: print(r)
conn.close()
"
```

Then run on the first returned id:

```bash
cd food-concierge
python scripts/parse_vk_menus.py --venue-id <ID> --dry-run
```

Expected: script finds group_id, prints album/wall photo count and dish counts, ends with `DRY RUN — not saving`.

- [ ] **Step 6: Commit**

```bash
git add food-concierge/scripts/parse_vk_menus.py food-concierge/tests/test_parse_vk_menus.py
git commit -m "feat: parse_vk_menus — VK albums + wall posts → Claude Vision → dishes_json"
```

---

## Self-Review

**Spec coverage:**
- ✅ 2GIS Vision prompt extended with weight_g + КБЖУ — Task 1
- ✅ VK albums (filtered by title) — Task 3, `get_menu_album_photos`
- ✅ VK wall posts fallback — Task 3, `get_wall_photo_urls`
- ✅ Deduplication by name — `dedup_dishes`, tested in Task 2
- ✅ `SKIP_IF_HAS_DISHES` guard — `main()` query
- ✅ CLI: `--venue-id`, `--dry-run` — Task 3
- ✅ Rate limiting (0.35s between VK calls, 1s between Vision calls) — Task 3
- ✅ VK_ACCESS_TOKEN support — `_vk_params`

**Type consistency:**
- `extract_screen_name` → `str | None` — used in `process_venue` ✅
- `pick_photo_url(sizes: list[dict])` → `str | None` — used in both `get_menu_album_photos` and `get_wall_photo_urls` ✅
- `dedup_dishes(dishes: list[dict])` — used in `process_venue` ✅
- `is_menu_album(title: str)` — used in `get_menu_album_photos` ✅
