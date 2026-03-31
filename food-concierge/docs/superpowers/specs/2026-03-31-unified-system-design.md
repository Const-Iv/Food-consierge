# Unified System Design: Bot + Webapp

**Date:** 2026-03-31
**Scope:** Единая идентификация по телефону, синхронизация состояний бота и webapp, новые API endpoints, обновлённый webapp onboarding и profile screen.

---

## 1. Принципы

- **Телефон — primary key** пользователя (`users.phone UNIQUE`)
- **TG ID — lookup key**: хранится в `user_platforms` (platform='telegram', platform_id=tg_id_as_text)
- **Состояния синхронизируются**: `is_guest`, `onboarding_done`, `consent_*`, адреса — видны и обновляемы из обоих интерфейсов
- **Парадигма профиля**: чипы (кухни + ограничения) + поля адресов + свободный текст-заметка

---

## 2. Изменения БД

### Новая миграция в `MIGRATIONS_SQL`:
```sql
ALTER TABLE users ADD COLUMN profile_notes TEXT
```

`profile_notes` — оригинальный free-text из бота или webapp, хранится рядом со структурированными полями.

---

## 3. API layer (`api/app.py` + `api/schemas.py`)

### 3.1 Вспомогательная функция

```python
async def get_user_by_tg_header(request: Request) -> dict | None:
    tg_id = request.headers.get("X-Telegram-User-Id")
    if not tg_id:
        return None
    return await get_user_by_platform("telegram", tg_id)
```

Используется во всех `/api/profile*` endpoints.

### 3.2 `POST /api/auth/phone`

```
Body: { phone: str, telegram_id: str }

Логика:
  1. Найти user по phone (get_user_by_phone)
  2. Если не найден — создать (INSERT users с phone, is_guest=1)
  3. Убедиться что user_platforms запись есть (telegram, telegram_id) — если нет, создать
  4. Вернуть полный профиль (200) + поле is_new: bool

Consents сохраняются отдельно на шаге 2 onboarding через PUT /api/profile.
```

### 3.3 `GET /api/profile`

```
Auth: X-Telegram-User-Id header → get_user_by_tg_header

Возвращает:
{
  id, phone, username, is_guest, onboarding_done,
  preferred_cuisines: list[str],  # из JSON
  restrictions: list[str],        # из JSON
  budget_min, budget_max,
  home_address, home_lat, home_lon,
  work_address, work_lat, work_lon,
  profile_notes,
  consent_terms, consent_data, consent_food_prefs, consent_marketing
}

404 если пользователь не найден по TG ID.
```

### 3.4 `PUT /api/profile`

```
Auth: X-Telegram-User-Id header

Body (все поля опциональны):
{
  preferred_cuisines?: list[str],
  restrictions?: list[str],
  budget_max?: int,
  home_address?: str,
  work_address?: str,
  profile_notes?: str,
  is_guest?: int,
  onboarding_done?: int,
  consent_terms?: int,
  consent_data?: int,
  consent_food_prefs?: int,
  consent_marketing?: int
}

Геокодирование: если переданы home_address или work_address — геокодировать и сохранить lat/lon.
Возвращает: { status: "ok" }
```

### 3.5 `POST /api/profile/parse`

```
Auth: X-Telegram-User-Id header (опционально)

Body: { text: str }

Вызывает bot.services.profile_parser.parse_profile_text(text).
Возвращает:
{
  restrictions: list[str],
  cuisines: list[str],
  work_address: str | null,
  home_address: str | null,
  trusted_venues: list[str],
  notes: str | null
}
```

### 3.6 Старые endpoints

`GET /api/user/{user_id}/profile` и `PUT /api/user/{user_id}/profile` — оставить, делегировать во внутренние query функции. Не ломать обратную совместимость.

---

## 4. Бот (`bot/`)

### 4.1 `bot/db/queries.py`
Добавить:
```python
async def get_user_by_phone(phone: str) -> dict | None
async def create_user_with_phone(phone: str, telegram_id: str) -> int  # возвращает user_id
async def ensure_platform_link(user_id: int, platform: str, platform_id: str) -> None
```

### 4.2 `bot/handlers/onboarding.py`
В `step_profile_confirm()` при сохранении профиля добавить:
```python
await update_user_profile(user_id, profile_notes=original_text)
```
где `original_text` — сырой текст из `REG_PROFILE_TEXT` шага (уже в `context.user_data["profile_text"]`).

