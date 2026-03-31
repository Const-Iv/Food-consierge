"""
Parse menu photos from 2GIS using Claude Vision.

For venues that have photo menus (album price_list_image) instead of
structured price lists, this script:
1. Fetches menu photo URLs from 2GIS photo API
2. Downloads each photo
3. Sends to Claude Vision to extract dishes
4. Saves to FC SQLite dishes_json

Usage:
  python scripts/parse_photo_menus.py [--venue-id ID]

Env vars needed:
  CLAUDE_PROXY_BASE_URL  — Claude proxy endpoint
  CLAUDE_PROXY_API_KEY   — Claude proxy key
  CLAUDE_MODEL           — model to use (default: claude-haiku-4-5-20251001)
  DB_PATH                — FC SQLite path

How menu photos are found:
  GET https://api.photo.2gis.com/3.0/objects/{firm_id}/albums/price_list_image/media
  key=gYu1s9N1wP (intercepted from 2GIS browser session)

Updating this mapping:
  When new venues are added to FC DB, find their 2GIS firm_id from the
  venue's 2GIS URL (e.g. 2gis.ru/kirov/firm/70000001088289215) and add
  to VENUE_FIRM_IDS below. Then run this script to populate dishes_json.
  Re-run periodically to refresh stale menus (e.g. weekly cron).
"""
import asyncio
import base64
import json
import os
import sys
import urllib.request

import aiosqlite
import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# FC venue_id → 2GIS firm_id
# Source: parse_all_venues.js scan (2GIS photo API confirmed price_list_image album exists)
# Venues marked *also_has_prices* already have dishes from /tab/prices parser — photos saved but Vision skipped
VENUE_FIRM_IDS = {
    # === Already parsed (will be skipped by SKIP_IF_HAS_DISHES) ===
    2:   "70000001088289215",   # Мореско
    7:   "70000001085772219",   # Рёберная
    12:  "8163302605593109",    # Царское Село
    20:  "70000001094317939",   # Сулугуни (Карла Маркса)
    36:  "70000001039146396",   # Ниндзя Шеф
    39:  "8163302605586955",    # Агата
    100: "8163302605587588",    # Пивной дворик
    18:  "8163302605592639",    # СПК Восток
    22:  "70000001007490698",   # Большая столовая
    26:  "70000001020340896",   # Сели-Поели
    27:  "70000001040758674",   # Сели-Поели 2
    29:  "70000001082776253",   # Ёлки Green
    30:  "70000001100051917",   # Ёлки Green 2
    75:  "70000001026030804",   # Coffee Like
    # === New batch: 65 venues with price_list_image in 2GIS ===
    1:   "70000001102643508",   # Сказки
    3:   "70000001051454032",   # Aviator
    5:   "70000001039265199",   # Куркума
    6:   "70000001100883441",   # Mama Roma
    8:   "70000001079712589",   # Острова
    9:   "70000001077337893",   # taberna Mama Toma
    10:  "70000001030153012",   # Mama Roma
    11:  "70000001037822562",   # Чайхана 84/46
    15:  "8163302605673736",    # Грандъ Буфетъ
    16:  "70000001026030804",   # Шоколадница
    19:  "70000001090570534",   # Свои
    28:  "8163303606000764",    # Окрошка
    31:  "8163302605620475",    # Горячая ложка
    37:  "8163302605587588",    # Бочка
    40:  "70000001017179875",   # Сушилка
    41:  "8163302605591954",    # СПК Центр
    42:  "8163302605623892",    # Сушилка
    43:  "8163302605699712",    # Мануфактура
    47:  "8163303606070644",    # Вятич Спорт
    49:  "70000001038255307",   # Додо Пицца
    50:  "70000001026036978",   # Zажигалка
    52:  "70000001024628842",   # SOLO Центральный
    54:  "70000001061371086",   # Alibi
    56:  "70000001032095503",   # Дурум
    59:  "70000001046033906",   # Корона
    60:  "70000001111396816",   # Лаваш Зерно
    63:  "70000001032344638",   # GKebab
    65:  "70000001038697406",   # Шаулинь
    66:  "70000001034575703",   # Бургер Кинг
    67:  "70000001027306909",   # Дурум
    69:  "70000001104416390",   # Искра
    70:  "70000001030125724",   # Хлеб & Пицца для друзей
    72:  "70000001019410617",   # Зерно
    76:  "70000001027164405",   # Буфет в обед
    77:  "70000001076559923",   # Тартин
    78:  "70000001058988985",   # Simply Coffee
    79:  "70000001109824489",   # Здрасте
    80:  "70000001065498561",   # Лампа Грина
    84:  "70000001095657145",   # Сладогория
    85:  "70000001105975392",   # Фреска
    89:  "70000001063522777",   # ВкусноБлин!
    90:  "70000001059814596",   # Вареничная
    91:  "8163302605587570",    # Блин'ОК
    92:  "8163302605592525",    # Глобус 60-е
    93:  "70000001034629485",   # Блин Да Мёд
    94:  "70000001068769552",   # О, чебурек!
    98:  "70000001046222472",   # Сулугуни
    99:  "70000001027621967",   # Сулугуни
    103: "70000001069415972",   # Чико
    106: "8163302605677640",    # Трактиръ Колесо
    108: "70000001006739141",   # Сакварели
    112: "70000001055399187",   # Мадлиани Хинкали и вино
    114: "70000001044813069",   # Мангал
    116: "70000001043988868",   # Трифон
    120: "70000001039323576",   # Сыто-Пряно
    122: "70000001068094788",   # Азия
    124: "70000001037076782",   # Суши мастер
    126: "70000001041805975",   # CubbyBar
    132: "70000001031069139",   # Дача
    134: "70000001042184232",   # Хлебное Ухо
    136: "70000001039022533",   # Хлебное Ухо
    138: "70000001048008894",   # Хлебное Ухо
    164: "70000001057637527",   # Бомарше
    170: "70000001112087835",   # Брокколи
    172: "70000001021128849",   # Govinda's
}

