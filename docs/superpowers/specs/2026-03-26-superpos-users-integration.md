# SuperPos/WellCa Users — Data Integration Spec

**Дата:** 2026-03-26
**Обновлено:** 2026-03-26
**Статус:** Draft — согласован с реализованной архитектурой FC
**Цель:** Описать какие данные о гостях из SuperPos/WellCa можно использовать в Food Concierge для предзаполнения профиля и сокращения онбординга.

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

### Таблица `user_addresses`

| Поле | Значение для Food Concierge |
|------|---------------------------|
| `street`, `building`, `city` | **→ `home_geo_hash`** / домашняя точка пользователя |
| `is_default` | Берём дефолтный адрес как home location |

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

### История заказов (`qrmenu_orders` + `qrmenu_order_items`)

| Что инферируем | Как | Точность |
|----------------|-----|---------|
| Любимые кухни | `product_name` → категории iiko → классификация | Средняя |
| Время суток заказов | `created_at` → паттерн (обед/ужин) | Высокая |
| Средний чек | `total_amount` avg | Высокая |
| Факт кальянных визитов | join с `hookah_orders` | Точно |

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

user_addresses (is_default=true)→     users.home_address (текст для геокодинга)
                                       → затем geocode_address() → users.home_lat/home_lon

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

### SuperPos API endpoint (нужно добавить в wave-bot)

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

### SuperPos (wave-bot) — нужно сделать
- [ ] Добавить endpoint `GET /api/internal/fc/guest-profile?tg_id=XXX` в wave-bot
- [ ] Создать API ключ для FC (`FC_SUPERPOS_API_KEY`) и добавить в env wave-bot
- [ ] Проверить заполненность `unified_guest_profiles.allergies` / `dietary_flags` — сколько % гостей заполнили
- [ ] Проверить качество `user_addresses` — есть ли строки адреса для геокодинга

### Food Concierge — нужно сделать
- [ ] Создать `bot/services/superpos_client.py` (код выше)
- [ ] Добавить в `bot/db/models.py`: `display_name TEXT`, `birthday DATE`, `superpos_synced INTEGER DEFAULT 0`
- [ ] Обновить `bot/handlers/onboarding.py`: проверка SuperPos → экран подтверждения
- [ ] Добавить `SUPERPOS_API_URL`, `SUPERPOS_API_KEY` в `config.py` и systemd unit
- [ ] Написать тесты для `superpos_client.py` (mock HTTP)

### Стратегия данных
- Направление: SuperPos → FC (одностороннее при первом входе)
- FC не пишет обратно в SuperPos (разные продукты)
- При конфликте (юзер поменял данные в FC) — FC-данные приоритетнее
- [ ] Юридически: уведомить пользователей что данные из SuperPos используются в FC
