# Tier 2: Pilot Features Design Spec

**Дата:** 2026-03-26
**Статус:** Approved
**Scope:** 6 фич для подготовки к пилоту Food Concierge

---

## 1. Обзор

Шесть фич, необходимых для перехода от MVP к пилоту на 50-200 пользователей:

| # | Фича | Тип |
|---|-------|-----|
| 8 | Метрики и дашборды | Backend + Web UI |
| 9 | Очередь ревью операций | Backend + Web UI |
| 10 | Версионирование меню | Backend + Web UI |
| 11 | Трекинг аффинити | Backend |
| 12 | Fallback поведение | Backend (бот) |
| 13 | Telegram WebApp | Frontend |

---

## 2. Архитектура

### Структура проекта

```
food-concierge/
├── bot/                          # существующий бот (расширяем)
│   ├── db/
│   │   ├── models.py             # +новые таблицы (events, review_queue, menu_diffs)
│   │   ├── queries.py            # +новые запросы
│   │   └── events.py             # NEW: event logger
│   ├── handlers/
│   │   ├── recommend.py          # модифицируем: event logging, fallback logic, affinity
│   │   └── feedback.py           # модифицируем: affinity update, visit tracking
│   └── services/
│       ├── affinity.py           # NEW: расчёт и обновление affinity scores
│       ├── metrics.py            # NEW: расчёт KPI
│       └── menu_version.py       # NEW: версионирование, диффы, freshness
├── dashboard/                    # NEW: FastAPI мини-дашборд
│   ├── app.py                    # FastAPI app
│   ├── routes/
│   │   ├── metrics.py            # страницы метрик
│   │   ├── review.py             # очередь ревью
│   │   ├── menu.py               # версии меню, диффы
│   │   └── api.py                # JSON API для WebApp
│   └── templates/                # Jinja2 HTML шаблоны
├── webapp/                       # NEW: Telegram WebApp (Vite + React)
│   ├── src/
│   │   ├── screens/              # Home, Results, VenueDetail, Feedback, Profile
│   │   └── api/                  # клиент к FastAPI
│   └── ...
└── config.py                     # +dashboard port, webapp URL
```

**Принцип:** FastAPI-сервер обслуживает и дашборд (SSR Jinja2), и JSON API для WebApp. Один процесс, одна SQLite БД.

---

## 3. Event Logging и Метрики (#8)

### Таблица events

```sql
CREATE TABLE events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_name TEXT NOT NULL,
    event_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    user_id INTEGER,
    request_id INTEGER,
    response_id INTEGER,
    venue_id INTEGER,
    platform TEXT DEFAULT 'telegram',
    payload TEXT
);
CREATE INDEX idx_events_name_time ON events(event_name, event_time);
CREATE INDEX idx_events_user ON events(user_id, event_time);
CREATE INDEX idx_events_request ON events(request_id);
```

### 12 событий

1. `recommendation_requested` — пользователь запросил подбор
2. `recommendation_shown` — ответ показан (payload: cards_count, familiar_count, new_count, fallback_flags)
3. `card_opened` — открыл карточку в WebApp (payload: venue_id, position, relationship_type)
4. `menu_option_expanded` — раскрыл набор блюд
5. `cta_clicked` — нажал CTA (payload: cta_type, venue_id)
6. `phone_clicked` — нажал телефон
7. `feedback_submitted` — дал фидбэк (payload: rating, venue_id)
8. `visit_confirmed` — подтвердил визит
9. `venue_selected` — выбрал место из выдачи
10. `degraded_response` — ответ деградировал (< 3 карточек)
11. `empty_response` — ничего не найдено
12. `onboarding_completed` — завершил онбординг

### Event Logger API

```python
# bot/db/events.py
async def log_event(
    event_name: str,
    user_id: int | None = None,
    request_id: int | None = None,
    response_id: int | None = None,
    venue_id: int | None = None,
    platform: str = "telegram",
    payload: dict | None = None,
) -> None
```

### Метрики (services/metrics.py)

| Метрика | Формула | Цель |
|---------|---------|------|
| Acceptance Rate | sessions с CTA click / total sessions | >=20% |
| Venue Selection Rate | sessions с venue_selected / total | >=15% |
| Degraded Response Rate | degraded_response / total | <15% |
| Positive Fit Rate | positive feedback / all feedback | >=60% |
| Safety Complaint Rate | safety complaints / feedback sessions | <1% |
| RQI (composite) | 0.30*Accept + 0.15*VenueSel + 0.20*FitRate - penalties | health score |

