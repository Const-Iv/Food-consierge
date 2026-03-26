# Food Concierge Bot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Telegram бот, который собирает профиль пользователя и даёт персонализированные рекомендации ресторанов через Claude Proxy.

**Architecture:** RAG-подход — профиль юзера + ближайшие рестораны с меню инжектятся в контекст Claude. Детерминированная фильтрация по расстоянию (Haversine) до отправки в Claude. Claude Proxy — Anthropic-совместимый passthrough на `https://console.kubn8n.store/api/v1/claude`.

**Tech Stack:** Python 3.11+, python-telegram-bot v20, anthropic SDK, SQLite (aiosqlite), Nominatim geocoding.

---

## File Map

```
food-concierge/
├── config.py                        # env vars, константы
├── requirements.txt
├── bot/
│   ├── main.py                      # точка входа, Application setup
│   ├── db/
│   │   ├── database.py              # init SQLite, get_db()
│   │   ├── models.py                # create_tables SQL
│   │   └── queries.py               # все SQL-запросы (get_user, save_user, get_venues, save_feedback)
│   ├── services/
│   │   ├── claude_client.py         # anthropic SDK → наш прокси, get_recommendation()
│   │   ├── geocoder.py              # Nominatim: text → (lat, lon)
│   │   ├── venue_filter.py          # Haversine фильтрация + подготовка данных для промпта
│   │   └── prompt_builder.py        # сборка system_prompt и user context
│   └── handlers/
│       ├── onboarding.py            # ConversationHandler: /start онбординг
│       ├── recommend.py             # обработка запросов на еду
│       └── feedback.py              # обработка 👍/👎
└── data/
    └── venues.json                  # seed данные ресторанов
```

---

## Task 1: Project Setup

**Files:**
- Create: `food-concierge/requirements.txt`
- Create: `food-concierge/config.py`

- [ ] **Step 1: Создать структуру папок**

```bash
mkdir -p food-concierge/bot/db food-concierge/bot/services food-concierge/bot/handlers food-concierge/data
touch food-concierge/bot/__init__.py food-concierge/bot/db/__init__.py
touch food-concierge/bot/services/__init__.py food-concierge/bot/handlers/__init__.py
```

- [ ] **Step 2: Создать requirements.txt**

```
python-telegram-bot==20.7
anthropic==0.49.0
aiosqlite==0.20.0
httpx==0.27.0
```

- [ ] **Step 3: Создать config.py**

```python
import os

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]

# Claude Proxy (management console)
CLAUDE_PROXY_BASE_URL = os.environ.get(
    "CLAUDE_PROXY_BASE_URL", "https://console.kubn8n.store/api/v1/claude"
)
CLAUDE_PROXY_API_KEY = os.environ["CLAUDE_PROXY_API_KEY"]
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6")

# SQLite
DB_PATH = os.environ.get("DB_PATH", "food_concierge.db")

# Venue filter
VENUE_RADIUS_KM = float(os.environ.get("VENUE_RADIUS_KM", "2.0"))

# Nominatim
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_USER_AGENT = "FoodConcierge/1.0 (contact@example.com)"
```

- [ ] **Step 4: Установить зависимости**

```bash
cd food-concierge
python -m venv venv
source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt
```

- [ ] **Step 5: Commit**

```bash
git add food-concierge/
git commit -m "feat: project structure and config"
```

---

## Task 2: Database — Models и Queries

**Files:**
- Create: `food-concierge/bot/db/database.py`
- Create: `food-concierge/bot/db/models.py`
- Create: `food-concierge/bot/db/queries.py`

- [ ] **Step 1: Написать тест**

Создать `food-concierge/tests/test_db.py`:

```python
import asyncio
import pytest
from bot.db.database import init_db, get_db
from bot.db.queries import (
    upsert_user, get_user,
    get_venues_all, save_feedback,
)

@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setenv("DB_PATH", db_path)
    asyncio.get_event_loop().run_until_complete(init_db())
    return db_path

def test_upsert_and_get_user(tmp_db):
    async def _run():
        await upsert_user(
            telegram_id=123,
            username="testuser",
            preferred_cuisines='["asian"]',
            restrictions='["no_dairy"]',
            budget_min=500,
            budget_max=1200,
            home_lat=55.73,
            home_lon=37.62,
            home_address="Москва, Арбат",
            onboarding_done=1,
        )
        user = await get_user(123)
        assert user["telegram_id"] == 123
        assert user["onboarding_done"] == 1
        assert user["home_lat"] == 55.73
    asyncio.get_event_loop().run_until_complete(_run())

def test_get_venues_all(tmp_db):
    async def _run():
        venues = await get_venues_all()
        assert isinstance(venues, list)
    asyncio.get_event_loop().run_until_complete(_run())
```

- [ ] **Step 2: Запустить тест — убедиться что падает**

```bash
cd food-concierge
pytest tests/test_db.py -v
```
Expected: ImportError или ModuleNotFoundError

- [ ] **Step 3: Создать database.py**

```python
import aiosqlite
import config

_db_path: str = None


async def init_db():
    global _db_path
    _db_path = config.DB_PATH
    async with aiosqlite.connect(_db_path) as db:
        from bot.db.models import CREATE_TABLES_SQL
        await db.executescript(CREATE_TABLES_SQL)
        await db.commit()


def get_db_path() -> str:
    return _db_path or config.DB_PATH
```

- [ ] **Step 4: Создать models.py**

