# Food Concierge Parser Backend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Каскадный парсер (2ГИС → Яндекс Еда → VK) который наполняет таблицу `venues` в SQLite данными о ресторанах Кирова с меню.

**Architecture:** Firecrawl scrapes web pages → Claude extracts structured JSON → aiosqlite writes to venues table. Cascade: if 2GIS has no menu → try Yandex Food → try VK group posts. All code lives in `bot/services/parser/`, CLI entry point in `scripts/parse_venues.py`.

**Tech Stack:** Python 3.11+, httpx (async HTTP), aiosqlite (DB), Claude via proxy (extraction), Firecrawl API (scraping), VK API (wall posts).

**Working directory for all commands:** `food-concierge/` inside the worktree.

---

## File Map

```
food-concierge/
├── config.py                              # MODIFY: add FIRECRAWL_API_KEY, CRAWL4AI_URL, VK_ACCESS_TOKEN
├── requirements.txt                       # MODIFY: add pytest-mock
├── bot/
│   ├── db/
│   │   └── queries.py                     # MODIFY: add upsert_venue, get_venues_without_menu, get_venue_count
│   └── services/
│       └── parser/
│           ├── __init__.py                # CREATE: empty
│           ├── firecrawl.py               # CREATE: Firecrawl API client (scrape url → markdown)
│           ├── extractor.py               # CREATE: Claude extraction (markdown → venue dict)
│           ├── pipeline.py                # CREATE: cascade logic + DB write
│           └── sources/
│               ├── __init__.py            # CREATE: empty
│               ├── twogis.py              # CREATE: 2GIS search + venue pages
│               ├── yandex.py              # CREATE: Yandex Food search + menu
│               └── vk.py                  # CREATE: VK API wall posts
├── scripts/
│   └── parse_venues.py                    # CREATE: CLI entry point
└── tests/
    ├── test_db_venue_queries.py            # CREATE: tests for new queries
    ├── test_firecrawl.py                  # CREATE: tests for Firecrawl client
    ├── test_extractor.py                  # CREATE: tests for Claude extractor
    ├── test_twogis.py                     # CREATE: tests for 2GIS parser
    ├── test_yandex.py                     # CREATE: tests for Yandex parser
    ├── test_vk.py                         # CREATE: tests for VK parser
    └── test_pipeline.py                   # CREATE: tests for pipeline
```

---

## Task 1: Add venue queries to DB

**Files:**
- Modify: `bot/db/queries.py`
- Create: `tests/test_db_venue_queries.py`

- [ ] **Step 1: Add pytest-mock to requirements.txt**

```
python-telegram-bot==20.7
anthropic==0.49.0
aiosqlite==0.20.0
httpx==0.27.0
pytest==8.1.0
pytest-asyncio==0.23.6
pytest-mock==3.14.0
```

- [ ] **Step 2: Install new dependency**

```bash
pip install pytest-mock==3.14.0
```

- [ ] **Step 3: Write failing tests**

Create `tests/test_db_venue_queries.py`:

```python
import pytest
import asyncio
import os
from bot.db.database import init_db
from bot.db.queries import upsert_venue, get_venues_without_menu, get_venue_count


@pytest.fixture
async def tmp_db(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setenv("DB_PATH", db_path)
    await init_db()
    return db_path


@pytest.mark.asyncio
async def test_upsert_venue_creates_new(tmp_db):
    venue_id = await upsert_venue(
        name="Тест Кафе",
        address="ул. Ленина, 1",
        lat=58.6,
        lon=49.6,
        cuisine="европейская",
        avg_check=800,
        phone="+7 (8332) 11-22-33",
        maps_url="https://2gis.ru/kirov/firm/123",
        dishes_json='[{"name": "Борщ", "price": 250}]',
    )
    assert isinstance(venue_id, int)
    assert venue_id > 0


@pytest.mark.asyncio
async def test_upsert_venue_updates_existing(tmp_db):
    await upsert_venue(
        name="Тест Кафе",
        address="ул. Ленина, 1",
        lat=58.6,
        lon=49.6,
        cuisine="европейская",
        avg_check=800,
        phone="+7 (8332) 11-22-33",
        maps_url="https://2gis.ru/kirov/firm/123",
        dishes_json="[]",
    )
    await upsert_venue(
        name="Тест Кафе",
        address="ул. Ленина, 1",
        lat=58.6,
        lon=49.6,
        cuisine="европейская",
        avg_check=900,
        phone="+7 (8332) 11-22-33",
        maps_url="https://2gis.ru/kirov/firm/123",
        dishes_json='[{"name": "Борщ", "price": 300}]',
    )
    count = await get_venue_count()
    assert count == 1  # no duplicate


@pytest.mark.asyncio
async def test_get_venues_without_menu(tmp_db):
    await upsert_venue(
        name="С меню",
        address="ул. Ленина, 1",
        lat=58.6, lon=49.6,
        cuisine="итальянская", avg_check=1000,
        phone=None, maps_url="https://2gis.ru/kirov/firm/1",
        dishes_json='[{"name": "Пицца", "price": 500}]',
    )
    await upsert_venue(
        name="Без меню",
        address="ул. Карла Маркса, 2",
        lat=58.61, lon=49.61,
        cuisine="азиатская", avg_check=700,
        phone=None, maps_url="https://2gis.ru/kirov/firm/2",
        dishes_json="[]",
    )
    without_menu = await get_venues_without_menu()
    assert len(without_menu) == 1
    assert without_menu[0]["name"] == "Без меню"


@pytest.mark.asyncio
async def test_get_venue_count(tmp_db):
    assert await get_venue_count() == 0
    await upsert_venue(
        name="Кафе А", address="ул. А, 1",
        lat=58.6, lon=49.6, cuisine="европейская",
        avg_check=600, phone=None,
        maps_url="https://2gis.ru/kirov/firm/10",
        dishes_json="[]",
    )
    assert await get_venue_count() == 1
```

