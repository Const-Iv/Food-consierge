# SuperPos/WellCa Users — Data Integration Spec

**Дата:** 2026-03-26
**Обновлено:** 2026-03-26
**Статус:** Draft — согласован с реализованной архитектурой FC
**Цель:** Разовый импорт гостей SuperPos/WellCa как первых пользователей Food Concierge с предзаполнением профиля на основе реальной истории заказов. Постоянная синхронизация не нужна.

---

## Источники данных

- **БД SuperPos (beget):** PostgreSQL, проект `wave-bot`
- **БД WellCa (beget):** та же база, multi-tenant через `org_id`
- **iiko API:** синхронизация баланса, категорий лояльности
- Клиенты: KUB (`org_id=3`), WAVE Kirov (`org_id=8`)

---

## Данные гостя — полная карта

### Таблица `guests` (основная)

| Поле | Тип | Значение для Food Concierge |
|------|-----|---------------------------|
| `tg_id` | BIGINT | **Ключ авторизации** — пользователь уже в нашей экосистеме, вход без регистрации |
| `phone10` / `phone_e164` | CHAR(10) | Идентификатор, резервный способ привязки |
| `name`, `surname` | TEXT | Персонализация приветствия |
| `birthday` | DATE | Контекст (день рождения = особый повод) |
| `gender` | VARCHAR | Дополнительный сигнал для персонализации |
| `categories` | TEXT | Категория лояльности (Amigo/Compadre/Patron, Junior/Middle/Senior) — прокси частоты посещений |
| `iiko_id` | UUID | Синхронизация с iiko для доп. данных |
| `admin_comment` | TEXT | Заметки персонала — не использовать в автоматике |

### Таблица `unified_guest_profiles` (кросс-org портрет)

> Ключевая таблица для Food Concierge — единый профиль гостя по номеру телефона.

| Поле | Тип | Значение для Food Concierge |
|------|-----|---------------------------|
| `allergies` | TEXT[] | **→ `hard_allergens`** в `user_restriction_profiles` |
| `dietary_flags` | JSONB | **→ диетические флаги**: vegan, vegetarian, lactose_free (`dairy_free`), gluten_free, no_alcohol |
| `preferences` | JSONB | **→ `user_preference_profiles`**: spicy tolerance, table preference и др. |
| `phone10` | VARCHAR(10) | PK — связь с `guests` |
| `tg_id` | BIGINT | Дублируется для прямой привязки |
| `home_org_id` | INTEGER | Основная организация гостя |

### Таблица `qrmenu_orders` — источник домашнего адреса ✅

> **Используем именно эту таблицу** — реальные адреса куда человек заказывал доставку, с готовыми координатами.

| Поле | Значение для Food Concierge |
|------|---------------------------|
| `delivery_lat` REAL | **→ `users.home_lat`** — координаты напрямую, геокодинг не нужен |
| `delivery_lng` REAL | **→ `users.home_lon`** |
| `delivery_street` + `delivery_building` + `delivery_city` | **→ `users.home_address`** (текстовое отображение) |
| `guest_id` | Связь с гостем |
| `created_at` | Берём самый **последний** заказ с доставкой (не первый) |

**SQL для извлечения домашней точки:**
```sql
SELECT delivery_lat, delivery_lng,
       delivery_city || ', ' || delivery_street || ', ' || delivery_building AS home_address
FROM qrmenu_orders
WHERE guest_id = $1
  AND delivery_type = 'delivery'
  AND delivery_lat IS NOT NULL
  AND delivery_lng IS NOT NULL
ORDER BY created_at DESC
LIMIT 1;
```

### Таблица `user_addresses` — НЕ используем

Это сохранённые адреса из формы — часто пустые или устаревшие. Реальные координаты из `qrmenu_orders` надёжнее.

### Таблица `hookah_orders`

| Поле | Значение для Food Concierge |
|------|---------------------------|
| `flavors` TEXT[] | Вкусовые предпочтения (sweet, fruit, mint → сигнал о вкусовом профиле) |
| `strength` VARCHAR | light/medium/strong → `spice_tolerance_level` прокси |
| `guest_id` | Связь с гостем |

> Факт заказа кальяна = гость ходит в заведения с кальяном → учитывать при venue ranking.

### Таблица `guest_scores` (smart loyalty)