```python
CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS users (
    telegram_id      INTEGER PRIMARY KEY,
    username         TEXT,
    preferred_cuisines TEXT,
    restrictions     TEXT,
    budget_min       INTEGER,
    budget_max       INTEGER,
    home_lat         REAL,
    home_lon         REAL,
    home_address     TEXT,
    onboarding_done  INTEGER DEFAULT 0,
    created_at       DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS venues (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    address     TEXT,
    lat         REAL,
    lon         REAL,
    cuisine     TEXT,
    avg_check   INTEGER,
    phone       TEXT,
    maps_url    TEXT,
    dishes_json TEXT,
    is_active   INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS feedback_events (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id  INTEGER,
    venue_name   TEXT,
    rating       INTEGER,
    request_text TEXT,
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""
```

- [ ] **Step 5: Создать queries.py**

```python
import aiosqlite
from bot.db.database import get_db_path


async def upsert_user(telegram_id: int, **kwargs):
    fields = ["telegram_id"] + list(kwargs.keys())
    placeholders = ",".join(["?"] * len(fields))
    updates = ",".join(f"{k}=excluded.{k}" for k in kwargs.keys())
    values = [telegram_id] + list(kwargs.values())
    sql = (
        f"INSERT INTO users ({','.join(fields)}) VALUES ({placeholders}) "
        f"ON CONFLICT(telegram_id) DO UPDATE SET {updates}"
    )
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(sql, values)
        await db.commit()


async def get_user(telegram_id: int) -> dict | None:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def get_venues_all() -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM venues WHERE is_active = 1"
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def save_feedback(telegram_id: int, venue_name: str, rating: int, request_text: str):
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO feedback_events (telegram_id, venue_name, rating, request_text) "
            "VALUES (?, ?, ?, ?)",
            (telegram_id, venue_name, rating, request_text),
        )
        await db.commit()
```

- [ ] **Step 6: Запустить тест — убедиться что проходит**

```bash
pytest tests/test_db.py -v
```
Expected: PASSED (3 tests)

- [ ] **Step 7: Commit**

```bash
git add food-concierge/bot/db/ food-concierge/tests/
git commit -m "feat: database models and queries"
```

---

## Task 3: Seed данные ресторанов + загрузка в БД

**Files:**
- Create: `food-concierge/data/venues.json`
- Create: `food-concierge/bot/db/seed.py`

- [ ] **Step 1: Создать venues.json**

Заполнить минимум 5 ресторанов (пример для Москвы). Каждый ресторан должен иметь реальные координаты.

```json
{
  "venues": [
    {
      "name": "Joly Woo",
      "address": "Москва, ул. Пятницкая, 5",
      "lat": 55.7344,
      "lon": 37.6266,
      "cuisine": ["asian", "pan_asian"],
      "avg_check": 900,
      "phone": "+7 495 123-45-67",
      "maps_url": "https://2gis.ru/moscow/search/Joly%20Woo",
      "dishes": [
        {
          "name": "Пад Тай с курицей",
          "price": 590,
          "tags": ["dairy_free", "high_protein"],
          "allergens": ["gluten"],
          "kcal": 520,
          "protein_g": 32
        },
        {
          "name": "Том Ям с морепродуктами",
          "price": 720,
          "tags": ["dairy_free", "gluten_free"],
          "allergens": ["shellfish"],
          "kcal": 380,
          "protein_g": 28
        },
        {
          "name": "Жареный рис с овощами",
          "price": 390,
          "tags": ["dairy_free", "vegetarian"],
          "allergens": ["gluten", "soy"],
          "kcal": 450,
          "protein_g": 12
        }
      ]
    },
    {
      "name": "Кофемания",
      "address": "Москва, Никитский бульвар, 7",
      "lat": 55.7521,
      "lon": 37.6041,
      "cuisine": ["european", "cafe"],
      "avg_check": 1200,
      "phone": "+7 495 234-56-78",
      "maps_url": "https://2gis.ru/moscow/search/%D0%9A%D0%BE%D1%84%D0%B5%D0%BC%D0%B0%D0%BD%D0%B8%D1%8F",
      "dishes": [
        {
          "name": "Яйца Бенедикт",
          "price": 690,
          "tags": ["high_protein"],
          "allergens": ["gluten", "dairy", "eggs"],
          "kcal": 580,
          "protein_g": 24
        },
        {
          "name": "Салат Нисуаз",
          "price": 750,
          "tags": ["dairy_free", "high_protein"],
          "allergens": ["fish", "eggs"],
          "kcal": 420,
          "protein_g": 31
        },
        {
          "name": "Авокадо тост",
          "price": 590,
          "tags": ["vegetarian"],
          "allergens": ["gluten"],
          "kcal": 480,
          "protein_g": 14
        }
      ]
    },
    {
      "name": "Воронеж",
      "address": "Москва, ул. Пречистенка, 4",
      "lat": 55.7456,
      "lon": 37.5989,
      "cuisine": ["russian", "steakhouse"],
      "avg_check": 2500,
      "phone": "+7 495 345-67-89",
      "maps_url": "https://2gis.ru/moscow/search/%D0%92%D0%BE%D1%80%D0%BE%D0%BD%D0%B5%D0%B6",
      "dishes": [
        {
          "name": "Рибай 300г",
          "price": 2900,
          "tags": ["dairy_free", "gluten_free", "high_protein"],
          "allergens": [],
          "kcal": 750,
          "protein_g": 55
        },
        {
          "name": "Говяжий бургер",
          "price": 890,
          "tags": ["high_protein"],
          "allergens": ["gluten", "dairy"],
          "kcal": 820,
          "protein_g": 42
        }
      ]
    },
    {
      "name": "Zuma",
      "address": "Москва, Страстной бульвар, 8А",
      "lat": 55.7628,
      "lon": 37.6127,
      "cuisine": ["japanese", "sushi"],
      "avg_check": 3000,
      "phone": "+7 495 456-78-90",
      "maps_url": "https://2gis.ru/moscow/search/Zuma",
      "dishes": [
        {
          "name": "Сет Премиум (32 шт)",
          "price": 2800,
          "tags": ["dairy_free"],
          "allergens": ["fish", "shellfish", "gluten", "soy"],
          "kcal": 1100,
          "protein_g": 68
        },
        {
          "name": "Тартар из тунца",
          "price": 1100,
          "tags": ["dairy_free", "gluten_free", "high_protein"],
          "allergens": ["fish", "soy"],
          "kcal": 290,
          "protein_g": 34
        }
      ]
    },
    {
      "name": "Мама Тао",
      "address": "Москва, Пушкинская площадь, 2",
      "lat": 55.7651,
      "lon": 37.6069,
      "cuisine": ["asian", "wok"],
      "avg_check": 600,
      "phone": "+7 495 567-89-01",
      "maps_url": "https://2gis.ru/moscow/search/%D0%9C%D0%B0%D0%BC%D0%B0%20%D0%A2%D0%B0%D0%BE",
      "dishes": [
        {
          "name": "Вок с говядиной",
          "price": 450,
          "tags": ["dairy_free", "high_protein"],
          "allergens": ["gluten", "soy"],
          "kcal": 490,
          "protein_g": 30
        },
        {
          "name": "Рис с курицей терияки",
          "price": 390,
          "tags": ["dairy_free"],
          "allergens": ["gluten", "soy"],
          "kcal": 510,
          "protein_g": 27
        },
        {
          "name": "Вегетарианский вок",
          "price": 350,
          "tags": ["dairy_free", "vegetarian"],
          "allergens": ["gluten", "soy"],
          "kcal": 380,
          "protein_g": 11
        }
      ]
    }
  ]
}
```