- [ ] **Step 4: Run tests — expect FAIL**

```bash
pytest tests/test_db_venue_queries.py -v
```

Expected: `ImportError` или `AttributeError` — функции ещё не существуют.

- [ ] **Step 5: Add functions to queries.py**

Добавить в конец `bot/db/queries.py`:

```python
async def upsert_venue(
    name: str,
    address: str,
    lat: float | None,
    lon: float | None,
    cuisine: str | None,
    avg_check: int | None,
    phone: str | None,
    maps_url: str,
    dishes_json: str,
) -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            """
            INSERT INTO venues (name, address, lat, lon, cuisine, avg_check, phone, maps_url, dishes_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(name, address) DO UPDATE SET
                lat=excluded.lat,
                lon=excluded.lon,
                cuisine=excluded.cuisine,
                avg_check=excluded.avg_check,
                phone=excluded.phone,
                maps_url=excluded.maps_url,
                dishes_json=excluded.dishes_json
            """,
            (name, address, lat, lon, cuisine, avg_check, phone, maps_url, dishes_json),
        )
        await db.commit()
        async with db.execute(
            "SELECT id FROM venues WHERE name = ? AND address = ?", (name, address)
        ) as cursor:
            row = await cursor.fetchone()
            return row[0]


async def get_venues_without_menu() -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM venues WHERE is_active = 1 AND (dishes_json IS NULL OR dishes_json = '[]')"
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def get_venue_count() -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute("SELECT COUNT(*) FROM venues WHERE is_active = 1") as cursor:
            row = await cursor.fetchone()
            return row[0]
```

- [ ] **Step 6: Add UNIQUE constraint to venues table in models.py**

В `bot/db/models.py` в CREATE TABLE venues добавить уникальный индекс (после таблицы):

```python
CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS users (
    ...
);

CREATE TABLE IF NOT EXISTS venues (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT,
    address     TEXT,
    lat         REAL,
    lon         REAL,
    cuisine     TEXT,
    avg_check   INTEGER,
    phone       TEXT,
    maps_url    TEXT,
    dishes_json TEXT,
    is_active   INTEGER DEFAULT 1,
    UNIQUE(name, address)
);

CREATE TABLE IF NOT EXISTS feedback_events (
    ...
);
"""
```

> **ВАЖНО:** Найди существующий CREATE TABLE venues в models.py и добавь `, UNIQUE(name, address)` перед закрывающей скобкой. Не переписывай весь файл.

- [ ] **Step 7: Run tests — expect PASS**

```bash
pytest tests/test_db_venue_queries.py -v
```

Expected: все 4 теста PASS.

- [ ] **Step 8: Commit**

```bash
git add bot/db/queries.py bot/db/models.py tests/test_db_venue_queries.py requirements.txt
git commit -m "feat(db): add upsert_venue, get_venues_without_menu, get_venue_count"
```

---

## Task 2: Firecrawl client

**Files:**
- Create: `bot/services/parser/__init__.py`
- Create: `bot/services/parser/firecrawl.py`
- Create: `tests/test_firecrawl.py`
- Modify: `config.py`

- [ ] **Step 1: Add parser config to config.py**

Добавить в конец `config.py`:

```python
# Parser — Firecrawl
FIRECRAWL_API_KEY = os.environ.get("FIRECRAWL_API_KEY", "")
FIRECRAWL_BASE_URL = "https://api.firecrawl.dev/v1"

# Parser — Crawl4AI fallback (from management console server)
CRAWL4AI_URL = os.environ.get("CRAWL4AI_URL", "http://localhost:11235")

# Parser — VK
VK_ACCESS_TOKEN = os.environ.get("VK_ACCESS_TOKEN", "")
VK_API_VERSION = "5.199"
```

