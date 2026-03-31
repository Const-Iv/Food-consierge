# Unified System (Bot + Webapp) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Объединить Telegram-бот и webapp в единую систему с идентификацией по телефону, синхронизацией профиля и onboarding-ом прямо в webapp.

**Architecture:** Phone — primary key пользователя. TG ID хранится в `user_platforms` и используется как lookup-ключ из webapp. Новые API endpoints (`/api/auth/phone`, `/api/profile` GET/PUT, `/api/profile/parse`) используют `X-Telegram-User-Id` header. Webapp получает полный onboarding (phone → consents → profile) если пользователь ещё не зарегистрирован.

**Tech Stack:** Python 3.11 + FastAPI + aiosqlite + Pydantic v2 (бэкенд), React + TypeScript + Telegram WebApp SDK (фронтенд), pytest + pytest-asyncio (тесты).

---

## Файловая структура

| Файл | Изменение |
|------|-----------|
| `bot/db/models.py` | +migration `profile_notes TEXT` |
| `bot/db/queries.py` | +`get_user_by_phone`, `create_user_with_phone`, `ensure_platform_link` |
| `bot/handlers/onboarding.py` | сохранять raw text → `profile_notes` |
| `api/schemas.py` | новые Pydantic схемы |
| `api/app.py` | 4 новых endpoint |
| `tests/test_queries.py` | тесты новых queries |
| `tests/test_api_profile.py` | тесты новых API endpoints |
| `webapp/src/api/client.ts` | новые функции, убрать сломанные |
| `webapp/src/screens/Onboarding.tsx` | новый файл |
| `webapp/src/App.tsx` | onboarding gate |
| `webapp/src/screens/Profile.tsx` | + адреса + заметки |
| `webapp/src/screens/Home.tsx` | + кнопки Дом/Работа |

---

### Task 1: DB migration + query functions

**Files:**
- Modify: `bot/db/models.py`
- Modify: `bot/db/queries.py`
- Modify: `tests/test_queries.py`

- [ ] **Step 1: Write failing tests**

Добавь в конец `tests/test_queries.py`:

```python
@pytest.mark.asyncio
async def test_get_user_by_phone(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_user_by_phone, create_user_with_phone

    await init_db()
    assert await get_user_by_phone("+79001234567") is None

    user_id = await create_user_with_phone("+79001234567", "111222333")
    assert user_id > 0

    user = await get_user_by_phone("+79001234567")
    assert user is not None
    assert user["phone"] == "+79001234567"


@pytest.mark.asyncio
async def test_ensure_platform_link(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import create_user_with_phone, ensure_platform_link, get_user_by_platform

    await init_db()
    user_id = await create_user_with_phone("+79009999999", "555")
    # Calling twice is idempotent
    await ensure_platform_link(user_id, "telegram", "555")
    await ensure_platform_link(user_id, "telegram", "555")
    user = await get_user_by_platform("telegram", "555")
    assert user is not None
    assert user["phone"] == "+79009999999"


@pytest.mark.asyncio
async def test_profile_notes(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, update_user_profile, get_user_by_id

    await init_db()
    user = await get_or_create_user_by_platform("telegram", "777", "u")
    await update_user_profile(user["id"], profile_notes="Не ем молочку, работаю у Адмиралтейства")
    updated = await get_user_by_id(user["id"])
    assert updated["profile_notes"] == "Не ем молочку, работаю у Адмиралтейства"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd food-concierge
python -m pytest tests/test_queries.py::test_get_user_by_phone tests/test_queries.py::test_ensure_platform_link tests/test_queries.py::test_profile_notes -v
```

Expected: FAIL — `ImportError` или `OperationalError: no column profile_notes`

- [ ] **Step 3: Add migration to models.py**

В конец списка `MIGRATIONS_SQL` в `bot/db/models.py` добавь:

```python
    "ALTER TABLE users ADD COLUMN profile_notes TEXT",
```

- [ ] **Step 4: Add query functions to queries.py**

Добавь в конец `bot/db/queries.py`:

```python
async def get_user_by_phone(phone: str) -> dict | None:
    """Get user by phone number. Returns None if not found."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE phone = ?", (phone,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def create_user_with_phone(phone: str, telegram_id: str) -> int:
    """Create user with phone as primary identifier + telegram platform link. Returns user_id."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "INSERT INTO users (phone, is_guest) VALUES (?, 1)",
            (phone,),
        )
        user_id = cursor.lastrowid
        await db.execute(
            "INSERT OR IGNORE INTO user_platforms (user_id, platform, platform_id) VALUES (?, 'telegram', ?)",
            (user_id, str(telegram_id)),
        )
        await db.commit()
        return user_id


async def ensure_platform_link(user_id: int, platform: str, platform_id: str) -> None:
    """Create platform→user link if it doesn't exist yet. Idempotent."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT OR IGNORE INTO user_platforms (user_id, platform, platform_id) VALUES (?, ?, ?)",
            (user_id, platform, str(platform_id)),
        )
        await db.commit()
```

- [ ] **Step 5: Run tests**

```bash
python -m pytest tests/test_queries.py::test_get_user_by_phone tests/test_queries.py::test_ensure_platform_link tests/test_queries.py::test_profile_notes -v
```

Expected: 3 passed

- [ ] **Step 6: Run full suite**

```bash
python -m pytest tests/ -q
```

Expected: все тесты pass (287 + 3 новых)

- [ ] **Step 7: Commit**

```bash
git add bot/db/models.py bot/db/queries.py tests/test_queries.py
git commit -m "feat: add profile_notes migration, get_user_by_phone, create_user_with_phone, ensure_platform_link"
```

---

### Task 2: Bot — save profile_notes on confirm

**Files:**
- Modify: `bot/handlers/onboarding.py`
- Modify: `tests/test_onboarding.py`

- [ ] **Step 1: Write failing test**

В `tests/test_onboarding.py` найди или добавь тест. Добавь в конец файла:

```python
@pytest.mark.asyncio
async def test_profile_notes_saved_on_confirm(tmp_db):
    """profile_notes must contain the raw free-text entered by the user."""
    from unittest.mock import AsyncMock, MagicMock, patch
    from bot.db.database import init_db
    from bot.db.queries import get_or_create_user_by_platform, get_user_by_id

    await init_db()
    user = await get_or_create_user_by_platform("telegram", "42", "tester")

    update = MagicMock()
    update.message.text = "Всё верно ✓"
    update.message.reply_text = AsyncMock()
    context = MagicMock()
    context.user_data = {
        "user_id": user["id"],
        "raw_profile_text": "Не ем молочку и морепродукты, работаю у Адмиралтейства",
        "parsed_profile": None,
    }

    from bot.handlers.onboarding import step_profile_confirm
    with patch("bot.handlers.onboarding.set_user_guest_flag", new_callable=AsyncMock):
        with patch("bot.handlers.onboarding.update_user_profile", new_callable=AsyncMock) as mock_upd:
            await step_profile_confirm(update, context)

    # Check profile_notes was passed
    calls_kwargs = [call.kwargs for call in mock_upd.call_args_list]
    calls_flat = {k: v for d in calls_kwargs for k, v in d.items()}
    assert "profile_notes" in calls_flat
    assert calls_flat["profile_notes"] == "Не ем молочку и морепродукты, работаю у Адмиралтейства"
```

- [ ] **Step 2: Run test to verify it fails**

```bash
python -m pytest tests/test_onboarding.py::test_profile_notes_saved_on_confirm -v
```

Expected: FAIL — `AssertionError: 'profile_notes' not in calls_flat`

- [ ] **Step 3: Save raw text in reg_profile_text**

В `bot/handlers/onboarding.py` найди функцию `reg_profile_text` (строка ~302) и добавь сохранение raw текста:

```python
async def reg_profile_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    await update.message.reply_text("Обрабатываю...", reply_markup=ReplyKeyboardRemove())

    parsed = await parse_profile_text(text)
    context.user_data["parsed_profile"] = parsed
    context.user_data["raw_profile_text"] = text          # ← добавить эту строку

    confirmation_text = format_profile_for_confirmation(parsed)
    await update.message.reply_text(
        confirmation_text,
        reply_markup=_confirm_keyboard(),
    )
    return REG_PROFILE_CONFIRM
```

- [ ] **Step 4: Save profile_notes in step_profile_confirm**

В `bot/handlers/onboarding.py` найди `step_profile_confirm` (строка ~317). В блоке `if parsed:` добавь `profile_notes` к первому вызову `update_user_profile`:

```python
    if parsed:
        # TODO: trusted_venues not persisted — no DB column yet (planned for future task)
        await update_user_profile(
            user_id,
            restrictions=json.dumps(parsed.restrictions, ensure_ascii=False),
            preferred_cuisines=json.dumps(parsed.cuisines, ensure_ascii=False),
            onboarding_done=1,
            profile_notes=context.user_data.get("raw_profile_text", ""),  # ← добавить
        )
```

И в ветке `else` (когда parsed is None):

```python
    else:
        await update_user_profile(
            user_id,
            onboarding_done=1,
            profile_notes=context.user_data.get("raw_profile_text", ""),  # ← добавить
        )
```

- [ ] **Step 5: Run test**

```bash
python -m pytest tests/test_onboarding.py::test_profile_notes_saved_on_confirm -v
```

Expected: PASS

- [ ] **Step 6: Run full suite**

```bash
python -m pytest tests/ -q
```

Expected: все pass

- [ ] **Step 7: Commit**

```bash
git add bot/handlers/onboarding.py tests/test_onboarding.py
git commit -m "feat: save raw profile text as profile_notes on confirm"
```

---

### Task 3: API schemas

**Files:**
- Modify: `api/schemas.py`

Тесты для схем неактуальны (Pydantic валидирует сам себя) — они покрыты в Task 4.

- [ ] **Step 1: Добавь новые схемы в api/schemas.py**

Добавь в конец файла `api/schemas.py`:

```python
class AuthPhoneRequest(BaseModel):
    phone: str
    telegram_id: str


class ProfileResponse(BaseModel):
    id: int
    phone: str | None = None
    username: str | None = None
    is_guest: int = 1
    onboarding_done: int = 0
    preferred_cuisines: list[str] = []
    restrictions: list[str] = []
    budget_min: int = 0
    budget_max: int = 2000
    home_address: str | None = None
    home_lat: float | None = None
    home_lon: float | None = None
    work_address: str | None = None
    work_lat: float | None = None
    work_lon: float | None = None
    profile_notes: str | None = None
    consent_terms: int = 0
    consent_data: int = 0
    consent_food_prefs: int = 0
    consent_marketing: int = 0


class ProfileUpdate(BaseModel):
    preferred_cuisines: list[str] | None = None
    restrictions: list[str] | None = None
    budget_max: int | None = None
    home_address: str | None = None
    work_address: str | None = None
    profile_notes: str | None = None
    is_guest: int | None = None
    onboarding_done: int | None = None
    consent_terms: int | None = None
    consent_data: int | None = None
    consent_food_prefs: int | None = None
    consent_marketing: int | None = None


class ParseProfileRequest(BaseModel):
    text: str


class ParseProfileResponse(BaseModel):
    restrictions: list[str] = []
    cuisines: list[str] = []
    work_address: str | None = None
    home_address: str | None = None
    trusted_venues: list[str] = []
    notes: str | None = None
```

- [ ] **Step 2: Commit**

```bash
git add api/schemas.py
git commit -m "feat: add AuthPhoneRequest, ProfileResponse, ProfileUpdate, ParseProfile schemas"
```

---

### Task 4: API endpoints

**Files:**
- Modify: `api/app.py`
- Create: `tests/test_api_profile.py`

- [ ] **Step 1: Write failing tests**

Создай `tests/test_api_profile.py`:

```python
import json
import pytest
from httpx import AsyncClient, ASGITransport


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def app_with_db(tmp_path, monkeypatch):
    import sys
    db_path = str(tmp_path / "test.db")
    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("TELEGRAM_TOKEN", "dummy")
    monkeypatch.setenv("CLAUDE_PROXY_API_KEY", "dummy")
    sys.modules.pop("config", None)
    import config
    monkeypatch.setattr(config, "DB_PATH", db_path)
    import bot.db.database as db_module
    monkeypatch.setattr(db_module, "config", config)
    db_module._db_path = None

    from api.app import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.mark.anyio
async def test_auth_phone_creates_user(app_with_db):
    resp = await app_with_db.post(
        "/api/auth/phone",
        json={"phone": "+79001112233", "telegram_id": "9876543"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["phone"] == "+79001112233"
    assert data["is_new"] is True


@pytest.mark.anyio
async def test_auth_phone_idempotent(app_with_db):
    payload = {"phone": "+79001112233", "telegram_id": "9876543"}
    r1 = await app_with_db.post("/api/auth/phone", json=payload)
    r2 = await app_with_db.post("/api/auth/phone", json=payload)
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r2.json()["is_new"] is False


@pytest.mark.anyio
async def test_get_profile_404_unknown(app_with_db):
    resp = await app_with_db.get(
        "/api/profile", headers={"X-Telegram-User-Id": "0000000"}
    )
    assert resp.status_code == 404


@pytest.mark.anyio
async def test_get_profile_returns_data(app_with_db):
    await app_with_db.post(
        "/api/auth/phone",
        json={"phone": "+79005551122", "telegram_id": "1111111"},
    )
    resp = await app_with_db.get(
        "/api/profile", headers={"X-Telegram-User-Id": "1111111"}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["phone"] == "+79005551122"
    assert "preferred_cuisines" in data
    assert "work_address" in data
    assert "profile_notes" in data


@pytest.mark.anyio
async def test_put_profile_updates_fields(app_with_db):
    await app_with_db.post(
        "/api/auth/phone",
        json={"phone": "+79002223344", "telegram_id": "2222222"},
    )
    resp = await app_with_db.put(
        "/api/profile",
        headers={"X-Telegram-User-Id": "2222222"},
        json={
            "preferred_cuisines": ["итальянская", "японская"],
            "restrictions": ["без молочки"],
            "consent_terms": 1,
            "consent_data": 1,
            "profile_notes": "Работаю у метро Невский",
        },
    )
    assert resp.status_code == 200

    profile = await app_with_db.get(
        "/api/profile", headers={"X-Telegram-User-Id": "2222222"}
    )
    data = profile.json()
    assert "итальянская" in data["preferred_cuisines"]
    assert data["consent_terms"] == 1
    assert data["profile_notes"] == "Работаю у метро Невский"


@pytest.mark.anyio
async def test_parse_profile_endpoint(app_with_db, monkeypatch):
    from bot.services import profile_parser
    from bot.services.profile_parser import ParsedProfile

    async def mock_parse(text):
        return ParsedProfile(
            restrictions=["no_dairy"],
            cuisines=["italian"],
            work_address="Невский пр., 1",
        )

    monkeypatch.setattr(profile_parser, "parse_profile_text", mock_parse)

    resp = await app_with_db.post(
        "/api/profile/parse",
        json={"text": "не ем молочку, работаю на Невском"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "no_dairy" in data["restrictions"]
    assert data["work_address"] == "Невский пр., 1"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_api_profile.py -v
```

Expected: FAIL — `404 Not Found` или `ImportError` (endpoints не существуют)

- [ ] **Step 3: Add helper function and new endpoints to api/app.py**

В `api/app.py` добавь импорты в секцию импортов вверху файла. Найди строку `from bot.db.queries import (` и обнови:

```python
from bot.db.queries import (
    get_user_by_platform,
    get_user_by_phone,
    create_user_with_phone,
    ensure_platform_link,
    get_venues_all,
    update_user_profile,
    update_user_consents,
    update_work_location,
)
from bot.db.database import init_db
from api.schemas import (
    RecommendRequest, RecommendResponse,
    FeedbackRequest,
    AuthPhoneRequest, ProfileResponse, ProfileUpdate,
    ParseProfileRequest, ParseProfileResponse,
)
```

Добавь вспомогательную функцию сразу после строки `app.add_middleware(...)`:

```python
async def _get_user_by_tg_header(request: Request) -> dict | None:
    tg_id = request.headers.get("X-Telegram-User-Id")
    if not tg_id:
        return None
    return await get_user_by_platform("telegram", str(tg_id))
```

Добавь импорт `Request` из fastapi: замени строку `from fastapi import FastAPI, HTTPException` на:

```python
from fastapi import FastAPI, HTTPException, Request
```

Добавь новые endpoints после раздела `# ---------- User profile ----------`:

```python
# ---------- Unified profile (phone-based) ----------

@app.post("/api/auth/phone")
async def auth_phone(req: AuthPhoneRequest):
    """Register or find user by phone. Returns profile + is_new flag."""
    user = await get_user_by_phone(req.phone)
    is_new = user is None
    if is_new:
        user_id = await create_user_with_phone(req.phone, req.telegram_id)
    else:
        user_id = user["id"]
        await ensure_platform_link(user_id, "telegram", req.telegram_id)

    from bot.db.queries import get_user_by_id
    user = await get_user_by_id(user_id)
    return _build_profile_response(user, is_new=is_new)


@app.get("/api/profile")
async def get_profile(request: Request):
    """Get current user profile by Telegram ID header."""
    user = await _get_user_by_tg_header(request)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return _build_profile_response(user)


@app.put("/api/profile")
async def update_profile_endpoint(request: Request, data: ProfileUpdate):
    """Update current user profile fields."""
    user = await _get_user_by_tg_header(request)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    updates: dict = {}
    if data.preferred_cuisines is not None:
        updates["preferred_cuisines"] = json.dumps(data.preferred_cuisines, ensure_ascii=False)
    if data.restrictions is not None:
        updates["restrictions"] = json.dumps(data.restrictions, ensure_ascii=False)
    if data.budget_max is not None:
        updates["budget_max"] = data.budget_max
    if data.profile_notes is not None:
        updates["profile_notes"] = data.profile_notes
    if data.is_guest is not None:
        updates["is_guest"] = data.is_guest
    if data.onboarding_done is not None:
        updates["onboarding_done"] = data.onboarding_done

    # Consents
    consent_updates = {}
    for field in ("consent_terms", "consent_data", "consent_food_prefs", "consent_marketing"):
        val = getattr(data, field)
        if val is not None:
            consent_updates[field] = val
    if consent_updates:
        await update_user_consents(user["id"], **{
            "consent_terms": consent_updates.get("consent_terms", user.get("consent_terms", 0)),
            "consent_data": consent_updates.get("consent_data", user.get("consent_data", 0)),
            "consent_food_prefs": consent_updates.get("consent_food_prefs", user.get("consent_food_prefs", 0)),
            "consent_marketing": consent_updates.get("consent_marketing", user.get("consent_marketing", 0)),
        })

    # Geocode addresses
    if data.home_address is not None:
        from bot.services.geocoder import geocode_address
        result = await geocode_address(data.home_address)
        if result:
            lat, lon, display = result
            updates["home_address"] = display
            updates["home_lat"] = lat
            updates["home_lon"] = lon
        else:
            updates["home_address"] = data.home_address

    if data.work_address is not None:
        from bot.services.geocoder import geocode_address
        result = await geocode_address(data.work_address)
        if result:
            lat, lon, display = result
            await update_work_location(user["id"], lat=lat, lon=lon, address=display)
        else:
            await update_work_location(user["id"], lat=None, lon=None, address=data.work_address)

    if updates:
        await update_user_profile(user["id"], **updates)

    return {"status": "ok"}


@app.post("/api/profile/parse", response_model=ParseProfileResponse)
async def parse_profile_endpoint(req: ParseProfileRequest):
    """AI-parse free-form text into structured profile fields."""
    from bot.services.profile_parser import parse_profile_text
    parsed = await parse_profile_text(req.text)
    return ParseProfileResponse(
        restrictions=parsed.restrictions,
        cuisines=parsed.cuisines,
        work_address=parsed.work_address,
        home_address=parsed.home_address,
        trusted_venues=parsed.trusted_venues,
        notes=parsed.notes,
    )
```