- [ ] **Step 2: Создать seed.py**

```python
"""Load venues from data/venues.json into DB."""
import json
import asyncio
from pathlib import Path
import aiosqlite
from bot.db.database import init_db, get_db_path


async def seed_venues():
    venues_path = Path(__file__).parent.parent.parent / "data" / "venues.json"
    data = json.loads(venues_path.read_text(encoding="utf-8"))

    async with aiosqlite.connect(get_db_path()) as db:
        # Clear existing venues
        await db.execute("DELETE FROM venues")

        for v in data["venues"]:
            await db.execute(
                """
                INSERT INTO venues (name, address, lat, lon, cuisine, avg_check, phone, maps_url, dishes_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    v["name"],
                    v["address"],
                    v["lat"],
                    v["lon"],
                    json.dumps(v.get("cuisine", []), ensure_ascii=False),
                    v.get("avg_check", 0),
                    v.get("phone", ""),
                    v.get("maps_url", ""),
                    json.dumps(v.get("dishes", []), ensure_ascii=False),
                ),
            )
        await db.commit()
        print(f"Seeded {len(data['venues'])} venues.")


if __name__ == "__main__":
    asyncio.run(init_db())
    asyncio.run(seed_venues())
```

- [ ] **Step 3: Проверить seed**

```bash
cd food-concierge
TELEGRAM_TOKEN=dummy CLAUDE_PROXY_API_KEY=dummy python -m bot.db.seed
```
Expected: `Seeded 5 venues.`

- [ ] **Step 4: Commit**

```bash
git add food-concierge/data/ food-concierge/bot/db/seed.py
git commit -m "feat: venue seed data and loader"
```

---

## Task 4: Venue Filter (Haversine)

**Files:**
- Create: `food-concierge/bot/services/venue_filter.py`
- Create: `food-concierge/tests/test_venue_filter.py`

- [ ] **Step 1: Написать тест**

```python
# tests/test_venue_filter.py
from bot.services.venue_filter import haversine_km, filter_venues_by_radius, format_venues_for_prompt

def test_haversine_same_point():
    assert haversine_km(55.73, 37.62, 55.73, 37.62) == 0.0

def test_haversine_known_distance():
    # Москва → Санкт-Петербург ~633 км
    dist = haversine_km(55.7558, 37.6173, 59.9343, 30.3351)
    assert 620 < dist < 650

def test_filter_venues_by_radius():
    venues = [
        {"name": "Близкий", "lat": 55.73, "lon": 37.62, "avg_check": 800},
        {"name": "Далёкий", "lat": 59.93, "lon": 30.33, "avg_check": 800},
    ]
    result = filter_venues_by_radius(venues, user_lat=55.73, user_lon=37.62, radius_km=2.0)
    assert len(result) == 1
    assert result[0]["name"] == "Близкий"
    assert "distance_km" in result[0]

def test_format_venues_for_prompt():
    import json
    venues = [
        {
            "name": "Тест Кафе",
            "address": "ул. Тестовая, 1",
            "avg_check": 700,
            "phone": "+7 999",
            "maps_url": "https://maps.example.com",
            "distance_km": 0.5,
            "dishes_json": json.dumps([
                {"name": "Блюдо 1", "price": 400, "tags": ["dairy_free"], "allergens": []}
            ]),
        }
    ]
    text = format_venues_for_prompt(venues)
    assert "Тест Кафе" in text
    assert "0.5 км" in text
    assert "Блюдо 1" in text
```

- [ ] **Step 2: Запустить тест — убедиться что падает**

```bash
pytest tests/test_venue_filter.py -v
```
Expected: ImportError

- [ ] **Step 3: Создать venue_filter.py**