# Venues already parsed via /tab/prices (skip to avoid overwriting):
SKIP_IF_HAS_DISHES = True

PHOTO_API_KEY = "gYu1s9N1wP"  # Intercepted from 2GIS browser session
MAX_PHOTOS_PER_VENUE = 20      # Process all available menu pages

CLAUDE_URL = os.environ.get("CLAUDE_PROXY_BASE_URL", "https://console.kubn8n.store/api/v1/claude")
CLAUDE_KEY = os.environ.get("CLAUDE_PROXY_API_KEY", "")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-4-5-20251001")
DB_PATH = os.environ.get("DB_PATH", "food_concierge.db")


def get_menu_photo_urls(firm_id: str) -> list[str]:
    """Fetch menu photo URLs from 2GIS price_list_image album."""
    url = (
        f"https://api.photo.2gis.com/3.0/objects/{firm_id}"
        f"/albums/price_list_image/media?key={PHOTO_API_KEY}"
        f"&page_size=50&locale=ru_RU"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())
    except Exception as e:
        print(f"    Photo API error: {e}")
        return []

    urls = []
    for item in data.get("items", []):
        if item.get("media_type") == "photo":
            photo_url = item.get("photo", {}).get("url")
            if photo_url:
                urls.append(photo_url)
    return urls


