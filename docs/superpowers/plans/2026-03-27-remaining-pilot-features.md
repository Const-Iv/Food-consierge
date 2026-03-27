# Remaining Pilot Features Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete all PRD requirements needed for a 50-200 user pilot: admin panel, WebApp screens, guardrail metrics, data model, and launch readiness.

**Architecture:** Extend existing FastAPI dashboard (SSR + API) and React WebApp. Add new DB tables via MIGRATIONS_SQL. All services stay in the monolithic Python package, communicating through shared SQLite.

**Tech Stack:** Python 3.9+, FastAPI, Jinja2, aiosqlite, React 19, TypeScript, Tailwind CSS

**Parallelization:** Tasks are grouped into 3 independent streams that can run simultaneously:
- **Stream A (Admin Panel):** Tasks 1-5 — dashboard routes + templates
- **Stream B (WebApp):** Tasks 6-10 — React screens + API endpoints
- **Stream C (Backend):** Tasks 11-15 — DB schema, services, metrics

Within each stream, tasks are sequential. Streams A, B, C have no cross-dependencies.

---

## Stream A: Admin Panel Completion

### Task 1: Recommendation Inspector

**Files:**
- Create: `food-concierge/dashboard/routes/inspector.py`
- Create: `food-concierge/dashboard/templates/inspector.html`
- Create: `food-concierge/dashboard/templates/inspector_detail.html`
- Modify: `food-concierge/dashboard/app.py` — register router

**What to build:**

1. `GET /inspector` — search page with filters: request_id, user_id (telegram_id), venue_name, date range
2. `GET /inspector/{request_id}` — detail page showing:
   - **Snapshot block:** query_text, lat/lon, created_at, context_json
   - **Response block:** cards_json, model_used, latency_ms
   - **Candidates block:** all recommendation_candidates for this request (venue name, rank, total_score, score_breakdown_json, is_selected, rejection_reason)
   - **Feedback block:** any feedback_events matching the same user + time window

**Search query:**
```sql
SELECT rr.*, resp.cards_json, resp.model_used, resp.latency_ms,
       u.username, up.platform_id
FROM recommendation_requests rr
LEFT JOIN recommendation_responses resp ON resp.request_id = rr.id
LEFT JOIN users u ON u.id = rr.user_id
LEFT JOIN user_platforms up ON up.user_id = u.id AND up.platform = 'telegram'
WHERE 1=1
  AND (? IS NULL OR rr.id = ?)
  AND (? IS NULL OR up.platform_id = ?)
  AND (? IS NULL OR rr.created_at >= ?)
ORDER BY rr.created_at DESC LIMIT 50
```

**Candidates query:**
```sql
SELECT rc.*, v.name as venue_name
FROM recommendation_candidates rc
JOIN venues v ON v.id = rc.venue_id
WHERE rc.request_id = ?
ORDER BY rc.rank ASC
```

**Template: inspector.html** — search form + results table (id, user, query, date, latency, cards count)
**Template: inspector_detail.html** — tabbed layout: Snapshot | Scoring | Response | Feedback

Register in app.py:
```python
from dashboard.routes.inspector import router as inspector_router
app.include_router(inspector_router)
```

Add nav link "Inspector" in base.html.

- [ ] Create inspector.py route with search + detail endpoints
- [ ] Create inspector.html with search form and results table
- [ ] Create inspector_detail.html with 4 blocks (snapshot, candidates/scoring, response, feedback)
- [ ] Register router in app.py, add nav link in base.html
- [ ] Test: navigate to /inspector, search by existing request_id
- [ ] Commit: `feat: recommendation inspector with scoring breakdown`

---

### Task 2: Venue Catalog CRUD

**Files:**
- Create: `food-concierge/dashboard/routes/venues.py`
- Create: `food-concierge/dashboard/templates/venues.html`
- Create: `food-concierge/dashboard/templates/venue_edit.html`
- Modify: `food-concierge/dashboard/app.py` — register router

**What to build:**

1. `GET /venues` — paginated list with filters (city, has_menu, has_cta, has_phone, is_active)
   - Columns: name, address, cuisine, avg_check, phone, CTA status, menu status, rating, active
2. `GET /venues/{id}/edit` — edit form with all venue fields
3. `POST /venues/{id}/edit` — save changes
4. `POST /venues/create` — create new venue
5. `POST /venues/{id}/toggle` — activate/deactivate
6. `POST /venues/{id}/merge` — merge duplicate (transfer menu links, keep master, deactivate slave)