```python
import json
import math


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Расстояние между двумя точками в километрах."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def filter_venues_by_radius(
    venues: list[dict], user_lat: float, user_lon: float, radius_km: float
) -> list[dict]:
    """Вернуть рестораны в радиусе, отсортированные по расстоянию."""
    result = []
    for v in venues:
        if v.get("lat") is None or v.get("lon") is None:
            continue
        dist = haversine_km(user_lat, user_lon, v["lat"], v["lon"])
        if dist <= radius_km:
            result.append({**v, "distance_km": round(dist, 2)})
    return sorted(result, key=lambda x: x["distance_km"])


def format_venues_for_prompt(venues: list[dict]) -> str:
    """Форматировать список ресторанов для инжекта в промпт Claude."""
    lines = []
    for v in venues:
        dishes = []
        try:
            dishes = json.loads(v.get("dishes_json") or "[]")
        except (json.JSONDecodeError, TypeError):
            pass

        lines.append(f"\n🍽️ {v['name']} ({v.get('distance_km', '?')} км)")
        lines.append(f"   Адрес: {v.get('address', '—')}")
        lines.append(f"   Средний чек: ~{v.get('avg_check', '?')}р")
        if v.get("phone"):
            lines.append(f"   Тел: {v['phone']}")
        if v.get("maps_url"):
            lines.append(f"   Карты: {v['maps_url']}")

        if dishes:
            lines.append("   Меню:")
            for d in dishes[:8]:  # не более 8 блюд на ресторан
                tags = ", ".join(d.get("tags", []))
                allergens = ", ".join(d.get("allergens", []))
                line = f"     • {d['name']} — {d.get('price', '?')}р"
                if tags:
                    line += f" [{tags}]"
                if allergens:
                    line += f" (аллергены: {allergens})"
                lines.append(line)

    return "\n".join(lines)
```

- [ ] **Step 4: Запустить тест — убедиться что проходит**

```bash
pytest tests/test_venue_filter.py -v
```
Expected: PASSED (4 tests)

- [ ] **Step 5: Commit**

```bash
git add food-concierge/bot/services/venue_filter.py food-concierge/tests/test_venue_filter.py
git commit -m "feat: haversine venue filter and prompt formatter"
```

---

## Task 5: Geocoder

**Files:**
- Create: `food-concierge/bot/services/geocoder.py`
- Create: `food-concierge/tests/test_geocoder.py`

- [ ] **Step 1: Написать тест (моковый — не хотим дёргать Nominatim в тестах)**

```python
# tests/test_geocoder.py
import pytest
from unittest.mock import AsyncMock, patch
from bot.services.geocoder import geocode_address

@pytest.mark.asyncio
async def test_geocode_returns_coords():
    mock_response = AsyncMock()
    mock_response.json = AsyncMock(return_value=[
        {"lat": "55.7558", "lon": "37.6173", "display_name": "Москва, Россия"}
    ])
    mock_response.raise_for_status = AsyncMock()

    with patch("bot.services.geocoder.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client_cls.return_value = mock_client

        result = await geocode_address("Москва")

    assert result is not None
    lat, lon, display = result
    assert abs(lat - 55.7558) < 0.01
    assert abs(lon - 37.6173) < 0.01
    assert "Москва" in display

@pytest.mark.asyncio
async def test_geocode_returns_none_on_empty():
    mock_response = AsyncMock()
    mock_response.json = AsyncMock(return_value=[])
    mock_response.raise_for_status = AsyncMock()

    with patch("bot.services.geocoder.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client_cls.return_value = mock_client

        result = await geocode_address("xyzblablabla")

    assert result is None
```

- [ ] **Step 2: Запустить тест — убедиться что падает**

```bash
pip install pytest-asyncio
pytest tests/test_geocoder.py -v
```
Expected: ImportError

- [ ] **Step 3: Создать geocoder.py**

```python
import httpx
import config


async def geocode_address(address: str) -> tuple[float, float, str] | None:
    """
    Геокодировать текстовый адрес через Nominatim.
    Возвращает (lat, lon, display_name) или None если не найдено.
    """
    params = {
        "q": address,
        "format": "json",
        "limit": 1,
        "addressdetails": 0,
    }
    headers = {"User-Agent": config.NOMINATIM_USER_AGENT}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(config.NOMINATIM_URL, params=params, headers=headers)
            response.raise_for_status()
            results = response.json()

        if not results:
            return None

        r = results[0]
        return float(r["lat"]), float(r["lon"]), r.get("display_name", address)

    except Exception:
        return None
```

- [ ] **Step 4: Запустить тест — убедиться что проходит**

```bash
pytest tests/test_geocoder.py -v
```
Expected: PASSED (2 tests)

- [ ] **Step 5: Commit**

```bash
git add food-concierge/bot/services/geocoder.py food-concierge/tests/test_geocoder.py
git commit -m "feat: nominatim geocoder"
```

---

## Task 6: Prompt Builder

**Files:**
- Create: `food-concierge/bot/services/prompt_builder.py`
- Create: `food-concierge/tests/test_prompt_builder.py`

- [ ] **Step 1: Написать тест**

```python
# tests/test_prompt_builder.py
from bot.services.prompt_builder import build_system_prompt, build_user_context

def test_system_prompt_not_empty():
    prompt = build_system_prompt()
    assert len(prompt) > 100
    assert "Food Concierge" in prompt
    assert "ограничения" in prompt.lower()

def test_user_context_contains_profile():
    context = build_user_context(
        cuisines=["asian", "italian"],
        restrictions=["no_dairy"],
        budget_min=500,
        budget_max=1200,
        venues_text="🍽️ Тест Кафе (0.5 км)\n   Средний чек: ~700р",
        user_query="хочу суши",
    )
    assert "asian" in context
    assert "no_dairy" in context
    assert "500" in context
    assert "Тест Кафе" in context
    assert "хочу суши" in context
```