Добавь вспомогательную функцию `_build_profile_response` перед новыми endpoints:

```python
def _build_profile_response(user: dict, is_new: bool = False) -> dict:
    def parse_json_list(raw) -> list[str]:
        if not raw:
            return []
        try:
            val = json.loads(raw) if isinstance(raw, str) else raw
            return val if isinstance(val, list) else []
        except Exception:
            return []

    result = {
        "id": user["id"],
        "phone": user.get("phone"),
        "username": user.get("username"),
        "is_guest": user.get("is_guest", 1),
        "onboarding_done": user.get("onboarding_done", 0),
        "preferred_cuisines": parse_json_list(user.get("preferred_cuisines")),
        "restrictions": parse_json_list(user.get("restrictions")),
        "budget_min": user.get("budget_min", 0),
        "budget_max": user.get("budget_max", 2000),
        "home_address": user.get("home_address"),
        "home_lat": user.get("home_lat"),
        "home_lon": user.get("home_lon"),
        "work_address": user.get("work_address"),
        "work_lat": user.get("work_lat"),
        "work_lon": user.get("work_lon"),
        "profile_notes": user.get("profile_notes"),
        "consent_terms": user.get("consent_terms", 0),
        "consent_data": user.get("consent_data", 0),
        "consent_food_prefs": user.get("consent_food_prefs", 0),
        "consent_marketing": user.get("consent_marketing", 0),
    }
    if is_new:
        result["is_new"] = True
    else:
        result["is_new"] = False
    return result
```

- [ ] **Step 4: Run tests**

```bash
python -m pytest tests/test_api_profile.py -v
```

Expected: 6 passed

- [ ] **Step 5: Run full suite**

```bash
python -m pytest tests/ -q
```

Expected: все pass

- [ ] **Step 6: Commit**

```bash
git add api/app.py api/schemas.py tests/test_api_profile.py
git commit -m "feat: add /api/auth/phone, /api/profile GET/PUT, /api/profile/parse endpoints"
```

---

### Task 5: Webapp — обновить api/client.ts

**Files:**
- Modify: `webapp/src/api/client.ts`

Тестирование: `cd webapp && npm run build` — должно собраться без ошибок TypeScript.

- [ ] **Step 1: Полностью замени содержимое webapp/src/api/client.ts**

```typescript
const BASE = '/api'

function getTelegramUserId(): string | null {
  try {
    const tg = (window as any).Telegram?.WebApp
    return tg?.initDataUnsafe?.user?.id?.toString() ?? null
  } catch {
    return null
  }
}

function authHeaders(): HeadersInit {
  const h: HeadersInit = { 'Content-Type': 'application/json' }
  const uid = getTelegramUserId()
  if (uid) h['X-Telegram-User-Id'] = uid
  return h
}

export interface UserProfile {
  id: number
  phone: string | null
  username: string | null
  is_guest: number
  onboarding_done: number
  preferred_cuisines: string[]
  restrictions: string[]
  budget_min: number
  budget_max: number
  home_address: string | null
  home_lat: number | null
  home_lon: number | null
  work_address: string | null
  work_lat: number | null
  work_lon: number | null
  profile_notes: string | null
  consent_terms: number
  consent_data: number
  consent_food_prefs: number
  consent_marketing: number
  is_new?: boolean
}

export interface ParsedProfile {
  restrictions: string[]
  cuisines: string[]
  work_address: string | null
  home_address: string | null
  trusted_venues: string[]
  notes: string | null
}

export async function authPhone(
  phone: string,
  telegramId: string,
): Promise<UserProfile> {
  const res = await fetch(`${BASE}/auth/phone`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ phone, telegram_id: telegramId }),
  })
  if (!res.ok) throw new Error(`auth/phone failed: ${res.status}`)
  return res.json()
}

export async function getProfile(): Promise<UserProfile> {
  const res = await fetch(`${BASE}/profile`, { headers: authHeaders() })
  if (res.status === 404) throw new NotFoundError('profile not found')
  if (!res.ok) throw new Error(`getProfile failed: ${res.status}`)
  return res.json()
}

export async function updateProfile(data: Partial<{
  preferred_cuisines: string[]
  restrictions: string[]
  budget_max: number
  home_address: string
  work_address: string
  profile_notes: string
  is_guest: number
  onboarding_done: number
  consent_terms: number
  consent_data: number
  consent_food_prefs: number
  consent_marketing: number
}>): Promise<void> {
  const res = await fetch(`${BASE}/profile`, {
    method: 'PUT',
    headers: authHeaders(),
    body: JSON.stringify(data),
  })
  if (!res.ok) throw new Error(`updateProfile failed: ${res.status}`)
}

export async function parseProfileText(text: string): Promise<ParsedProfile> {
  const res = await fetch(`${BASE}/profile/parse`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ text }),
  })
  if (!res.ok) throw new Error(`parseProfile failed: ${res.status}`)
  return res.json()
}

export async function recommend(lat: number, lon: number, query: string) {
  const res = await fetch(`${BASE}/recommend`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ lat, lon, query }),
  })
  return res.json()
}

export async function getHistory() {
  const res = await fetch(`${BASE}/history`, { headers: authHeaders() })
  return res.json()
}

export async function sendFeedback(venue_name: string, rating: number) {
  const res = await fetch(`${BASE}/feedback`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ venue_name, rating }),
  })
  return res.json()
}

export interface DetailedFeedbackPayload {
  venue_name: string
  overall: string
  fit: string
  choice: string
  negative_reason: string | null
}

export async function sendDetailedFeedback(payload: DetailedFeedbackPayload) {
  const res = await fetch(`${BASE}/feedback/detailed`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify(payload),
  })
  return res.json()
}

export async function getVenue(venueId: number) {
  const res = await fetch(`${BASE}/venues/${venueId}`, { headers: authHeaders() })
  return res.json()
}

export async function confirmVisit(venue_id: number) {
  const res = await fetch(`${BASE}/visit/confirm`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ venue_id }),
  })
  return res.json()
}

export class NotFoundError extends Error {}
```