**Merge logic:**
```python
async def merge_venues(master_id: int, slave_id: int):
    """Merge slave into master: move menus, dishes, affinities to master, deactivate slave."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE menus SET venue_id = ? WHERE venue_id = ?", (master_id, slave_id))
        await db.execute("UPDATE dishes SET venue_id = ? WHERE venue_id = ?", (master_id, slave_id))
        await db.execute("UPDATE user_venue_affinity SET venue_id = ? WHERE venue_id = ?", (master_id, slave_id))
        await db.execute("UPDATE venues SET is_active = 0 WHERE id = ?", (slave_id,))
        await db.commit()
```

- [ ] Create venues.py with list, edit, create, toggle, merge endpoints
- [ ] Create venues.html list template with filters
- [ ] Create venue_edit.html form template
- [ ] Register router, add nav link
- [ ] Test: list venues, edit one, toggle active
- [ ] Commit: `feat: venue catalog CRUD with merge`

---

### Task 3: Dish Intelligence Module

**Files:**
- Create: `food-concierge/dashboard/routes/dishes.py`
- Create: `food-concierge/dashboard/templates/dishes.html`
- Create: `food-concierge/dashboard/templates/dish_edit.html`
- Modify: `food-concierge/dashboard/app.py`

**What to build:**

1. `GET /dishes` — list with filters: venue, low_confidence, missing_allergens, missing_nutrition
   - Shows: name, venue, category, price, kcal, allergens completeness, confidence
2. `GET /dishes/{id}/edit` — edit allergens, nutrition, confidence, tags, risk flags
3. `POST /dishes/{id}/edit` — save changes
4. `POST /dishes/{id}/suppress` — mark dish as unavailable

**Key SQL for filtered list:**
```sql
SELECT d.*, v.name as venue_name,
    CASE WHEN d.allergens IS NULL OR d.allergens = '[]' THEN 0 ELSE 1 END as has_allergens,
    CASE WHEN d.kcal IS NOT NULL THEN 1 ELSE 0 END as has_nutrition
FROM dishes d
JOIN venues v ON v.id = d.venue_id
WHERE d.is_available = 1
ORDER BY has_allergens ASC, d.updated_at DESC
```

- [ ] Create dishes.py with list, edit, suppress endpoints
- [ ] Create templates
- [ ] Register router, add nav link
- [ ] Test: list dishes, filter by missing allergens, edit one
- [ ] Commit: `feat: dish intelligence module with allergen/nutrition editing`

---

### Task 4: Audit Log

**Files:**
- Modify: `food-concierge/bot/db/models.py` — add audit_log table
- Create: `food-concierge/bot/db/audit.py` — log_audit() function
- Create: `food-concierge/dashboard/routes/audit.py`
- Create: `food-concierge/dashboard/templates/audit.html`
- Modify: `food-concierge/dashboard/routes/review.py` — add audit calls
- Modify: `food-concierge/dashboard/routes/venues.py` — add audit calls
- Modify: `food-concierge/dashboard/routes/dishes.py` — add audit calls
- Test: `food-concierge/tests/test_audit.py`

**Migration:**
```python
"CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, entity_type TEXT NOT NULL, entity_id INTEGER NOT NULL, old_value TEXT, new_value TEXT, reason TEXT, actor TEXT DEFAULT 'system', created_at DATETIME DEFAULT CURRENT_TIMESTAMP)",
"CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_log(entity_type, entity_id)",
```

**audit.py:**
```python
async def log_audit(action: str, entity_type: str, entity_id: int, old_value=None, new_value=None, reason=None, actor="system"):
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO audit_log (action, entity_type, entity_id, old_value, new_value, reason, actor) VALUES (?,?,?,?,?,?,?)",
            (action, entity_type, entity_id,
             json.dumps(old_value, ensure_ascii=False) if old_value else None,
             json.dumps(new_value, ensure_ascii=False) if new_value else None,
             reason, actor),
        )
        await db.commit()
```

**Dashboard page:** `GET /audit` — list with filters by entity_type, action, date range.

**Wire into:**
- review.py: `update_review_status()` → `log_audit("status_change", "review_queue", id, ...)`
- venues.py: edit/toggle/merge → `log_audit("edit"/"toggle"/"merge", "venue", id, ...)`
- dishes.py: edit/suppress → `log_audit("edit"/"suppress", "dish", id, ...)`