- [ ] **Step 2: Запустить тест — убедиться что падает**

```bash
pytest tests/test_prompt_builder.py -v
```

- [ ] **Step 3: Создать prompt_builder.py**

```python
SYSTEM_PROMPT = """Ты — Food Concierge, персональный ассистент выбора еды вне дома.

Твоя задача — дать ровно 3 персонализированные рекомендации: место + что именно заказать.

ПРАВИЛА:
1. Отвечай строго на русском языке
2. Учитывай ВСЕ ограничения пользователя — это критично для здоровья
3. Уважай бюджет — не предлагай блюда выше указанного максимума
4. Давай конкретику: точные названия блюд из меню, цены, итоговая сумма

ФОРМАТ КАЖДОЙ КАРТОЧКИ (3 штуки):
📍 [Название места] — [расстояние]
✅ Почему подходит:
  • [причина 1]
  • [причина 2]
🍽️ Вариант 1: [блюдо] [цена] + [блюдо] [цена] = [итого]р
🍽️ Вариант 2: [блюдо] [цена] = [итого]р
⚠️ Риск: [если есть неопределённость по аллергенам или составу — предупреди]
📞 [телефон] | 🗺️ [ссылка на карты]

Если подходящих мест меньше 3 — дай столько сколько есть и объясни почему остальные не подходят.
Если ни одно место не подходит — честно скажи об этом и объясни причину.
"""


def build_system_prompt() -> str:
    return SYSTEM_PROMPT


def build_user_context(
    cuisines: list[str],
    restrictions: list[str],
    budget_min: int,
    budget_max: int,
    venues_text: str,
    user_query: str,
) -> str:
    cuisines_str = ", ".join(cuisines) if cuisines else "любые"
    restrictions_str = ", ".join(restrictions) if restrictions else "нет"

    return f"""ПРОФИЛЬ ПОЛЬЗОВАТЕЛЯ:
• Предпочитает кухни: {cuisines_str}
• Ограничения/диета: {restrictions_str}
• Бюджет: {budget_min}–{budget_max}р

РЕСТОРАНЫ РЯДОМ:
{venues_text}

ЗАПРОС ПОЛЬЗОВАТЕЛЯ: {user_query}"""
```

- [ ] **Step 4: Запустить тест — убедиться что проходит**

```bash
pytest tests/test_prompt_builder.py -v
```
Expected: PASSED (2 tests)

- [ ] **Step 5: Commit**

```bash
git add food-concierge/bot/services/prompt_builder.py food-concierge/tests/test_prompt_builder.py
git commit -m "feat: system prompt and user context builder"
```

---

## Task 7: Claude Client

**Files:**
- Create: `food-concierge/bot/services/claude_client.py`
- Create: `food-concierge/tests/test_claude_client.py`

- [ ] **Step 1: Написать тест (мок)**

```python
# tests/test_claude_client.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from bot.services.claude_client import get_recommendation

@pytest.mark.asyncio
async def test_get_recommendation_returns_text():
    mock_message = MagicMock()
    mock_message.content = [MagicMock(text="Вот 3 рекомендации...")]

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.messages = AsyncMock()
    mock_client.messages.create = AsyncMock(return_value=mock_message)

    with patch("bot.services.claude_client.anthropic.AsyncAnthropic", return_value=mock_client):
        result = await get_recommendation(
            system_prompt="Ты ассистент",
            user_context="Профиль: нет ограничений\nРестораны: ...",
        )

    assert "рекомендации" in result.lower()
```

- [ ] **Step 2: Запустить тест — убедиться что падает**

```bash
pytest tests/test_claude_client.py -v
```

- [ ] **Step 3: Создать claude_client.py**

```python
import anthropic
import config


async def get_recommendation(system_prompt: str, user_context: str) -> str:
    """
    Отправить запрос в Claude через наш прокси.
    Возвращает текст ответа.
    """
    client = anthropic.AsyncAnthropic(
        api_key=config.CLAUDE_PROXY_API_KEY,
        base_url=config.CLAUDE_PROXY_BASE_URL,
        default_headers={"X-Claude-Key": config.CLAUDE_PROXY_API_KEY},
    )

    message = await client.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=2000,
        system=system_prompt,
        messages=[{"role": "user", "content": user_context}],
    )

    return message.content[0].text
```

- [ ] **Step 4: Запустить тест — убедиться что проходит**

```bash
pytest tests/test_claude_client.py -v
```
Expected: PASSED (1 test)

- [ ] **Step 5: Commit**

```bash
git add food-concierge/bot/services/claude_client.py food-concierge/tests/test_claude_client.py
git commit -m "feat: claude client via management console proxy"
```

---

## Task 8: Onboarding Handler

**Files:**
- Create: `food-concierge/bot/handlers/onboarding.py`

- [ ] **Step 1: Создать onboarding.py**

