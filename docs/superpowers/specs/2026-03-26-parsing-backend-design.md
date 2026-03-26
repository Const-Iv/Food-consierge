# Food Concierge — Parsing Backend Design

**Date:** 2026-03-26
**Scope:** Фаза 1 — сбор данных о заведениях и меню для MVP-1
**City:** Киров, Кировская область
**Status:** Approved

---

## Контекст

Food Concierge — Telegram бот, который рекомендует рестораны через Claude Proxy (RAG подход).
Параллельная сессия уже реализовала: структуру бота, БД (SQLite), handlers скелет.

**Моя часть** — каскадный парсер, который наполняет таблицу `venues` данными из 2ГИС → Яндекс Еда → VK.

Репо: одно общее. БД: SQLite (`food_concierge.db`) через `aiosqlite`. PostgreSQL для MVP не нужна.

---

## Существующая БД-схема (из bot/db/models.py)

```sql
CREATE TABLE venues (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT,
    address     TEXT,
    lat         REAL,
    lon         REAL,
    cuisine     TEXT,
    avg_check   INTEGER,
    phone       TEXT,
    maps_url    TEXT,
    dishes_json TEXT,   -- JSON строка со списком блюд
    is_active   INTEGER DEFAULT 1
);
```

Парсер пишет именно в эту таблицу.

---

## Архитектура парсинга

### Место в репо

```
food-concierge/
├── bot/
│   ├── db/
│   │   ├── models.py         # (существует)
│   │   ├── queries.py        # (существует) + добавляем upsert_venue
│   │   └── database.py       # (существует)
│   └── services/
│       └── parser/           # НОВОЕ
│           ├── firecrawl.py  # Firecrawl API client
│           ├── sources/
│           │   ├── twogis.py     # 2ГИС парсер
│           │   ├── yandex.py     # Яндекс Еда fallback
│           │   └── vk.py         # VK API fallback
│           ├── extractor.py  # Claude → структурированный JSON
│           └── pipeline.py   # каскад + запись в venues
└── scripts/
    └── parse_venues.py       # CLI точка запуска парсера
```

### Инструменты

| Инструмент | Роль | Когда |
|------------|------|-------|
| Firecrawl API | Основной | 2ГИС, Яндекс Еда, сайты |
| Crawl4AI (MC сервер) | Fallback | Если Firecrawl не справился |
| VK API | Дополнительный | VK группы ресторанов |

---

## Каскадный pipeline

```
Input: "Киров" (город)
  ↓
[1] twogis.py — Firecrawl
    POST https://api.firecrawl.dev/v1/scrape
    url: https://2gis.ru/kirov/search/ресторан%20кафе
    → список заведений (paginate по страницам)
    → для каждого: url страницы → меню

  ↓ если dishes пустые:

[2] yandex.py — Firecrawl
    url: https://eda.yandex.ru/kirov
    поиск по name заведения
    → меню с ценами

  ↓ если dishes пустые:

[3] vk.py — VK API
    ссылка из links.vk (из 2ГИС)
    wall.get → посты с "меню", "прайс"
    → text extraction

  ↓ всегда:

[4] extractor.py — Claude claude-sonnet-4-6
    raw markdown → структурированный JSON
    confidence_score = (заполненных полей) / (всего полей)

  ↓

[5] pipeline.py → queries.upsert_venue() → SQLite
    дедупликация по (name + address)
    dishes_json = json.dumps(dishes_list)
```

---

## Схема данных парсера (промежуточный JSON)

```json
{
  "source": "2gis | yandex_food | vk",
  "parsed_at": "ISO datetime",
  "name": "string",
  "address": "string",
  "lat": "number | null",
  "lon": "number | null",
  "phone": "string | null",
  "maps_url": "string",
  "avg_check": "number | null",
  "cuisine": "string",
  "dishes": [
    {
      "category": "string",
      "name": "string",
      "description": "string | null",
      "price": "number",
      "weight": "string | null",
      "tags": ["string"]
    }
  ],
  "confidence_score": "number (0..1)"
}
```

`dishes` → `json.dumps()` → `venues.dishes_json`

---

## Изменения в queries.py

Добавить к существующим функциям:

```python
async def upsert_venue(
    name: str, address: str, lat: float, lon: float,
    cuisine: str, avg_check: int, phone: str,
    maps_url: str, dishes_json: str
) -> int:
    # INSERT OR REPLACE по (name, address)
    # Возвращает venue_id

async def get_venues_without_menu() -> list[dict]:
    # WHERE dishes_json IS NULL OR dishes_json = '[]'
    # Для повторного прогона fallback-парсинга

async def get_venue_count() -> int:
    # Для отчёта после прогона
```

---

## Firecrawl client (firecrawl.py)

```python
# POST https://api.firecrawl.dev/v1/scrape
# Headers: Authorization: Bearer {FIRECRAWL_API_KEY}
# Body:
{
  "url": "...",
  "formats": ["markdown"],
  "actions": [...]  # опционально: клики для открытия меню
}
```

API key из env: `FIRECRAWL_API_KEY`

Если Firecrawl вернул ошибку или пустой markdown → fallback на Crawl4AI (POST `{CRAWL4AI_URL}/crawl`).

---

## Claude extraction (extractor.py)

Промпт Константина + доп. поля:

```
Extract structured restaurant data from the page.
Return ONLY valid JSON. Do not add explanations.
Rules:
- Use only information explicitly present on the page
- If data is missing — return null
[schema выше]
```

Модель: `claude-sonnet-4-6` через MC proxy (`CLAUDE_PROXY_BASE_URL`).

---

## Config (добавить в config.py)

```python
FIRECRAWL_API_KEY = os.environ["FIRECRAWL_API_KEY"]
CRAWL4AI_URL = os.environ.get("CRAWL4AI_URL", "http://localhost:11235")
```

---

## CLI запуск (scripts/parse_venues.py)

```bash
python scripts/parse_venues.py --city kirov --limit 500
```

Логирует прогресс: сколько заведений найдено, сколько с меню, сколько без.

---

## Критерии готовности (из PRD Launch Readiness)

- 300–500 заведений в Кирове в таблице venues
- 70%+ с непустым dishes_json
- 85%+ с maps_url (2ГИС или Яндекс)
- 90%+ с phone

---

## Порядок реализации

1. Добавить `upsert_venue`, `get_venues_without_menu` в queries.py
2. Написать `firecrawl.py` — базовый HTTP клиент
3. Написать `twogis.py` — поиск + парсинг заведений Кирова
4. Написать `extractor.py` — Claude extraction
5. Написать `pipeline.py` — склейка, дедупликация, запись
6. Написать `yandex.py` — fallback
7. Написать `vk.py` — fallback
8. Написать `scripts/parse_venues.py` — CLI точка входа
9. Прогон по Кирову → 300–500 заведений