### Дашборд страницы

- **Exec dashboard:** WAU, acceptance, degraded rate, RQI за период
- **Quality dashboard:** familiar/new split, scenario breakdown
- **Ops dashboard:** stale menus, broken CTA, review queue volume

Визуализация: Chart.js для графиков, Jinja2 + Tailwind для layout.

---

## 4. Очередь ревью (#9)

### Таблица review_queue

```sql
CREATE TABLE review_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    entity_id INTEGER NOT NULL,
    severity TEXT DEFAULT 'P2',
    issue_type TEXT NOT NULL,
    status TEXT DEFAULT 'new',
    description TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    resolved_at DATETIME
);
CREATE INDEX idx_review_severity ON review_queue(severity, status);
CREATE INDEX idx_review_entity ON review_queue(entity_type, entity_id);
```

### Автоматический скан

Функция `scan_quality_issues()` запускается при старте дашборда + по кнопке:

| Issue type | Severity | Условие |
|-----------|----------|---------|
| `stale_menu` | P1 | venue без обновления меню > 30 дней |
| `missing_menu` | P1 | venue с пустым dishes_json |
| `broken_cta` | P0 | venue без maps_url и без url_2gis |
| `missing_phone` | P2 | venue без phone |
| `low_rating` | P3 | rating_2gis < 3.5 |
| `no_allergens` | P2 | dishes без allergens в популярных venues |
| `negative_feedback_spike` | P1 | venue с >2 негативных фидбэков за неделю |

### Действия модератора

- Approve — закрыть как решённое
- Suppress — убрать venue/dish из рекомендаций (is_active = 0)
- Escalate — повысить severity
- Add note — комментарий
- Re-scan — пересканировать venue

### UI

Список с фильтрами по severity, entity_type, status. Счётчики P0/P1 на главной.

---

## 5. Версионирование меню (#10)

### Расширение таблицы menus

```sql
ALTER TABLE menus ADD COLUMN freshness_score REAL DEFAULT 1.0;
ALTER TABLE menus ADD COLUMN dish_count INTEGER DEFAULT 0;
ALTER TABLE menus ADD COLUMN checksum TEXT;
```

### Таблица menu_diffs

```sql
CREATE TABLE menu_diffs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    venue_id INTEGER NOT NULL REFERENCES venues(id),
    old_menu_id INTEGER REFERENCES menus(id),
    new_menu_id INTEGER NOT NULL REFERENCES menus(id),
    added_json TEXT,
    removed_json TEXT,
    changed_json TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

### Сервис menu_version.py

```python
async def import_menu_version(venue_id, dishes, source) -> menu_id
    # Checksum-дедупликация, версионирование, diff generation

async def compute_diff(old_menu_id, new_menu_id) -> dict
    # added / removed / changed по normalized name

async def get_freshness_score(menu) -> float
    # Линейный decay: 1.0 -> 0.0 за 90 дней
    # freshness = max(0, 1 - days_since_import / 90)

async def get_menu_history(venue_id) -> list[dict]
```

### Интеграция

Скрипты `load_venues_from_json.py` и `import_superpos_venues.py` вызывают `import_menu_version()` вместо прямого upsert.

### Дашборд

- Freshness индикаторы (зелёный/жёлтый/красный)
- История версий с диффами
- Фильтр: stale first, most changes first

---

## 6. Трекинг аффинити (#11)

### Три триггера обновления

**1. После feedback (кнопки бота):**
- positive → positive_feedback_count += 1, affinity_score += 0.2
- negative → negative_feedback_count += 1, affinity_score -= 0.3
- dish affinity: positive_count / negative_count

**2. После visit confirmation:**
- visit_count += 1, last_visited_at = now
- affinity_score += 0.5

**3. Периодический decay (раз в сутки):**
- affinity_score *= 0.95 для записей с last_visited_at > 30 дней

### Формула affinity_score

```
visit_factor    = min(visit_count / 5, 1.0)
feedback_factor = (positive - negative) / max(positive + negative, 1)
recency_factor  = max(0, 1 - days_since_visit / 60)