- [ ] **Step 2: Create parser package**

```bash
touch bot/services/parser/__init__.py
touch bot/services/parser/sources/__init__.py
mkdir -p scripts
```

- [ ] **Step 3: Write failing test**

Create `tests/test_firecrawl.py`:

```python
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from bot.services.parser.firecrawl import scrape


@pytest.mark.asyncio
async def test_scrape_returns_markdown_on_success():
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "success": True,
        "data": {"markdown": "# Ресторан Пример\nБорщ — 250 ₽"}
    }
    with patch("bot.services.parser.firecrawl.httpx.AsyncClient") as mock_client:
        mock_client.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=mock_response
        )
        result = await scrape("https://2gis.ru/kirov/firm/123")
    assert result == "# Ресторан Пример\nБорщ — 250 ₽"


@pytest.mark.asyncio
async def test_scrape_returns_none_on_api_error():
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"success": False, "error": "blocked"}
    with patch("bot.services.parser.firecrawl.httpx.AsyncClient") as mock_client:
        mock_client.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=mock_response
        )
        result = await scrape("https://2gis.ru/kirov/firm/123")
    assert result is None


@pytest.mark.asyncio
async def test_scrape_returns_none_on_http_error():
    mock_response = MagicMock()
    mock_response.status_code = 429
    with patch("bot.services.parser.firecrawl.httpx.AsyncClient") as mock_client:
        mock_client.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=mock_response
        )
        result = await scrape("https://2gis.ru/kirov/firm/123")
    assert result is None
```

- [ ] **Step 4: Run tests — expect FAIL**

```bash
pytest tests/test_firecrawl.py -v
```

Expected: `ImportError: cannot import name 'scrape'`

- [ ] **Step 5: Create bot/services/parser/firecrawl.py**

```python
import httpx
from config import FIRECRAWL_API_KEY, FIRECRAWL_BASE_URL


async def scrape(url: str, wait_for: str | None = None) -> str | None:
    """Scrape a URL with Firecrawl. Returns markdown or None on failure."""
    payload: dict = {"url": url, "formats": ["markdown"]}
    if wait_for:
        payload["actions"] = [{"type": "wait", "selector": wait_for}]

    async with httpx.AsyncClient(timeout=45) as client:
        resp = await client.post(
            f"{FIRECRAWL_BASE_URL}/scrape",
            headers={
                "Authorization": f"Bearer {FIRECRAWL_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
        )

    if resp.status_code != 200:
        return None
    data = resp.json()
    if not data.get("success"):
        return None
    return data.get("data", {}).get("markdown") or None
```

- [ ] **Step 6: Run tests — expect PASS**

```bash
pytest tests/test_firecrawl.py -v
```

Expected: все 3 теста PASS.

- [ ] **Step 7: Commit**

```bash
git add config.py bot/services/parser/__init__.py bot/services/parser/sources/__init__.py bot/services/parser/firecrawl.py tests/test_firecrawl.py
git commit -m "feat(parser): add Firecrawl client"
```

---

## Task 3: Claude extractor

**Files:**
- Create: `bot/services/parser/extractor.py`
- Create: `tests/test_extractor.py`

- [ ] **Step 1: Write failing test**

Create `tests/test_extractor.py`:

```python
import pytest
import json
from unittest.mock import AsyncMock, MagicMock, patch
from bot.services.parser.extractor import extract, compute_confidence


def test_compute_confidence_full_data():
    venue = {
        "name": "Кафе", "address": "ул. А, 1", "phone": "+7999",
        "maps_url": "https://2gis.ru/1", "avg_check": 800,
        "cuisine": "европейская",
        "dishes": [{"name": "Борщ", "price": 250, "category": "Супы"}],
    }
    score = compute_confidence(venue)
    assert score > 0.7


def test_compute_confidence_empty_dishes():
    venue = {
        "name": "Кафе", "address": "ул. А, 1", "phone": None,
        "maps_url": "https://2gis.ru/1", "avg_check": None,
        "cuisine": None, "dishes": [],
    }
    score = compute_confidence(venue)
    assert score < 0.5


@pytest.mark.asyncio
async def test_extract_parses_valid_json_response():
    dishes = [{"category": "Супы", "name": "Борщ", "price": 250, "description": None, "weight": "300г", "tags": []}]
    api_json = json.dumps({
        "name": "Тест Кафе", "address": "ул. Ленина, 1",
        "phone": "+7 (8332) 11-22-33", "maps_url": "https://2gis.ru/kirov/firm/1",
        "avg_check": 800, "cuisine": "европейская", "dishes": dishes,
    })
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "content": [{"type": "text", "text": api_json}]
    }
    with patch("bot.services.parser.extractor.httpx.AsyncClient") as mock_client:
        mock_client.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=mock_response
        )
        result = await extract("# Тест Кафе\nБорщ — 250 ₽")
    assert result is not None
    assert result["name"] == "Тест Кафе"
    assert len(result["dishes"]) == 1


@pytest.mark.asyncio
async def test_extract_returns_none_on_invalid_json():
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "content": [{"type": "text", "text": "Извините, не могу обработать"}]
    }
    with patch("bot.services.parser.extractor.httpx.AsyncClient") as mock_client:
        mock_client.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=mock_response
        )
        result = await extract("some markdown")
    assert result is None
```