def download_image_b64(url: str) -> str | None:
    """Download image and return as base64 string."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return base64.standard_b64encode(r.read()).decode()
    except Exception as e:
        print(f"    Download error: {e}")
        return None


async def extract_dishes_from_photo(
    http_client: httpx.AsyncClient,
    img_b64: str,
    venue_name: str,
) -> tuple[list[dict], list[str]]:
    """Send menu photo via /chat-vision endpoint.

    Returns:
        (dishes, page_tags) — dishes list and list of section names visible on this page.
        page_tags are used to route guests to the right page (e.g. "Бургеры" → page with burgers).
    """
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
        "Если видны граммы/вес — запиши в weight_g числом (только цифра, без единиц). Иначе null.\n"
        "Если видна таблица КБЖУ — заполни kcal, protein_g, fat_g, carbs_g. Иначе null.\n"
        "Если цен несколько (размер/порция) — возьми максимальную. "
        "Если цена не видна — не включай позицию в items. "
        "Верни ТОЛЬКО JSON объект, без пояснений."
    )

    # Use fresh connection each time (proxy drops keep-alive after large requests)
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
                        "max_tokens": 4000,
                    },
                )
            if resp.status_code in (500, 502, 503, 429):
                wait = 30 * (attempt + 1)
                print(f"    Retry {attempt+1}/5 (HTTP {resp.status_code}, wait {wait}s)")
                await asyncio.sleep(wait)
                continue
            resp.raise_for_status()
            break
        except (httpx.ReadError, httpx.RemoteProtocolError, httpx.ReadTimeout) as e:
            if attempt < 4:
                wait = 10 * (attempt + 1)
                print(f"    Retry {attempt+1}/5 ({type(e).__name__}, wait {wait}s)")
                await asyncio.sleep(wait)
            else:
                raise
    data = resp.json()
    text = data.get("content", "").strip()

    if not text:
        print("    No text in response")
        return [], []
    # Strip markdown code fences if present
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    try:
        result = json.loads(text)
        items = result.get("items", [])
        page_tags = result.get("page_tags", [])
        dishes = [i for i in items if isinstance(i, dict) and i.get("name") and i.get("price")]
        return dishes, page_tags
    except json.JSONDecodeError:
        print(f"    JSON parse error: {text[:100]}")
        return [], []


async def update_venue_dishes(
    venue_id: int,
    dishes: list[dict] | None,
    photo_entries: list[dict],
) -> None:
    """Update venue in DB. If dishes is None, keep existing dishes_json unchanged."""
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        await db.execute("PRAGMA busy_timeout = 10000")
        # Add menu_photos_json column if not exists yet (migration)
        try:
            await db.execute("ALTER TABLE venues ADD COLUMN menu_photos_json TEXT")
        except Exception:
            pass
        if dishes is not None:
            await db.execute(
                "UPDATE venues SET dishes_json=?, menu_photos_json=? WHERE id=?",
                (
                    json.dumps(dishes, ensure_ascii=False),
                    json.dumps(photo_entries, ensure_ascii=False),
                    venue_id,
                ),
            )
        else:
            # Only update photo entries, keep existing dishes
            await db.execute(
                "UPDATE venues SET menu_photos_json=? WHERE id=?",
                (json.dumps(photo_entries, ensure_ascii=False), venue_id),
            )
        await db.commit()


async def main(target_id: int | None = None, batch_ids: list[int] | None = None) -> None:
    client = httpx.AsyncClient(timeout=120)

    # Load existing dishes if skip flag is set
    existing: dict[int, bool] = {}
    if SKIP_IF_HAS_DISHES:
        async with aiosqlite.connect(DB_PATH, timeout=30) as db:
            rows = await db.execute_fetchall(
                "SELECT id, dishes_json FROM venues"
            )
            for row in rows:
                vid, dj = row[0], row[1]
                if dj and dj != "[]":
                    try:
                        existing[vid] = len(json.loads(dj)) > 0
                    except Exception:
                        pass

    to_process = list(VENUE_FIRM_IDS.items())
    if target_id is not None:
        to_process = [(target_id, VENUE_FIRM_IDS[target_id])]
    elif batch_ids is not None:
        to_process = [(vid, VENUE_FIRM_IDS[vid]) for vid in batch_ids if vid in VENUE_FIRM_IDS]

    stats = {"success": 0, "skipped": 0, "no_photos": 0, "error": 0}

    for venue_id, firm_id in to_process:
        # Get venue name
        async with aiosqlite.connect(DB_PATH, timeout=30) as db:
            row = await (await db.execute(
                "SELECT name FROM venues WHERE id=?", (venue_id,)
            )).fetchone()
        if not row:
            print(f"[{venue_id}] Not found in DB, skip")
            continue
        name = row[0]

        if SKIP_IF_HAS_DISHES and existing.get(venue_id):
            print(f"[{venue_id}] {name}: already has dishes, skip")
            stats["skipped"] += 1
            continue

        print(f"\n[{venue_id}] {name} (firm={firm_id})")
        photo_urls = get_menu_photo_urls(firm_id)
        if not photo_urls:
            print(f"  No menu photos found")
            stats["no_photos"] += 1
            continue

        print(f"  Found {len(photo_urls)} menu photos, processing up to {MAX_PHOTOS_PER_VENUE}")
        all_dishes: list[dict] = []
        seen_names: set[str] = set()
        # Each entry: {url, tags} — tags = section names visible on this page
        photo_entries: list[dict] = []

        has_existing_dishes = existing.get(venue_id, False)

        for i, url in enumerate(photo_urls[:MAX_PHOTOS_PER_VENUE]):
            print(f"  Photo {i+1}/{min(len(photo_urls), MAX_PHOTOS_PER_VENUE)}: {url.split('/')[-1]}")

            # If venue already has dishes from /tab/prices, skip Vision but still tag photo URLs
            if has_existing_dishes:
                photo_entries.append({"url": url, "tags": []})
                continue

            img_b64 = download_image_b64(url)
            if not img_b64:
                photo_entries.append({"url": url, "tags": []})
                continue
            try:
                dishes, page_tags = await extract_dishes_from_photo(client, img_b64, name)
                new = [d for d in dishes if d["name"] not in seen_names]
                seen_names.update(d["name"] for d in new)
                all_dishes.extend(new)
                photo_entries.append({"url": url, "tags": page_tags})
                print(f"    → {len(dishes)} items ({len(new)} new), tags: {page_tags}")
            except httpx.HTTPStatusError as e:
                print(f"    HTTP {e.response.status_code}: {e.response.text[:200]}")
                photo_entries.append({"url": url, "tags": []})
            except Exception as e:
                print(f"    Claude error [{type(e).__name__}]: {e}")
                photo_entries.append({"url": url, "tags": []})
                stats["error"] += 1

            await asyncio.sleep(1)  # rate limit

        # Save photo entries always; dishes only if newly extracted
        await update_venue_dishes(venue_id, all_dishes if all_dishes else None, photo_entries)
        if has_existing_dishes:
            print(f"  Already has dishes — saved {len(photo_entries)} photo pages (URLs only)")
            stats["success"] += 1
        elif all_dishes:
            print(f"  Saved {len(all_dishes)} dishes + {len(photo_entries)} photo pages")
            stats["success"] += 1
        else:
            print(f"  No dishes extracted, but {len(photo_entries)} photo pages stored for manual review")
            stats["error"] += 1

    print("\n=== ИТОГ ===")
    print(f"Успешно: {stats['success']}")
    print(f"Пропущено (уже есть): {stats['skipped']}")
    print(f"Нет фото: {stats['no_photos']}")
    print(f"Ошибки: {stats['error']}")


if __name__ == "__main__":
    target = None
    batch_ids = None
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--venue-id" and i + 1 < len(args):
            target = int(args[i + 1])
            i += 2
        elif args[i] == "--ids" and i + 1 < len(args):
            batch_ids = [int(x) for x in args[i + 1].split(",")]
            i += 2
        else:
            i += 1
    asyncio.run(main(target, batch_ids))
