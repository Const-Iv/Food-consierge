# Food Concierge MVP-1 — Design Spec

**Date:** 2026-03-26
**Approach:** Variant A — RAG через Claude Proxy
**Surface:** Telegram Bot

---

## 1. Суть MVP

Telegram бот, который:
1. Собирает профиль пользователя при онбординге
2. На запрос "хочу поесть" уточняет текущую локацию
3. Фильтрует рестораны по расстоянию + ограничениям
4. Отправляет в Claude Proxy профиль + список ресторанов → получает 3 персонализированные карточки
5. Сохраняет фидбек для улучшения рекомендаций

---

## 2. Архитектура

```
Telegram User
     ↓
python-telegram-bot (Bot Handler)
     ↓
Context Builder
├── User Profile DB (SQLite)
│   ├── предпочтения (кухни, вкусы)
│   ├── ограничения (аллергены, диета)
│   ├── бюджет (min/max)
│   ├── home_lat / home_lon
│   └── история выборов + фидбек
├── Current Location (из запроса)
│   ├── Telegram геолокация (lat/lon напрямую)
│   ├── "Я дома" → home_lat/lon из профиля
│   └── Текст адреса → Nominatim geocoding → lat/lon
└── Venue Filter (Haversine, радиус 2 км)
     ↓
Claude Proxy (management console)
├── system_prompt: роль Food Concierge
├── context: профиль юзера + отфильтрованные рестораны с меню
└── user_message: запрос пользователя
     ↓
Ответ: 3 карточки (место + почему + 2 варианта заказа + цена + риск)
     ↓
Telegram (форматированный ответ)
```

---

## 3. Стек

| Компонент | Технология |
|-----------|-----------|
| Язык | Python 3.11+ |
| Telegram | python-telegram-bot v20 (async) |
| База данных | SQLite (dev) → PostgreSQL (prod) |
| AI | Claude Proxy из management console |
| Геокодинг | Nominatim (OpenStreetMap, бесплатно) |
| Деплой | server 141.105.69.250, systemd |

---

## 4. Структура проекта

```
food-concierge/
├── bot/
│   ├── main.py              # точка входа, Application setup
│   ├── handlers/
│   │   ├── onboarding.py    # ConversationHandler: /start онбординг
│   │   ├── recommend.py     # обработка запросов на еду
│   │   └── feedback.py      # обработка фидбека после еды
│   ├── services/
│   │   ├── claude_client.py # обёртка над Claude Proxy API
│   │   ├── geocoder.py      # геокодинг текста → lat/lon
│   │   ├── venue_filter.py  # Haversine фильтрация ресторанов
│   │   └── prompt_builder.py # сборка system_prompt + context
│   └── db/
│       ├── database.py      # SQLite connection, init
│       ├── models.py        # User, Venue, Dish, FeedbackEvent
│       └── venue_data.py    # начальные данные ресторанов (JSON seed)
├── data/
│   └── venues.json          # вручную заполненные рестораны
├── config.py                # env vars: TELEGRAM_TOKEN, CLAUDE_API_URL
└── requirements.txt
```

---

## 5. База данных

### users
```sql
CREATE TABLE users (
    telegram_id     INTEGER PRIMARY KEY,
    username        TEXT,
    preferred_cuisines  TEXT,  -- JSON array: ["asian", "italian"]
    restrictions    TEXT,      -- JSON array: ["no_dairy", "no_gluten"]
    budget_min      INTEGER,
    budget_max      INTEGER,
    home_lat        REAL,
    home_lon        REAL,
    home_address    TEXT,      -- human-readable для подтверждения
    onboarding_done INTEGER DEFAULT 0,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

### venues
```sql
CREATE TABLE venues (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    address     TEXT,
    lat         REAL,
    lon         REAL,
    cuisine     TEXT,          -- JSON array
    avg_check   INTEGER,
    speed_min   INTEGER,       -- среднее время обслуживания
    phone       TEXT,
    maps_url    TEXT,
    is_active   INTEGER DEFAULT 1
);
```

### dishes
```sql
CREATE TABLE dishes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    venue_id    INTEGER REFERENCES venues(id),
    name        TEXT NOT NULL,
    price       INTEGER,
    description TEXT,
    tags        TEXT,          -- JSON: ["dairy_free", "high_protein"]
    allergens   TEXT,          -- JSON: ["gluten", "eggs"]
    kcal        INTEGER,
    protein_g   REAL,
    is_active   INTEGER DEFAULT 1
);
```

### feedback_events
```sql
CREATE TABLE feedback_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id     INTEGER REFERENCES users(telegram_id),
    venue_id        INTEGER REFERENCES venues(id),
    rating          INTEGER,   -- 1 (👍) или -1 (👎)
    request_text    TEXT,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

---

## 6. Флоу онбординга

ConversationHandler с состояниями:

```
/start
  → STEP_CUISINE: "Какие кухни любишь?" (кнопки: Азиатская, Итальянская, Русская, Любая...)
  → STEP_RESTRICTIONS: "Есть ограничения?" (кнопки: Без лактозы, Без глютена, Вегетарианство, Нет)
  → STEP_BUDGET: "Средний бюджет на еду?" (кнопки: до 500р, 500-1000р, 1000-2000р, от 2000р)
  → STEP_HOME: "Где живёшь? Напиши адрес или отправь геолокацию"
    [📍 Отправить геолокацию]
  → геокодируем → "Нашёл: [адрес]. Верно?" [Да / Нет, исправить]
  → DONE: "Готово! Теперь напиши что хочешь поесть 🍽️"
```

---

## 7. Флоу запроса на рекомендацию

```
Юзер: "хочу суши за 1000р без молочки"

Бот: "Где сейчас находишься?"
     [📍 Моя геолокация]  [🏠 Я дома]  [✍️ Написать адрес]

Юзер: выбирает вариант

→ venue_filter.py: Haversine фильтрация в радиусе 2 км
→ prompt_builder.py: собираем контекст
→ claude_client.py: POST к Claude Proxy
→ парсим ответ → форматируем 3 карточки → отправляем

Под каждой карточкой:
  [👍 Пойду сюда]  [👎 Не подходит]
```

---

## 8. Промпт

### System prompt
```
Ты — Food Concierge, персональный ассистент выбора еды вне дома.
Твоя задача — дать 3 конкретные рекомендации: место + что именно заказать.

Правила:
- Отвечай строго на русском
- 3 карточки, каждая: название места, почему подходит (2-3 пункта),
  2 варианта заказа с ценой, итого, риски (если есть)
- Учитывай ВСЕ ограничения пользователя — это критично
- Будь конкретным: названия блюд, цены, суммы
- Формат карточки: эмодзи + название, затем пункты
```

### User context (динамический)
```
ПРОФИЛЬ ПОЛЬЗОВАТЕЛЯ:
- Предпочитает: {cuisines}
- Ограничения: {restrictions}
- Бюджет: {budget_min}-{budget_max}р

РЕСТОРАНЫ РЯДОМ ({distance} км от тебя):
{для каждого ресторана: название, кухня, средний чек, топ-блюда с ценами и тегами}

ЗАПРОС: {user_message}
```

---

## 9. Интеграция с Claude Proxy

Используем HTTP вызов к management console Claude Proxy endpoint.

```python
# claude_client.py
import httpx

CLAUDE_PROXY_URL = "https://console.kubn8n.store/api/v1/claude/..."

async def get_recommendation(system_prompt: str, context: str, user_message: str) -> str:
    payload = {
        "messages": [{"role": "user", "content": f"{context}\n\nЗАПРОС: {user_message}"}],
        "system": system_prompt,
        "model": "claude-sonnet-4-6",
        "max_tokens": 2000,
    }
    # ... вызов с API ключом management console
```

> Нужно уточнить endpoint и auth у Claude Proxy в management console.

---

## 10. Геокодинг

```python
# geocoder.py — Nominatim (бесплатно, без API ключа)
import httpx

async def geocode(address: str) -> tuple[float, float] | None:
    url = "https://nominatim.openstreetmap.org/search"
    params = {"q": address, "format": "json", "limit": 1}
    headers = {"User-Agent": "FoodConcierge/1.0"}
    # возвращает (lat, lon) или None
```

---

## 11. Данные ресторанов (seed)

Стартуем с `data/venues.json` — вручную заполняем 15-20 ресторанов одного района/города для пилота.

Структура:
```json
{
  "venues": [
    {
      "name": "Joly Woo",
      "address": "Москва, ул. Пятницкая, 5",
      "lat": 55.7346,
      "lon": 37.6268,
      "cuisine": ["asian", "pan_asian"],
      "avg_check": 900,
      "phone": "+7...",
      "maps_url": "https://2gis.ru/...",
      "dishes": [
        {
          "name": "Пад Тай с курицей",
          "price": 590,
          "tags": ["dairy_free", "high_protein"],
          "allergens": ["gluten"],
          "kcal": 520,
          "protein_g": 32
        }
      ]
    }
  ]
}
```

---

## 12. Деплой

- Сервер: 141.105.69.250
- Systemd unit: `food-concierge-bot.service`
- Env: `TELEGRAM_TOKEN`, `CLAUDE_PROXY_URL`, `CLAUDE_PROXY_API_KEY`
- Логи: journalctl

---

## 13. Что НЕ входит в MVP-1

- Scoring формулы (Place Score, Dish Score из PRD)
- Парсинг меню с сайтов / OCR
- iOS приложение
- Аффинити реранкинг
- Проверка открыт ли ресторан сейчас
- Мультипользовательские группы

---

## 14. Definition of Done MVP-1

- [ ] Онбординг собирает профиль + геолокацию дома
- [ ] Запрос уточняет текущую локацию (3 способа)
- [ ] Фильтрация по расстоянию работает
- [ ] Claude возвращает 3 карточки по профилю
- [ ] Фидбек (👍/👎) сохраняется
- [ ] Бот запущен на сервере и работает стабильно
- [ ] Заполнено 15+ ресторанов в venues.json