- [ ] Add audit_log table migration
- [ ] Create audit.py with log_audit()
- [ ] Write test for log_audit
- [ ] Create audit dashboard page
- [ ] Wire into review, venue, dish routes
- [ ] Commit: `feat: audit log for all admin actions`

---

### Task 5: Feature Flags UI

**Files:**
- Modify: `food-concierge/bot/db/models.py` — add feature_flags table
- Create: `food-concierge/bot/services/feature_flags.py`
- Create: `food-concierge/dashboard/routes/flags.py`
- Create: `food-concierge/dashboard/templates/flags.html`
- Test: `food-concierge/tests/test_feature_flags.py`

**Migration:**
```python
"CREATE TABLE IF NOT EXISTS feature_flags (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, value TEXT NOT NULL, description TEXT, scope TEXT DEFAULT 'global', updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)",
```

**Seed flags (in init or migration):**
- `response_target_count` = "3"
- `familiar_max_quota` = "2"
- `new_min_quota` = "1"
- `venue_score_threshold` = "0.25"
- `diversity_penalty_level` = "0.3"
- `confidence_min_level` = "low"
- `allow_2_results_fallback` = "true"
- `venue_radius_primary_km` = "2.0"
- `venue_radius_extended_km` = "5.0"

**feature_flags.py:**
```python
_cache: dict[str, str] = {}

async def get_flag(name: str, default: str = "") -> str:
    if name in _cache:
        return _cache[name]
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute("SELECT value FROM feature_flags WHERE name = ?", (name,)) as cur:
            row = await cur.fetchone()
            val = row[0] if row else default
            _cache[name] = val
            return val

async def set_flag(name: str, value: str):
    _cache[name] = value
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO feature_flags (name, value) VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET value = ?, updated_at = CURRENT_TIMESTAMP",
            (name, value, value))
        await db.commit()

async def get_all_flags() -> list[dict]: ...
def invalidate_cache(): _cache.clear()
```

**Dashboard:** `GET /flags` — table of all flags with inline edit form. `POST /flags/{name}` — update value.

- [ ] Add feature_flags table
- [ ] Create feature_flags.py service with cache
- [ ] Write tests
- [ ] Create flags dashboard page
- [ ] Commit: `feat: feature flags with admin UI and in-memory cache`

---

## Stream B: WebApp Completion

### Task 6: Quick Clarifier Screen

**Files:**
- Create: `food-concierge/webapp/src/screens/Clarifier.tsx`
- Modify: `food-concierge/webapp/src/App.tsx` — add clarifier step

**What to build:**

Step-by-step clarifier shown before search when user taps "Подобрать" without a specific query.

4 quick-select steps (chip-based, not form):
1. **Time:** 15 мин / 30 мин / 45+ мин / не важно
2. **Budget:** до 700₽ / до 1000₽ / до 1500₽ / без лимита
3. **Format:** на месте / с собой / доставка
4. **Scenario:** быстро / встреча / спокойно поесть / после тренировки / безопасный

Each step: single-select chips, auto-advance to next step. Back button per step. Progress dots at top.

Output: concatenated query string like "быстро, до 1000₽, на месте" passed to recommend API.

**App.tsx flow:** home → clarifier (if no specific query) → loading → results

- [ ] Create Clarifier.tsx with 4-step chip selection
- [ ] Update App.tsx: route through clarifier when query is generic
- [ ] Build and test
- [ ] Commit: `feat: quick clarifier screen with 4-step context refinement`

---

### Task 7: Venue Details Screen

**Files:**
- Create: `food-concierge/webapp/src/screens/VenueDetail.tsx`
- Modify: `food-concierge/dashboard/routes/api.py` — add `GET /api/venues/{id}`
- Modify: `food-concierge/webapp/src/api/client.ts` — add getVenue()
- Modify: `food-concierge/webapp/src/App.tsx`

**API endpoint:**
```python
@router.get("/venues/{venue_id}")
async def get_venue(venue_id: int):
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM venues WHERE id = ?", (venue_id,)) as cur:
            venue = await cur.fetchone()
        if not venue:
            raise HTTPException(404)
        # Get dishes
        async with db.execute("SELECT * FROM dishes WHERE venue_id = ? AND is_available = 1 ORDER BY category, name", (venue_id,)) as cur:
            dishes = [dict(r) for r in await cur.fetchall()]
    result = dict(venue)
    result["dishes"] = dishes
    return result
```