- [ ] **Step 2: Проверь сборку**

```bash
cd food-concierge/webapp && npm run build 2>&1 | tail -20
```

Expected: `✓ built in` без ошибок TypeScript

- [ ] **Step 3: Commit**

```bash
cd ..
git add webapp/src/api/client.ts
git commit -m "feat: webapp — new unified API client with phone auth, profile CRUD, parse"
```

---

### Task 6: Webapp — Onboarding.tsx

**Files:**
- Create: `webapp/src/screens/Onboarding.tsx`

- [ ] **Step 1: Создай webapp/src/screens/Onboarding.tsx**

```typescript
import { useState } from 'react'
import { authPhone, updateProfile } from '../api/client'

const CUISINE_OPTIONS = [
  'Русская', 'Итальянская', 'Японская', 'Грузинская', 'Узбекская',
  'Китайская', 'Корейская', 'Мексиканская', 'Французская', 'Американская',
]

const RESTRICTION_OPTIONS = [
  'Без глютена', 'Без лактозы', 'Вегетарианское', 'Веганское',
  'Без орехов', 'Халяль', 'Кошерное', 'Без сахара',
]

type Step = 'phone' | 'consents' | 'profile'

interface Props {
  onComplete: () => void
}

function getTgWebApp(): any {
  try { return (window as any).Telegram?.WebApp } catch { return null }
}

export default function Onboarding({ onComplete }: Props) {
  const [step, setStep] = useState<Step>('phone')
  const [phoneLoading, setPhoneLoading] = useState(false)
  const [phoneError, setPhoneError] = useState('')
  const [manualPhone, setManualPhone] = useState('')
  const [showManual, setShowManual] = useState(false)

  // Consents step
  const [consentTerms, setConsentTerms] = useState(false)
  const [consentData, setConsentData] = useState(false)
  const [consentFood, setConsentFood] = useState(false)
  const [consentMarketing, setConsentMarketing] = useState(false)
  const [consentSaving, setConsentSaving] = useState(false)

  // Profile step
  const [cuisines, setCuisines] = useState<string[]>([])
  const [restrictions, setRestrictions] = useState<string[]>([])
  const [homeAddress, setHomeAddress] = useState('')
  const [workAddress, setWorkAddress] = useState('')
  const [notes, setNotes] = useState('')
  const [profileSaving, setProfileSaving] = useState(false)

  const handleRequestPhone = () => {
    const tg = getTgWebApp()
    if (tg?.requestContact) {
      setPhoneLoading(true)
      tg.onEvent('contactRequested', async (data: any) => {
        setPhoneLoading(false)
        if (data?.status === 'sent') {
          const phone = data?.response?.contact?.phone_number
          const tgId = tg.initDataUnsafe?.user?.id?.toString() ?? '0'
          if (phone) {
            try {
              await authPhone(phone, tgId)
              setStep('consents')
            } catch {
              setPhoneError('Ошибка регистрации. Попробуй ещё раз.')
            }
          } else {
            setPhoneError('Не удалось получить номер. Введи вручную.')
            setShowManual(true)
          }
        } else {
          setPhoneError('Телефон не передан. Введи вручную.')
          setShowManual(true)
        }
      })
      tg.requestContact()
    } else {
      setShowManual(true)
    }
  }

  const handleManualPhone = async () => {
    if (!manualPhone.trim()) return
    setPhoneLoading(true)
    try {
      const tg = getTgWebApp()
      const tgId = tg?.initDataUnsafe?.user?.id?.toString() ?? '0'
      await authPhone(manualPhone.trim(), tgId)
      setStep('consents')
    } catch {
      setPhoneError('Ошибка. Проверь номер и попробуй ещё раз.')
    }
    setPhoneLoading(false)
  }

  const handleConsents = async () => {
    setConsentSaving(true)
    try {
      await updateProfile({
        consent_terms: consentTerms ? 1 : 0,
        consent_data: consentData ? 1 : 0,
        consent_food_prefs: consentFood ? 1 : 0,
        consent_marketing: consentMarketing ? 1 : 0,
      })
      setStep('profile')
    } catch { /* ignore — proceed anyway */ }
    setConsentSaving(false)
  }

  const handleProfileSave = async () => {
    setProfileSaving(true)
    try {
      await updateProfile({
        preferred_cuisines: cuisines,
        restrictions,
        home_address: homeAddress || undefined,
        work_address: workAddress || undefined,
        profile_notes: notes || undefined,
        onboarding_done: 1,
        is_guest: 0,
      })
      onComplete()
    } catch { onComplete() /* proceed even on error */ }
    setProfileSaving(false)
  }

  const toggleChip = (list: string[], item: string, setter: (v: string[]) => void) => {
    setter(list.includes(item) ? list.filter(x => x !== item) : [...list, item])
  }

  if (step === 'phone') {
    return (
      <div className="p-4 min-h-screen flex flex-col justify-center">
        <h1 className="text-2xl font-bold text-[#9f402d] mb-2">Food Concierge</h1>
        <p className="text-gray-600 mb-8">Сохраним профиль — рекомендации станут точнее.</p>

        {!showManual ? (
          <button
            onClick={handleRequestPhone}
            disabled={phoneLoading}
            className="w-full bg-[#9f402d] text-white py-3 rounded-lg font-medium disabled:opacity-50 mb-3"
          >
            {phoneLoading ? 'Ожидание...' : '📱 Поделиться номером'}
          </button>
        ) : (
          <div className="mb-3">
            <input
              type="tel"
              placeholder="+7 900 123 45 67"
              value={manualPhone}
              onChange={e => setManualPhone(e.target.value)}
              className="w-full border border-gray-300 rounded-lg p-3 mb-2"
            />
            <button
              onClick={handleManualPhone}
              disabled={phoneLoading}
              className="w-full bg-[#9f402d] text-white py-3 rounded-lg font-medium disabled:opacity-50"
            >
              {phoneLoading ? 'Сохраняю...' : 'Продолжить'}
            </button>
          </div>
        )}

        {phoneError && <p className="text-red-500 text-sm mt-2">{phoneError}</p>}

        {!showManual && (
          <button
            onClick={() => setShowManual(true)}
            className="text-sm text-gray-500 underline mt-2"
          >
            Ввести номер вручную
          </button>
        )}
      </div>
    )
  }

  if (step === 'consents') {
    return (
      <div className="p-4 pb-24">
        <h2 className="text-xl font-bold mb-6">Согласия</h2>

        {[
          { label: 'Принимаю пользовательское соглашение', val: consentTerms, set: setConsentTerms, required: true },
          { label: 'Соглашаюсь на обработку данных для работы сервиса', val: consentData, set: setConsentData, required: true },
          { label: 'Разрешаю учитывать мои пожелания по еде и ограничения', val: consentFood, set: setConsentFood, required: false },
          { label: 'Хочу получать рекомендации и обновления сервиса', val: consentMarketing, set: setConsentMarketing, required: false },
        ].map(({ label, val, set, required }) => (
          <label key={label} className="flex items-start gap-3 mb-4 cursor-pointer">
            <input
              type="checkbox"
              checked={val}
              onChange={e => set(e.target.checked)}
              className="mt-1 w-5 h-5 accent-[#9f402d]"
            />
            <span className="text-sm text-gray-700">
              {label}
              {required && <span className="text-red-500 ml-1">*</span>}
            </span>
          </label>
        ))}

        <button
          onClick={handleConsents}
          disabled={!consentTerms || !consentData || consentSaving}
          className="w-full bg-[#9f402d] text-white py-3 rounded-lg font-medium disabled:opacity-50"
        >
          {consentSaving ? 'Сохраняю...' : 'Продолжить'}
        </button>
      </div>
    )
  }

  // step === 'profile'
  return (
    <div className="p-4 pb-28">
      <h2 className="text-xl font-bold mb-2">Расскажите о себе</h2>
      <p className="text-gray-500 text-sm mb-6">Можно пропустить и заполнить позже в профиле.</p>

      <section className="mb-5">
        <h3 className="font-medium mb-2">Любимые кухни</h3>
        <div className="flex flex-wrap gap-2">
          {CUISINE_OPTIONS.map(c => (
            <button key={c} onClick={() => toggleChip(cuisines, c, setCuisines)}
              className={`px-3 py-1.5 rounded-full text-sm border transition-colors ${
                cuisines.includes(c) ? 'bg-[#9f402d] text-white border-[#9f402d]' : 'bg-white border-gray-300 text-gray-700'
              }`}>
              {c}
            </button>
          ))}
        </div>
      </section>

      <section className="mb-5">
        <h3 className="font-medium mb-2">Ограничения</h3>
        <div className="flex flex-wrap gap-2">
          {RESTRICTION_OPTIONS.map(r => (
            <button key={r} onClick={() => toggleChip(restrictions, r, setRestrictions)}
              className={`px-3 py-1.5 rounded-full text-sm border transition-colors ${
                restrictions.includes(r) ? 'bg-[#9f402d] text-white border-[#9f402d]' : 'bg-white border-gray-300 text-gray-700'
              }`}>
              {r}
            </button>
          ))}
        </div>
      </section>

      <section className="mb-4">
        <h3 className="font-medium mb-2">🏠 Адрес дома</h3>
        <input type="text" value={homeAddress} onChange={e => setHomeAddress(e.target.value)}
          placeholder="ул. Ленина, 5, Москва"
          className="w-full border border-gray-300 rounded-lg p-3 text-sm" />
      </section>

      <section className="mb-4">
        <h3 className="font-medium mb-2">💼 Адрес работы</h3>
        <input type="text" value={workAddress} onChange={e => setWorkAddress(e.target.value)}
          placeholder="Адмиралтейство, СПБ"
          className="w-full border border-gray-300 rounded-lg p-3 text-sm" />
      </section>

      <section className="mb-6">
        <h3 className="font-medium mb-2">📝 Заметки</h3>
        <textarea value={notes} onChange={e => setNotes(e.target.value)}
          placeholder="Доверяю ресторанам Новикова, не ем острое..."
          className="w-full border border-gray-300 rounded-lg p-3 text-sm h-20" />
      </section>

      <button onClick={handleProfileSave} disabled={profileSaving}
        className="w-full bg-[#9f402d] text-white py-3 rounded-lg font-medium disabled:opacity-50">
        {profileSaving ? 'Сохраняю...' : 'Готово'}
      </button>

      <button onClick={onComplete} className="w-full text-sm text-gray-400 mt-3 py-2">
        Пропустить
      </button>
    </div>
  )
}
```