affinity_score  = 0.4 * visit_factor + 0.3 * feedback_factor + 0.3 * recency_factor
```

### Использование

- `affinity_score > 0.3` → venue помечается как `familiar`
- `is_explicit_favorite = true` → всегда familiar
- Контекст в prompt: "Пользователь был здесь N раз, последний визит X дней назад"

### Visit confirmation в боте

Через 2 часа или при следующем запросе:
```
Ты ходил в [Название]?
[Да, был] [Нет]
```

---

## 7. Fallback поведение (#12)

### Три уровня ответа

| Уровень | Условие | Поведение |
|---------|---------|-----------|
| Full (3 карточки) | >=3 valid venues | Стандартный ответ |
| Partial (1-2 карточки) | 1-2 valid venues | Честно показываем сколько есть |
| Empty | 0 valid venues | Нет карточек, предлагаем ослабить фильтры |

### Двухэтапный поиск (distance — soft factor)

```python
# Этап 1: primary zone (2 km)
primary = filter_venues_by_radius(venues, lat, lon, 2.0)

# Этап 2: если primary < 3, расширяем до 5 km
if count_valid(primary) < 3:
    extended = filter_venues_by_radius(venues, lat, lon, 5.0)
    # Добавляем лучшие из extended
```

Радиус 2 км — soft preference. Лучшее место на 3 км важнее слабого на 500 м. Distance — фактор ранжирования, не отсечения.

### Валидация venue

```python
def is_venue_valid(venue) -> bool:
    dishes = json.loads(venue.get("dishes_json") or "[]")
    has_dishes = len(dishes) >= 2
    has_cta = bool(venue.get("url_2gis") or venue.get("maps_url"))
    has_address = bool(venue.get("address"))
    return has_dishes and has_cta and has_address
```

### Empty state message

```
Рядом не нашлось сильных вариантов под твой запрос.

Попробуй:
- Увеличить бюджет
- Упростить запрос
- Другой запрос
```

### Partial state message

```
Нашёл только N подходящих мест рядом.
```

### Fallback actions (inline кнопки)

- `[Без лимита бюджета]` — снимает бюджетный фильтр
- `[Любая кухня]` — убирает cuisine filter
- `[Другой запрос]` — новый поиск

---

## 8. Telegram WebApp (#13)

### Технологии

- Vite + React 19 + TypeScript
- Tailwind CSS
- Telegram WebApp SDK (`@twa-dev/sdk`)
- API: FastAPI (тот же сервер что дашборд)

### Дизайн-система

- Terracotta `#9f402d`, Amber `#795900`, Cream `#fefccf`

### 5 экранов

**1. Home:**
- Контекстная строка (город, ограничения, бюджет)
- Quick chips: Быстро поесть, До 1000р, Для встречи, Без молочки, С собой
- Кнопка "Где поесть?"
- Геолокация через TG WebApp API

**2. Results:**
- Header: "3 подходящих варианта" / "2 варианта рядом" (fallback)
- Context summary chips
- Карточки: название + familiar/new badge, ETA, средний чек, "почему подходит", 2 menu options (collapsed), risk/confidence, CTA + телефон

**3. Venue Detail:**
- Полная карточка: адрес, часы, телефон, CTA
- 2 menu options expanded (состав, КБЖУ)
- "Что уточнить" (соусы, аллергены)
- Теги: тихо / быстро / для встречи

**4. Feedback:**
- 3 быстрых вопроса: overall / fit / что выбрал
- Negative follow-up
- < 15 секунд

**5. Profile:**
- Кухни, ограничения, бюджет
- Избранные места
- История рекомендаций

### API эндпоинты

```
POST /api/recommend        — запрос рекомендации
GET  /api/venues/{id}      — детали venue
POST /api/feedback         — фидбэк
POST /api/visit/confirm    — подтверждение визита
GET  /api/profile          — профиль
PUT  /api/profile          — обновление профиля
GET  /api/history          — история рекомендаций
```

### Авторизация

Telegram WebApp `initData` — валидация HMAC, user_id из TG.

### Запуск

Кнопка "Подобрать" в боте открывает WebApp. Бот продолжает работать как fallback.

---

## 9. Зависимости между фичами

```
Events (#8) ← базовая зависимость для всего
    ├── Metrics dashboard (#8)
    ├── Review queue (#9) — использует events для negative_feedback_spike
    └── Affinity (#11) — логирует visit_confirmed, feedback_submitted

Menu versioning (#10) — независимая, но review queue (#9) использует freshness

Fallback (#12) — зависит от venue validation logic, интегрируется с events

WebApp (#13) — зависит от API endpoints, которые используют все остальные сервисы
```

### Порядок реализации

1. Events + DB schema (фундамент)
2. Menu versioning (независимый)
3. Affinity service (зависит от events)
4. Fallback logic (зависит от venue validation)
5. Review queue + metrics dashboard (зависит от events + freshness)
6. WebApp (зависит от API)