```python
import json
import logging
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from telegram.ext import (
    ContextTypes, ConversationHandler, CommandHandler,
    MessageHandler, filters,
)
from bot.db.queries import upsert_user
from bot.services.geocoder import geocode_address

logger = logging.getLogger(__name__)

# Состояния ConversationHandler
STEP_CUISINE, STEP_RESTRICTIONS, STEP_BUDGET, STEP_HOME, STEP_HOME_CONFIRM = range(5)

CUISINE_OPTIONS = [
    ["🍜 Азиатская", "🍕 Итальянская"],
    ["🥩 Русская/Европейская", "🍣 Японская"],
    ["🌮 Мексиканская", "🥗 Любая"],
]

RESTRICTION_OPTIONS = [
    ["🥛 Без лактозы", "🌾 Без глютена"],
    ["🥦 Вегетарианство", "🌱 Веганство"],
    ["❌ Нет ограничений"],
]

BUDGET_OPTIONS = [
    ["💰 до 500р", "💰💰 500–1000р"],
    ["💰💰💰 1000–2000р", "💎 от 2000р"],
]

CUISINE_MAP = {
    "🍜 Азиатская": "asian",
    "🍕 Итальянская": "italian",
    "🥩 Русская/Европейская": "russian",
    "🍣 Японская": "japanese",
    "🌮 Мексиканская": "mexican",
    "🥗 Любая": "any",
}

RESTRICTION_MAP = {
    "🥛 Без лактозы": "no_dairy",
    "🌾 Без глютена": "no_gluten",
    "🥦 Вегетарианство": "vegetarian",
    "🌱 Веганство": "vegan",
    "❌ Нет ограничений": "none",
}

BUDGET_MAP = {
    "💰 до 500р": (0, 500),
    "💰💰 500–1000р": (500, 1000),
    "💰💰💰 1000–2000р": (1000, 2000),
    "💎 от 2000р": (2000, 9999),
}


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    await upsert_user(telegram_id=user.id, username=user.username or "")

    reply_markup = ReplyKeyboardMarkup(CUISINE_OPTIONS, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text(
        f"Привет, {user.first_name}! 👋\n\n"
        "Я помогу тебе выбрать где поесть — быстро и по делу.\n\n"
        "Давай настроим твои предпочтения. Это займёт 1 минуту.\n\n"
        "Какую кухню предпочитаешь?",
        reply_markup=reply_markup,
    )
    context.user_data["cuisines"] = []
    return STEP_CUISINE


async def step_cuisine(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text
    cuisine = CUISINE_MAP.get(text, text)
    context.user_data["cuisines"].append(cuisine)

    reply_markup = ReplyKeyboardMarkup(RESTRICTION_OPTIONS, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text(
        "Есть ли ограничения в питании?",
        reply_markup=reply_markup,
    )
    return STEP_RESTRICTIONS


async def step_restrictions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text
    restriction = RESTRICTION_MAP.get(text, "none")
    context.user_data["restriction"] = restriction

    reply_markup = ReplyKeyboardMarkup(BUDGET_OPTIONS, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text(
        "Какой у тебя средний бюджет на еду?",
        reply_markup=reply_markup,
    )
    return STEP_BUDGET


async def step_budget(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text
    budget_min, budget_max = BUDGET_MAP.get(text, (500, 1500))
    context.user_data["budget_min"] = budget_min
    context.user_data["budget_max"] = budget_max

    location_button = KeyboardButton("📍 Отправить геолокацию", request_location=True)
    reply_markup = ReplyKeyboardMarkup(
        [[location_button]], resize_keyboard=True, one_time_keyboard=True
    )
    await update.message.reply_text(
        "Последний шаг! Где ты живёшь?\n\n"
        "Отправь геолокацию или напиши адрес текстом (например: Москва, Арбат)",
        reply_markup=reply_markup,
    )
    return STEP_HOME


async def step_home(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.message.location:
        lat = update.message.location.latitude
        lon = update.message.location.longitude
        context.user_data["home_lat"] = lat
        context.user_data["home_lon"] = lon
        context.user_data["home_address"] = f"{lat:.4f}, {lon:.4f}"
        return await _confirm_home(update, context)

    address = update.message.text.strip()
    await update.message.reply_text("🔍 Ищу адрес...", reply_markup=ReplyKeyboardRemove())

    result = await geocode_address(address)
    if not result:
        await update.message.reply_text(
            "Не смог найти этот адрес 😔 Попробуй написать точнее или отправь геолокацию."
        )
        return STEP_HOME

    lat, lon, display = result
    context.user_data["home_lat"] = lat
    context.user_data["home_lon"] = lon
    context.user_data["home_address"] = display
    return await _confirm_home(update, context)


async def _confirm_home(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    display = context.user_data["home_address"]
    reply_markup = ReplyKeyboardMarkup(
        [["✅ Да, верно", "❌ Нет, исправить"]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await update.message.reply_text(
        f"Нашёл: {display}\n\nВсё верно?",
        reply_markup=reply_markup,
    )
    return STEP_HOME_CONFIRM


async def step_home_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text

    if "Нет" in text:
        location_button = KeyboardButton("📍 Отправить геолокацию", request_location=True)
        reply_markup = ReplyKeyboardMarkup([[location_button]], resize_keyboard=True)
        await update.message.reply_text(
            "Попробуй ещё раз — напиши адрес или отправь геолокацию:",
            reply_markup=reply_markup,
        )
        return STEP_HOME

    # Сохранить всё в БД
    ud = context.user_data
    restriction = ud.get("restriction", "none")
    restrictions = [] if restriction == "none" else [restriction]

    await upsert_user(
        telegram_id=update.effective_user.id,
        preferred_cuisines=json.dumps(ud.get("cuisines", []), ensure_ascii=False),
        restrictions=json.dumps(restrictions, ensure_ascii=False),
        budget_min=ud.get("budget_min", 500),
        budget_max=ud.get("budget_max", 1500),
        home_lat=ud.get("home_lat"),
        home_lon=ud.get("home_lon"),
        home_address=ud.get("home_address", ""),
        onboarding_done=1,
    )

    await update.message.reply_text(
        "🎉 Готово! Профиль настроен.\n\n"
        "Теперь просто напиши что хочешь поесть:\n"
        "Например: «хочу суши за 1000р» или «что-нибудь лёгкое без молочки»",
        reply_markup=ReplyKeyboardRemove(),
    )
    return ConversationHandler.END


def get_onboarding_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            STEP_CUISINE: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_cuisine)],
            STEP_RESTRICTIONS: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_restrictions)],
            STEP_BUDGET: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_budget)],
            STEP_HOME: [
                MessageHandler(filters.LOCATION, step_home),
                MessageHandler(filters.TEXT & ~filters.COMMAND, step_home),
            ],
            STEP_HOME_CONFIRM: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_home_confirm)],
        },
        fallbacks=[CommandHandler("start", start)],
        allow_reentry=True,
    )
```

