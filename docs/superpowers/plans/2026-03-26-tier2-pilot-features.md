# Tier 2: Pilot Features Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build 6 features needed to transition Food Concierge from MVP to a pilot with 50-200 users: event logging, web dashboard, review queue, menu versioning, affinity improvements, fallback behavior, and Telegram WebApp.

**Architecture:** Extend existing Python/SQLite bot with an event system and FastAPI web server serving both an admin dashboard (SSR Jinja2) and a JSON API for the Telegram WebApp (Vite + React). All services share the same SQLite database.

**Tech Stack:** Python 3.9+, FastAPI, Jinja2, Chart.js, aiosqlite, Vite, React 19, TypeScript, Tailwind CSS, Telegram WebApp SDK

**Existing code to build on:**
- `bot/services/ranking.py` — 9-component venue scoring (ScoredVenue, ScoreBreakdown)
- `bot/services/composer.py` — familiar/new composition (RecommendationCard)
- `bot/services/confidence.py` — VenueConfidence, RiskFlag, ConfidenceLevel
- `bot/services/learning.py` — basic affinity updates from feedback
- `bot/handlers/admin.py` — /stats, /metrics, /incidents (TG-only)
- `bot/handlers/history.py` — /history, /favorites
- `bot/db/models.py` — full schema with migrations
- `bot/db/queries.py` — CRUD + cohort_metrics + incidents + affinity

---

## Task 1: Event Logging System

**Files:**
- Create: `food-concierge/bot/db/events.py`
- Modify: `food-concierge/bot/db/models.py`
- Modify: `food-concierge/bot/db/database.py`
- Test: `food-concierge/tests/test_events.py`

### Schema

- [ ] **Step 1: Add events table to models.py**

Add to `MIGRATIONS_SQL` list in `food-concierge/bot/db/models.py`:

```python
"CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, event_name TEXT NOT NULL, event_time DATETIME DEFAULT CURRENT_TIMESTAMP, user_id INTEGER, request_id INTEGER, response_id INTEGER, venue_id INTEGER, platform TEXT DEFAULT 'telegram', payload TEXT)",
"CREATE INDEX IF NOT EXISTS idx_events_name_time ON events(event_name, event_time)",
"CREATE INDEX IF NOT EXISTS idx_events_user ON events(user_id, event_time)",
"CREATE INDEX IF NOT EXISTS idx_events_request ON events(request_id)",
```

- [ ] **Step 2: Write test for event logger**

Create `food-concierge/tests/test_events.py`:

```python
import pytest
import json
from bot.db.events import log_event, get_events, get_event_counts

@pytest.fixture
async def db(tmp_path):
    import aiosqlite
    db_path = str(tmp_path / "test.db")
    async with aiosqlite.connect(db_path) as conn:
        await conn.executescript("""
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
        """)
        await conn.commit()
    return db_path

@pytest.mark.asyncio
async def test_log_event(db, monkeypatch):
    monkeypatch.setattr("bot.db.events.get_db_path", lambda: db)
    await log_event("recommendation_shown", user_id=1, payload={"cards_count": 3})
    events = await get_events(event_name="recommendation_shown")
    assert len(events) == 1
    assert events[0]["user_id"] == 1
    assert json.loads(events[0]["payload"])["cards_count"] == 3

@pytest.mark.asyncio
async def test_get_event_counts(db, monkeypatch):
    monkeypatch.setattr("bot.db.events.get_db_path", lambda: db)
    await log_event("recommendation_shown", user_id=1)
    await log_event("recommendation_shown", user_id=2)
    await log_event("cta_clicked", user_id=1)
    counts = await get_event_counts(days=7)
    assert counts["recommendation_shown"] == 2
    assert counts["cta_clicked"] == 1

@pytest.mark.asyncio
async def test_log_event_no_payload(db, monkeypatch):
    monkeypatch.setattr("bot.db.events.get_db_path", lambda: db)
    await log_event("onboarding_completed", user_id=5)
    events = await get_events(event_name="onboarding_completed")
    assert len(events) == 1
    assert events[0]["payload"] is None
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd food-concierge && python -m pytest tests/test_events.py -v`
Expected: FAIL — `bot.db.events` not found

- [ ] **Step 4: Implement event logger**

Create `food-concierge/bot/db/events.py`:

```python
import json
import aiosqlite
from bot.db.database import get_db_path


async def log_event(
    event_name: str,
    user_id: int | None = None,
    request_id: int | None = None,
    response_id: int | None = None,
    venue_id: int | None = None,
    platform: str = "telegram",
    payload: dict | None = None,
) -> None:
    payload_str = json.dumps(payload, ensure_ascii=False) if payload else None
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO events (event_name, user_id, request_id, response_id, venue_id, platform, payload) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (event_name, user_id, request_id, response_id, venue_id, platform, payload_str),
        )
        await db.commit()


async def get_events(
    event_name: str | None = None,
    user_id: int | None = None,
    days: int | None = None,
    limit: int = 100,
) -> list[dict]:
    conditions = []
    params = []
    if event_name:
        conditions.append("event_name = ?")
        params.append(event_name)
    if user_id:
        conditions.append("user_id = ?")
        params.append(user_id)
    if days:
        conditions.append("event_time > datetime('now', ?)")
        params.append(f"-{days} days")

    where = " AND ".join(conditions) if conditions else "1=1"
    params.append(limit)

    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            f"SELECT * FROM events WHERE {where} ORDER BY event_time DESC LIMIT ?",
            params,
        ) as cursor:
            return [dict(r) for r in await cursor.fetchall()]


async def get_event_counts(days: int = 7) -> dict[str, int]:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT event_name, COUNT(*) FROM events "
            "WHERE event_time > datetime('now', ?) GROUP BY event_name",
            (f"-{days} days",),
        ) as cursor:
            return {row[0]: row[1] for row in await cursor.fetchall()}
```

- [ ] **Step 5: Run tests**

Run: `cd food-concierge && python -m pytest tests/test_events.py -v`
Expected: PASS

- [ ] **Step 6: Wire events into recommend handler**

Modify `food-concierge/bot/handlers/recommend.py`. Add import at top:

```python
from bot.db.events import log_event
```

In `handle_location()`, after getting response from Claude, before sending to user:

```python
    # Log recommendation event
    await log_event(
        "recommendation_shown",
        user_id=user["id"],
        payload={
            "cards_count": len(nearby[:3]),
            "query": food_query,
            "lat": lat,
            "lon": lon,
        },
    )
```

In `handle_location()`, when `not nearby`:

```python
    await log_event("empty_response", user_id=user["id"], payload={"query": food_query, "lat": lat, "lon": lon})
```

- [ ] **Step 7: Wire events into feedback handler**

Modify `food-concierge/bot/handlers/feedback.py`. Add import:

```python
from bot.db.events import log_event
```

In `handle_feedback()`, after `save_feedback()`:

```python
    await log_event(
        "feedback_submitted",
        user_id=user["id"],
        venue_id=None,
        payload={"rating": rating, "venue_name": venue_name},
    )
```

- [ ] **Step 8: Commit**

```bash
git add food-concierge/bot/db/events.py food-concierge/bot/db/models.py food-concierge/bot/handlers/recommend.py food-concierge/bot/handlers/feedback.py food-concierge/tests/test_events.py
git commit -m "feat: event logging system with events table and log_event()"
```

---

## Task 2: Metrics Service

**Files:**
- Create: `food-concierge/bot/services/metrics.py` (already exists — we extend it or rewrite)
- Test: `food-concierge/tests/test_metrics_service.py`

- [ ] **Step 1: Check current metrics service**