**Screen layout:**
- Header: name, ETA, address, phone, CTA button
- "Why chosen" block: fit_explanation + bullets (passed from Results)
- 2 menu options (expanded with KBZHU)
- "What to clarify" block: risk notes
- Tags: atmosphere (quiet, family, etc.)
- Full dish list by category (collapsible)

- [ ] Add GET /api/venues/{id} endpoint
- [ ] Add getVenue() to client.ts
- [ ] Create VenueDetail.tsx
- [ ] Wire into App.tsx navigation
- [ ] Build and test
- [ ] Commit: `feat: venue details screen with full menu and risk notes`

---

### Task 8: Post-meal Feedback Screen

**Files:**
- Create: `food-concierge/webapp/src/screens/Feedback.tsx`
- Modify: `food-concierge/dashboard/routes/api.py` — add `POST /api/feedback/detailed`
- Modify: `food-concierge/webapp/src/api/client.ts` — add sendDetailedFeedback()
- Modify: `food-concierge/webapp/src/App.tsx`

**3-step flow (< 15 seconds):**
1. "Как в целом?" → Отлично / Нормально / Не подошло
2. "Насколько попало в запрос?" → Точно попала / Частично / Не попала
3. "Что выбрали?" → Набор 1 / Набор 2 / Другое / Не пошёл

If negative → follow-up: Дорого / Долго / Не подошло по ограничениям / Не понравилось место / Другое

**API:**
```python
class DetailedFeedbackRequest(BaseModel):
    venue_name: str
    overall: str       # "excellent" | "ok" | "bad"
    fit: str           # "exact" | "partial" | "miss"
    choice: str        # "option1" | "option2" | "other" | "didnt_go"
    negative_reason: str | None = None

@router.post("/api/feedback/detailed")
async def detailed_feedback(body: DetailedFeedbackRequest, x_telegram_user_id: str = Header(None)):
    ...
```

- [ ] Create Feedback.tsx with 3-step + conditional follow-up
- [ ] Add detailed feedback API endpoint
- [ ] Add client function
- [ ] Wire into App.tsx (accessible from Results)
- [ ] Build and test
- [ ] Commit: `feat: post-meal feedback screen with 3-step flow`

---

### Task 9: Profile Screen

**Files:**
- Create: `food-concierge/webapp/src/screens/Profile.tsx`
- Modify: `food-concierge/dashboard/routes/api.py` — add `PUT /api/profile`
- Modify: `food-concierge/webapp/src/api/client.ts` — add updateProfile()
- Modify: `food-concierge/webapp/src/App.tsx` — add bottom nav

**Profile sections:**
- Preferred cuisines (multi-select chips)
- Restrictions (multi-select chips)
- Budget range (slider or chips)
- Novelty preference (slider: больше знакомого ↔ больше нового)
- Favorite venues list (from user_venue_affinity with is_explicit_favorite)

**API:**
```python
class ProfileUpdateRequest(BaseModel):
    preferred_cuisines: list[str] | None = None
    restrictions: list[str] | None = None
    budget_min: int | None = None
    budget_max: int | None = None

@router.put("/api/profile")
async def update_profile(body: ProfileUpdateRequest, ...):
    ...
```

- [ ] Create Profile.tsx with editable sections
- [ ] Add PUT /api/profile endpoint
- [ ] Add bottom navigation bar to App.tsx (Подобрать / История / Профиль)
- [ ] Build and test
- [ ] Commit: `feat: profile screen with preferences editing and bottom nav`

---

### Task 10: History Screen

**Files:**
- Create: `food-concierge/webapp/src/screens/History.tsx`
- Modify: `food-concierge/webapp/src/api/client.ts` — getHistory already exists
- Modify: `food-concierge/webapp/src/App.tsx`

**Screen:**
- List of past recommendations: date, query, venues shown, what user chose
- Each item expandable to show full response
- "Repeat" button → re-runs same query with current location

**Uses existing `GET /api/history` endpoint.**

- [ ] Create History.tsx
- [ ] Wire into bottom nav
- [ ] Build and test
- [ ] Commit: `feat: history screen with past recommendations`

---

## Stream C: Backend & Data

### Task 11: Data Model — venue_channels + venue_hours