- [ ] **Step 2: Проверь сборку**

```bash
cd food-concierge/webapp && npm run build 2>&1 | tail -10
```

Expected: `✓ built in` без TypeScript ошибок

- [ ] **Step 3: Commit**

```bash
cd ..
git add webapp/src/screens/Onboarding.tsx
git commit -m "feat: webapp — Onboarding screen (phone → consents → profile)"
```

---

### Task 7: Webapp — onboarding gate в App.tsx

**Files:**
- Modify: `webapp/src/App.tsx`

- [ ] **Step 1: Обнови webapp/src/App.tsx**

Добавь `useEffect` и состояние onboarding. Найди в файле строку:
```typescript
import { useState, useRef } from 'react'
```
Замени на:
```typescript
import { useState, useRef, useEffect } from 'react'
```

Добавь импорт Onboarding и NotFoundError:
```typescript
import Onboarding from './screens/Onboarding'
import { getProfile, NotFoundError } from './api/client'
```

В теле компонента `App` сразу после объявления стейтов добавь:

```typescript
  const [authChecked, setAuthChecked] = useState(false)
  const [needsOnboarding, setNeedsOnboarding] = useState(false)

  useEffect(() => {
    getProfile()
      .then(() => {
        setAuthChecked(true)
      })
      .catch((err) => {
        if (err instanceof NotFoundError) {
          setNeedsOnboarding(true)
        }
        setAuthChecked(true)
      })
  }, [])
```