---

## 5. Webapp

### 5.1 `webapp/src/api/client.ts`

Новые функции:
```typescript
export async function authPhone(phone: string, telegramId: string, consents: {...}): Promise<UserProfile>
export async function getProfile(): Promise<UserProfile>      // GET /api/profile
export async function updateProfile(data: Partial<ProfileUpdate>): Promise<void>  // PUT /api/profile
export async function parseProfileText(text: string): Promise<ParsedProfile>     // POST /api/profile/parse
```

Убрать старые вызовы `/api/user/{id}/...`.

### 5.2 `webapp/src/App.tsx`

При монтировании:
```
1. GET /api/profile (с X-Telegram-User-Id из Telegram.WebApp)
2. Если 200 → обычный flow (home screen)
3. Если 404 → показать <Onboarding onComplete={() => setScreen('home')} />
```

Добавить состояние `screen: 'onboarding' | 'home' | ...`.

### 5.3 `webapp/src/screens/Onboarding.tsx` (новый файл)

3 шага:
1. **Phone** — кнопка «Поделиться номером» через `Telegram.WebApp.requestContact()`. Ждём callback, затем `POST /api/auth/phone`.
2. **Consents** — 4 чекбокса (аналог бота). «Продолжить» активен только при согласии на пункты 1+2. `PUT /api/profile` с consent_*.
3. **Profile** — чипы кухни + ограничения + поля home_address, work_address, textarea profile_notes. `PUT /api/profile`.

После шага 3 → `onComplete()`.

### 5.4 `webapp/src/screens/Profile.tsx`

Добавить к существующим чипам:
- Текстовое поле «🏠 Адрес дома» (строка)
- Текстовое поле «💼 Адрес работы» (строка)
- Textarea «📝 Заметки» (profile_notes)
- Бюджет — уже есть

Загрузка при монтировании — `GET /api/profile`.
Сохранение — `PUT /api/profile` со всеми полями.

### 5.5 `webapp/src/screens/Home.tsx`

При монтировании — `GET /api/profile`. Если `home_address` есть → показать кнопку «🏠 Дом». Если `work_address` есть → «💼 Работа». Клик по кнопке — использует сохранённые координаты (home_lat/lon или work_lat/lon). Если координаты null (адрес есть, но geocode не выполнился) — передаёт адрес как текст в запрос.

---

## 6. Изменяемые файлы

| Файл | Изменение |
|------|-----------|
| `bot/db/models.py` | +`profile_notes` миграция |
| `bot/db/queries.py` | +`get_user_by_phone`, `create_user_with_phone`, `ensure_platform_link` |
| `bot/handlers/onboarding.py` | сохранять `profile_notes` при confirm |
| `api/app.py` | новые endpoints: `/api/auth/phone`, `/api/profile` GET/PUT, `/api/profile/parse` |
| `api/schemas.py` | `AuthPhoneRequest`, `ProfileResponse`, `ProfileUpdate`, `ParseProfileRequest` |
| `webapp/src/api/client.ts` | новые функции, убрать старые `/user/{id}/` вызовы |
| `webapp/src/App.tsx` | onboarding check при монтировании |
| `webapp/src/screens/Onboarding.tsx` | новый файл, 3 шага |
| `webapp/src/screens/Profile.tsx` | + адреса, заметки |
| `webapp/src/screens/Home.tsx` | + кнопки Дом/Работа |

---

## 7. Что НЕ меняется

- Весь bot CJM flow (onboarding, recommend, ranker, composer) — без изменений
- Таблица `user_platforms` — уже существует, используется как есть
- Webapp экраны Results, VenueDetail, History, Feedback, Clarifier — без изменений

---

## 8. Acceptance Criteria

1. Новый пользователь в webapp проходит onboarding (phone → consents → profile) без бота
2. Пользователь зарегистрированный в боте открывает webapp — сразу home screen (no onboarding)
3. Изменения в профиле из webapp видны в боте и наоборот (одна запись в БД)
4. `GET /api/profile` по TG ID возвращает все поля включая work_address, profile_notes, consents
5. Profile screen показывает адреса и заметки, сохраняет их
6. Home screen показывает кнопки Дом/Работа если адреса сохранены
7. `POST /api/profile/parse` возвращает ParsedProfile из свободного текста
8. `profile_notes` сохраняется в боте при подтверждении профиля