| Поле | Значение для Food Concierge |
|------|---------------------------|
| `avg_check` NUMERIC | **→ `budget_min_rub` / `budget_max_rub`** — предзаполнение budget band |
| `engagement_score` 0-100 | Сигнал активности пользователя |
| `churn_risk_level` | Не использовать в FC напрямую |
| `days_since_last_visit` | Не использовать в FC напрямую |

### Таблица `guest_notes`

| Поле | Значение для Food Concierge |
|------|---------------------------|
| `note_text` | Неструктурированные заметки персонала — **не использовать** в автоматике |
| `author_role` | waiter / hookah / admin |

### История заказов (`qrmenu_orders` + `qrmenu_order_items`) — парсинг интересов

| Что инферируем | SQL / логика | Точность |
|----------------|-------------|---------|
| **Средний чек** | `AVG(total_amount)` по последним 20 заказам | Высокая → `budget_min/max` |
| **Время суток** | `EXTRACT(HOUR FROM created_at)` → паттерн обед/ужин | Высокая → контекст в промпте |
| **Любимые блюда** | `qrmenu_order_items.product_name` частота → топ-5 | Средняя → `preferred_cuisines` hint |
| **Тип кухни** | маппинг iiko-категорий → asian/european/etc | Средняя (нужен словарь категорий) |
| **Факт доставки** | любой заказ с `delivery_type='delivery'` | Точно → есть домашний адрес |

**SQL для топ блюд:**
```sql
SELECT product_name, COUNT(*) as cnt
FROM qrmenu_order_items oi
JOIN qrmenu_orders o ON o.id = oi.order_id
WHERE o.guest_id = $1
GROUP BY product_name
ORDER BY cnt DESC
LIMIT 10;
```

Топ-10 названий блюд → передаём в Claude для классификации по кухням:
`"Определи кухню для каждого блюда из списка: [Пад Тай, Том Ям, Пицца Маргарита...]. Верни JSON {cuisine: count}"`

### Рассылки (`broadcasts` + `broadcast_recipients` + `broadcast_clicks`)

| Данные | Значение для Food Concierge |
|--------|---------------------------|
| Факт подписки на рассылку | Канал для re-engagement уведомлений |
| `broadcast_clicks` | Интерес к определённым акциям/событиям |
| `target_categories` | Сегментация (можно использовать для A/B в FC) |

---

## Маппинг SuperPos → Food Concierge Data Model

> Наша реализованная схема FC: `users` + `user_platforms` + `venues` + `feedback_events`.
> Поля `users`: id, phone, username, preferred_cuisines (JSON), restrictions (JSON), budget_min, budget_max, home_lat, home_lon, home_address, onboarding_done.

```
SuperPos                              Food Concierge (реальная схема)
─────────────────────────────────────────────────────────────────────
guests.phone_e164               →     users.phone  (PRIMARY KEY связи)
guests.tg_id (str)              →     user_platforms: platform='telegram', platform_id=str(tg_id)
guests.name + surname           →     users.username

unified_guest_profiles.allergies       →  users.restrictions JSON:
  ['gluten']                    →       ["no_gluten"]
  ['dairy']                     →       ["no_dairy"]
  ['nuts']                      →       ["no_nuts"]  (расширить enum)
unified_guest_profiles.dietary_flags
  .vegan        = true          →       users.restrictions += "vegan"
  .vegetarian   = true          →       users.restrictions += "vegetarian"
  .lactose_free = true          →       users.restrictions += "no_dairy"
  .gluten_free  = true          →       users.restrictions += "no_gluten"

qrmenu_orders (последний delivery)→    users.home_lat / users.home_lon (координаты напрямую!)
                                       users.home_address (city + street + building текстом)

guest_scores.avg_check          →     users.budget_min / users.budget_max
  < 700 ₽                       →       budget_min=0,    budget_max=700
  700–1500 ₽                    →       budget_min=700,  budget_max=1500
  > 1500 ₽                      →       budget_min=1500, budget_max=9999

qrmenu_order_items (анализ)     →     users.preferred_cuisines JSON (inferred, с подтверждением)
hookah_orders (any)             →     в промпт добавляем контекст "бывает в кальянных"
```

### Поля которых пока нет в схеме FC — добавить при интеграции