- [ ] **Step 2: Run tests — expect FAIL**

```bash
pytest tests/test_extractor.py -v
```

Expected: `ImportError: cannot import name 'extract'`

- [ ] **Step 3: Create bot/services/parser/extractor.py**

```python
import json
import re
import httpx
from config import CLAUDE_PROXY_BASE_URL, CLAUDE_PROXY_API_KEY, CLAUDE_MODEL

_SYSTEM_PROMPT = """Extract structured restaurant data from the page.
Return ONLY valid JSON. Do not add explanations.

Rules:
- Use only information explicitly present on the page
- Do not guess or infer missing values
- If data is missing — return null
- Normalize text (remove extra spaces, line breaks)

Output schema:
{
  "name": "string",
  "address": "string | null",
  "phone": "string | null",
  "maps_url": "string | null",
  "avg_check": "number | null",
  "cuisine": "string | null",
  "dishes": [
    {
      "category": "string",
      "name": "string",
      "description": "string | null",
      "price": "number | null",
      "weight": "string | null",
      "tags": ["string"]
    }
  ]
}"""


async def extract(markdown: str) -> dict | None:
    """Send markdown to Claude via proxy, return parsed venue dict or None."""
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            f"{CLAUDE_PROXY_BASE_URL}/messages",
            headers={
                "Authorization": f"Bearer {CLAUDE_PROXY_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": CLAUDE_MODEL,
                "max_tokens": 4096,
                "system": _SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": markdown[:15000]}],
            },
        )
    if resp.status_code != 200:
        return None
    content = resp.json().get("content", [])
    text = next((c["text"] for c in content if c["type"] == "text"), None)
    if not text:
        return None
    # Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Try extracting JSON block from text
    match = re.search(r'\{[\s\S]*\}', text)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    return None


def compute_confidence(venue: dict) -> float:
    """Score 0..1 based on how many important fields are filled."""
    scores = {
        "name": 0.15,
        "address": 0.15,
        "phone": 0.10,
        "maps_url": 0.10,
        "avg_check": 0.10,
        "cuisine": 0.10,
    }
    total = sum(scores.values())  # 0.70 from basic fields
    score = sum(v for k, v in scores.items() if venue.get(k))
    dishes = venue.get("dishes") or []
    if dishes:
        score += 0.20  # has any dishes
        if any(d.get("price") for d in dishes):
            score += 0.10  # has prices
    return round(score / (total + 0.30), 2)
```

- [ ] **Step 4: Run tests — expect PASS**

```bash
pytest tests/test_extractor.py -v
```

Expected: все 4 теста PASS.

- [ ] **Step 5: Commit**

```bash
git add bot/services/parser/extractor.py tests/test_extractor.py
git commit -m "feat(parser): add Claude extractor with confidence scoring"
```

---

## Task 4: 2GIS parser

**Files:**
- Create: `bot/services/parser/sources/twogis.py`
- Create: `tests/test_twogis.py`

- [ ] **Step 1: Write failing test**

Create `tests/test_twogis.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch
from bot.services.parser.sources.twogis import parse_venue_list_from_markdown, build_search_url


def test_build_search_url():
    url = build_search_url("kirov", "рестораны")
    assert "2gis.ru" in url
    assert "kirov" in url


def test_parse_venue_list_extracts_2gis_links():
    markdown = """
## Joly Wine & Dine
Адрес: Октябрьский проспект, 145
[Открыть](https://2gis.ru/kirov/firm/141265769115148)

## Кафе Горка
Адрес: ул. Карла Маркса, 54
[Открыть](https://2gis.ru/kirov/firm/141265769200001)
"""
    links = parse_venue_list_from_markdown(markdown)
    assert len(links) == 2
    assert all("2gis.ru" in url for url in links)


def test_parse_venue_list_returns_empty_on_no_links():
    markdown = "Нет заведений в данной категории"
    links = parse_venue_list_from_markdown(markdown)
    assert links == []


@pytest.mark.asyncio
async def test_get_venues_calls_scrape_and_returns_markdown_list():
    with patch("bot.services.parser.sources.twogis.scrape") as mock_scrape:
        mock_scrape.return_value = """
## Кафе А
[Открыть](https://2gis.ru/kirov/firm/111)
"""
        from bot.services.parser.sources.twogis import get_venue_urls
        urls = await get_venue_urls("kirov", pages=1)
    assert isinstance(urls, list)
```