- [ ] **Step 2: Commit**

```bash
git add food-concierge/bot/handlers/onboarding.py
git commit -m "feat: onboarding conversation handler"
```

---

## Task 9: Recommend Handler

**Files:**
- Create: `food-concierge/bot/handlers/recommend.py`

- [ ] **Step 1: Создать recommend.py**

```python
import json
import logging
from telegram import Update, KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    ContextTypes, ConversationHandler, MessageHandler,
    CommandHandler, filters,
)
from bot.db.queries import get_user, get_venues_all
from bot.services.venue_filter import filter_venues_by_radius, format_venues_for_prompt
from bot.services.prompt_builder import build_system_prompt, build_user_context
from bot.services.claude_client import get_recommendation
from bot.services.geocoder import geocode_address
import config

logger = logging.getLogger(__name__)

WAIT_LOCATION = 1


async def handle_food_request(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = await get_user(update.effective_user.id)

    if not user or not user.get("onboarding_done"):
        await update.message.reply_text(
            "Сначала давай настроим профиль — напиши /start"
        )
        return ConversationHandler.END

    context.user_data["food_query"] = update.message.text

    location_button = KeyboardButton("📍 Моя геолокация", request_location=True)
    reply_markup = ReplyKeyboardMarkup(
        [[location_button], ["🏠 Я дома"]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await update.message.reply_text(
        "Где ты сейчас находишься?",
        reply_markup=reply_markup,
    )
    return WAIT_LOCATION


async def handle_location(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.message.location:
        lat = update.message.location.latitude
        lon = update.message.location.longitude
    elif update.message.text == "🏠 Я дома":
        user = await get_user(update.effective_user.id)
        lat = user.get("home_lat")
        lon = user.get("home_lon")
        if not lat or not lon:
            await update.message.reply_text(
                "Адрес дома не сохранён. Напиши адрес текстом или запусти /start заново.",
                reply_markup=ReplyKeyboardRemove(),
            )
            return ConversationHandler.END
    else:
        # Текстовый адрес
        await update.message.reply_text("🔍 Ищу адрес...", reply_markup=ReplyKeyboardRemove())
        result = await geocode_address(update.message.text)
        if not result:
            await update.message.reply_text(
                "Не нашёл адрес 😔 Попробуй ещё раз или отправь геолокацию."
            )
            return ConversationHandler.END
        lat, lon, _ = result

    await update.message.reply_text("🔍 Ищу варианты рядом...", reply_markup=ReplyKeyboardRemove())

    # Получить данные
    user = await get_user(update.effective_user.id)
    all_venues = await get_venues_all()

    nearby = filter_venues_by_radius(all_venues, lat, lon, config.VENUE_RADIUS_KM)

    if not nearby:
        await update.message.reply_text(
            f"К сожалению, в радиусе {config.VENUE_RADIUS_KM} км нет ресторанов в нашей базе.\n"
            "Попробуй расширить область или напиши другой адрес."
        )
        return ConversationHandler.END

    # Собрать контекст
    cuisines = json.loads(user.get("preferred_cuisines") or "[]")
    restrictions = json.loads(user.get("restrictions") or "[]")
    venues_text = format_venues_for_prompt(nearby[:10])  # не более 10 мест

    user_context = build_user_context(
        cuisines=cuisines,
        restrictions=restrictions,
        budget_min=user.get("budget_min", 500),
        budget_max=user.get("budget_max", 1500),
        venues_text=venues_text,
        user_query=context.user_data.get("food_query", "посоветуй что поесть"),
    )

    try:
        response = await get_recommendation(
            system_prompt=build_system_prompt(),
            user_context=user_context,
        )
    except Exception as e:
        logger.error(f"Claude error: {e}")
        await update.message.reply_text(
            "Ой, что-то пошло не так 😔 Попробуй ещё раз через минуту."
        )
        return ConversationHandler.END

    # Сохранить контекст для фидбека
    context.user_data["last_response"] = response
    context.user_data["last_venues"] = [v["name"] for v in nearby[:3]]

    # Отправить ответ с кнопками фидбека
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    keyboard = [
        [
            InlineKeyboardButton("👍 Помогло", callback_data="feedback_good"),
            InlineKeyboardButton("👎 Не то", callback_data="feedback_bad"),
        ]
    ]
    await update.message.reply_text(
        response,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode=None,
    )
    return ConversationHandler.END


def get_recommend_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            MessageHandler(
                filters.TEXT & ~filters.COMMAND,
                handle_food_request,
            )
        ],
        states={
            WAIT_LOCATION: [
                MessageHandler(filters.LOCATION, handle_location),
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_location),
            ],
        },
        fallbacks=[CommandHandler("start", lambda u, c: ConversationHandler.END)],
    )
```