```sql
ALTER TABLE users ADD COLUMN display_name TEXT;   -- guests.name + surname
ALTER TABLE users ADD COLUMN birthday DATE;        -- guests.birthday
ALTER TABLE users ADD COLUMN superpos_synced INTEGER DEFAULT 0;  -- флаг "данные из SuperPos"
```

---

## Что автозаполняем — что спрашиваем

### Автозаполняем без вопросов
- Имя (`guests.name`)
- Аллергены (`unified_guest_profiles.allergies`) — если заполнены
- Диетические флаги (`unified_guest_profiles.dietary_flags`) — если заполнены
- Домашний район (`user_addresses` default)
- Бюджетный диапазон (из `guest_scores.avg_check`)
- Hookah preference (из `hookah_orders`)

### Показываем "экран подтверждения профиля" — 1 тап
> "Мы уже знаем кое-что о вас. Проверьте и скорректируйте:"
- Показываем предзаполненные данные
- Пользователь может исправить или добавить

### Спрашиваем явно (нет нигде)
- **Сценарные приоритеты** (быстро / полезно / встреча / etc) — 1 шаг вместо 6 стандартных
- **Геолокация "сейчас"** — всегда динамически в момент запроса
- **Аллергены** — если `allergies` пусто, спрашиваем явно (safety-critical)

---

## Стратегия: разовый импорт (не постоянная синхронизация)

Постоянная синхра не нужна. Делаем **один раз**:

1. Скрипт `scripts/import_superpos_users.py` читает SuperPos PostgreSQL напрямую (read-only)
2. Для каждого гостя с `tg_id IS NOT NULL` — создаёт запись в FC
3. Парсит интересы через Claude (топ блюд → кухни)
4. Записывает в FC SQLite / PostgreSQL

После импорта:
- Когда гость пишет в FC бот → его `tg_id` уже в `user_platforms` → сразу показываем экран подтверждения
- Новые пользователи (не из SuperPos) проходят стандартный онбординг

---

## Технические детали интеграции

### Идентификация пользователя — реализованная архитектура FC

```
Пользователь → /start в Telegram
       ↓
FC: get_or_create_user_by_platform("telegram", str(tg_id))
       ↓
  Смотрим user_platforms таблицу
       ↓
  [Не найден] ──→ Запрос к SuperPos API: GET /api/internal/guest?tg_id=XXX
                         ↓
                   [Найден в SuperPos]        [Не найден]
                         ↓                        ↓
                  prefill_from_superpos()    Стандартный онбординг
                  + экран подтверждения      (phone → preferences → home)
                         ↓
                  update_user_phone(phone_e164)
                  update_user_profile(restrictions, budget, home...)
                  user_platforms: добавить 'superpos' platform
```

### Скрипт разового импорта: `scripts/import_superpos_users.py`