**Files:**
- Modify: `food-concierge/bot/db/models.py` — add 2 tables
- Create: `food-concierge/bot/db/venue_data.py` — CRUD for channels/hours
- Test: `food-concierge/tests/test_venue_data.py`

**Migrations:**
```python
"CREATE TABLE IF NOT EXISTS venue_channels (id INTEGER PRIMARY KEY AUTOINCREMENT, venue_id INTEGER NOT NULL REFERENCES venues(id), channel_type TEXT NOT NULL, channel_url TEXT, is_primary INTEGER DEFAULT 0, is_active INTEGER DEFAULT 1, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)",
"CREATE TABLE IF NOT EXISTS venue_hours (id INTEGER PRIMARY KEY AUTOINCREMENT, venue_id INTEGER NOT NULL REFERENCES venues(id), weekday INTEGER NOT NULL, open_time TEXT, close_time TEXT, is_closed INTEGER DEFAULT 0, special_rules TEXT, UNIQUE(venue_id, weekday))",
```

**venue_data.py functions:**
```python
async def get_venue_channels(venue_id: int) -> list[dict]
async def set_primary_cta(venue_id: int, channel_type: str, url: str)
async def get_venue_hours(venue_id: int) -> list[dict]
async def set_venue_hours(venue_id: int, hours: list[dict])
async def is_venue_open_now(venue_id: int) -> bool  # check against current time
```

- [ ] Add migrations
- [ ] Create venue_data.py
- [ ] Write tests (channels CRUD, hours check, is_open_now)
- [ ] Commit: `feat: venue_channels and venue_hours tables`

---

### Task 12: Guardrail Metrics

**Files:**
- Create: `food-concierge/bot/services/guardrails.py`
- Modify: `food-concierge/dashboard/routes/metrics.py` — add guardrail section
- Modify: `food-concierge/dashboard/templates/dashboard.html` — add guardrail cards
- Test: `food-concierge/tests/test_guardrails.py`

**guardrails.py:**
```python
THRESHOLDS = {
    "safety_complaint_rate": 0.01,      # <1%
    "low_confidence_exposure": 0.15,     # <15%
    "broken_cta_rate": 0.01,            # <1%
    "outdated_menu_rate": 0.10,         # <10%
    "degraded_response_rate": 0.15,     # <15%
}

async def calculate_guardrails(days: int = 7) -> dict:
    """Returns dict with each guardrail: value, threshold, is_ok"""

async def check_guardrails(days: int = 7) -> list[dict]:
    """Returns list of breached guardrails with severity"""
```

**Guardrail calculations:**
- `safety_complaint_rate`: feedback_events with feedback_type='safety' / total feedback
- `low_confidence_exposure`: events with payload containing low_confidence / total recommendation_shown
- `broken_cta_rate`: venues without CTA / total active venues
- `outdated_menu_rate`: venues with stale menu (>30d) / total active venues
- `degraded_response_rate`: from existing metrics_calc

**Dashboard:** Add "Guardrails" section below KPI cards — red/green indicators per guardrail.

- [ ] Create guardrails.py with threshold checks
- [ ] Write tests
- [ ] Add guardrail cards to dashboard
- [ ] Commit: `feat: guardrail metrics with threshold monitoring`

---

### Task 13: Recommendation Snapshots

**Files:**
- Modify: `food-concierge/bot/handlers/recommend.py` — save full context per recommendation
- Modify: `food-concierge/bot/db/queries.py` — enhance save_recommendation_request/response

**What to change:**

Currently `save_recommendation_request` and `save_recommendation_response` exist but aren't called in the main recommend flow. Wire them in:

In `handle_location()`, after generating recommendations:
```python
# Save request snapshot
request_id = await save_recommendation_request(
    user_id=user["id"],
    query_text=food_query,
    lat=lat, lon=lon,
    context_json=json.dumps({
        "cuisines": cuisines,
        "restrictions": restrictions,
        "budget_max": budget_max,
        "venue_count": len(nearby),
        "valid_count": len(valid),
    })
)

# Save response snapshot
import time
start = time.monotonic()
response = await get_recommendation(...)
latency_ms = int((time.monotonic() - start) * 1000)

response_id = await save_recommendation_response(
    request_id=request_id,
    cards_json=response,
    model_used=config.CLAUDE_MODEL,
    latency_ms=latency_ms,
)

# Save candidates (if using ranking pipeline)
for i, v in enumerate(ranked[:10]):
    await save_recommendation_candidate(
        request_id=request_id,
        venue_id=v.get("id", 0),
        rank=i+1,
        total_score=v.get("relevance_score", 0),
        score_breakdown_json=None,
        is_selected=1 if i < 3 else 0,
    )
```