- [ ] **Step 2: Commit**

```bash
git add food-concierge/bot/handlers/recommend.py
git commit -m "feat: recommend conversation handler"
```

---

## Task 10: Feedback Handler

**Files:**
- Create: `food-concierge/bot/handlers/feedback.py`

- [ ] **Step 1: Создать feedback.py**

```python
import logging
from telegram import Update
from telegram.ext import ContextTypes, CallbackQueryHandler
from bot.db.queries import save_feedback

logger = logging.getLogger(__name__)


async def handle_feedback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data
    user_id = update.effective_user.id
    venues = context.user_data.get("last_venues", [])
    food_query = context.user_data.get("food_query", "")

    rating = 1 if data == "feedback_good" else -1
    venue_name = venues[0] if venues else "unknown"

    await save_feedback(
        telegram_id=user_id,
        venue_name=venue_name,
        rating=rating,
        request_text=food_query,
    )

    if rating == 1:
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text("Отлично! Приятного аппетита 🍽️")
    else:
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(
            "Жаль 😔 Напиши что именно не подошло — я учту это в следующий раз."
        )


def get_feedback_handler() -> CallbackQueryHandler:
    return CallbackQueryHandler(handle_feedback, pattern="^feedback_")
```

- [ ] **Step 2: Commit**

```bash
git add food-concierge/bot/handlers/feedback.py
git commit -m "feat: feedback callback handler"
```

---

## Task 11: Main Entry Point

**Files:**
- Create: `food-concierge/bot/main.py`

- [ ] **Step 1: Создать main.py**

```python
import asyncio
import logging
import sys
import os

# Добавить корень проекта в sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from telegram.ext import Application
from bot.db.database import init_db
from bot.db.seed import seed_venues
from bot.handlers.onboarding import get_onboarding_handler
from bot.handlers.recommend import get_recommend_handler
from bot.handlers.feedback import get_feedback_handler
import config

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


async def post_init(app):
    await init_db()
    # Seed если БД пустая
    from bot.db.queries import get_venues_all
    venues = await get_venues_all()
    if not venues:
        logger.info("No venues found, seeding...")
        await seed_venues()


def main():
    app = (
        Application.builder()
        .token(config.TELEGRAM_TOKEN)
        .post_init(post_init)
        .build()
    )

    # Порядок важен: onboarding перехватывает /start, recommend — всё остальное
    app.add_handler(get_onboarding_handler())
    app.add_handler(get_feedback_handler())
    app.add_handler(get_recommend_handler())

    logger.info("Food Concierge bot started")
    app.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Запустить локально (smoke test)**

Создать `.env` файл:
```
TELEGRAM_TOKEN=<твой токен>
CLAUDE_PROXY_API_KEY=<ключ проекта из management console>
CLAUDE_PROXY_BASE_URL=https://console.kubn8n.store/api/v1/claude
```

```bash
cd food-concierge
source venv/bin/activate
export $(cat .env | xargs)
python bot/main.py
```

Expected: `Food Concierge bot started` в логах, бот отвечает на `/start` в Telegram

- [ ] **Step 3: Commit**

```bash
git add food-concierge/bot/main.py
git commit -m "feat: main entry point, wire up all handlers"
```

---

## Task 12: Деплой на сервер

**Files:**
- Create: `food-concierge/deploy/food-concierge.service`

- [ ] **Step 1: Создать systemd unit**

```ini
[Unit]
Description=Food Concierge Telegram Bot
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/root/food-concierge
Environment="TELEGRAM_TOKEN=REPLACE_ME"
Environment="CLAUDE_PROXY_API_KEY=REPLACE_ME"
Environment="CLAUDE_PROXY_BASE_URL=https://console.kubn8n.store/api/v1/claude"
Environment="DB_PATH=/root/food-concierge/data/food_concierge.db"
ExecStart=/root/food-concierge/venv/bin/python bot/main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

- [ ] **Step 2: Задеплоить на сервер**

```bash
# Локально
rsync -av food-concierge/ root@141.105.69.250:/root/food-concierge/

# На сервере
ssh root@141.105.69.250
cd /root/food-concierge
python3 -m venv venv
venv/bin/pip install -r requirements.txt

# Вставить реальные значения токенов в service файл
cp deploy/food-concierge.service /etc/systemd/system/
nano /etc/systemd/system/food-concierge.service  # вставить токены

systemctl daemon-reload
systemctl enable food-concierge
systemctl start food-concierge
systemctl status food-concierge
```

Expected: `Active: active (running)`

- [ ] **Step 3: Проверить логи**

```bash
journalctl -u food-concierge -f
```

- [ ] **Step 4: Commit**

```bash
git add food-concierge/deploy/
git commit -m "feat: systemd deploy config"
git push origin main
```

---

## Self-Review

**Spec coverage:**
- ✅ Онбординг (кухня, ограничения, бюджет, адрес дома) → Task 8
- ✅ 3 способа локации при запросе (GPS, "Я дома", текст) → Task 9
- ✅ Haversine фильтрация → Task 4
- ✅ Claude Proxy интеграция → Task 7
- ✅ 3 карточки с блюдами → system prompt в Task 6
- ✅ Фидбек 👍/👎 → Task 10
- ✅ Seed данные ресторанов → Task 3
- ✅ Деплой на сервер → Task 12

**Нужно сделать вручную до деплоя:**
- Получить Telegram Bot Token через @BotFather
- Создать проект в management console и получить CLAUDE_PROXY_API_KEY
- Заполнить `venues.json` реальными ресторанами нужного города