- [ ] **Step 2: Run tests — expect FAIL**

```bash
pytest tests/test_twogis.py -v
```

Expected: `ImportError`

- [ ] **Step 3: Create bot/services/parser/sources/twogis.py**

```python
import re
from bot.services.parser.firecrawl import scrape


def build_search_url(city_slug: str, query: str) -> str:
    """Build 2GIS search URL for given city and query."""
    encoded = query.replace(" ", "%20")
    return f"https://2gis.ru/{city_slug}/search/{encoded}"


def parse_venue_list_from_markdown(markdown: str) -> list[str]:
    """Extract 2GIS firm URLs from search results markdown."""
    pattern = r'https://2gis\.ru/[a-z_]+/firm/[\d]+'
    urls = re.findall(pattern, markdown)
    # Deduplicate preserving order
    seen = set()
    result = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            result.append(url)
    return result


async def get_venue_urls(city_slug: str, pages: int = 3) -> list[str]:
    """Scrape 2GIS search results and return list of venue page URLs."""
    queries = ["рестораны", "кафе", "столовая", "суши", "пицца"]
    all_urls: list[str] = []
    seen: set[str] = set()

    for query in queries:
        for page in range(1, pages + 1):
            url = build_search_url(city_slug, query)
            if page > 1:
                url += f"?page={page}"
            markdown = await scrape(url)
            if not markdown:
                break
            urls = parse_venue_list_from_markdown(markdown)
            for u in urls:
                if u not in seen:
                    seen.add(u)
                    all_urls.append(u)

    return all_urls


async def scrape_venue_page(url: str) -> str | None:
    """Scrape a single 2GIS venue page, returning markdown."""
    return await scrape(url)
```

- [ ] **Step 4: Run tests — expect PASS**

```bash
pytest tests/test_twogis.py -v
```

Expected: все 4 теста PASS.

- [ ] **Step 5: Commit**

```bash
git add bot/services/parser/sources/twogis.py tests/test_twogis.py
git commit -m "feat(parser): add 2GIS venue URL discovery"
```

---

## Task 5: Yandex Food parser (fallback)

**Files:**
- Create: `bot/services/parser/sources/yandex.py`
- Create: `tests/test_yandex.py`

- [ ] **Step 1: Write failing test**

Create `tests/test_yandex.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch
from bot.services.parser.sources.yandex import build_search_url, get_menu_markdown


def test_build_search_url_encodes_name():
    url = build_search_url("Киров", "Joly Wine")
    assert "eda.yandex.ru" in url
    assert "Joly" in url or "%D0%96" in url or "Joly" in url


@pytest.mark.asyncio
async def test_get_menu_markdown_returns_none_on_scrape_failure():
    with patch("bot.services.parser.sources.yandex.scrape", return_value=None):
        result = await get_menu_markdown("Киров", "НесуществующееКафе123")
    assert result is None


@pytest.mark.asyncio
async def test_get_menu_markdown_returns_string_on_success():
    with patch("bot.services.parser.sources.yandex.scrape", return_value="# Меню\nБорщ 250 ₽"):
        result = await get_menu_markdown("Киров", "Тест Кафе")
    assert result == "# Меню\nБорщ 250 ₽"
```

- [ ] **Step 2: Run tests — expect FAIL**

```bash
pytest tests/test_yandex.py -v
```

- [ ] **Step 3: Create bot/services/parser/sources/yandex.py**

```python
from urllib.parse import quote
from bot.services.parser.firecrawl import scrape


def build_search_url(city: str, venue_name: str) -> str:
    """Build Yandex Food search URL for a venue in a city."""
    query = quote(f"{venue_name} {city}")
    return f"https://eda.yandex.ru/search?text={query}"


async def get_menu_markdown(city: str, venue_name: str) -> str | None:
    """Search Yandex Food for a venue and return its page markdown."""
    search_url = build_search_url(city, venue_name)
    search_markdown = await scrape(search_url)
    if not search_markdown:
        return None

    # Extract first Yandex Food restaurant link from search results
    import re
    pattern = r'https://eda\.yandex\.ru/[a-z]+/[^)\s"]+'
    match = re.search(pattern, search_markdown)
    if not match:
        return search_markdown  # return search page itself as fallback

    venue_url = match.group(0)
    return await scrape(venue_url)
```