В начале `renderContent()` добавь проверку до существующей логики:

```typescript
  const renderContent = () => {
    if (!authChecked) {
      return (
        <div className="flex items-center justify-center min-h-screen">
          <div className="animate-spin w-8 h-8 border-4 border-[var(--terracotta)] border-t-transparent rounded-full" />
        </div>
      )
    }

    if (needsOnboarding) {
      return <Onboarding onComplete={() => setNeedsOnboarding(false)} />
    }

    // ... остальной код renderContent остаётся без изменений
```

- [ ] **Step 2: Проверь сборку**

```bash
cd food-concierge/webapp && npm run build 2>&1 | tail -10
```

Expected: `✓ built in`

- [ ] **Step 3: Commit**

```bash
cd ..
git add webapp/src/App.tsx
git commit -m "feat: webapp — onboarding gate on app mount (check profile → show onboarding if 404)"
```

---

### Task 8: Webapp — Profile.tsx с адресами и заметками

**Files:**
- Modify: `webapp/src/screens/Profile.tsx`

- [ ] **Step 1: Полностью замени webapp/src/screens/Profile.tsx**

```typescript
import { useEffect, useState } from 'react'
import { getProfile, updateProfile } from '../api/client'

const CUISINE_OPTIONS = [
  'Русская', 'Итальянская', 'Японская', 'Грузинская', 'Узбекская',
  'Китайская', 'Корейская', 'Мексиканская', 'Индийская', 'Тайская',
  'Французская', 'Американская', 'Вьетнамская',
]

const RESTRICTION_OPTIONS = [
  'Без глютена', 'Без лактозы', 'Вегетарианское', 'Веганское',
  'Без орехов', 'Халяль', 'Кошерное', 'Без сахара',
]

const BUDGET_OPTIONS = [
  { label: 'До 500₽', value: 500 },
  { label: 'До 700₽', value: 700 },
  { label: 'До 1000₽', value: 1000 },
  { label: 'До 1500₽', value: 1500 },
  { label: 'До 2500₽', value: 2500 },
  { label: 'Без лимита', value: 0 },
]

export default function Profile() {
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)

  const [cuisines, setCuisines] = useState<string[]>([])
  const [restrictions, setRestrictions] = useState<string[]>([])
  const [budget, setBudget] = useState<number>(0)
  const [homeAddress, setHomeAddress] = useState('')
  const [workAddress, setWorkAddress] = useState('')
  const [notes, setNotes] = useState('')

  useEffect(() => {
    getProfile()
      .then(data => {
        setCuisines(data.preferred_cuisines ?? [])
        setRestrictions(data.restrictions ?? [])
        setBudget(data.budget_max ?? 0)
        setHomeAddress(data.home_address ?? '')
        setWorkAddress(data.work_address ?? '')
        setNotes(data.profile_notes ?? '')
      })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  const toggleChip = (list: string[], item: string, setter: (v: string[]) => void) => {
    setter(list.includes(item) ? list.filter(x => x !== item) : [...list, item])
  }

  const handleSave = async () => {
    setSaving(true)
    setSaved(false)
    try {
      await updateProfile({
        preferred_cuisines: cuisines,
        restrictions,
        budget_max: budget || undefined,
        home_address: homeAddress || undefined,
        work_address: workAddress || undefined,
        profile_notes: notes || undefined,
      })
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
    } catch { /* ignore */ }
    setSaving(false)
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin w-8 h-8 border-4 border-[var(--terracotta)] border-t-transparent rounded-full" />
      </div>
    )
  }

  return (
    <div className="p-4 pb-24">
      <h1 className="text-xl font-bold mb-6">Профиль</h1>

      <section className="mb-6">
        <h2 className="font-medium mb-3">Любимые кухни</h2>
        <div className="flex flex-wrap gap-2">
          {CUISINE_OPTIONS.map(c => (
            <button key={c} onClick={() => toggleChip(cuisines, c, setCuisines)}
              className={`px-3 py-1.5 rounded-full text-sm border transition-colors ${
                cuisines.includes(c) ? 'bg-[var(--terracotta)] text-white border-[var(--terracotta)]' : 'bg-white border-gray-300 text-gray-700'
              }`}>
              {c}
            </button>
          ))}
        </div>
      </section>

      <section className="mb-6">
        <h2 className="font-medium mb-3">Ограничения</h2>
        <div className="flex flex-wrap gap-2">
          {RESTRICTION_OPTIONS.map(r => (
            <button key={r} onClick={() => toggleChip(restrictions, r, setRestrictions)}
              className={`px-3 py-1.5 rounded-full text-sm border transition-colors ${
                restrictions.includes(r) ? 'bg-[var(--terracotta)] text-white border-[var(--terracotta)]' : 'bg-white border-gray-300 text-gray-700'
              }`}>
              {r}
            </button>
          ))}
        </div>
      </section>

      <section className="mb-6">
        <h2 className="font-medium mb-3">Бюджет на человека</h2>
        <div className="flex flex-wrap gap-2">
          {BUDGET_OPTIONS.map(b => (
            <button key={b.value} onClick={() => setBudget(b.value)}
              className={`px-3 py-1.5 rounded-full text-sm border transition-colors ${
                budget === b.value ? 'bg-[var(--terracotta)] text-white border-[var(--terracotta)]' : 'bg-white border-gray-300 text-gray-700'
              }`}>
              {b.label}
            </button>
          ))}
        </div>
      </section>

      <section className="mb-4">
        <h2 className="font-medium mb-2">🏠 Адрес дома</h2>
        <input type="text" value={homeAddress} onChange={e => setHomeAddress(e.target.value)}
          placeholder="ул. Ленина, 5"
          className="w-full border border-gray-300 rounded-lg p-3 text-sm" />
      </section>

      <section className="mb-4">
        <h2 className="font-medium mb-2">💼 Адрес работы</h2>
        <input type="text" value={workAddress} onChange={e => setWorkAddress(e.target.value)}
          placeholder="Адмиралтейство, СПБ"
          className="w-full border border-gray-300 rounded-lg p-3 text-sm" />
      </section>

      <section className="mb-6">
        <h2 className="font-medium mb-2">📝 Заметки</h2>
        <textarea value={notes} onChange={e => setNotes(e.target.value)}
          placeholder="Доверяю ресторанам Новикова, не ем острое..."
          className="w-full border border-gray-300 rounded-lg p-3 text-sm h-20" />
      </section>

      <button onClick={handleSave} disabled={saving}
        className="w-full bg-[var(--terracotta)] text-white py-3 rounded-lg font-medium disabled:opacity-50">
        {saving ? 'Сохраняю...' : saved ? 'Сохранено!' : 'Сохранить'}
      </button>
    </div>
  )
}
```