- [ ] Wire save_recommendation_request into handle_location
- [ ] Wire save_recommendation_response with latency tracking
- [ ] Wire save_recommendation_candidate for top venues
- [ ] Test: make a recommendation, check DB has request + response + candidates
- [ ] Commit: `feat: save full recommendation snapshots for debugging`

---

### Task 14: Launch Readiness Checker

**Files:**
- Create: `food-concierge/bot/services/launch_readiness.py`
- Create: `food-concierge/dashboard/routes/readiness.py`
- Create: `food-concierge/dashboard/templates/readiness.html`
- Test: `food-concierge/tests/test_launch_readiness.py`

**Checklist items (from PRD):**

```python
LAUNCH_CRITERIA = {
    "catalog": {
        "min_venues": 300,
        "menu_coverage_pct": 70,        # % venues with active menu
        "cta_coverage_pct": 85,         # % top venues with valid CTA
        "phone_coverage_pct": 90,       # % top venues with phone
    },
    "recommendations": {
        "three_cards_pct": 80,          # % requests producing 3 cards
        "two_cards_pct": 90,            # % producing at least 2
        "low_confidence_pct": 15,       # max % low confidence exposure
    },
    "ux": {
        "onboarding_completion_pct": 40,
        "first_result_pct": 90,
        "acceptance_pct": 20,
    },
    "risk": {
        "broken_cta_pct": 1,           # max %
        "safety_complaints": 0,         # near-zero tolerance
    },
}

async def check_readiness() -> dict:
    """Returns {category: {criterion: {value, target, passed}}}"""
```

**Dashboard:** `GET /readiness` — green/red checklist with progress bars.

- [ ] Create launch_readiness.py
- [ ] Write tests
- [ ] Create readiness dashboard page
- [ ] Register route, add nav link
- [ ] Commit: `feat: launch readiness checker with formal criteria`

---

### Task 15: ExplorationScore Improvements

**Files:**
- Modify: `food-concierge/bot/services/ranking.py` — add exploration_score function
- Test: `food-concierge/tests/test_exploration.py`

**Current state:** `personal_affinity_score()` exists but ExplorationScore (for new venues) is basic.

**Add `exploration_score()` with 5 components:**
```python
def exploration_score(
    venue: dict,
    user_cuisines: list[str],
    user_avg_check: int,
    venue_confidence: float,
    matched_dishes_count: int,
    total_dishes: int,
) -> float:
    # E1: cuisine_similarity — how similar to user's preferred cuisines (0-1)
    # E2: price_similarity — how close avg_check to user's usual range (0-1)
    # E3: data_confidence — venue confidence score (0-1)
    # E4: menu_coverage — matched_dishes / threshold (0-1)
    # E5: novelty_value — 1.0 for never-seen venues, decay with exposure count

    score = (0.25 * cuisine_sim + 0.20 * price_sim + 0.25 * confidence
             + 0.20 * coverage + 0.10 * novelty)
    return clamp(score, 0.0, 1.0)
```

Wire into `rank_venues()` as part of the scoring when `is_familiar=False`.

- [ ] Create exploration_score function
- [ ] Write tests
- [ ] Wire into ranking pipeline
- [ ] Commit: `feat: exploration score with 5 components for new venue ranking`

---

## Dependency Graph

```
Stream A (Admin):  Task 1 → Task 2 → Task 3 → Task 4 → Task 5
Stream B (WebApp): Task 6 → Task 7 → Task 8 → Task 9 → Task 10
Stream C (Backend): Task 11 → Task 12 → Task 13 → Task 14 → Task 15
```

All 3 streams run in parallel. No cross-stream dependencies.

## Completion Checklist

After all tasks, verify:
- [ ] Dashboard: /dashboard, /review, /menus, /inspector, /venues, /dishes, /audit, /flags, /readiness — all load
- [ ] WebApp: Home → Clarifier → Results → VenueDetail → Feedback + Profile + History
- [ ] All new tests pass
- [ ] 217+ existing tests still pass
- [ ] Launch readiness page shows current status