```python
"""
One-time import of SuperPos guests into Food Concierge.
Reads SuperPos PostgreSQL (read-only), writes to FC SQLite.

Usage:
  SUPERPOS_DB_URL=postgresql://readonly:pass@beget/wavebot \
  CLAUDE_PROXY_API_KEY=xxx \
  python scripts/import_superpos_users.py
"""
import asyncio, json, os
import asyncpg
import aiosqlite
from bot.db.database import init_db
from bot.db.queries import get_or_create_user_by_platform, update_user_phone, update_user_profile

SUPERPOS_DB_URL = os.environ["SUPERPOS_DB_URL"]

SUPERPOS_QUERY = """
SELECT
    g.tg_id,
    g.phone_e164,
    g.name,
    g.surname,
    ugp.allergies,
    ugp.dietary_flags,
    gs.avg_check,
    -- Последний адрес доставки (координаты напрямую)
    (SELECT delivery_lat FROM qrmenu_orders
     WHERE guest_id = g.id AND delivery_type = 'delivery'
       AND delivery_lat IS NOT NULL ORDER BY created_at DESC LIMIT 1) AS home_lat,
    (SELECT delivery_lng FROM qrmenu_orders
     WHERE guest_id = g.id AND delivery_type = 'delivery'
       AND delivery_lng IS NOT NULL ORDER BY created_at DESC LIMIT 1) AS home_lon,
    (SELECT delivery_city || ', ' || delivery_street || ', ' || delivery_building
     FROM qrmenu_orders
     WHERE guest_id = g.id AND delivery_type = 'delivery'
       AND delivery_lat IS NOT NULL ORDER BY created_at DESC LIMIT 1) AS home_address,
    -- Топ блюд для парсинга кухни
    (SELECT json_agg(product_name ORDER BY cnt DESC) FROM (
        SELECT oi.product_name, COUNT(*) cnt
        FROM qrmenu_order_items oi JOIN qrmenu_orders o ON o.id = oi.order_id
        WHERE o.guest_id = g.id
        GROUP BY oi.product_name ORDER BY cnt DESC LIMIT 10
    ) t) AS top_dishes
FROM guests g
LEFT JOIN unified_guest_profiles ugp ON ugp.phone10 = g.phone10
LEFT JOIN guest_scores gs ON gs.guest_id = g.id
WHERE g.tg_id IS NOT NULL
  AND g.org_id IN (3, 8);  -- KUB + WAVE
"""

def map_budget(avg_check):
    if not avg_check:
        return 0, 2000
    if avg_check < 700:
        return 0, 700
    if avg_check < 1500:
        return 700, 1500
    return 1500, 9999

def map_restrictions(allergies, dietary_flags):
    restrictions = []
    flags = dietary_flags or {}
    allergen_map = {'dairy': 'no_dairy', 'gluten': 'no_gluten', 'nuts': 'no_nuts'}
    for a in (allergies or []):
        if a in allergen_map:
            restrictions.append(allergen_map[a])
    if flags.get('vegan'):       restrictions.append('vegan')
    if flags.get('vegetarian'):  restrictions.append('vegetarian')
    if flags.get('lactose_free'):restrictions.append('no_dairy')
    if flags.get('gluten_free'): restrictions.append('no_gluten')
    return list(set(restrictions))

async def classify_cuisines(top_dishes: list) -> list:
    """Ask Claude to classify dish names into cuisine types."""
    from bot.services.claude_client import get_recommendation
    if not top_dishes:
        return []
    prompt = (
        f"Classify these dish names into cuisine types. "
        f"Dishes: {', '.join(top_dishes[:10])}. "
        f"Return ONLY a JSON array of cuisine types from: "
        f"[asian, japanese, italian, russian, european, mexican, any]. "
        f"Example: [\"asian\", \"italian\"]"
    )
    try:
        result = await get_recommendation(
            system_prompt="You are a food classifier. Return only valid JSON array.",
            user_context=prompt,
        )
        cuisines = json.loads(result.strip())
        return list(set(cuisines)) if isinstance(cuisines, list) else []
    except Exception:
        return []

async def main():
    await init_db()
    conn = await asyncpg.connect(SUPERPOS_DB_URL)
    rows = await conn.fetch(SUPERPOS_QUERY)
    await conn.close()

    print(f"Found {len(rows)} SuperPos guests with tg_id")
    imported = 0

    for row in rows:
        tg_id = str(row['tg_id'])
        phone = row['phone_e164']

        # Create user in FC
        user = await get_or_create_user_by_platform("telegram", tg_id, row['name'])

        if phone:
            await update_user_phone(user['id'], phone)

        # Map restrictions
        restrictions = map_restrictions(row['allergies'], row['dietary_flags'])
        budget_min, budget_max = map_budget(row['avg_check'])

        # Classify cuisines from order history
        top_dishes = list(row['top_dishes'] or [])
        cuisines = await classify_cuisines(top_dishes)

        await update_user_profile(
            user['id'],
            preferred_cuisines=json.dumps(cuisines or ['any'], ensure_ascii=False),
            restrictions=json.dumps(restrictions, ensure_ascii=False),
            budget_min=budget_min,
            budget_max=budget_max,
            home_lat=row['home_lat'],
            home_lon=row['home_lon'],
            home_address=row['home_address'] or '',
            onboarding_done=0,   # 0 = покажем экран подтверждения при первом входе
        )
        imported += 1
        if imported % 10 == 0:
            print(f"  Imported {imported}/{len(rows)}...")

    print(f"Done. Imported {imported} users.")

if __name__ == "__main__":
    asyncio.run(main())
```

**`onboarding_done=0`** — при первом входе в бот покажем экран подтверждения, не полный онбординг.

### SuperPos API endpoint (нужно добавить в wave-bot — только если нужна онлайн-проверка)