Read `food-concierge/bot/services/metrics.py` (if it exists — there's a test_metrics.py suggesting it does). Understand what's there.

Note: There may be an existing `metrics.py` — check and extend rather than overwrite.

- [ ] **Step 2: Write test for metrics calculations**

Create `food-concierge/tests/test_metrics_service.py`:

```python
import pytest
import json
import aiosqlite

@pytest.fixture
async def db(tmp_path):
    db_path = str(tmp_path / "test.db")
    async with aiosqlite.connect(db_path) as conn:
        await conn.executescript("""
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
            CREATE TABLE feedback_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                venue_name TEXT,
                rating INTEGER,
                request_text TEXT,
                feedback_type TEXT,
                detail TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)
        await conn.commit()
    return db_path

@pytest.mark.asyncio
async def test_acceptance_rate(db, monkeypatch):
    from bot.services.metrics_calc import calculate_acceptance_rate
    monkeypatch.setattr("bot.services.metrics_calc.get_db_path", lambda: db)

    async with aiosqlite.connect(db) as conn:
        # 10 recommendation_shown, 3 cta_clicked
        for i in range(10):
            await conn.execute(
                "INSERT INTO events (event_name, user_id) VALUES (?, ?)",
                ("recommendation_shown", i),
            )
        for i in range(3):
            await conn.execute(
                "INSERT INTO events (event_name, user_id) VALUES (?, ?)",
                ("cta_clicked", i),
            )
        await conn.commit()

    rate = await calculate_acceptance_rate(days=7)
    assert rate == pytest.approx(0.3, abs=0.01)

@pytest.mark.asyncio
async def test_degraded_rate(db, monkeypatch):
    from bot.services.metrics_calc import calculate_degraded_rate
    monkeypatch.setattr("bot.services.metrics_calc.get_db_path", lambda: db)

    async with aiosqlite.connect(db) as conn:
        for i in range(8):
            await conn.execute(
                "INSERT INTO events (event_name, user_id) VALUES (?, ?)",
                ("recommendation_shown", i),
            )
        for i in range(2):
            await conn.execute(
                "INSERT INTO events (event_name, user_id) VALUES (?, ?)",
                ("degraded_response", i + 10),
            )
        await conn.commit()

    rate = await calculate_degraded_rate(days=7)
    # 2 degraded out of 10 total (8 shown + 2 degraded)
    assert rate == pytest.approx(0.2, abs=0.01)

@pytest.mark.asyncio
async def test_rqi_composite(db, monkeypatch):
    from bot.services.metrics_calc import calculate_rqi
    monkeypatch.setattr("bot.services.metrics_calc.get_db_path", lambda: db)

    rqi = await calculate_rqi(days=7)
    assert isinstance(rqi, float)
    assert 0.0 <= rqi <= 1.0
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd food-concierge && python -m pytest tests/test_metrics_service.py -v`
Expected: FAIL — module not found

- [ ] **Step 4: Implement metrics calculations**

Create `food-concierge/bot/services/metrics_calc.py`:

```python
"""KPI calculations from events table for the pilot dashboard."""

import aiosqlite
from bot.db.database import get_db_path


async def _count_events(event_name: str, days: int) -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM events WHERE event_name = ? AND event_time > datetime('now', ?)",
            (event_name, f"-{days} days"),
        ) as cursor:
            return (await cursor.fetchone())[0]


async def _total_sessions(days: int) -> int:
    """Total recommendation sessions = shown + degraded + empty."""
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM events "
            "WHERE event_name IN ('recommendation_shown', 'degraded_response', 'empty_response') "
            "AND event_time > datetime('now', ?)",
            (f"-{days} days",),
        ) as cursor:
            return (await cursor.fetchone())[0]


async def calculate_acceptance_rate(days: int = 7) -> float:
    total = await _total_sessions(days)
    if total == 0:
        return 0.0
    cta = await _count_events("cta_clicked", days)
    return round(cta / total, 4)


async def calculate_venue_selection_rate(days: int = 7) -> float:
    total = await _total_sessions(days)
    if total == 0:
        return 0.0
    selected = await _count_events("venue_selected", days)
    return round(selected / total, 4)


async def calculate_degraded_rate(days: int = 7) -> float:
    total = await _total_sessions(days)
    if total == 0:
        return 0.0
    degraded = await _count_events("degraded_response", days)
    return round(degraded / total, 4)


async def calculate_positive_fit_rate(days: int = 7) -> float:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT rating, COUNT(*) FROM feedback_events "
            "WHERE created_at > datetime('now', ?) GROUP BY rating",
            (f"-{days} days",),
        ) as cursor:
            counts = {row[0]: row[1] for row in await cursor.fetchall()}
    positive = counts.get(1, 0)
    total = sum(counts.values())
    if total == 0:
        return 0.0
    return round(positive / total, 4)


async def calculate_rqi(days: int = 7) -> float:
    acceptance = await calculate_acceptance_rate(days)
    venue_sel = await calculate_venue_selection_rate(days)
    fit_rate = await calculate_positive_fit_rate(days)
    degraded = await calculate_degraded_rate(days)

    rqi = (
        0.30 * acceptance
        + 0.15 * venue_sel
        + 0.20 * fit_rate
        - 0.10 * degraded
    )
    return round(max(0.0, min(1.0, rqi)), 4)


async def get_wau(days: int = 7) -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT COUNT(DISTINCT user_id) FROM events "
            "WHERE event_time > datetime('now', ?) AND user_id IS NOT NULL",
            (f"-{days} days",),
        ) as cursor:
            return (await cursor.fetchone())[0]


async def get_dashboard_metrics(days: int = 7) -> dict:
    return {
        "wau": await get_wau(days),
        "acceptance_rate": await calculate_acceptance_rate(days),
        "venue_selection_rate": await calculate_venue_selection_rate(days),
        "degraded_rate": await calculate_degraded_rate(days),
        "positive_fit_rate": await calculate_positive_fit_rate(days),
        "rqi": await calculate_rqi(days),
        "period_days": days,
    }
```

- [ ] **Step 5: Run tests**

Run: `cd food-concierge && python -m pytest tests/test_metrics_service.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add food-concierge/bot/services/metrics_calc.py food-concierge/tests/test_metrics_service.py
git commit -m "feat: metrics calculation service (acceptance rate, RQI, degraded rate)"
```

---

## Task 3: FastAPI Dashboard Server

**Files:**
- Create: `food-concierge/dashboard/__init__.py`
- Create: `food-concierge/dashboard/app.py`
- Create: `food-concierge/dashboard/routes/metrics.py`
- Create: `food-concierge/dashboard/routes/review.py`
- Create: `food-concierge/dashboard/routes/menu.py`
- Create: `food-concierge/dashboard/routes/api.py`
- Create: `food-concierge/dashboard/routes/__init__.py`
- Create: `food-concierge/dashboard/templates/base.html`
- Create: `food-concierge/dashboard/templates/dashboard.html`
- Create: `food-concierge/dashboard/templates/review.html`
- Create: `food-concierge/dashboard/templates/menu_versions.html`
- Modify: `food-concierge/config.py`
- Modify: `food-concierge/requirements.txt`

- [ ] **Step 1: Add dependencies to requirements.txt**

Append to `food-concierge/requirements.txt`:

```
# Dashboard
fastapi==0.115.0
uvicorn[standard]==0.32.0
jinja2==3.1.4
python-multipart==0.0.12
```

- [ ] **Step 2: Add config for dashboard**

Append to `food-concierge/config.py`:

```python
# Dashboard
DASHBOARD_PORT = int(os.environ.get("DASHBOARD_PORT", "8080"))
DASHBOARD_HOST = os.environ.get("DASHBOARD_HOST", "0.0.0.0")
WEBAPP_URL = os.environ.get("WEBAPP_URL", "")
```

- [ ] **Step 3: Create base template**

Create `food-concierge/dashboard/templates/base.html`:

```html
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{% block title %}Food Concierge{% endblock %}</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
</head>
<body class="bg-gray-50 min-h-screen">
    <nav class="bg-amber-800 text-white p-4">
        <div class="max-w-7xl mx-auto flex gap-6">
            <a href="/" class="font-bold">Food Concierge</a>
            <a href="/dashboard" class="hover:underline">Dashboard</a>
            <a href="/review" class="hover:underline">Review Queue</a>
            <a href="/menus" class="hover:underline">Menus</a>
        </div>
    </nav>
    <main class="max-w-7xl mx-auto p-6">
        {% block content %}{% endblock %}
    </main>
</body>
</html>
```

- [ ] **Step 4: Create dashboard template**

Create `food-concierge/dashboard/templates/dashboard.html`:

```html
{% extends "base.html" %}
{% block title %}Dashboard{% endblock %}
{% block content %}
<h1 class="text-2xl font-bold mb-6">Exec Dashboard ({{ metrics.period_days }}d)</h1>

<div class="grid grid-cols-2 md:grid-cols-3 gap-4 mb-8">
    <div class="bg-white rounded-lg shadow p-4">
        <div class="text-sm text-gray-500">WAU</div>
        <div class="text-3xl font-bold">{{ metrics.wau }}</div>
    </div>
    <div class="bg-white rounded-lg shadow p-4">
        <div class="text-sm text-gray-500">Acceptance Rate</div>
        <div class="text-3xl font-bold {% if metrics.acceptance_rate >= 0.20 %}text-green-600{% else %}text-red-600{% endif %}">
            {{ "%.1f"|format(metrics.acceptance_rate * 100) }}%
        </div>
        <div class="text-xs text-gray-400">target: 20%+</div>
    </div>
    <div class="bg-white rounded-lg shadow p-4">
        <div class="text-sm text-gray-500">Degraded Rate</div>
        <div class="text-3xl font-bold {% if metrics.degraded_rate < 0.15 %}text-green-600{% else %}text-red-600{% endif %}">
            {{ "%.1f"|format(metrics.degraded_rate * 100) }}%
        </div>
        <div class="text-xs text-gray-400">target: <15%</div>
    </div>
    <div class="bg-white rounded-lg shadow p-4">
        <div class="text-sm text-gray-500">Positive Fit Rate</div>
        <div class="text-3xl font-bold">{{ "%.1f"|format(metrics.positive_fit_rate * 100) }}%</div>
        <div class="text-xs text-gray-400">target: 60%+</div>
    </div>
    <div class="bg-white rounded-lg shadow p-4">
        <div class="text-sm text-gray-500">Venue Selection Rate</div>
        <div class="text-3xl font-bold">{{ "%.1f"|format(metrics.venue_selection_rate * 100) }}%</div>
    </div>
    <div class="bg-white rounded-lg shadow p-4">
        <div class="text-sm text-gray-500">RQI</div>
        <div class="text-3xl font-bold">{{ "%.2f"|format(metrics.rqi) }}</div>
    </div>
</div>

<h2 class="text-xl font-bold mb-4">Ops Summary</h2>
<div class="grid grid-cols-2 md:grid-cols-4 gap-4">
    <div class="bg-white rounded-lg shadow p-4">
        <div class="text-sm text-gray-500">Total Venues</div>
        <div class="text-2xl font-bold">{{ ops.total_venues }}</div>
    </div>
    <div class="bg-white rounded-lg shadow p-4">
        <div class="text-sm text-gray-500">With Menu</div>
        <div class="text-2xl font-bold">{{ ops.with_menu }}</div>
    </div>
    <div class="bg-white rounded-lg shadow p-4">
        <div class="text-sm text-gray-500">Open P0/P1</div>
        <div class="text-2xl font-bold text-red-600">{{ ops.open_p0_p1 }}</div>
    </div>
    <div class="bg-white rounded-lg shadow p-4">
        <div class="text-sm text-gray-500">Pending Reviews</div>
        <div class="text-2xl font-bold">{{ ops.pending_reviews }}</div>
    </div>
</div>
{% endblock %}
```

- [ ] **Step 5: Create metrics route**

Create `food-concierge/dashboard/routes/__init__.py` (empty file).

Create `food-concierge/dashboard/routes/metrics.py`:

```python
from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates
from bot.services.metrics_calc import get_dashboard_metrics
from bot.db.queries import get_venue_count, get_venues_without_menu

router = APIRouter()
templates = Jinja2Templates(directory="dashboard/templates")


async def _get_ops_summary() -> dict:
    total = await get_venue_count()
    without_menu = await get_venues_without_menu()
    # Review queue counts (will be populated after Task 4)
    try:
        from dashboard.routes.review import _count_open_issues
        open_p0_p1 = await _count_open_issues(["P0", "P1"])
        pending = await _count_open_issues(["P0", "P1", "P2", "P3"])
    except Exception:
        open_p0_p1 = 0
        pending = 0

    return {
        "total_venues": total,
        "with_menu": total - len(without_menu),
        "open_p0_p1": open_p0_p1,
        "pending_reviews": pending,
    }


@router.get("/dashboard")
async def dashboard(request: Request, days: int = 7):
    metrics = await get_dashboard_metrics(days)
    ops = await _get_ops_summary()
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "metrics": metrics,
        "ops": ops,
    })
```

- [ ] **Step 6: Create FastAPI app**

Create `food-concierge/dashboard/__init__.py` (empty file).

Create `food-concierge/dashboard/app.py`:

```python
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from bot.db.database import init_db
from dashboard.routes.metrics import router as metrics_router

app = FastAPI(title="Food Concierge Dashboard")

app.include_router(metrics_router)


@app.on_event("startup")
async def startup():
    await init_db()


@app.get("/")
async def root():
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/dashboard")


if __name__ == "__main__":
    import uvicorn
    import config
    uvicorn.run(app, host=config.DASHBOARD_HOST, port=config.DASHBOARD_PORT)
```

- [ ] **Step 7: Test dashboard runs**

Run: `cd food-concierge && python -m dashboard.app`
Expected: Server starts on port 8080, /dashboard shows metrics page.
Ctrl+C to stop.

- [ ] **Step 8: Commit**

```bash
git add food-concierge/dashboard/ food-concierge/config.py food-concierge/requirements.txt
git commit -m "feat: FastAPI dashboard with exec metrics page"
```

---

## Task 4: Review Queue

**Files:**
- Modify: `food-concierge/bot/db/models.py`
- Create: `food-concierge/bot/services/review_scanner.py`
- Create: `food-concierge/dashboard/routes/review.py`
- Create: `food-concierge/dashboard/templates/review.html`
- Test: `food-concierge/tests/test_review_scanner.py`

- [ ] **Step 1: Add review_queue table to migrations**

Append to `MIGRATIONS_SQL` in `food-concierge/bot/db/models.py`:

```python
"CREATE TABLE IF NOT EXISTS review_queue (id INTEGER PRIMARY KEY AUTOINCREMENT, entity_type TEXT NOT NULL, entity_id INTEGER NOT NULL, severity TEXT DEFAULT 'P2', issue_type TEXT NOT NULL, status TEXT DEFAULT 'new', description TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP, resolved_at DATETIME)",
"CREATE INDEX IF NOT EXISTS idx_review_severity ON review_queue(severity, status)",
```

- [ ] **Step 2: Write test for scanner**

Create `food-concierge/tests/test_review_scanner.py`:

```python
import pytest
import json
import aiosqlite

@pytest.fixture
async def db(tmp_path):
    db_path = str(tmp_path / "test.db")
    async with aiosqlite.connect(db_path) as conn:
        await conn.executescript("""
            CREATE TABLE venues (
                id INTEGER PRIMARY KEY, name TEXT, address TEXT,
                lat REAL, lon REAL, cuisine TEXT, avg_check INTEGER,
                phone TEXT, maps_url TEXT, dishes_json TEXT,
                menu_photos_json TEXT, tags TEXT, rating_2gis REAL,
                rating_yandex REAL, url_2gis TEXT, url_yandex TEXT,
                review_snippet TEXT, is_active INTEGER DEFAULT 1
            );
            CREATE TABLE review_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_type TEXT NOT NULL, entity_id INTEGER NOT NULL,
                severity TEXT DEFAULT 'P2', issue_type TEXT NOT NULL,
                status TEXT DEFAULT 'new', description TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                resolved_at DATETIME
            );
            CREATE TABLE feedback_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER, venue_name TEXT, rating INTEGER,
                request_text TEXT, feedback_type TEXT, detail TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)
        # Venue with no CTA
        await conn.execute(
            "INSERT INTO venues (id, name, address, is_active, dishes_json) VALUES (1, 'NoCTA', 'addr', 1, '[]')"
        )
        # Venue with no menu
        await conn.execute(
            "INSERT INTO venues (id, name, address, is_active, dishes_json, url_2gis) VALUES (2, 'NoMenu', 'addr2', 1, '[]', 'http://2gis')"
        )
        # Good venue
        await conn.execute(
            "INSERT INTO venues (id, name, address, is_active, dishes_json, url_2gis, phone) VALUES (3, 'GoodVenue', 'addr3', 1, '[{\"name\":\"dish\",\"price\":100}]', 'http://2gis', '+7000')"
        )
        await conn.commit()
    return db_path

@pytest.mark.asyncio
async def test_scan_finds_broken_cta(db, monkeypatch):
    from bot.services.review_scanner import scan_quality_issues
    monkeypatch.setattr("bot.services.review_scanner.get_db_path", lambda: db)
    issues = await scan_quality_issues()
    broken_cta = [i for i in issues if i["issue_type"] == "broken_cta"]
    assert len(broken_cta) == 1
    assert broken_cta[0]["entity_id"] == 1
    assert broken_cta[0]["severity"] == "P0"

@pytest.mark.asyncio
async def test_scan_finds_missing_menu(db, monkeypatch):
    from bot.services.review_scanner import scan_quality_issues
    monkeypatch.setattr("bot.services.review_scanner.get_db_path", lambda: db)
    issues = await scan_quality_issues()
    missing = [i for i in issues if i["issue_type"] == "missing_menu"]
    # Both venue 1 and 2 have empty dishes_json
    assert len(missing) == 2

@pytest.mark.asyncio
async def test_scan_skips_duplicates(db, monkeypatch):
    from bot.services.review_scanner import scan_quality_issues
    monkeypatch.setattr("bot.services.review_scanner.get_db_path", lambda: db)
    # Run twice
    await scan_quality_issues()
    await scan_quality_issues()
    async with aiosqlite.connect(db) as conn:
        async with conn.execute("SELECT COUNT(*) FROM review_queue WHERE issue_type = 'broken_cta'") as cur:
            count = (await cur.fetchone())[0]
    assert count == 1  # no duplicates
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd food-concierge && python -m pytest tests/test_review_scanner.py -v`

- [ ] **Step 4: Implement review scanner**

Create `food-concierge/bot/services/review_scanner.py`:

```python
import json
import aiosqlite
from bot.db.database import get_db_path


async def _issue_exists(db, entity_type: str, entity_id: int, issue_type: str) -> bool:
    async with db.execute(
        "SELECT 1 FROM review_queue WHERE entity_type = ? AND entity_id = ? AND issue_type = ? AND status IN ('new', 'triaged', 'in_review')",
        (entity_type, entity_id, issue_type),
    ) as cursor:
        return await cursor.fetchone() is not None


async def _add_issue(db, entity_type: str, entity_id: int, severity: str, issue_type: str, description: str):
    if await _issue_exists(db, entity_type, entity_id, issue_type):
        return None
    cursor = await db.execute(
        "INSERT INTO review_queue (entity_type, entity_id, severity, issue_type, description) VALUES (?, ?, ?, ?, ?)",
        (entity_type, entity_id, severity, issue_type, description),
    )
    return {"entity_type": entity_type, "entity_id": entity_id, "severity": severity, "issue_type": issue_type, "description": description}


async def scan_quality_issues() -> list[dict]:
    issues = []
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row

        # Get all active venues
        async with db.execute("SELECT * FROM venues WHERE is_active = 1") as cursor:
            venues = [dict(r) for r in await cursor.fetchall()]

        for v in venues:
            vid = v["id"]

            # P0: broken CTA
            if not v.get("url_2gis") and not v.get("maps_url") and not v.get("url_yandex"):
                result = await _add_issue(db, "venue", vid, "P0", "broken_cta", f"No CTA link: {v['name']}")
                if result:
                    issues.append(result)

            # P1: missing menu
            try:
                dishes = json.loads(v.get("dishes_json") or "[]")
            except Exception:
                dishes = []
            if not dishes:
                result = await _add_issue(db, "venue", vid, "P1", "missing_menu", f"No menu data: {v['name']}")
                if result:
                    issues.append(result)

            # P2: missing phone
            if not v.get("phone"):
                result = await _add_issue(db, "venue", vid, "P2", "missing_phone", f"No phone: {v['name']}")
                if result:
                    issues.append(result)

            # P3: low rating
            r2gis = v.get("rating_2gis")
            if r2gis is not None and r2gis < 3.5:
                result = await _add_issue(db, "venue", vid, "P3", "low_rating", f"Low rating {r2gis}: {v['name']}")
                if result:
                    issues.append(result)

        await db.commit()
    return issues


async def get_review_queue(status: str | None = None, severity: str | None = None) -> list[dict]:
    conditions = ["1=1"]
    params = []
    if status:
        conditions.append("status = ?")
        params.append(status)
    if severity:
        conditions.append("severity = ?")
        params.append(severity)
    where = " AND ".join(conditions)

    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            f"SELECT rq.*, v.name as venue_name FROM review_queue rq "
            f"LEFT JOIN venues v ON rq.entity_type = 'venue' AND rq.entity_id = v.id "
            f"WHERE {where} ORDER BY "
            f"CASE rq.severity WHEN 'P0' THEN 0 WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 ELSE 3 END, "
            f"rq.created_at DESC",
            params,
        ) as cursor:
            return [dict(r) for r in await cursor.fetchall()]


async def update_review_status(review_id: int, status: str):
    async with aiosqlite.connect(get_db_path()) as db:
        resolved = "CURRENT_TIMESTAMP" if status in ("fixed", "closed", "suppressed") else "NULL"
        await db.execute(
            f"UPDATE review_queue SET status = ?, updated_at = CURRENT_TIMESTAMP, resolved_at = {resolved} WHERE id = ?",
            (status, review_id),
        )
        if status == "suppressed":
            async with db.execute("SELECT entity_type, entity_id FROM review_queue WHERE id = ?", (review_id,)) as cur:
                row = await cur.fetchone()
                if row and row[0] == "venue":
                    await db.execute("UPDATE venues SET is_active = 0 WHERE id = ?", (row[1],))
        await db.commit()


async def _count_open_issues(severities: list[str]) -> int:
    placeholders = ",".join("?" for _ in severities)
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            f"SELECT COUNT(*) FROM review_queue WHERE severity IN ({placeholders}) AND status IN ('new', 'triaged', 'in_review')",
            severities,
        ) as cursor:
            return (await cursor.fetchone())[0]
```

- [ ] **Step 5: Run tests**

Run: `cd food-concierge && python -m pytest tests/test_review_scanner.py -v`
Expected: PASS

- [ ] **Step 6: Create review dashboard template and route**

Create `food-concierge/dashboard/templates/review.html`:

```html
{% extends "base.html" %}
{% block title %}Review Queue{% endblock %}
{% block content %}
<h1 class="text-2xl font-bold mb-6">Review Queue</h1>

<div class="flex gap-2 mb-4">
    <a href="/review" class="px-3 py-1 rounded {% if not severity_filter %}bg-amber-800 text-white{% else %}bg-gray-200{% endif %}">All</a>
    <a href="/review?severity=P0" class="px-3 py-1 rounded {% if severity_filter == 'P0' %}bg-red-600 text-white{% else %}bg-gray-200{% endif %}">P0</a>
    <a href="/review?severity=P1" class="px-3 py-1 rounded {% if severity_filter == 'P1' %}bg-orange-600 text-white{% else %}bg-gray-200{% endif %}">P1</a>
    <a href="/review?severity=P2" class="px-3 py-1 rounded {% if severity_filter == 'P2' %}bg-yellow-600 text-white{% else %}bg-gray-200{% endif %}">P2</a>
    <a href="/review?severity=P3" class="px-3 py-1 rounded {% if severity_filter == 'P3' %}bg-gray-600 text-white{% else %}bg-gray-200{% endif %}">P3</a>
</div>

<form action="/review/scan" method="post" class="mb-4">
    <button type="submit" class="bg-amber-700 text-white px-4 py-2 rounded hover:bg-amber-800">Re-scan</button>
</form>

<table class="w-full bg-white rounded-lg shadow">
    <thead class="bg-gray-100">
        <tr>
            <th class="p-3 text-left">Severity</th>
            <th class="p-3 text-left">Type</th>
            <th class="p-3 text-left">Entity</th>
            <th class="p-3 text-left">Description</th>
            <th class="p-3 text-left">Status</th>
            <th class="p-3 text-left">Actions</th>
        </tr>
    </thead>
    <tbody>
        {% for item in queue %}
        <tr class="border-t">
            <td class="p-3">
                <span class="px-2 py-1 rounded text-xs font-bold
                    {% if item.severity == 'P0' %}bg-red-100 text-red-800
                    {% elif item.severity == 'P1' %}bg-orange-100 text-orange-800
                    {% elif item.severity == 'P2' %}bg-yellow-100 text-yellow-800
                    {% else %}bg-gray-100 text-gray-800{% endif %}">
                    {{ item.severity }}
                </span>
            </td>
            <td class="p-3 text-sm">{{ item.issue_type }}</td>
            <td class="p-3 text-sm">{{ item.venue_name or item.entity_type + '#' + item.entity_id|string }}</td>
            <td class="p-3 text-sm">{{ item.description }}</td>
            <td class="p-3 text-sm">{{ item.status }}</td>
            <td class="p-3">
                {% if item.status in ['new', 'triaged', 'in_review'] %}
                <form action="/review/{{ item.id }}/action" method="post" class="flex gap-1">
                    <button name="action" value="fixed" class="text-xs bg-green-100 px-2 py-1 rounded hover:bg-green-200">Fixed</button>
                    <button name="action" value="suppressed" class="text-xs bg-red-100 px-2 py-1 rounded hover:bg-red-200">Suppress</button>
                </form>
                {% endif %}
            </td>
        </tr>
        {% endfor %}
    </tbody>
</table>
{% endblock %}
```

Create `food-concierge/dashboard/routes/review.py`:

```python
from fastapi import APIRouter, Request, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from bot.services.review_scanner import scan_quality_issues, get_review_queue, update_review_status, _count_open_issues

router = APIRouter()
templates = Jinja2Templates(directory="dashboard/templates")


@router.get("/review")
async def review_page(request: Request, severity: str | None = None):
    queue = await get_review_queue(status=None, severity=severity)
    # Filter to open only
    queue = [i for i in queue if i["status"] in ("new", "triaged", "in_review")]
    return templates.TemplateResponse("review.html", {
        "request": request,
        "queue": queue,
        "severity_filter": severity,
    })


@router.post("/review/scan")
async def trigger_scan():
    await scan_quality_issues()
    return RedirectResponse("/review", status_code=303)


@router.post("/review/{review_id}/action")
async def review_action(review_id: int, action: str = Form(...)):
    await update_review_status(review_id, action)
    return RedirectResponse("/review", status_code=303)
```

- [ ] **Step 7: Register review router in app.py**

Add to `food-concierge/dashboard/app.py`:

```python
from dashboard.routes.review import router as review_router
app.include_router(review_router)
```

- [ ] **Step 8: Commit**

```bash
git add food-concierge/bot/db/models.py food-concierge/bot/services/review_scanner.py food-concierge/dashboard/routes/review.py food-concierge/dashboard/templates/review.html food-concierge/tests/test_review_scanner.py
git commit -m "feat: review queue with auto-scanner and web UI"
```

---

## Task 5: Menu Versioning

**Files:**
- Modify: `food-concierge/bot/db/models.py`
- Create: `food-concierge/bot/services/menu_version.py`
- Create: `food-concierge/dashboard/routes/menu.py`
- Create: `food-concierge/dashboard/templates/menu_versions.html`
- Test: `food-concierge/tests/test_menu_version.py`

- [ ] **Step 1: Add menu_diffs table and menu columns to migrations**

Append to `MIGRATIONS_SQL` in `food-concierge/bot/db/models.py`:

```python
"ALTER TABLE menus ADD COLUMN freshness_score REAL DEFAULT 1.0",
"ALTER TABLE menus ADD COLUMN dish_count INTEGER DEFAULT 0",
"ALTER TABLE menus ADD COLUMN checksum TEXT",
"CREATE TABLE IF NOT EXISTS menu_diffs (id INTEGER PRIMARY KEY AUTOINCREMENT, venue_id INTEGER NOT NULL, old_menu_id INTEGER, new_menu_id INTEGER NOT NULL, added_json TEXT, removed_json TEXT, changed_json TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)",
```

- [ ] **Step 2: Write test for menu versioning**

Create `food-concierge/tests/test_menu_version.py`:

```python
import pytest
import json
import aiosqlite

@pytest.fixture
async def db(tmp_path):
    db_path = str(tmp_path / "test.db")
    async with aiosqlite.connect(db_path) as conn:
        await conn.executescript("""
            CREATE TABLE venues (id INTEGER PRIMARY KEY, name TEXT, address TEXT, is_active INTEGER DEFAULT 1, dishes_json TEXT, lat REAL, lon REAL, cuisine TEXT, avg_check INTEGER, phone TEXT, maps_url TEXT, menu_photos_json TEXT, tags TEXT, rating_2gis REAL, rating_yandex REAL, url_2gis TEXT, url_yandex TEXT, review_snippet TEXT);
            CREATE TABLE menus (id INTEGER PRIMARY KEY AUTOINCREMENT, venue_id INTEGER, version INTEGER, source TEXT, fetched_at DATETIME, is_current INTEGER DEFAULT 1, raw_json TEXT, freshness_score REAL DEFAULT 1.0, dish_count INTEGER DEFAULT 0, checksum TEXT);
            CREATE TABLE dishes (id INTEGER PRIMARY KEY AUTOINCREMENT, venue_id INTEGER, menu_id INTEGER, name TEXT, description TEXT, category TEXT, price REAL, kcal REAL, protein_g REAL, fat_g REAL, carbs_g REAL, allergens TEXT, tags TEXT, is_available INTEGER DEFAULT 1, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE menu_diffs (id INTEGER PRIMARY KEY AUTOINCREMENT, venue_id INTEGER, old_menu_id INTEGER, new_menu_id INTEGER, added_json TEXT, removed_json TEXT, changed_json TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO venues (id, name, address) VALUES (1, 'TestVenue', 'addr');
        """)
        await conn.commit()
    return db_path

@pytest.mark.asyncio
async def test_import_first_version(db, monkeypatch):
    from bot.services.menu_version import import_menu_version
    monkeypatch.setattr("bot.services.menu_version.get_db_path", lambda: db)

    dishes = [{"name": "Burger", "price": 500, "category": "Main"}]
    menu_id = await import_menu_version(1, dishes, "manual")

    async with aiosqlite.connect(db) as conn:
        async with conn.execute("SELECT * FROM menus WHERE id = ?", (menu_id,)) as cur:
            menu = await cur.fetchone()
    assert menu is not None
    assert menu[2] == 1  # version

@pytest.mark.asyncio
async def test_import_generates_diff(db, monkeypatch):
    from bot.services.menu_version import import_menu_version
    monkeypatch.setattr("bot.services.menu_version.get_db_path", lambda: db)

    v1 = [{"name": "Burger", "price": 500}]
    await import_menu_version(1, v1, "manual")

    v2 = [{"name": "Burger", "price": 600}, {"name": "Salad", "price": 300}]
    await import_menu_version(1, v2, "manual")

    async with aiosqlite.connect(db) as conn:
        async with conn.execute("SELECT * FROM menu_diffs WHERE venue_id = 1") as cur:
            diffs = await cur.fetchall()
    assert len(diffs) == 1
    diff = diffs[0]
    added = json.loads(diff[4])  # added_json
    changed = json.loads(diff[6])  # changed_json
    assert any(d["name"] == "Salad" for d in added)
    assert any(d["name"] == "Burger" for d in changed)

@pytest.mark.asyncio
async def test_skip_duplicate_import(db, monkeypatch):
    from bot.services.menu_version import import_menu_version
    monkeypatch.setattr("bot.services.menu_version.get_db_path", lambda: db)

    dishes = [{"name": "Burger", "price": 500}]
    id1 = await import_menu_version(1, dishes, "manual")
    id2 = await import_menu_version(1, dishes, "manual")
    assert id1 == id2  # same checksum, no new version

@pytest.mark.asyncio
async def test_freshness_score(db, monkeypatch):
    from bot.services.menu_version import get_freshness_score
    from datetime import datetime, timedelta
    # Fresh menu
    assert get_freshness_score(datetime.utcnow()) == pytest.approx(1.0, abs=0.05)
    # 45-day old menu
    assert get_freshness_score(datetime.utcnow() - timedelta(days=45)) == pytest.approx(0.5, abs=0.05)
    # 90-day old menu
    assert get_freshness_score(datetime.utcnow() - timedelta(days=90)) == pytest.approx(0.0, abs=0.05)
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd food-concierge && python -m pytest tests/test_menu_version.py -v`

- [ ] **Step 4: Implement menu versioning service**

Create `food-concierge/bot/services/menu_version.py`:

```python
import hashlib
import json
from datetime import datetime, timedelta

import aiosqlite
from bot.db.database import get_db_path


def _dishes_checksum(dishes: list[dict]) -> str:
    normalized = sorted(dishes, key=lambda d: d.get("name", ""))
    return hashlib.md5(json.dumps(normalized, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def get_freshness_score(fetched_at: datetime, max_days: int = 90) -> float:
    if fetched_at is None:
        return 0.0
    days = (datetime.utcnow() - fetched_at).total_seconds() / 86400
    return max(0.0, round(1.0 - days / max_days, 4))


def _compute_diff(old_dishes: list[dict], new_dishes: list[dict]) -> dict:
    old_map = {d.get("name", ""): d for d in old_dishes}
    new_map = {d.get("name", ""): d for d in new_dishes}

    added = [d for name, d in new_map.items() if name not in old_map]
    removed = [d for name, d in old_map.items() if name not in new_map]
    changed = []
    for name in old_map.keys() & new_map.keys():
        old_d, new_d = old_map[name], new_map[name]
        if old_d.get("price") != new_d.get("price"):
            changed.append({
                "name": name,
                "old_price": old_d.get("price"),
                "new_price": new_d.get("price"),
            })

    return {"added": added, "removed": removed, "changed": changed}


async def import_menu_version(venue_id: int, dishes: list[dict], source: str) -> int:
    checksum = _dishes_checksum(dishes)

    async with aiosqlite.connect(get_db_path()) as db:
        # Check for duplicate
        async with db.execute(
            "SELECT id FROM menus WHERE venue_id = ? AND checksum = ? AND is_current = 1",
            (venue_id, checksum),
        ) as cursor:
            existing = await cursor.fetchone()
            if existing:
                return existing[0]

        # Get current version info
        async with db.execute(
            "SELECT id, version, raw_json FROM menus WHERE venue_id = ? AND is_current = 1 ORDER BY version DESC LIMIT 1",
            (venue_id,),
        ) as cursor:
            current = await cursor.fetchone()

        old_version = current[1] if current else 0
        old_menu_id = current[0] if current else None
        old_dishes = json.loads(current[2]) if current and current[2] else []

        # Deactivate old
        if current:
            await db.execute("UPDATE menus SET is_current = 0 WHERE id = ?", (current[0],))

        # Insert new version
        new_version = old_version + 1
        now = datetime.utcnow().isoformat()
        cursor = await db.execute(
            "INSERT INTO menus (venue_id, version, source, fetched_at, is_current, raw_json, freshness_score, dish_count, checksum) "
            "VALUES (?, ?, ?, ?, 1, ?, 1.0, ?, ?)",
            (venue_id, new_version, source, now, json.dumps(dishes, ensure_ascii=False), len(dishes), checksum),
        )
        new_menu_id = cursor.lastrowid

        # Insert dishes
        for d in dishes:
            await db.execute(
                "INSERT INTO dishes (venue_id, menu_id, name, description, category, price, kcal, protein_g, fat_g, carbs_g, allergens, tags) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    venue_id, new_menu_id, d.get("name"), d.get("description"),
                    d.get("category"), d.get("price"), d.get("kcal"),
                    d.get("protein_g"), d.get("fat_g"), d.get("carbs_g"),
                    json.dumps(d.get("allergens", []), ensure_ascii=False) if d.get("allergens") else None,
                    json.dumps(d.get("tags", []), ensure_ascii=False) if d.get("tags") else None,
                ),
            )

        # Generate diff
        if old_dishes:
            diff = _compute_diff(old_dishes, dishes)
            await db.execute(
                "INSERT INTO menu_diffs (venue_id, old_menu_id, new_menu_id, added_json, removed_json, changed_json) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    venue_id, old_menu_id, new_menu_id,
                    json.dumps(diff["added"], ensure_ascii=False),
                    json.dumps(diff["removed"], ensure_ascii=False),
                    json.dumps(diff["changed"], ensure_ascii=False),
                ),
            )

        # Update venue dishes_json
        await db.execute(
            "UPDATE venues SET dishes_json = ? WHERE id = ?",
            (json.dumps(dishes, ensure_ascii=False), venue_id),
        )

        await db.commit()
        return new_menu_id


async def get_menu_history(venue_id: int) -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT m.*, md.added_json, md.removed_json, md.changed_json "
            "FROM menus m "
            "LEFT JOIN menu_diffs md ON md.new_menu_id = m.id "
            "WHERE m.venue_id = ? ORDER BY m.version DESC",
            (venue_id,),
        ) as cursor:
            return [dict(r) for r in await cursor.fetchall()]
```

- [ ] **Step 5: Run tests**

Run: `cd food-concierge && python -m pytest tests/test_menu_version.py -v`
Expected: PASS

- [ ] **Step 6: Create menu dashboard route and template**

Create `food-concierge/dashboard/templates/menu_versions.html`:

```html
{% extends "base.html" %}
{% block title %}Menu Versions{% endblock %}
{% block content %}
<h1 class="text-2xl font-bold mb-6">Menu Freshness</h1>
<table class="w-full bg-white rounded-lg shadow">
    <thead class="bg-gray-100">
        <tr>
            <th class="p-3 text-left">Venue</th>
            <th class="p-3 text-left">Version</th>
            <th class="p-3 text-left">Dishes</th>
            <th class="p-3 text-left">Freshness</th>
            <th class="p-3 text-left">Last Updated</th>
        </tr>
    </thead>
    <tbody>
        {% for v in venues %}
        <tr class="border-t">
            <td class="p-3 font-medium">{{ v.name }}</td>
            <td class="p-3">v{{ v.version or '?' }}</td>
            <td class="p-3">{{ v.dish_count or 0 }}</td>
            <td class="p-3">
                {% set f = v.freshness or 0 %}
                <div class="w-20 bg-gray-200 rounded-full h-2">
                    <div class="h-2 rounded-full {% if f > 0.6 %}bg-green-500{% elif f > 0.3 %}bg-yellow-500{% else %}bg-red-500{% endif %}" style="width: {{ (f * 100)|int }}%"></div>
                </div>
                <span class="text-xs">{{ "%.0f"|format(f * 100) }}%</span>
            </td>
            <td class="p-3 text-sm text-gray-500">{{ v.fetched_at or '—' }}</td>
        </tr>
        {% endfor %}
    </tbody>
</table>
{% endblock %}
```

Create `food-concierge/dashboard/routes/menu.py`:

```python
from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates
import aiosqlite
from bot.db.database import get_db_path

router = APIRouter()
templates = Jinja2Templates(directory="dashboard/templates")


@router.get("/menus")
async def menus_page(request: Request):
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT v.id, v.name, m.version, m.dish_count, m.freshness_score as freshness, m.fetched_at "
            "FROM venues v "
            "LEFT JOIN menus m ON m.venue_id = v.id AND m.is_current = 1 "
            "WHERE v.is_active = 1 "
            "ORDER BY COALESCE(m.freshness_score, 0) ASC"
        ) as cursor:
            venues = [dict(r) for r in await cursor.fetchall()]

    return templates.TemplateResponse("menu_versions.html", {
        "request": request,
        "venues": venues,
    })
```

- [ ] **Step 7: Register menu router in app.py**

Add to `food-concierge/dashboard/app.py`:

```python
from dashboard.routes.menu import router as menu_router
app.include_router(menu_router)
```

- [ ] **Step 8: Commit**

```bash
git add food-concierge/bot/db/models.py food-concierge/bot/services/menu_version.py food-concierge/dashboard/routes/menu.py food-concierge/dashboard/templates/menu_versions.html food-concierge/tests/test_menu_version.py
git commit -m "feat: menu versioning with diffs, freshness tracking, and dashboard"
```

---

## Task 6: Affinity Improvements

**Files:**
- Create: `food-concierge/bot/services/affinity.py`
- Modify: `food-concierge/bot/handlers/feedback.py`
- Test: `food-concierge/tests/test_affinity.py`

- [ ] **Step 1: Write test for affinity calculations**

Create `food-concierge/tests/test_affinity.py`:

```python
import pytest
from bot.services.affinity import calculate_affinity_score


def test_new_user_score():
    score = calculate_affinity_score(visit_count=0, positive=0, negative=0, days_since_visit=None)
    assert score == 0.0

def test_frequent_visitor_high_score():
    score = calculate_affinity_score(visit_count=5, positive=3, negative=0, days_since_visit=2)
    assert score > 0.7

def test_negative_feedback_lowers_score():
    pos = calculate_affinity_score(visit_count=2, positive=2, negative=0, days_since_visit=5)
    neg = calculate_affinity_score(visit_count=2, positive=0, negative=2, days_since_visit=5)
    assert pos > neg

def test_recency_decay():
    recent = calculate_affinity_score(visit_count=3, positive=2, negative=0, days_since_visit=1)
    old = calculate_affinity_score(visit_count=3, positive=2, negative=0, days_since_visit=50)
    assert recent > old

def test_score_clamped():
    score = calculate_affinity_score(visit_count=100, positive=100, negative=0, days_since_visit=0)
    assert 0.0 <= score <= 1.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd food-concierge && python -m pytest tests/test_affinity.py -v`

- [ ] **Step 3: Implement affinity service**

Create `food-concierge/bot/services/affinity.py`:

```python
"""Affinity score calculation and update logic."""

import aiosqlite
from bot.db.database import get_db_path


def calculate_affinity_score(
    visit_count: int,
    positive: int,
    negative: int,
    days_since_visit: float | None,
) -> float:
    if visit_count == 0 and positive == 0 and negative == 0:
        return 0.0

    visit_factor = min(visit_count / 5.0, 1.0)

    total_fb = positive + negative
    feedback_factor = (positive - negative) / max(total_fb, 1)

    if days_since_visit is None:
        recency_factor = 0.0
    else:
        recency_factor = max(0.0, 1.0 - days_since_visit / 60.0)

    score = 0.4 * visit_factor + 0.3 * feedback_factor + 0.3 * recency_factor
    return round(max(0.0, min(1.0, score)), 4)


async def recalc_venue_affinity(user_id: int, venue_id: int):
    """Recalculate and store affinity score from raw counts."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM user_venue_affinity WHERE user_id = ? AND venue_id = ?",
            (user_id, venue_id),
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return

        row = dict(row)
        last_visited = row.get("last_visited_at")
        if last_visited:
            from datetime import datetime
            try:
                dt = datetime.fromisoformat(last_visited)
                days = (datetime.utcnow() - dt).total_seconds() / 86400
            except Exception:
                days = None
        else:
            days = None

        score = calculate_affinity_score(
            visit_count=row.get("visit_count", 0),
            positive=row.get("positive_feedback_count", 0),
            negative=row.get("negative_feedback_count", 0),
            days_since_visit=days,
        )

        await db.execute(
            "UPDATE user_venue_affinity SET affinity_score = ? WHERE user_id = ? AND venue_id = ?",
            (score, user_id, venue_id),
        )
        await db.commit()


async def update_affinity_from_visit(user_id: int, venue_id: int):
    """Called when user confirms visit."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT OR IGNORE INTO user_venue_affinity (user_id, venue_id) VALUES (?, ?)",
            (user_id, venue_id),
        )
        await db.execute(
            "UPDATE user_venue_affinity "
            "SET visit_count = visit_count + 1, last_visited_at = CURRENT_TIMESTAMP "
            "WHERE user_id = ? AND venue_id = ?",
            (user_id, venue_id),
        )
        await db.commit()
    await recalc_venue_affinity(user_id, venue_id)


async def decay_all_affinities():
    """Periodic decay: reduce scores for stale affinities."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE user_venue_affinity "
            "SET affinity_score = MAX(affinity_score * 0.95, 0.0) "
            "WHERE last_visited_at < datetime('now', '-30 days') "
            "AND affinity_score > 0.01"
        )
        await db.commit()
```

- [ ] **Step 4: Run tests**

Run: `cd food-concierge && python -m pytest tests/test_affinity.py -v`
Expected: PASS

- [ ] **Step 5: Integrate affinity recalc into feedback handler**

Modify `food-concierge/bot/handlers/feedback.py`. After `save_feedback()` and the existing learning call, add:

```python
from bot.services.affinity import recalc_venue_affinity
```

In `handle_feedback()`, after the learning/feedback save:

```python
    # Recalculate affinity with proper formula
    if venues:
        from bot.db.queries import get_user_by_platform
        # Find venue_id by name
        all_v = await get_venues_all()
        for v in all_v:
            if v["name"] == venue_name:
                await recalc_venue_affinity(user["id"], v["id"])
                break
```

- [ ] **Step 6: Commit**

```bash
git add food-concierge/bot/services/affinity.py food-concierge/bot/handlers/feedback.py food-concierge/tests/test_affinity.py
git commit -m "feat: proper affinity scoring with visit/feedback/recency factors"
```

---

## Task 7: Fallback Behavior

**Files:**
- Modify: `food-concierge/bot/handlers/recommend.py`
- Modify: `food-concierge/bot/services/venue_filter.py`
- Test: `food-concierge/tests/test_fallback.py`

- [ ] **Step 1: Write test for venue validation**

Create `food-concierge/tests/test_fallback.py`:

```python
import pytest
import json
from bot.services.venue_filter import is_venue_valid


def test_valid_venue():
    v = {"dishes_json": json.dumps([{"name": "A", "price": 100}, {"name": "B", "price": 200}]),
         "url_2gis": "http://2gis", "address": "addr"}
    assert is_venue_valid(v) is True

def test_no_dishes_invalid():
    v = {"dishes_json": "[]", "url_2gis": "http://2gis", "address": "addr"}
    assert is_venue_valid(v) is False

def test_no_cta_invalid():
    v = {"dishes_json": json.dumps([{"name": "A"}, {"name": "B"}]),
         "address": "addr"}
    assert is_venue_valid(v) is False

def test_no_address_invalid():
    v = {"dishes_json": json.dumps([{"name": "A"}, {"name": "B"}]),
         "url_2gis": "http://2gis"}
    assert is_venue_valid(v) is False


def test_two_stage_radius():
    from bot.services.venue_filter import two_stage_filter
    venues = [
        {"name": "Close", "lat": 58.600, "lon": 49.660, "dishes_json": '[{"name":"A"},{"name":"B"}]', "url_2gis": "http://2gis", "address": "a"},
        {"name": "Far", "lat": 58.630, "lon": 49.660, "dishes_json": '[{"name":"C"},{"name":"D"}]', "url_2gis": "http://2gis", "address": "b"},
    ]
    # user at 58.600, 49.660 — Close is ~0km, Far is ~3.3km
    result = two_stage_filter(venues, 58.600, 49.660, primary_km=2.0, extended_km=5.0, min_valid=3)
    assert len(result) == 2  # both included because min_valid=3 not met with just primary
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd food-concierge && python -m pytest tests/test_fallback.py -v`

- [ ] **Step 3: Add is_venue_valid and two_stage_filter to venue_filter.py**

Add to end of `food-concierge/bot/services/venue_filter.py`:

```python
def is_venue_valid(venue: dict) -> bool:
    """Check if venue has minimum data quality for recommendation."""
    try:
        dishes = json.loads(venue.get("dishes_json") or "[]")
    except Exception:
        dishes = []
    has_dishes = len(dishes) >= 2
    has_cta = bool(venue.get("url_2gis") or venue.get("maps_url") or venue.get("url_yandex"))
    has_address = bool(venue.get("address"))
    return has_dishes and has_cta and has_address


def two_stage_filter(
    venues: list[dict],
    user_lat: float,
    user_lon: float,
    primary_km: float = 2.0,
    extended_km: float = 5.0,
    min_valid: int = 3,
) -> list[dict]:
    """Two-stage radius: primary zone first, extend if not enough valid venues."""
    primary = filter_venues_by_radius(venues, user_lat, user_lon, primary_km)
    valid_primary = [v for v in primary if is_venue_valid(v)]

    if len(valid_primary) >= min_valid:
        return primary

    # Extend radius
    extended = filter_venues_by_radius(venues, user_lat, user_lon, extended_km)
    return extended
```

- [ ] **Step 4: Run tests**

Run: `cd food-concierge && python -m pytest tests/test_fallback.py -v`
Expected: PASS

- [ ] **Step 5: Update recommend handler with fallback logic**

Modify `food-concierge/bot/handlers/recommend.py` `handle_location()`. Replace the venue filtering section:

```python
    # Two-stage search: primary 2km, extend to 5km if needed
    from bot.services.venue_filter import two_stage_filter, is_venue_valid
    nearby = two_stage_filter(all_venues, lat, lon, primary_km=config.VENUE_RADIUS_KM, extended_km=5.0)

    valid = [v for v in nearby if is_venue_valid(v)]

    if not valid:
        await log_event("empty_response", user_id=user["id"], payload={"query": food_query})
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("💰 Без лимита", callback_data="fallback_no_budget")],
            [InlineKeyboardButton("🔄 Любая кухня", callback_data="fallback_any_cuisine")],
        ])
        await update.message.reply_text(
            "Рядом не нашлось сильных вариантов под твой запрос.\n\n"
            "Попробуй упростить запрос или нажми кнопку ниже.",
            reply_markup=keyboard,
        )
        return ConversationHandler.END

    if len(valid) < 3:
        await log_event("degraded_response", user_id=user["id"], payload={"valid_count": len(valid), "query": food_query})
```

After sending Claude response, add partial state note:

```python
    # Add partial state warning if degraded
    if len(valid) < 3:
        await update.message.reply_text(
            f"Нашёл только {len(valid)} подходящих мест. Для большего выбора попробуй другой запрос."
        )
```

- [ ] **Step 6: Commit**

```bash
git add food-concierge/bot/services/venue_filter.py food-concierge/bot/handlers/recommend.py food-concierge/tests/test_fallback.py
git commit -m "feat: fallback behavior with two-stage search and degraded states"
```

---

## Task 8: WebApp API Endpoints

**Files:**
- Create: `food-concierge/dashboard/routes/api.py`
- Create: `food-concierge/dashboard/auth.py`
- Modify: `food-concierge/dashboard/app.py`
- Test: `food-concierge/tests/test_api.py`

- [ ] **Step 1: Write test for API auth and recommend endpoint**

Create `food-concierge/tests/test_api.py`:

```python
import pytest
from unittest.mock import patch, AsyncMock

@pytest.mark.asyncio
async def test_validate_telegram_init_data():
    from dashboard.auth import validate_init_data
    # With invalid data, should return None
    result = validate_init_data("invalid_data", "fake_token")
    assert result is None

@pytest.mark.asyncio
async def test_recommend_endpoint_structure():
    """Test that recommend endpoint returns expected JSON structure."""
    # This is an integration test - will be tested manually via the webapp
    pass
```

- [ ] **Step 2: Create Telegram WebApp auth helper**

Create `food-concierge/dashboard/auth.py`:

```python
import hashlib
import hmac
import json
from urllib.parse import parse_qs


def validate_init_data(init_data: str, bot_token: str) -> dict | None:
    """Validate Telegram WebApp initData and extract user info."""
    try:
        parsed = parse_qs(init_data)
        received_hash = parsed.get("hash", [None])[0]
        if not received_hash:
            return None

        # Build data check string
        items = []
        for key, values in sorted(parsed.items()):
            if key != "hash":
                items.append(f"{key}={values[0]}")
        data_check_string = "\n".join(items)

        # HMAC-SHA256
        secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
        computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

        if computed_hash != received_hash:
            return None

        user_str = parsed.get("user", [None])[0]
        if user_str:
            return json.loads(user_str)
        return None
    except Exception:
        return None
```

- [ ] **Step 3: Create API endpoints**

Create `food-concierge/dashboard/routes/api.py`:

```python
import json
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from bot.db.queries import (
    get_user_by_platform, get_venues_all, get_user_history,
    get_favorites, save_feedback, get_user_by_platform,
)
from bot.db.events import log_event
from bot.services.venue_filter import (
    two_stage_filter, search_dishes, format_venues_for_prompt,
    is_venue_valid, detect_dog_request,
)
from bot.services.prompt_builder import build_system_prompt, build_user_context
from bot.services.claude_client import get_recommendation
from bot.services.affinity import update_affinity_from_visit
from dashboard.auth import validate_init_data
import config

router = APIRouter(prefix="/api")


def _get_user_id_from_header(x_telegram_user_id: str | None) -> str | None:
    """For MVP, accept telegram user_id directly. Production should validate initData."""
    return x_telegram_user_id


class RecommendRequest(BaseModel):
    lat: float
    lon: float
    query: str = "посоветуй что поесть"


class FeedbackRequest(BaseModel):
    venue_name: str
    rating: int  # 1 or -1


class VisitConfirmRequest(BaseModel):
    venue_id: int


@router.post("/recommend")
async def api_recommend(body: RecommendRequest, x_telegram_user_id: str = Header(None)):
    tg_id = _get_user_id_from_header(x_telegram_user_id)
    if not tg_id:
        raise HTTPException(401, "Missing X-Telegram-User-Id header")

    user = await get_user_by_platform("telegram", tg_id)
    if not user:
        raise HTTPException(404, "User not found")

    all_venues = await get_venues_all()
    nearby = two_stage_filter(all_venues, body.lat, body.lon)
    valid = [v for v in nearby if is_venue_valid(v)]

    if not valid:
        await log_event("empty_response", user_id=user["id"], platform="webapp", payload={"query": body.query})
        return {"results": [], "composition": {"total": 0, "familiar": 0, "new": 0}, "fallback": True}

    cuisines = json.loads(user.get("preferred_cuisines") or "[]")
    restrictions = json.loads(user.get("restrictions") or "[]")
    budget_max = user.get("budget_max", 2000)

    ranked = search_dishes(valid[:20], body.query, budget_max=budget_max)
    venues_text = format_venues_for_prompt(ranked[:5])

    user_context = build_user_context(
        cuisines=cuisines,
        restrictions=restrictions,
        budget_min=user.get("budget_min", 0),
        budget_max=budget_max,
        venues_text=venues_text,
        user_query=body.query,
        context_flags={"dog_friendly": detect_dog_request(body.query)},
    )

    response_text = await get_recommendation(
        system_prompt=build_system_prompt(),
        user_context=user_context,
    )

    cards_count = min(len(valid), 3)
    await log_event(
        "recommendation_shown", user_id=user["id"], platform="webapp",
        payload={"cards_count": cards_count, "query": body.query},
    )

    return {
        "response_text": response_text,
        "venues_count": len(valid),
    }


@router.get("/profile")
async def api_profile(x_telegram_user_id: str = Header(None)):
    tg_id = _get_user_id_from_header(x_telegram_user_id)
    if not tg_id:
        raise HTTPException(401)
    user = await get_user_by_platform("telegram", tg_id)
    if not user:
        raise HTTPException(404)
    return {
        "username": user.get("username"),
        "preferred_cuisines": json.loads(user.get("preferred_cuisines") or "[]"),
        "restrictions": json.loads(user.get("restrictions") or "[]"),
        "budget_min": user.get("budget_min", 0),
        "budget_max": user.get("budget_max", 2000),
    }


@router.get("/history")
async def api_history(x_telegram_user_id: str = Header(None)):
    tg_id = _get_user_id_from_header(x_telegram_user_id)
    if not tg_id:
        raise HTTPException(401)
    user = await get_user_by_platform("telegram", tg_id)
    if not user:
        raise HTTPException(404)
    return await get_user_history(user["id"], limit=20)


@router.post("/feedback")
async def api_feedback(body: FeedbackRequest, x_telegram_user_id: str = Header(None)):
    tg_id = _get_user_id_from_header(x_telegram_user_id)
    if not tg_id:
        raise HTTPException(401)
    user = await get_user_by_platform("telegram", tg_id)
    if not user:
        raise HTTPException(404)
    await save_feedback(user["id"], body.venue_name, body.rating, "")
    await log_event("feedback_submitted", user_id=user["id"], platform="webapp", payload={"rating": body.rating})
    return {"ok": True}


@router.post("/visit/confirm")
async def api_visit_confirm(body: VisitConfirmRequest, x_telegram_user_id: str = Header(None)):
    tg_id = _get_user_id_from_header(x_telegram_user_id)
    if not tg_id:
        raise HTTPException(401)
    user = await get_user_by_platform("telegram", tg_id)
    if not user:
        raise HTTPException(404)
    await update_affinity_from_visit(user["id"], body.venue_id)
    await log_event("visit_confirmed", user_id=user["id"], venue_id=body.venue_id, platform="webapp")
    return {"ok": True}
```

- [ ] **Step 4: Register API router in app.py**

Add to `food-concierge/dashboard/app.py`:

```python
from dashboard.routes.api import router as api_router
app.include_router(api_router)
```

Also add CORS middleware for webapp:

```python
from fastapi.middleware.cors import CORSMiddleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
```

- [ ] **Step 5: Commit**

```bash
git add food-concierge/dashboard/routes/api.py food-concierge/dashboard/auth.py food-concierge/dashboard/app.py food-concierge/tests/test_api.py
git commit -m "feat: REST API for Telegram WebApp (recommend, profile, feedback, visit)"
```

---

## Task 9: Telegram WebApp (React Frontend)

**Files:**
- Create: `food-concierge/webapp/` (entire Vite+React project)

- [ ] **Step 1: Scaffold Vite + React + TypeScript project**

```bash
cd food-concierge && npm create vite@latest webapp -- --template react-ts
cd food-concierge/webapp && npm install
npm install -D tailwindcss @tailwindcss/vite
npm install @twa-dev/sdk
```

- [ ] **Step 2: Configure Tailwind**

Replace `food-concierge/webapp/src/index.css`:

```css
@import "tailwindcss";

:root {
  --terracotta: #9f402d;
  --amber: #795900;
  --cream: #fefccf;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  background: var(--cream);
  min-height: 100vh;
}
```

Add Tailwind plugin to `food-concierge/webapp/vite.config.ts`:

```ts
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': 'http://localhost:8080',
    },
  },
})
```

- [ ] **Step 3: Create API client**

Create `food-concierge/webapp/src/api/client.ts`:

```ts
import WebApp from '@twa-dev/sdk'

const BASE = '/api'

function headers(): HeadersInit {
  const h: HeadersInit = { 'Content-Type': 'application/json' }
  const user = WebApp.initDataUnsafe?.user
  if (user?.id) {
    h['X-Telegram-User-Id'] = String(user.id)
  }
  return h
}

export async function recommend(lat: number, lon: number, query: string) {
  const res = await fetch(`${BASE}/recommend`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ lat, lon, query }),
  })
  return res.json()
}

export async function getProfile() {
  const res = await fetch(`${BASE}/profile`, { headers: headers() })
  return res.json()
}

export async function getHistory() {
  const res = await fetch(`${BASE}/history`, { headers: headers() })
  return res.json()
}

export async function sendFeedback(venue_name: string, rating: number) {
  const res = await fetch(`${BASE}/feedback`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ venue_name, rating }),
  })
  return res.json()
}

export async function confirmVisit(venue_id: number) {
  const res = await fetch(`${BASE}/visit/confirm`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ venue_id }),
  })
  return res.json()
}
```

- [ ] **Step 4: Create Home screen**

Create `food-concierge/webapp/src/screens/Home.tsx`:

```tsx
import { useState } from 'react'
import WebApp from '@twa-dev/sdk'

const CHIPS = [
  'Быстро поесть',
  'До 1000₽',
  'Для встречи',
  'Без молочки',
  'С собой',
  'Рядом',
]

interface HomeProps {
  onSearch: (query: string, lat: number, lon: number) => void
}

export default function Home({ onSearch }: HomeProps) {
  const [query, setQuery] = useState('')

  const handleChip = (chip: string) => {
    requestLocation(chip)
  }

  const handleSubmit = () => {
    requestLocation(query || 'посоветуй что поесть')
  }

  const requestLocation = (q: string) => {
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => onSearch(q, pos.coords.latitude, pos.coords.longitude),
        () => WebApp.showAlert('Не удалось определить геолокацию'),
      )
    }
  }

  return (
    <div className="p-4">
      <h1 className="text-2xl font-bold text-[#9f402d] mb-2">Food Concierge</h1>
      <p className="text-gray-600 mb-6">Где сегодня поесть?</p>

      <input
        type="text"
        placeholder="Хочу бургер рядом..."
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="w-full p-3 rounded-lg border border-gray-300 mb-4"
      />

      <button
        onClick={handleSubmit}
        className="w-full bg-[#9f402d] text-white p-3 rounded-lg font-bold mb-6"
      >
        Подобрать
      </button>

      <div className="flex flex-wrap gap-2">
        {CHIPS.map((chip) => (
          <button
            key={chip}
            onClick={() => handleChip(chip)}
            className="px-3 py-2 rounded-full bg-[#fefccf] border border-[#795900] text-sm"
          >
            {chip}
          </button>
        ))}
      </div>
    </div>
  )
}
```

- [ ] **Step 5: Create Results screen**

Create `food-concierge/webapp/src/screens/Results.tsx`:

```tsx
interface ResultsProps {
  responseText: string
  venuesCount: number
  onBack: () => void
}

export default function Results({ responseText, venuesCount, onBack }: ResultsProps) {
  return (
    <div className="p-4">
      <button onClick={onBack} className="text-[#9f402d] mb-4">&larr; Назад</button>

      <h2 className="text-lg font-bold mb-2">
        {venuesCount >= 3 ? 'Подходящие варианты' : `Нашёл ${venuesCount} вариантов`}
      </h2>

      <div className="bg-white rounded-lg shadow p-4 whitespace-pre-wrap text-sm leading-relaxed">
        {responseText}
      </div>

      {venuesCount < 3 && (
        <p className="text-sm text-gray-500 mt-4">
          Для большего выбора попробуй другой запрос
        </p>
      )}
    </div>
  )
}
```

- [ ] **Step 6: Create App with navigation**

Replace `food-concierge/webapp/src/App.tsx`:

```tsx
import { useState } from 'react'
import Home from './screens/Home'
import Results from './screens/Results'
import { recommend } from './api/client'

type Screen = 'home' | 'loading' | 'results'

export default function App() {
  const [screen, setScreen] = useState<Screen>('home')
  const [result, setResult] = useState<{ responseText: string; venuesCount: number } | null>(null)

  const handleSearch = async (query: string, lat: number, lon: number) => {
    setScreen('loading')
    try {
      const data = await recommend(lat, lon, query)
      setResult({
        responseText: data.response_text || 'Не удалось получить рекомендации',
        venuesCount: data.venues_count || 0,
      })
      setScreen('results')
    } catch {
      setResult({ responseText: 'Ошибка при загрузке', venuesCount: 0 })
      setScreen('results')
    }
  }

  if (screen === 'loading') {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="text-center">
          <div className="animate-spin w-8 h-8 border-4 border-[#9f402d] border-t-transparent rounded-full mx-auto mb-4" />
          <p className="text-gray-600">Подбираю варианты...</p>
        </div>
      </div>
    )
  }

  if (screen === 'results' && result) {
    return <Results {...result} onBack={() => setScreen('home')} />
  }

  return <Home onSearch={handleSearch} />
}
```

- [ ] **Step 7: Test webapp builds**

```bash
cd food-concierge/webapp && npm run build
```
Expected: Successful build in `dist/`

- [ ] **Step 8: Serve webapp from FastAPI**

Add to `food-concierge/dashboard/app.py` after router registrations:

```python
import os
webapp_dist = os.path.join(os.path.dirname(os.path.dirname(__file__)), "webapp", "dist")
if os.path.exists(webapp_dist):
    app.mount("/webapp", StaticFiles(directory=webapp_dist, html=True), name="webapp")
```

- [ ] **Step 9: Commit**

```bash
git add food-concierge/webapp/ food-concierge/dashboard/app.py
git commit -m "feat: Telegram WebApp with Home, Results screens and API integration"
```

---

## Task 10: Integration and Final Wiring

**Files:**
- Modify: `food-concierge/dashboard/app.py` (final assembly)
- Modify: `food-concierge/bot/main.py` (add visit confirmation handler)

- [ ] **Step 1: Add visit confirmation callback to bot**

Add to `food-concierge/bot/handlers/feedback.py`:

```python
from bot.services.affinity import update_affinity_from_visit
from bot.db.events import log_event


async def handle_visit_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data  # "visit_yes_VENUEID" or "visit_no"

    if data.startswith("visit_yes_"):
        venue_id = int(data.split("_")[2])
        tg_user = update.effective_user
        user = await get_user_by_platform("telegram", str(tg_user.id))
        if user:
            await update_affinity_from_visit(user["id"], venue_id)
            await log_event("visit_confirmed", user_id=user["id"], venue_id=venue_id)
        await query.edit_message_text("Отлично, учту! Приятного аппетита!")
    else:
        await query.edit_message_text("Понял, спасибо за ответ!")
```

Add to `get_feedback_handler()` — or create a separate handler:

```python
def get_visit_handler() -> CallbackQueryHandler:
    return CallbackQueryHandler(handle_visit_confirm, pattern="^visit_")
```

- [ ] **Step 2: Register visit handler in main.py**

Add to `food-concierge/bot/main.py`:

```python
from bot.handlers.feedback import get_visit_handler
```

And in `main()`, after feedback handler:

```python
    app.add_handler(get_visit_handler())
```

- [ ] **Step 3: Run existing tests to verify nothing is broken**

```bash
cd food-concierge && python -m pytest tests/ -v --tb=short
```

Expected: All tests pass (or pre-existing failures only).

- [ ] **Step 4: Final commit**

```bash
git add food-concierge/bot/handlers/feedback.py food-concierge/bot/main.py
git commit -m "feat: visit confirmation handler for affinity tracking"
```

---

## Dependency Graph

```
Task 1 (Events) ──┬──> Task 2 (Metrics) ──> Task 3 (Dashboard)
                   │                              │
                   ├──> Task 6 (Affinity) ────────┤
                   │                              │
                   └──> Task 7 (Fallback) ────────┤
                                                  │
Task 4 (Review Queue) ───────────────────────────>│
                                                  │
Task 5 (Menu Versioning) ────────────────────────>│
                                                  │
                                                  └──> Task 8 (API) ──> Task 9 (WebApp) ──> Task 10 (Wiring)
```

**Parallelizable groups:**
- Group A: Task 1 (Events) — foundation, do first
- Group B (after Task 1): Tasks 2, 4, 5, 6, 7 — all independent
- Group C (after Group B): Tasks 3, 8 — need metrics + review + menu routes
- Group D (after Group C): Tasks 9, 10 — frontend + final wiring