- [ ] **Step 4: Run tests — expect PASS**

```bash
pytest tests/test_yandex.py -v
```

- [ ] **Step 5: Commit**

```bash
git add bot/services/parser/sources/yandex.py tests/test_yandex.py
git commit -m "feat(parser): add Yandex Food fallback parser"
```

---

## Task 6: VK parser (fallback)

**Files:**
- Create: `bot/services/parser/sources/vk.py`
- Create: `tests/test_vk.py`

- [ ] **Step 1: Write failing test**

Create `tests/test_vk.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch
from bot.services.parser.sources.vk import extract_group_id, get_menu_posts_text


def test_extract_group_id_from_vk_url():
    assert extract_group_id("https://vk.com/cafe_test") == "cafe_test"
    assert extract_group_id("https://vk.com/club123456") == "club123456"
    assert extract_group_id("not_a_url") is None


@pytest.mark.asyncio
async def test_get_menu_posts_text_returns_none_without_token():
    with patch("bot.services.parser.sources.vk.VK_ACCESS_TOKEN", ""):
        result = await get_menu_posts_text("cafe_test")
    assert result is None


@pytest.mark.asyncio
async def test_get_menu_posts_text_filters_menu_posts():
    mock_response = AsyncMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "response": {
            "items": [
                {"text": "Сегодня у нас новое меню! Борщ — 250 ₽, Пельмени — 300 ₽"},
                {"text": "Завтра закрыты на технический перерыв"},
                {"text": "Наш прайс-лист обновлён: Пицца — 450 ₽"},
            ]
        }
    }
    with patch("bot.services.parser.sources.vk.VK_ACCESS_TOKEN", "fake_token"):
        with patch("bot.services.parser.sources.vk.httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )
            result = await get_menu_posts_text("cafe_test")
    assert result is not None
    assert "Борщ" in result or "Пицца" in result
    assert "технический перерыв" not in result
```

- [ ] **Step 2: Run tests — expect FAIL**

```bash
pytest tests/test_vk.py -v
```

- [ ] **Step 3: Create bot/services/parser/sources/vk.py**

```python
import re
import httpx
from config import VK_ACCESS_TOKEN, VK_API_VERSION

_MENU_KEYWORDS = ["меню", "прайс", "цена", "₽", "руб", "стоимость", "блюда"]


def extract_group_id(vk_url: str) -> str | None:
    """Extract VK group short name or ID from URL."""
    match = re.search(r'vk\.com/([a-zA-Z0-9_]+)', vk_url)
    return match.group(1) if match else None


async def get_menu_posts_text(group_id: str, count: int = 50) -> str | None:
    """Fetch wall posts from VK group and return menu-related text."""
    if not VK_ACCESS_TOKEN:
        return None

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(
            "https://api.vk.com/method/wall.get",
            params={
                "domain": group_id,
                "count": count,
                "access_token": VK_ACCESS_TOKEN,
                "v": VK_API_VERSION,
            },
        )
    if resp.status_code != 200:
        return None

    data = resp.json()
    items = data.get("response", {}).get("items", [])
    menu_texts = [
        item["text"]
        for item in items
        if item.get("text") and any(kw in item["text"].lower() for kw in _MENU_KEYWORDS)
    ]
    if not menu_texts:
        return None
    return "\n\n---\n\n".join(menu_texts[:5])
```

- [ ] **Step 4: Run tests — expect PASS**

```bash
pytest tests/test_vk.py -v
```

- [ ] **Step 5: Commit**

```bash
git add bot/services/parser/sources/vk.py tests/test_vk.py
git commit -m "feat(parser): add VK group menu posts fallback"
```

---

## Task 7: Pipeline

**Files:**
- Create: `bot/services/parser/pipeline.py`
- Create: `tests/test_pipeline.py`

- [ ] **Step 1: Write failing test**

Create `tests/test_pipeline.py`:

```python
import pytest
import json
from unittest.mock import AsyncMock, patch, MagicMock
from bot.services.parser.pipeline import process_venue_url, run_pipeline


@pytest.mark.asyncio
async def test_process_venue_url_saves_to_db():
    extracted = {
        "name": "Тест Кафе",
        "address": "ул. Ленина, 1",
        "lat": 58.6, "lon": 49.6,
        "phone": "+7 (8332) 11-22-33",
        "maps_url": "https://2gis.ru/kirov/firm/1",
        "avg_check": 800,
        "cuisine": "европейская",
        "dishes": [{"name": "Борщ", "price": 250, "category": "Супы", "description": None, "weight": None, "tags": []}],
    }
    with patch("bot.services.parser.pipeline.scrape_venue_page", return_value="# Тест"), \
         patch("bot.services.parser.pipeline.extract", return_value=extracted), \
         patch("bot.services.parser.pipeline.upsert_venue", new_callable=AsyncMock) as mock_upsert:
        mock_upsert.return_value = 1
        result = await process_venue_url("https://2gis.ru/kirov/firm/1", city="Киров")
    assert result["saved"] is True
    assert mock_upsert.called


@pytest.mark.asyncio
async def test_process_venue_url_tries_yandex_fallback_when_no_dishes():
    extracted_no_menu = {
        "name": "Кафе Без Меню", "address": "ул. Маркса, 2",
        "lat": None, "lon": None, "phone": None,
        "maps_url": "https://2gis.ru/kirov/firm/2",
        "avg_check": None, "cuisine": None, "dishes": [],
    }
    extracted_with_menu = {**extracted_no_menu, "dishes": [{"name": "Пицца", "price": 400, "category": "Горячее", "description": None, "weight": None, "tags": []}]}

    with patch("bot.services.parser.pipeline.scrape_venue_page", return_value="# Кафе"), \
         patch("bot.services.parser.pipeline.extract", side_effect=[extracted_no_menu, extracted_with_menu]), \
         patch("bot.services.parser.pipeline.get_menu_markdown_yandex", return_value="# Яндекс меню"), \
         patch("bot.services.parser.pipeline.upsert_venue", new_callable=AsyncMock, return_value=2):
        result = await process_venue_url("https://2gis.ru/kirov/firm/2", city="Киров")
    assert result["source_menu"] == "yandex"
```

- [ ] **Step 2: Run tests — expect FAIL**

```bash
pytest tests/test_pipeline.py -v
```

- [ ] **Step 3: Create bot/services/parser/pipeline.py**

```python
import json
import logging
from bot.services.parser.firecrawl import scrape
from bot.services.parser.extractor import extract, compute_confidence
from bot.services.parser.sources.twogis import get_venue_urls, scrape_venue_page
from bot.services.parser.sources.yandex import get_menu_markdown as get_menu_markdown_yandex
from bot.services.parser.sources.vk import extract_group_id, get_menu_posts_text
from bot.db.queries import upsert_venue

logger = logging.getLogger(__name__)


async def process_venue_url(url: str, city: str = "Киров") -> dict:
    """Full pipeline for one venue: scrape → extract → fallback → save."""
    result = {"url": url, "saved": False, "source_menu": "2gis", "confidence": 0.0}

    # Step 1: scrape 2GIS venue page
    markdown = await scrape_venue_page(url)
    if not markdown:
        result["error"] = "scrape_failed"
        return result

    # Step 2: extract with Claude
    venue = await extract(markdown)
    if not venue:
        result["error"] = "extract_failed"
        return result

    # Step 3: Yandex Food fallback if no dishes
    if not venue.get("dishes"):
        yandex_md = await get_menu_markdown_yandex(city, venue.get("name", ""))
        if yandex_md:
            yandex_venue = await extract(yandex_md)
            if yandex_venue and yandex_venue.get("dishes"):
                venue["dishes"] = yandex_venue["dishes"]
                result["source_menu"] = "yandex"

    # Step 4: VK fallback if still no dishes
    if not venue.get("dishes"):
        vk_url = venue.get("vk_url") or _find_vk_url_in_markdown(markdown)
        if vk_url:
            group_id = extract_group_id(vk_url)
            if group_id:
                vk_text = await get_menu_posts_text(group_id)
                if vk_text:
                    vk_venue = await extract(vk_text)
                    if vk_venue and vk_venue.get("dishes"):
                        venue["dishes"] = vk_venue["dishes"]
                        result["source_menu"] = "vk"

    # Step 5: save to DB
    dishes_json = json.dumps(venue.get("dishes") or [], ensure_ascii=False)
    confidence = compute_confidence(venue)
    result["confidence"] = confidence

    try:
        venue_id = await upsert_venue(
            name=venue.get("name") or "Неизвестное заведение",
            address=venue.get("address") or "",
            lat=venue.get("lat"),
            lon=venue.get("lon"),
            cuisine=venue.get("cuisine"),
            avg_check=venue.get("avg_check"),
            phone=venue.get("phone"),
            maps_url=venue.get("maps_url") or url,
            dishes_json=dishes_json,
        )
        result["saved"] = True
        result["venue_id"] = venue_id
        logger.info("Saved venue %s (id=%s, conf=%.2f)", venue.get("name"), venue_id, confidence)
    except Exception as e:
        result["error"] = str(e)

    return result


def _find_vk_url_in_markdown(markdown: str) -> str | None:
    import re
    match = re.search(r'https://vk\.com/[a-zA-Z0-9_]+', markdown)
    return match.group(0) if match else None


async def run_pipeline(city_slug: str = "kirov", city_name: str = "Киров", limit: int = 500) -> dict:
    """Run full parsing pipeline for a city. Returns stats dict."""
    stats = {"total_urls": 0, "saved": 0, "errors": 0, "with_menu": 0}

    urls = await get_venue_urls(city_slug, pages=5)
    urls = urls[:limit]
    stats["total_urls"] = len(urls)

    for url in urls:
        result = await process_venue_url(url, city=city_name)
        if result.get("saved"):
            stats["saved"] += 1
            if result.get("source_menu"):
                stats["with_menu"] += 1
        else:
            stats["errors"] += 1

    return stats
```