- [ ] **Step 2: Проверь сборку**

```bash
cd food-concierge/webapp && npm run build 2>&1 | tail -10
```

Expected: `✓ built in`

- [ ] **Step 3: Commit**

```bash
cd ..
git add webapp/src/screens/Profile.tsx
git commit -m "feat: webapp Profile — add home/work address and profile notes fields"
```

---

### Task 9: Webapp — Home.tsx с кнопками Дом/Работа

**Files:**
- Modify: `webapp/src/screens/Home.tsx`

- [ ] **Step 1: Полностью замени webapp/src/screens/Home.tsx**

```typescript
import { useState, useEffect } from 'react'
import { getProfile, UserProfile } from '../api/client'

const CHIPS = [
  'Быстро поесть', 'До 1000₽', 'Для встречи',
  'Без молочки', 'С собой', 'Рядом',
]

interface HomeProps {
  onSearch: (query: string, lat: number, lon: number) => void
}

export default function Home({ onSearch }: HomeProps) {
  const [query, setQuery] = useState('')
  const [profile, setProfile] = useState<UserProfile | null>(null)

  useEffect(() => {
    getProfile().then(setProfile).catch(() => {})
  }, [])

  const requestGeoAndSearch = (q: string) => {
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        pos => onSearch(q, pos.coords.latitude, pos.coords.longitude),
        () => alert('Не удалось определить геолокацию'),
      )
    }
  }

  const searchFromSaved = (lat: number | null, lon: number | null, address: string | null, q: string) => {
    if (lat != null && lon != null) {
      onSearch(q, lat, lon)
    } else if (address) {
      // No coords — pass address as part of query
      requestGeoAndSearch(`${q} рядом с ${address}`)
    } else {
      requestGeoAndSearch(q)
    }
  }

  const hasHome = !!profile?.home_address
  const hasWork = !!profile?.work_address

  return (
    <div className="p-4">
      <h1 className="text-2xl font-bold text-[#9f402d] mb-2">Food Concierge</h1>
      <p className="text-gray-600 mb-6">Где сегодня поесть?</p>

      <input
        type="text"
        placeholder="Хочу бургер рядом..."
        value={query}
        onChange={e => setQuery(e.target.value)}
        className="w-full p-3 rounded-lg border border-gray-300 mb-4"
      />

      <button
        onClick={() => requestGeoAndSearch(query || 'посоветуй что поесть')}
        className="w-full bg-[#9f402d] text-white p-3 rounded-lg font-bold mb-4"
      >
        Подобрать
      </button>

      {(hasHome || hasWork) && (
        <div className="flex gap-2 mb-4">
          {hasHome && (
            <button
              onClick={() => searchFromSaved(
                profile!.home_lat, profile!.home_lon, profile!.home_address,
                query || 'посоветуй что поесть',
              )}
              className="flex-1 flex items-center justify-center gap-1 py-2 px-3 rounded-lg border border-gray-300 text-sm text-gray-700 bg-white"
            >
              🏠 Дом
            </button>
          )}
          {hasWork && (
            <button
              onClick={() => searchFromSaved(
                profile!.work_lat, profile!.work_lon, profile!.work_address,
                query || 'посоветуй что поесть',
              )}
              className="flex-1 flex items-center justify-center gap-1 py-2 px-3 rounded-lg border border-gray-300 text-sm text-gray-700 bg-white"
            >
              💼 Работа
            </button>
          )}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {CHIPS.map(chip => (
          <button key={chip} onClick={() => requestGeoAndSearch(chip)}
            className="px-3 py-2 rounded-full bg-[#fefccf] border border-[#795900] text-sm">
            {chip}
          </button>
        ))}
      </div>
    </div>
  )
}
```

- [ ] **Step 2: Проверь сборку**

```bash
cd food-concierge/webapp && npm run build 2>&1 | tail -10
```

Expected: `✓ built in`

- [ ] **Step 3: Run full Python test suite**

```bash
cd ..
python -m pytest tests/ -q
```

Expected: все pass

- [ ] **Step 4: Commit**

```bash
git add webapp/src/screens/Home.tsx
git commit -m "feat: webapp Home — Дом/Работа quick buttons from saved profile addresses"
```

---

### Task 10: Push

- [ ] **Step 1: Push**

```bash
git push origin main
```