```
GET /api/internal/fc/guest-profile?tg_id=XXX
Authorization: Bearer <FC_SUPERPOS_API_KEY>

Response 200:
{
  "phone_e164": "+79991234567",
  "name": "Иван",
  "surname": "Петров",
  "allergies": ["dairy"],
  "dietary_flags": {"vegan": false, "vegetarian": false, "lactose_free": true, "gluten_free": false},
  "default_address": "Киров, ул. Ленина, 1",
  "avg_check": 850,
  "hookah_visitor": true,
  "loyalty_category": "Senior"
}

Response 404: {"detail": "not found"}
```

### Новый сервис FC: `bot/services/superpos_client.py`

```python
import httpx
import os

SUPERPOS_API_URL = os.environ.get("SUPERPOS_API_URL", "https://superpos.example.com")
SUPERPOS_API_KEY = os.environ.get("SUPERPOS_API_KEY", "")

async def fetch_guest_by_tg_id(tg_id: int) -> dict | None:
    """Lookup guest in SuperPos by Telegram ID. Returns profile dict or None."""
    if not SUPERPOS_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                f"{SUPERPOS_API_URL}/api/internal/fc/guest-profile",
                params={"tg_id": tg_id},
                headers={"Authorization": f"Bearer {SUPERPOS_API_KEY}"},
            )
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return resp.json()
    except Exception:
        return None  # SuperPos недоступен → стандартный онбординг
```

### Изменения в `bot/handlers/onboarding.py`

В функции `start()` после `get_or_create_user_by_platform()`, перед показом онбординга:

```python
# Проверяем SuperPos — может пользователь уже у нас
superpos_profile = await fetch_guest_by_tg_id(tg_user.id)
if superpos_profile:
    # Префиллим профиль
    await _prefill_from_superpos(user["id"], superpos_profile)
    # Показываем экран подтверждения вместо полного онбординга
    return await _show_profile_confirmation(update, context, superpos_profile)
# Иначе — стандартный онбординг (phone → preferences → home)
```

### Нормализация номера телефона

SuperPos хранит `phone10` (10 цифр без +7) и `phone_e164` (+7XXXXXXXXXX).
FC хранит `users.phone` в формате E.164 (`+7XXXXXXXXXX`).

```python
def normalize_phone(phone10: str) -> str:
    """Convert 10-digit Russian phone to E.164."""
    digits = ''.join(filter(str.isdigit, phone10))
    if len(digits) == 10:
        return f"+7{digits}"
    if len(digits) == 11 and digits.startswith('7'):
        return f"+{digits}"
    return phone10  # уже E.164 или непонятный формат
```

### Приватность
- Не тащить `admin_comment`, `guest_notes` — это внутренние заметки персонала
- Не тащить `balance`, `card_number` — не нужно для FC
- Явно показать пользователю что именно мы знаем (экран подтверждения)
- Дать возможность очистить/скорректировать данные

---

## Объём аудитории

- KUB (`org_id=3`): гости ресторана KUB, Киров
- WAVE (`org_id=8`): гости WAVE Night, Киров
- Категории: Junior/Middle/Senior (KUB), Amigo/Compadre/Patron (WAVE)
- Patron/Senior = самые лояльные, частые гости → первые тестировщики FC

---

## TODO при интеграции

### SuperPos (wave-bot)
- [ ] Проверить заполненность `unified_guest_profiles.allergies` / `dietary_flags` — сколько % гостей заполнили
- [ ] Проверить наличие `delivery_lat/delivery_lng` в `qrmenu_orders` — сколько % заказов имеют координаты

### Food Concierge — нужно сделать
- [ ] Создать `scripts/import_superpos_users.py` (код в разделе выше)
- [ ] Добавить `asyncpg` в `requirements.txt` (только для импорта)
- [ ] Добавить в `bot/db/models.py`: `display_name TEXT`, `superpos_synced INTEGER DEFAULT 0`
- [ ] Обновить `bot/handlers/onboarding.py`: если профиль частично заполнен → экран подтверждения вместо полного онбординга
- [ ] Запустить: `SUPERPOS_DB_URL=... CLAUDE_PROXY_API_KEY=... python scripts/import_superpos_users.py`

### Стратегия данных
- Направление: SuperPos → FC (одностороннее, разово)
- FC не пишет обратно в SuperPos
- При изменении данных пользователем в FC — FC-данные приоритетнее
- [ ] Юридически: уведомить пользователей что данные используются в новом сервисе