- [ ] **Step 4: Run tests — expect PASS**

```bash
pytest tests/test_pipeline.py -v
```

- [ ] **Step 5: Commit**

```bash
git add bot/services/parser/pipeline.py tests/test_pipeline.py
git commit -m "feat(parser): add cascade pipeline (2GIS → Yandex → VK)"
```

---

## Task 8: CLI entry point

**Files:**
- Create: `scripts/parse_venues.py`

- [ ] **Step 1: Create scripts/parse_venues.py**

```python
#!/usr/bin/env python3
"""
CLI entry point for Food Concierge venue parser.

Usage:
    python scripts/parse_venues.py --city kirov --limit 500
"""
import asyncio
import argparse
import logging
import sys
import os

# Ensure food-concierge root is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.db.database import init_db
from bot.db.queries import get_venue_count
from bot.services.parser.pipeline import run_pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("parse_venues")


async def main():
    parser = argparse.ArgumentParser(description="Food Concierge venue parser")
    parser.add_argument("--city", default="kirov", help="City slug for 2GIS (default: kirov)")
    parser.add_argument("--city-name", default="Киров", help="City name in Russian (default: Киров)")
    parser.add_argument("--limit", type=int, default=500, help="Max venues to parse (default: 500)")
    args = parser.parse_args()

    logger.info("Initializing DB...")
    await init_db()

    count_before = await get_venue_count()
    logger.info("Venues in DB before run: %d", count_before)

    logger.info("Starting pipeline: city=%s, limit=%d", args.city, args.limit)
    stats = await run_pipeline(
        city_slug=args.city,
        city_name=args.city_name,
        limit=args.limit,
    )

    count_after = await get_venue_count()
    logger.info("=== DONE ===")
    logger.info("URLs discovered:  %d", stats["total_urls"])
    logger.info("Venues saved:     %d", stats["saved"])
    logger.info("With menu:        %d", stats["with_menu"])
    logger.info("Errors:           %d", stats["errors"])
    logger.info("Total in DB now:  %d", count_after)


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Run all tests to confirm nothing broken**

```bash
pytest tests/ -v --tb=short
```

Expected: все тесты PASS.

- [ ] **Step 3: Set env vars and do a smoke run (5 venues)**

```bash
export FIRECRAWL_API_KEY=fc-72c5e47ee0144786b76fb789371b9f53
export CLAUDE_PROXY_API_KEY=<ключ>
export TELEGRAM_TOKEN=dummy

python scripts/parse_venues.py --city kirov --limit 5
```

Expected: в логах "Saved venue ..." 3–5 раз, в БД появятся записи.

- [ ] **Step 4: Final commit**

```bash
git add scripts/parse_venues.py
git commit -m "feat(parser): add CLI entry point parse_venues.py"
```

---

## Self-Review

**Spec coverage:**
- ✅ Firecrawl client — Task 2
- ✅ 2GIS source — Task 4
- ✅ Yandex fallback — Task 5
- ✅ VK fallback — Task 6
- ✅ Claude extractor + confidence_score — Task 3
- ✅ Pipeline cascade — Task 7
- ✅ upsert_venue, get_venues_without_menu, get_venue_count — Task 1
- ✅ CLI scripts/parse_venues.py — Task 8
- ✅ Config: FIRECRAWL_API_KEY, CRAWL4AI_URL, VK_ACCESS_TOKEN — Task 2 Step 1
- ✅ Дедупликация по (name, address) — Task 1 Step 6 (UNIQUE constraint)
- ✅ dishes_json — JSON строка в venues — Task 7 Step 3

**Placeholder scan:** нет TBD, все шаги содержат реальный код.

**Type consistency:**
- `scrape()` → `str | None` — используется везде одинаково
- `extract()` → `dict | None` — pipeline проверяет `if not venue`
- `upsert_venue()` → `int` (venue_id) — pipeline сохраняет в result
- `get_venue_urls()` → `list[str]` — pipeline итерирует
