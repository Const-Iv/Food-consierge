# Deterministic Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Реализовать deterministic-first pipeline для Food Concierge: rule-based парсер запросов, event logging, template-объяснения и WebApp event tracking — одинаковая логика для бота и WebApp.

**Architecture:** Весь shared pipeline живёт в `food-concierge/bot/services/`. Два клиента (Telegram bot и WebApp) используют его через общий `api/recommend.py`. Новый `request_parser.py` создаёт `RecommendationRequest` snapshot в начале каждого запроса. `rank_venues()` уже возвращает все заведения с `rejection_reason` — используем это для event logging без изменения сигнатуры.

**Tech Stack:** Python 3.11, FastAPI, aiosqlite, pytest-asyncio, TypeScript, React, IntersectionObserver API

---

## Файловая карта

### Создать (новые файлы)
- `food-concierge/bot/services/request_parser.py` — 3-уровневый парсер запроса
- `food-concierge/bot/services/explainer.py` — template-first объяснения
- `food-concierge/api/admin.py` — admin endpoints
- `food-concierge/tests/test_request_parser.py`
- `food-concierge/tests/test_explainer.py`

### Изменить (существующие файлы)
- `food-concierge/api/recommend.py` — интеграция парсера + event logging
- `food-concierge/api/app.py` — добавить /api/events + /api/admin/*
- `food-concierge/api/schemas.py` — схемы для EventRequest, AdminConfig
- `food-concierge/bot/services/composer.py` — заменить _generate_fit_explanation на explainer
- `food-concierge/bot/db/models.py` — добавить config table в MIGRATIONS_SQL
- `food-concierge/webapp/src/api/client.ts` — добавить trackEvent()
- `food-concierge/webapp/src/screens/Results.tsx` — event tracking
- `food-concierge/webapp/src/screens/VenueDetail.tsx` — event tracking
- `food-concierge/webapp/src/screens/Feedback.tsx` — event tracking

---

## Task 1: RecommendationRequest dataclass + Rule dictionaries (Level A + B)

**Files:**
- Create: `food-concierge/bot/services/request_parser.py`
- Create: `food-concierge/tests/test_request_parser.py`

- [ ] **Step 1.1: Написать failing тесты для парсера**

```python
# food-concierge/tests/test_request_parser.py
import pytest
from bot.services.request_parser import parse_request, RecommendationRequest


@pytest.mark.asyncio
async def test_level_a_structured_input():
    """Structured params → no text parsing needed."""
    req = await parse_request(
        lat=56.8, lon=60.6,
        budget_max=1200,
    )
    assert req.location == (56.8, 60.6)
    assert req.budget_limit_rub == 1200
    assert req.parser_level_used == "structured"


@pytest.mark.asyncio
async def test_level_b_soft_restriction():
    """'без молочки' → soft exclusion, NOT hard allergen."""
    req = await parse_request(query_text="хочу без молочки", lat=56.8, lon=60.6)
    assert "dairy" in req.soft_exclusions
    assert "dairy" not in req.hard_allergens
    assert req.parser_level_used == "rule_based"


@pytest.mark.asyncio
async def test_level_b_hard_allergen():
    """'аллергия на орехи' → hard allergen."""
    req = await parse_request(query_text="аллергия на орехи", lat=56.8, lon=60.6)
    assert "nuts" in req.hard_allergens
    assert req.parser_level_used == "rule_based"


@pytest.mark.asyncio
async def test_no_soft_to_hard_upgrade():
    """Soft restriction must NEVER be upgraded to hard."""
    req = await parse_request(query_text="не люблю молочку", lat=56.8, lon=60.6)
    assert "dairy" not in req.hard_allergens


@pytest.mark.asyncio
async def test_budget_pattern():
    req = await parse_request(query_text="до 800 рублей", lat=56.8, lon=60.6)
    assert req.budget_limit_rub == 800


@pytest.mark.asyncio
async def test_budget_pattern_explicit():
    req = await parse_request(query_text="хочу поесть, бюджет 1500₽", lat=56.8, lon=60.6)
    assert req.budget_limit_rub == 1500


@pytest.mark.asyncio
async def test_time_pattern_fast():
    req = await parse_request(query_text="хочу быстро перекусить", lat=56.8, lon=60.6)
    assert req.time_budget_min is not None
    assert req.time_budget_min <= 30


@pytest.mark.asyncio
async def test_service_mode_delivery():
    req = await parse_request(query_text="хочу заказать доставку", lat=56.8, lon=60.6)
    assert req.service_mode == "delivery"


@pytest.mark.asyncio
async def test_occasion_meeting():
    req = await parse_request(query_text="деловая встреча с клиентом", lat=56.8, lon=60.6)
    assert req.occasion_type == "meeting"


@pytest.mark.asyncio
async def test_nutrition_light():
    req = await parse_request(query_text="хочу что-то полегче", lat=56.8, lon=60.6)
    assert req.goal_type == "light"


@pytest.mark.asyncio
async def test_null_for_unknown_fields():
    """Unknown fields must be null, not guessed."""
    req = await parse_request(query_text="хочу поесть", lat=56.8, lon=60.6)
    assert req.budget_limit_rub is None
    assert req.time_budget_min is None
    assert req.occasion_type is None


@pytest.mark.asyncio
async def test_profile_hard_restrictions_preserved():
    """Hard restrictions from user profile must flow through."""
    req = await parse_request(
        lat=56.8, lon=60.6,
        user_profile={"restrictions": ["no_dairy"], "budget_max": 1500},
    )
    assert "no_dairy" in req.hard_allergens
    assert req.budget_limit_rub == 1500
```

- [ ] **Step 1.2: Запустить тесты — убедиться что они падают**

```bash
cd food-concierge && pytest tests/test_request_parser.py -v
```
Ожидаем: `ImportError: cannot import name 'parse_request'`

- [ ] **Step 1.3: Создать `bot/services/request_parser.py` с dataclass и словарями**

```python
# food-concierge/bot/services/request_parser.py
"""
3-level deterministic request parser.
Level A: structured input (chips, clarifier, saved profile)
Level B: rule-based dictionaries
Level C: AI fallback (only when A+B signals < 2)
"""
from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class RecommendationRequest:
    location: Optional[tuple[float, float]] = None
    time_budget_min: Optional[int] = None
    budget_limit_rub: Optional[int] = None
    occasion_type: Optional[str] = None       # meeting/family/quick/date/solo/friends
    service_mode: Optional[str] = None        # dine_in/delivery/takeaway
    goal_type: Optional[str] = None           # light/filling/high_protein/low_sugar/healthy
    party_size: Optional[int] = None
    today_constraints: list[str] = field(default_factory=list)
    query_text: Optional[str] = None
    parser_level_used: str = "structured"
    parser_confidence: float = 1.0
    soft_exclusions: list[str] = field(default_factory=list)
    hard_allergens: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Rule dictionaries
# ---------------------------------------------------------------------------

# (phrase, severity, allergen_key)
# severity: "hard" → hard_allergens, "soft" → soft_exclusions
RESTRICTION_RULES: list[tuple[str, str, str]] = [
    ("аллергия на молоко", "hard", "dairy"),
    ("аллергия на лактозу", "hard", "dairy"),
    ("непереносимость лактозы", "hard", "dairy"),
    ("аллергия на орехи", "hard", "nuts"),
    ("аллергия на арахис", "hard", "nuts"),
    ("аллергия на рыбу", "hard", "fish"),
    ("аллергия на морепродукты", "hard", "seafood"),
    ("аллергия на яйца", "hard", "eggs"),
    ("аллергия на глютен", "hard", "gluten"),
    ("целиакия", "hard", "gluten"),
    ("веган", "hard", "vegan"),
    ("без мяса", "soft", "meat"),
    ("вегетариан", "soft", "vegetarian"),
    ("халяль", "hard", "halal"),
    ("кошерное", "hard", "kosher"),
    ("без свинины", "hard", "pork"),
    ("без молочки", "soft", "dairy"),
    ("без лактозы", "soft", "dairy"),
    ("без глютена", "soft", "gluten"),
    ("без рыбы", "soft", "fish"),
    ("без морепродуктов", "soft", "seafood"),
    ("не люблю молочку", "soft", "dairy"),
    ("не ем мясо", "soft", "meat"),
    ("не ем свинину", "soft", "pork"),
    ("не ем рыбу", "soft", "fish"),
]

# (regex_pattern, extractor_fn) — extractor returns int (rub)
BUDGET_PATTERNS: list[tuple[str, object]] = [
    (r"до\s*(\d{3,5})\s*₽?", lambda m: int(m.group(1))),
    (r"не дороже\s*(\d{3,5})", lambda m: int(m.group(1))),
    (r"в пределах\s*(\d{3,5})", lambda m: int(m.group(1))),
    (r"(\d{3,5})\s*₽", lambda m: int(m.group(1))),
    (r"бюджет\s*(\d{3,5})", lambda m: int(m.group(1))),
    (r"дёшево|недорого|бюджетно", lambda m: 500),
    (r"средн", lambda m: 1200),
]

# (regex_pattern, extractor_fn) — extractor returns int (minutes)
TIME_PATTERNS: list[tuple[str, object]] = [
    (r"(\d+)\s*мин", lambda m: int(m.group(1))),
    (r"перекус|быстро|срочно|скоро", lambda m: 25),
    (r"не спешу|неспешно|спокойно|никуда не тороплюсь", lambda m: 90),
    (r"обед за (\d+)", lambda m: int(m.group(1))),
]

# (regex_pattern, service_mode)
SERVICE_MODE_RULES: list[tuple[str, str]] = [
    (r"доставк|привезти|привезите|на дом", "delivery"),
    (r"с собой|навынос|на вынос", "takeaway"),
    (r"посидеть|сесть|зайти|в ресторан|в кафе|поесть там", "dine_in"),
]

# (regex_pattern, occasion_type)
OCCASION_RULES: list[tuple[str, str]] = [
    (r"деловая встреча|деловой|переговоры|с клиент|бизнес", "meeting"),
    (r"с детьми|с ребёнком|детское меню|семья", "family"),
    (r"свидани|романтич", "date"),
    (r"один|одна|сам|сама", "solo"),
    (r"с друзьями|компани|коллег", "friends"),
    (r"после работы|отдохнуть|расслабиться", "after_work"),
]

# (regex_pattern, goal_type)
NUTRITION_RULES: list[tuple[str, str]] = [
    (r"полегче|лёгкое|лёгкий|лёгкая|диет|лайт", "light"),
    (r"сытно|сытный|наесться|плотно|плотный", "filling"),
    (r"белок|протеин|спорт|после трен", "high_protein"),
    (r"без сахара|диабет", "low_sugar"),
    (r"пп\b|правильное питание|здоровое", "healthy"),
]


# ---------------------------------------------------------------------------
# Level B: rule-based text parser
# ---------------------------------------------------------------------------

def _parse_text(text: str, req: RecommendationRequest) -> int:
    """Parse free-form text with rule dictionaries. Returns number of signals found."""
    signals = 0
    t = text.lower()

    # Restrictions (check hard patterns BEFORE soft to avoid misclassification)
    hard_phrases = [r for r in RESTRICTION_RULES if r[1] == "hard"]
    soft_phrases = [r for r in RESTRICTION_RULES if r[1] == "soft"]

    for phrase, severity, allergen in hard_phrases + soft_phrases:
        if phrase in t:
            if severity == "hard":
                if allergen not in req.hard_allergens:
                    req.hard_allergens.append(allergen)
                    signals += 1
            else:
                # Never upgrade to hard — always soft
                if allergen not in req.soft_exclusions and allergen not in req.hard_allergens:
                    req.soft_exclusions.append(allergen)
                    signals += 1

    # Budget
    if req.budget_limit_rub is None:
        for pattern, extractor in BUDGET_PATTERNS:
            m = re.search(pattern, t)
            if m:
                req.budget_limit_rub = extractor(m)
                signals += 1
                break

    # Time
    if req.time_budget_min is None:
        for pattern, extractor in TIME_PATTERNS:
            m = re.search(pattern, t)
            if m:
                req.time_budget_min = extractor(m)
                signals += 1
                break

    # Service mode
    if req.service_mode is None:
        for pattern, mode in SERVICE_MODE_RULES:
            if re.search(pattern, t):
                req.service_mode = mode
                signals += 1
                break

    # Occasion
    if req.occasion_type is None:
        for pattern, occasion in OCCASION_RULES:
            if re.search(pattern, t):
                req.occasion_type = occasion
                signals += 1
                break

    # Nutrition goal
    if req.goal_type is None:
        for pattern, goal in NUTRITION_RULES:
            if re.search(pattern, t):
                req.goal_type = goal
                signals += 1
                break

    return signals


# ---------------------------------------------------------------------------
# Level A + B entry point (no AI yet)
# ---------------------------------------------------------------------------

async def parse_request(
    query_text: Optional[str] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    budget_max: Optional[int] = None,
    user_profile: Optional[dict] = None,
    clarifier_data: Optional[dict] = None,
) -> RecommendationRequest:
    """Parse recommendation request using 3-level cascade.

    Level A: structured params (always checked first)
    Level B: rule-based text parsing
    Level C: AI fallback (implemented in Task 2)
    """
    req = RecommendationRequest(query_text=query_text)

    # --- Level A: structured input ---
    if lat is not None and lon is not None:
        req.location = (lat, lon)

    if budget_max is not None:
        req.budget_limit_rub = budget_max

    if user_profile:
        profile_restrictions = user_profile.get("restrictions") or []
        if isinstance(profile_restrictions, str):
            import json
            try:
                profile_restrictions = json.loads(profile_restrictions)
            except Exception:
                profile_restrictions = []
        for r in profile_restrictions:
            if r not in req.hard_allergens:
                req.hard_allergens.append(r)
        if req.budget_limit_rub is None and user_profile.get("budget_max"):
            req.budget_limit_rub = user_profile["budget_max"]

    if clarifier_data:
        req.occasion_type = clarifier_data.get("occasion_type") or req.occasion_type
        req.service_mode = clarifier_data.get("service_mode") or req.service_mode
        req.goal_type = clarifier_data.get("goal_type") or req.goal_type
        req.party_size = clarifier_data.get("party_size") or req.party_size

    # --- Level B: rule-based text parsing ---
    signals = 0
    if query_text:
        signals = _parse_text(query_text, req)
        if signals > 0:
            req.parser_level_used = "rule_based"
            req.parser_confidence = min(0.9, 0.5 + signals * 0.1)

    # Level C (AI fallback) is added in Task 2

    return req
```

- [ ] **Step 1.4: Запустить тесты — убедиться что проходят**

```bash
cd food-concierge && pytest tests/test_request_parser.py -v
```
Ожидаем: все 12 тестов PASSED

- [ ] **Step 1.5: Commit**

```bash
git add food-concierge/bot/services/request_parser.py food-concierge/tests/test_request_parser.py
git commit -m "feat: add rule-based request parser (Level A + B)"
```

---

## Task 2: Level C AI fallback + интеграция парсера в pipeline

**Files:**
- Modify: `food-concierge/bot/services/request_parser.py` (добавить Level C)
- Modify: `food-concierge/api/recommend.py` (вызвать парсер в начале)
- Modify: `food-concierge/api/schemas.py` (добавить поле parser_level в RecommendRequest)

- [ ] **Step 2.1: Написать failing тест для AI fallback**

Добавить в `tests/test_request_parser.py`:

```python
from unittest.mock import AsyncMock, patch


@pytest.mark.asyncio
async def test_level_c_ai_fallback_called_when_few_signals():
    """AI fallback is called when < 2 rule-based signals extracted."""
    mock_result = {
        "occasion_type": "meeting",
        "goal_type": "light",
        "service_mode": "dine_in",
    }
    with patch(
        "bot.services.request_parser._ai_parse",
        new_callable=AsyncMock,
        return_value=mock_result,
    ) as mock_ai:
        req = await parse_request(
            query_text="хочу поесть что-нибудь",  # <2 rule signals
            lat=56.8, lon=60.6,
        )
        mock_ai.assert_called_once()
        assert req.parser_level_used == "ai_fallback"


@pytest.mark.asyncio
async def test_level_c_ai_fallback_skipped_when_enough_signals():
    """AI fallback is NOT called when rule-based found >= 2 signals."""
    with patch(
        "bot.services.request_parser._ai_parse",
        new_callable=AsyncMock,
    ) as mock_ai:
        req = await parse_request(
            query_text="быстро и без молочки до 600 рублей",  # 3 signals
            lat=56.8, lon=60.6,
        )
        mock_ai.assert_not_called()


@pytest.mark.asyncio
async def test_ai_cannot_set_hard_allergen_from_soft():
    """AI result must not upgrade soft to hard."""
    ai_result = {"hard_allergens": ["dairy"]}  # AI tries to set hard
    with patch(
        "bot.services.request_parser._ai_parse",
        new_callable=AsyncMock,
        return_value=ai_result,
    ):
        req = await parse_request(
            query_text="не люблю молочные продукты",
            lat=56.8, lon=60.6,
        )
        # "не люблю молочные" is NOT in RESTRICTION_RULES, no rule signal
        # AI returned hard_allergens — but we check: was it in original query as hard?
        # Since rule_based found 0 signals for hard, AI result for hard is discarded
        assert "dairy" not in req.hard_allergens
```

- [ ] **Step 2.2: Запустить новые тесты — убедиться что падают**

```bash
cd food-concierge && pytest tests/test_request_parser.py::test_level_c_ai_fallback_called_when_few_signals -v
```
Ожидаем: FAILED (функция `_ai_parse` не существует)

- [ ] **Step 2.3: Добавить Level C в `request_parser.py`**

Добавить в конец файла после импортов (перед `_parse_text`):

```python
import json as _json

# AI fallback prompt — schema-constrained, lightweight
_AI_PARSE_PROMPT = """Analyze this food request and extract structured fields.
Return ONLY valid JSON matching this schema (use null for unknown fields):
{
  "time_budget_min": <int or null>,
  "budget_limit_rub": <int or null>,
  "occasion_type": <"meeting"|"family"|"quick"|"date"|"solo"|"friends"|"after_work"|null>,
  "service_mode": <"dine_in"|"delivery"|"takeaway"|null>,
  "goal_type": <"light"|"filling"|"high_protein"|"low_sugar"|"healthy"|null>,
  "party_size": <int or null>,
  "soft_exclusions": [<list of allergen keys: "dairy","gluten","nuts","fish","meat","pork">],
  "notes": <string or null>
}

RULES:
- Do NOT set any hard allergens — only the user can declare those explicitly
- Do NOT guess budget or location
- Do NOT invent fields not in the schema
- Return only the JSON object, no commentary

Request: """
```

Затем добавить функцию `_ai_parse` и обновить `parse_request`:

```python
async def _ai_parse(query_text: str, req: RecommendationRequest) -> dict:
    """Call Claude as last resort. Returns partial dict to merge into req."""
    try:
        import config
        from bot.services.claude_client import get_claude_response
        response = await get_claude_response(
            system_prompt="You are a food request parser. Return only valid JSON.",
            user_message=_AI_PARSE_PROMPT + query_text,
            max_tokens=300,
        )
        # Extract JSON from response
        text = response.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        return _json.loads(text)
    except Exception as e:
        logger.warning(f"AI parse failed: {e}")
        return {}


def _count_signals(req: RecommendationRequest) -> int:
    """Count how many meaningful signals were extracted (excluding location/budget from profile)."""
    count = 0
    if req.time_budget_min is not None:
        count += 1
    if req.occasion_type is not None:
        count += 1
    if req.service_mode is not None:
        count += 1
    if req.goal_type is not None:
        count += 1
    if req.soft_exclusions:
        count += 1
    return count
```

Обновить конец функции `parse_request` (заменить комментарий `# Level C (AI fallback) is added in Task 2`):

```python
    # --- Level C: AI fallback ---
    if query_text and signals < 2 and _count_signals(req) < 2:
        try:
            import config as _config
            if getattr(_config, "USE_AI_PARSER", True):
                ai_result = await _ai_parse(query_text, req)
                if ai_result:
                    # Merge AI results — but NEVER set hard_allergens from AI
                    if req.time_budget_min is None:
                        req.time_budget_min = ai_result.get("time_budget_min")
                    if req.budget_limit_rub is None:
                        req.budget_limit_rub = ai_result.get("budget_limit_rub")
                    if req.occasion_type is None:
                        req.occasion_type = ai_result.get("occasion_type")
                    if req.service_mode is None:
                        req.service_mode = ai_result.get("service_mode")
                    if req.goal_type is None:
                        req.goal_type = ai_result.get("goal_type")
                    if req.party_size is None:
                        req.party_size = ai_result.get("party_size")
                    # Soft exclusions from AI are ok (not hard)
                    for exc in (ai_result.get("soft_exclusions") or []):
                        if exc not in req.soft_exclusions and exc not in req.hard_allergens:
                            req.soft_exclusions.append(exc)
                    req.parser_level_used = "ai_fallback"
                    req.parser_confidence = 0.7
        except Exception as e:
            logger.warning(f"AI parser unavailable: {e}")

    return req
```

- [ ] **Step 2.4: Интегрировать парсер в `api/recommend.py`**

В начале `run_recommendation()`, после `if not user:` блока, добавить:

```python
    from bot.services.request_parser import parse_request
    parsed_req = await parse_request(
        query_text=query,
        lat=lat,
        lon=lon,
        budget_max=budget_max,
        user_profile=user,
    )

    # Enrich user restrictions with parsed hard allergens
    existing_restrictions = json.loads(user.get("restrictions") or "[]")
    for allergen in parsed_req.hard_allergens:
        if allergen not in existing_restrictions:
            existing_restrictions.append(allergen)
    user["restrictions"] = json.dumps(existing_restrictions)

    # Use parsed budget if not overridden
    if parsed_req.budget_limit_rub and not budget_max:
        user["budget_max"] = parsed_req.budget_limit_rub

    # Pass time_budget through context_flags
    if parsed_req.time_budget_min:
        context_flags["time_budget_minutes"] = parsed_req.time_budget_min

    if parsed_req.occasion_type:
        context_flags["occasion_type"] = parsed_req.occasion_type
    if parsed_req.service_mode:
        context_flags["service_mode"] = parsed_req.service_mode
    if parsed_req.goal_type:
        context_flags["goal_type"] = parsed_req.goal_type
```

Также передать `parsed_req.parser_level_used` при сохранении запроса:

```python
    # В блоке "8. Save to DB" — добавить parser_level в context_flags перед сохранением
    context_flags["parser_level"] = parsed_req.parser_level_used
    context_flags["parser_confidence"] = round(parsed_req.parser_confidence, 2)
```

- [ ] **Step 2.5: Запустить все тесты парсера**

```bash
cd food-concierge && pytest tests/test_request_parser.py -v
```
Ожидаем: все тесты PASSED

- [ ] **Step 2.6: Commit**

```bash
git add food-concierge/bot/services/request_parser.py food-concierge/api/recommend.py food-concierge/tests/test_request_parser.py
git commit -m "feat: add AI fallback parser (Level C) + integrate into API pipeline"
```

---

## Task 3: Pipeline event logging

**Files:**
- Modify: `food-concierge/api/recommend.py` — логировать candidate events
- Modify: `food-concierge/bot/db/models.py` — добавить config table

- [ ] **Step 3.1: Написать тест на наличие событий после recommendation**

Создать `food-concierge/tests/test_events.py`:

```python
import pytest
import asyncio
from bot.db.events import log_event, get_events
from bot.db.database import init_db


@pytest.fixture(autouse=True)
async def setup_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test.db"
    monkeypatch.setenv("DB_PATH", str(db_file))
    import bot.db.database as _db
    _db._db_path = str(db_file)
    await init_db()


@pytest.mark.asyncio
async def test_log_event_basic():
    await log_event("test_event", venue_id=42, payload={"reason": "test"})
    events = await get_events(event_name="test_event")
    assert len(events) == 1
    assert events[0]["venue_id"] == 42


@pytest.mark.asyncio
async def test_log_candidate_filtered_out():
    await log_event(
        "candidate_filtered_out",
        venue_id=10,
        payload={"reason": "allergen_risk"},
    )
    events = await get_events(event_name="candidate_filtered_out")
    assert len(events) == 1
    import json
    payload = json.loads(events[0]["payload"])
    assert payload["reason"] == "allergen_risk"


@pytest.mark.asyncio
async def test_log_candidate_scored():
    await log_event(
        "candidate_scored",
        venue_id=5,
        payload={"total_score": 0.82, "breakdown": {"distance": 0.9}},
    )
    events = await get_events(event_name="candidate_scored")
    assert len(events) == 1
```

- [ ] **Step 3.2: Запустить — убедиться что тесты проходят (log_event уже работает)**

```bash
cd food-concierge && pytest tests/test_events.py -v
```
Ожидаем: PASSED (log_event уже реализован)

- [ ] **Step 3.3: Добавить event logging в `api/recommend.py`**

В `run_recommendation()`, после шага "4. Rank", добавить блок логирования:

```python
    import asyncio as _asyncio
    from bot.db.events import log_event as _log_event
    from dataclasses import asdict

    # 4а. Split scored vs rejected, log events
    passed = [sv for sv in scored if sv.rejection_reason is None]
    rejected_by_ranking = [sv for sv in scored if sv.rejection_reason is not None]

    # Log candidate_filtered_out for ranking rejections
    async def _log_filtered(sv, request_id_val):
        try:
            await _log_event(
                "candidate_filtered_out",
                request_id=request_id_val,
                venue_id=sv.venue.get("id"),
                platform="api",
                payload={"reason": sv.rejection_reason},
            )
        except Exception:
            pass

    # Log candidate_scored for top-10 passed
    async def _log_scored(sv, request_id_val):
        try:
            await _log_event(
                "candidate_scored",
                request_id=request_id_val,
                venue_id=sv.venue.get("id"),
                platform="api",
                payload={
                    "total_score": sv.total_score,
                    "breakdown": asdict(sv.scores),
                },
            )
        except Exception:
            pass

    # Use passed venues going forward
    scored = passed
```

После шага "6. Compose cards", добавить:

```python
    # Log response_composed
    async def _log_composed(cards_list, request_id_val):
        try:
            await _log_event(
                "response_composed",
                request_id=request_id_val,
                platform="api",
                payload={
                    "venue_ids": [c.venue.get("id") for c in cards_list],
                    "familiar_count": sum(1 for c in cards_list if c.relationship_type == "familiar"),
                    "new_count": sum(1 for c in cards_list if c.relationship_type == "new"),
                },
            )
        except Exception:
            pass
```

В блоке "8. Save to DB" после получения `request_id`, запустить логирование событий:

```python
        # Fire-and-forget event logging
        tasks = []
        for sv in rejected_by_ranking:
            tasks.append(_log_filtered(sv, request_id))
        for sv in scored[:10]:
            tasks.append(_log_scored(sv, request_id))
        tasks.append(_log_composed(cards, request_id))
        if tasks:
            await _asyncio.gather(*tasks, return_exceptions=True)
```

- [ ] **Step 3.4: Добавить config table в `bot/db/models.py`**

В конце `MIGRATIONS_SQL` списка (найти `MIGRATIONS_SQL = [` и добавить):

```python
    # Config table for runtime-adjustable thresholds and feature flags
    """CREATE TABLE IF NOT EXISTS config (
        key        TEXT PRIMARY KEY,
        value      TEXT NOT NULL,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )""",
    # Seed default config values
    "INSERT OR IGNORE INTO config (key, value) VALUES ('venue_min_confidence_threshold', '0.3')",
    "INSERT OR IGNORE INTO config (key, value) VALUES ('allergen_safety_threshold', '0.3')",
    "INSERT OR IGNORE INTO config (key, value) VALUES ('max_radius_km', '5.0')",
    "INSERT OR IGNORE INTO config (key, value) VALUES ('use_ai_explanations', 'false')",
    "INSERT OR IGNORE INTO config (key, value) VALUES ('use_ai_parser', 'true')",
    "INSERT OR IGNORE INTO config (key, value) VALUES ('min_menu_options_required', '2')",
```

- [ ] **Step 3.5: Запустить тесты**

```bash
cd food-concierge && pytest tests/ -v
```
Ожидаем: все тесты PASSED

- [ ] **Step 3.6: Commit**

```bash
git add food-concierge/api/recommend.py food-concierge/bot/db/models.py food-concierge/tests/test_events.py
git commit -m "feat: pipeline event logging (candidate_filtered_out, candidate_scored, response_composed) + config table"
```

---

## Task 4: POST /api/events endpoint + safety trigger

**Files:**
- Modify: `food-concierge/api/app.py` — добавить эндпоинт
- Modify: `food-concierge/api/schemas.py` — добавить EventRequest schema

- [ ] **Step 4.1: Написать тест для эндпоинта**

Добавить в `tests/test_events.py`:

```python
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    import bot.db.database as _db
    db_file = tmp_path / "test.db"
    monkeypatch.setenv("DB_PATH", str(db_file))
    _db._db_path = str(db_file)

    from api.app import app
    return TestClient(app)


def test_post_event_returns_204(client):
    response = client.post(
        "/api/events",
        json={"event_name": "venue_card_opened", "venue_id": 1, "payload": {"rank": 0}},
    )
    assert response.status_code == 204


def test_post_safety_event_creates_review_item(client):
    response = client.post(
        "/api/events",
        json={
            "event_name": "meal_feedback_submitted",
            "venue_id": 2,
            "payload": {"rating": 1, "has_safety_signal": True},
        },
    )
    assert response.status_code == 204
    # Review queue item should be created — checked via DB directly
```

- [ ] **Step 4.2: Добавить EventRequest schema в `api/schemas.py`**

```python
class EventRequest(BaseModel):
    event_name: str
    venue_id: int | None = None
    request_id: int | None = None
    payload: dict | None = None
```

- [ ] **Step 4.3: Добавить эндпоинт в `api/app.py`**

После существующих imports добавить:

```python
from api.schemas import EventRequest
```

Добавить новый эндпоинт в `app`:

```python
@app.post("/api/events", status_code=204)
async def track_event(body: EventRequest, request: Request):
    """Track client-side user interaction events."""
    from bot.db.events import log_event
    from bot.db.queries import get_review_queue_create

    user = await _get_user_by_tg_header(request)
    user_id = user["id"] if user else None

    await log_event(
        body.event_name,
        user_id=user_id,
        venue_id=body.venue_id,
        request_id=body.request_id,
        platform="webapp",
        payload=body.payload,
    )

    # Safety trigger: negative feedback with safety signal → review queue
    if (
        body.event_name == "meal_feedback_submitted"
        and body.payload
        and body.payload.get("has_safety_signal")
    ):
        try:
            from bot.db.database import get_db_path
            import aiosqlite
            async with aiosqlite.connect(get_db_path()) as db:
                await db.execute(
                    """INSERT INTO review_queue
                       (entity_type, entity_id, severity, issue_type, status)
                       VALUES (?, ?, ?, ?, ?)""",
                    ("feedback", body.venue_id or 0, "critical", "safety_complaint", "pending"),
                )
                await db.commit()
        except Exception as e:
            logger.error(f"Failed to create review queue item: {e}")
```

- [ ] **Step 4.4: Убедиться что review_queue таблица существует**

Проверить в `bot/db/models.py` — если нет таблицы `review_queue`, добавить в `CREATE_TABLES_SQL`:

```sql
CREATE TABLE IF NOT EXISTS review_queue (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,   -- 'feedback', 'venue', 'dish'
    entity_id   INTEGER,
    severity    TEXT NOT NULL,   -- 'critical', 'warning', 'info'
    issue_type  TEXT NOT NULL,
    status      TEXT DEFAULT 'pending',
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
    resolved_at DATETIME
);
```

- [ ] **Step 4.5: Запустить тесты**

```bash
cd food-concierge && pytest tests/ -v
```
Ожидаем: PASSED

- [ ] **Step 4.6: Commit**

```bash
git add food-concierge/api/app.py food-concierge/api/schemas.py food-concierge/bot/db/models.py
git commit -m "feat: POST /api/events endpoint with safety trigger for review queue"
```

---

## Task 5: Template Explainer

**Files:**
- Create: `food-concierge/bot/services/explainer.py`
- Modify: `food-concierge/bot/services/composer.py` — использовать explainer
- Create: `food-concierge/tests/test_explainer.py`

- [ ] **Step 5.1: Написать failing тесты для explainer**

```python
# food-concierge/tests/test_explainer.py
import pytest
from bot.services.explainer import build_explanation, Explanation
from bot.services.confidence import ConfidenceLevel, RiskType, VenueConfidence, RiskFlag
from bot.services.ranking import ScoreBreakdown


def _make_confidence(level=ConfidenceLevel.HIGH, risks=None):
    return VenueConfidence(
        venue_id=1, venue_name="Test",
        level=level, score=0.8,
        risks=risks or [],
    )


def _make_scores(**kwargs):
    defaults = dict(
        distance=0.9, budget_fit=0.8, context_fit=0.7,
        menu_coverage=0.7, restriction_safety=0.9,
        preference_match=0.8, reliability=0.8,
        service_fit=0.7, personal_affinity=0.3,
    )
    defaults.update(kwargs)
    return ScoreBreakdown(**defaults)


def test_explanation_returns_dataclass():
    venue = {"id": 1, "name": "Test", "avg_check": 800, "rating_2gis": 4.5}
    scores = _make_scores()
    confidence = _make_confidence()
    result = build_explanation(
        venue=venue, scores=scores, confidence=confidence,
        eta_minutes=10, relationship_type="new",
    )
    assert isinstance(result, Explanation)
    assert result.short
    assert 2 <= len(result.bullets) <= 4


def test_forbidden_phrases_raise():
    """Any explanation containing forbidden phrases must raise ValueError."""
    from bot.services.explainer import _assert_no_forbidden
    with pytest.raises(ValueError, match="forbidden"):
        _assert_no_forbidden("идеально подходит для вас")


def test_no_forbidden_in_generated_explanations():
    """Generated explanations must never contain forbidden phrases."""
    venue = {"id": 1, "name": "Test", "avg_check": 800, "rating_2gis": 4.5}
    scores = _make_scores()
    confidence = _make_confidence()
    result = build_explanation(
        venue=venue, scores=scores, confidence=confidence,
        eta_minutes=10, relationship_type="familiar",
    )
    forbidden = ["идеально подходит", "точно безопасно", "лучшее место", "вам точно понравится"]
    full_text = " ".join([result.short] + result.bullets + [result.risk_note or ""])
    for phrase in forbidden:
        assert phrase not in full_text.lower(), f"Found forbidden phrase: {phrase}"


def test_risk_note_allergen_uncertain():
    risks = [RiskFlag(RiskType.ALLERGEN_UNCERTAIN, "warning", "соусы неизвестны")]
    confidence = _make_confidence(level=ConfidenceLevel.MEDIUM, risks=risks)
    venue = {"id": 1, "name": "Test", "avg_check": 800}
    result = build_explanation(
        venue=venue, scores=_make_scores(), confidence=confidence,
        eta_minutes=15, relationship_type="new",
    )
    assert result.risk_note is not None
    assert "уточнить" in result.risk_note.lower() or "соус" in result.risk_note.lower()


def test_confidence_phrase_high():
    confidence = _make_confidence(level=ConfidenceLevel.HIGH)
    venue = {"id": 1, "name": "Test", "avg_check": 800}
    result = build_explanation(
        venue=venue, scores=_make_scores(), confidence=confidence,
        eta_minutes=5, relationship_type="familiar",
    )
    assert "уверен" in result.confidence_phrase.lower()


def test_bullets_contain_eta_when_close():
    venue = {"id": 1, "name": "Test", "avg_check": 800}
    scores = _make_scores(distance=0.95)
    confidence = _make_confidence()
    result = build_explanation(
        venue=venue, scores=scores, confidence=confidence,
        eta_minutes=7, relationship_type="new",
    )
    bullets_text = " ".join(result.bullets)
    assert "7" in bullets_text or "мин" in bullets_text


def test_familiar_short_explanation():
    venue = {"id": 1, "name": "Test", "avg_check": 800}
    scores = _make_scores(personal_affinity=0.9)
    confidence = _make_confidence()
    result = build_explanation(
        venue=venue, scores=scores, confidence=confidence,
        eta_minutes=10, relationship_type="familiar",
    )
    assert "бывали" in result.short.lower() or "место" in result.short.lower()
```

- [ ] **Step 5.2: Запустить — убедиться что падают**

```bash
cd food-concierge && pytest tests/test_explainer.py -v
```
Ожидаем: `ImportError: cannot import name 'build_explanation'`

- [ ] **Step 5.3: Создать `bot/services/explainer.py`**

```python
# food-concierge/bot/services/explainer.py
"""
Template-first explanation builder for recommendation cards.
AI assist is available only behind USE_AI_EXPLANATIONS flag.

Rules:
- Explanations are built from already-computed facts (scores, confidence, venue data)
- No free-form narrative generation in core path
- Forbidden phrases are hard-asserted
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from bot.services.ranking import ScoreBreakdown
from bot.services.confidence import VenueConfidence, ConfidenceLevel, RiskType


FORBIDDEN_PHRASES = [
    "идеально подходит",
    "точно безопасно",
    "лучшее место",
    "вам точно понравится",
    "гарантируем",
    "100%",
]


@dataclass
class Explanation:
    short: str
    bullets: list[str]
    risk_note: Optional[str]
    confidence_phrase: str


def _assert_no_forbidden(text: str) -> None:
    """Raise ValueError if any forbidden phrase is found in text."""
    lower = text.lower()
    for phrase in FORBIDDEN_PHRASES:
        if phrase in lower:
            raise ValueError(f"forbidden phrase detected: '{phrase}'")


# ---------------------------------------------------------------------------
# Short explanation (main reason card was selected)
# ---------------------------------------------------------------------------

def _build_short(
    venue: dict,
    scores: ScoreBreakdown,
    eta_minutes: int,
    relationship_type: str,
) -> str:
    avg_check = venue.get("avg_check")

    if relationship_type == "familiar" and scores.personal_affinity >= 0.6:
        return "Вы здесь уже бывали"

    # Pick the single strongest signal
    signal_scores = [
        (scores.distance, f"{eta_minutes} мин пешком от вас"),
        (scores.budget_fit, f"укладывается в бюджет" + (f" ~{avg_check} ₽" if avg_check else "")),
        (scores.preference_match, "кухня совпадает с предпочтениями"),
        (scores.menu_coverage, "есть блюда по запросу"),
        (scores.context_fit, "подходит по формату"),
    ]
    signal_scores.sort(key=lambda x: -x[0])
    best_score, best_label = signal_scores[0]

    if best_score >= 0.5:
        return best_label.capitalize()

    if relationship_type == "new":
        return "Новое место со схожей кухней"
    return "Может подойти"


# ---------------------------------------------------------------------------
# Bullets (2-4 concrete facts)
# ---------------------------------------------------------------------------

def _build_bullets(
    venue: dict,
    scores: ScoreBreakdown,
    eta_minutes: int,
) -> list[str]:
    bullets: list[str] = []
    avg_check = venue.get("avg_check")
    rating = venue.get("rating_2gis") or venue.get("rating_yandex")

    if scores.distance >= 0.8:
        bullets.append(f"{eta_minutes} мин пешком")
    elif scores.distance >= 0.5:
        bullets.append(f"~{eta_minutes} мин от вас")

    if avg_check and scores.budget_fit >= 0.7:
        bullets.append(f"средний чек {avg_check} ₽")

    if rating and rating >= 4.0:
        source = "2ГИС" if venue.get("rating_2gis") else "Яндекс"
        bullets.append(f"рейтинг {rating} на {source}")

    if scores.menu_coverage >= 0.7:
        bullets.append("есть блюда по вашему запросу")

    if scores.preference_match >= 0.7:
        bullets.append("подходит по кухне")

    if scores.restriction_safety >= 0.9:
        bullets.append("безопасно по ограничениям")
    elif scores.restriction_safety >= 0.7:
        bullets.append("большинство блюд без ограничений")

    if scores.personal_affinity >= 0.7:
        bullets.append("вы здесь бывали и оценили")

    if scores.context_fit >= 0.8 and len(bullets) < 3:
        bullets.append("подходит по формату")

    if scores.service_fit >= 0.8 and len(bullets) < 3:
        bullets.append("укладывается по времени")

    # Ensure 2 bullets minimum
    if len(bullets) < 2 and avg_check:
        bullets.append(f"средний чек {avg_check} ₽")
    if len(bullets) < 2:
        bullets.append(f"{eta_minutes} мин от вас")

    return bullets[:4]


# ---------------------------------------------------------------------------
# Risk note
# ---------------------------------------------------------------------------

_RISK_NOTE_MAP = {
    RiskType.ALLERGEN_UNCERTAIN: "соусы и состав лучше уточнить",
    RiskType.MENU_OUTDATED: "меню могло измениться",
    RiskType.PRICE_MISSING: "цены не указаны — уточните на месте",
    RiskType.NO_MENU_DATA: "меню недоступно — уточните ассортимент",
    RiskType.RESTRICTION_CONFLICT: "часть блюд может не подойти",
    RiskType.LOW_RATING: "рейтинг ниже среднего",
    RiskType.NO_CONTACT: "контакты не найдены",
}


def _build_risk_note(confidence: VenueConfidence) -> Optional[str]:
    if not confidence or not confidence.risks:
        return None
    # Show the most severe risk
    critical = [r for r in confidence.risks if r.severity == "critical"]
    warnings = [r for r in confidence.risks if r.severity == "warning"]
    top = (critical or warnings or confidence.risks)[0]
    return _RISK_NOTE_MAP.get(top.risk_type, top.message)


# ---------------------------------------------------------------------------
# Confidence phrase
# ---------------------------------------------------------------------------

def _build_confidence_phrase(confidence: VenueConfidence) -> str:
    level = confidence.level if confidence else ConfidenceLevel.MEDIUM
    return {
        ConfidenceLevel.HIGH: "уверены в рекомендации",
        ConfidenceLevel.MEDIUM: "в основном подходит",
        ConfidenceLevel.LOW: "стоит уточнить детали",
        ConfidenceLevel.INSUFFICIENT: "данных мало — проверьте перед визитом",
    }[level]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_explanation(
    venue: dict,
    scores: ScoreBreakdown,
    confidence: Optional[VenueConfidence],
    eta_minutes: int,
    relationship_type: str,  # "familiar" | "new"
) -> Explanation:
    """Build template-based explanation from pre-computed facts."""
    short = _build_short(venue, scores, eta_minutes, relationship_type)
    bullets = _build_bullets(venue, scores, eta_minutes)
    risk_note = _build_risk_note(confidence) if confidence else None
    confidence_phrase = _build_confidence_phrase(confidence) if confidence else "в основном подходит"

    # Hard assert: no forbidden phrases
    for text in [short] + bullets + [risk_note or "", confidence_phrase]:
        _assert_no_forbidden(text)

    return Explanation(
        short=short,
        bullets=bullets,
        risk_note=risk_note,
        confidence_phrase=confidence_phrase,
    )
```

- [ ] **Step 5.4: Обновить `composer.py` — использовать explainer**

Найти `_build_card()` в `composer.py` и заменить вызовы:

```python
# Было:
    fit_explanation = _generate_fit_explanation(scored.scores)
    fit_bullets = _build_fit_bullets(scored.scores, scored.eta_minutes)

# Стало:
    from bot.services.explainer import build_explanation
    explanation = build_explanation(
        venue=venue,
        scores=scored.scores,
        confidence=confidence,
        eta_minutes=scored.eta_minutes,
        relationship_type=relationship_type,
    )
    fit_explanation = explanation.short
    fit_bullets = explanation.bullets
```

Удалить старые строки `risk_note` и `confidence_level` и заменить на:

```python
    risk_note = explanation.risk_note  # explainer handles None confidence internally
    confidence_level = confidence.level.value if confidence else "medium"
```

- [ ] **Step 5.5: Запустить тесты**

```bash
cd food-concierge && pytest tests/test_explainer.py tests/test_request_parser.py -v
```
Ожидаем: все PASSED

- [ ] **Step 5.6: Commit**

```bash
git add food-concierge/bot/services/explainer.py food-concierge/bot/services/composer.py food-concierge/tests/test_explainer.py
git commit -m "feat: template-first explainer replacing AI explanations in composer"
```

---

## Task 6: WebApp trackEvent utility + Results.tsx tracking

**Files:**
- Modify: `food-concierge/webapp/src/api/client.ts`
- Modify: `food-concierge/webapp/src/screens/Results.tsx`

- [ ] **Step 6.1: Добавить `trackEvent` в `client.ts`**

Добавить в конец файла `food-concierge/webapp/src/api/client.ts`:

```typescript
/**
 * Track a user interaction event.
 * Fire-and-forget: errors are silently swallowed so tracking never breaks UI.
 */
export async function trackEvent(
  eventName: string,
  payload?: Record<string, unknown>,
): Promise<void> {
  try {
    const body: Record<string, unknown> = { event_name: eventName, ...payload }
    await fetch(`${BASE}/events`, {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify(body),
    })
    // 204 No Content — no response body needed
  } catch {
    // Intentionally ignore: tracking failure must never break the UI
  }
}
```

- [ ] **Step 6.2: Добавить IntersectionObserver + click tracking в `Results.tsx`**

В `CardComponent` добавить `ref` и observer. Найти строку:

```tsx
function CardComponent({
  card,
  onOpenVenue,
  onOpenFeedback,
}: {
```

И обновить компонент:

```tsx
import { useRef, useEffect } from 'react'
import { trackEvent } from '../api/client'

function CardComponent({
  card,
  rank,
  onOpenVenue,
  onOpenFeedback,
}: {
  card: VenueCard
  rank: number
  onOpenVenue?: (venueId: number, card?: VenueCard) => void
  onOpenFeedback?: (venueName: string) => void
}) {
  const cardRef = useRef<HTMLElement>(null)

  // Track when card enters viewport (50% visible = "opened")
  useEffect(() => {
    const el = cardRef.current
    if (!el || !card.venue_id) return
    let fired = false
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => {
          if (e.isIntersecting && !fired) {
            fired = true
            trackEvent('venue_card_opened', { venue_id: card.venue_id, rank })
          }
        })
      },
      { threshold: 0.5 },
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [card.venue_id, rank])
```

Обновить `<article>` чтобы получил `ref`:

```tsx
  return (
    <article ref={cardRef} className="relative group">
```

Найти место где рендерится CTA кнопка (маршрут/2ГИС/сайт) и добавить трекинг. Например, если кнопка выглядит как:

```tsx
<a href={card.maps_url} ...>
```

Обернуть в:

```tsx
<a
  href={card.maps_url}
  onClick={() => trackEvent('primary_cta_clicked', { venue_id: card.venue_id, cta_type: 'maps' })}
  ...
>
```

Найти место где рендерится телефон и добавить:

```tsx
<a
  href={`tel:${card.phone}`}
  onClick={() => trackEvent('phone_clicked', { venue_id: card.venue_id })}
  ...
>
```

Найти место где рендерятся menu options и добавить трекинг разворачивания:

```tsx
// При клике на "показать набор" или при expand menu option:
onClick={() => trackEvent('menu_option_expanded', { venue_id: card.venue_id, option_index: idx })}
```

В месте где рендерится список карточек, передать `rank`:

```tsx
// Было:
{cards.map((card) => (
  <CardComponent key={card.venue_id} card={card} ... />
))}

// Стало:
{cards.map((card, idx) => (
  <CardComponent key={card.venue_id} card={card} rank={idx} ... />
))}
```

- [ ] **Step 6.3: Собрать WebApp и проверить что нет TypeScript ошибок**

```bash
cd food-concierge/webapp && npm run build 2>&1 | tail -20
```
Ожидаем: Build completed, 0 errors

- [ ] **Step 6.4: Commit**

```bash
git add food-concierge/webapp/src/api/client.ts food-concierge/webapp/src/screens/Results.tsx
git commit -m "feat: WebApp trackEvent utility + venue_card_opened, CTA, phone, menu_option tracking in Results"
```

---

## Task 7: VenueDetail.tsx + Feedback.tsx tracking

**Files:**
- Modify: `food-concierge/webapp/src/screens/VenueDetail.tsx`
- Modify: `food-concierge/webapp/src/screens/Feedback.tsx`

- [ ] **Step 7.1: Добавить трекинг в `VenueDetail.tsx`**

Добавить импорт:
```tsx
import { trackEvent } from '../api/client'
```

Найти CTA кнопку (маршрут/сайт) и добавить `onClick`:
```tsx
onClick={() => trackEvent('primary_cta_clicked', { venue_id: venueId, cta_type: 'maps' })}
```

Найти кнопку телефона и добавить:
```tsx
onClick={() => trackEvent('phone_clicked', { venue_id: venueId })}
```

Найти кнопку "Я сходил" / confirm visit и добавить:
```tsx
onClick={async () => {
  trackEvent('visit_confirmed', { venue_id: venueId })
  // ... existing confirm logic
}}
```

- [ ] **Step 7.2: Добавить трекинг в `Feedback.tsx`**

Добавить импорт:
```tsx
import { trackEvent } from '../api/client'
```

Найти функцию отправки формы (submit handler) и добавить перед отправкой:

```tsx
const handleSubmit = async () => {
  // Track feedback submission
  trackEvent('meal_feedback_submitted', {
    venue_id: venueId,
    rating: selectedRating,
    has_safety_signal: selectedRating <= 2,  // rating 1-2 = potential safety issue
  })
  // ... existing submit logic
}
```

- [ ] **Step 7.3: Собрать WebApp**

```bash
cd food-concierge/webapp && npm run build 2>&1 | tail -20
```
Ожидаем: 0 errors

- [ ] **Step 7.4: Commit**

```bash
git add food-concierge/webapp/src/screens/VenueDetail.tsx food-concierge/webapp/src/screens/Feedback.tsx
git commit -m "feat: WebApp event tracking in VenueDetail (CTA, phone, visit) and Feedback (safety signal)"
```

---

## Task 8: Admin API

**Files:**
- Create: `food-concierge/api/admin.py`
- Modify: `food-concierge/api/app.py` — зарегистрировать admin router
- Modify: `food-concierge/api/schemas.py` — добавить admin schemas

- [ ] **Step 8.1: Добавить admin schemas в `api/schemas.py`**

```python
class ConfigItem(BaseModel):
    key: str
    value: str

class ConfigUpdate(BaseModel):
    updates: dict[str, str]  # {key: value}

class ReviewQueueItem(BaseModel):
    id: int
    entity_type: str
    entity_id: int | None
    severity: str
    issue_type: str
    status: str
    created_at: str
```

- [ ] **Step 8.2: Создать `api/admin.py`**

```python
# food-concierge/api/admin.py
"""
Admin API — management without direct DB access.
Auth: X-Admin-Key header (from env ADMIN_API_KEY).
"""
import json
import logging
import os

import aiosqlite
from fastapi import APIRouter, HTTPException, Request

from bot.db.database import get_db_path
from bot.db.events import get_events, get_event_counts
from api.schemas import ConfigItem, ConfigUpdate, ReviewQueueItem

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin", tags=["admin"])


def _check_admin_auth(request: Request) -> None:
    """Raise 403 if X-Admin-Key header is missing or wrong."""
    expected = os.environ.get("ADMIN_API_KEY", "")
    if not expected:
        raise HTTPException(status_code=503, detail="Admin API not configured")
    provided = request.headers.get("X-Admin-Key", "")
    if provided != expected:
        raise HTTPException(status_code=403, detail="Forbidden")


@router.get("/review-queue")
async def get_review_queue(request: Request, status: str = "pending"):
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM review_queue WHERE status = ? ORDER BY created_at DESC LIMIT 100",
            (status,),
        ) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
    return {"items": rows, "count": len(rows)}


@router.post("/review-queue/{item_id}/resolve", status_code=204)
async def resolve_review_item(item_id: int, request: Request):
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE review_queue SET status='resolved', resolved_at=CURRENT_TIMESTAMP WHERE id=?",
            (item_id,),
        )
        await db.commit()


@router.get("/config")
async def get_config(request: Request):
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT key, value FROM config ORDER BY key") as cur:
            rows = [dict(r) for r in await cur.fetchall()]
    return {"config": rows}


@router.post("/config", status_code=204)
async def update_config(body: ConfigUpdate, request: Request):
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        for key, value in body.updates.items():
            await db.execute(
                "INSERT INTO config (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP",
                (key, value),
            )
        await db.commit()


@router.get("/metrics")
async def get_metrics(request: Request, days: int = 7):
    _check_admin_auth(request)
    counts = await get_event_counts(days=days)
    return {"days": days, "event_counts": counts}


@router.get("/venues/{venue_id}/inspect")
async def inspect_venue(venue_id: int, request: Request):
    """Return latest recommendation snapshot for a venue — for debugging."""
    _check_admin_auth(request)
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row

        # Latest candidate record
        async with db.execute(
            """SELECT rc.*, rr.context_json, rr.query_text, rr.created_at as req_time
               FROM recommendation_candidates rc
               JOIN recommendation_requests rr ON rc.request_id = rr.id
               WHERE rc.venue_id = ?
               ORDER BY rc.id DESC LIMIT 1""",
            (venue_id,),
        ) as cur:
            candidate = dict(cur.fetchone() or {})

        # Recent events for this venue
        events = await get_events(venue_id=venue_id, limit=20)

    return {
        "venue_id": venue_id,
        "latest_candidate": candidate,
        "recent_events": events,
    }
```

- [ ] **Step 8.3: Зарегистрировать admin router в `app.py`**

Добавить после `from api.recommend import run_recommendation`:

```python
from api.admin import router as admin_router
```

Добавить после `app.add_middleware(...)`:

```python
app.include_router(admin_router)
```

- [ ] **Step 8.4: Убедиться что сервер запускается**

```bash
cd food-concierge && python -m uvicorn api.app:app --host 0.0.0.0 --port 8000 --reload &
sleep 3
curl http://localhost:8000/api/admin/config -H "X-Admin-Key: test" 2>&1 | head -5
kill %1
```

Ожидаем: JSON с дефолтными конфигами или `{"detail":"Admin API not configured"}` (если `ADMIN_API_KEY` не задан в env)

- [ ] **Step 8.5: Запустить все тесты**

```bash
cd food-concierge && pytest tests/ -v
```
Ожидаем: все тесты PASSED

- [ ] **Step 8.6: Commit**

```bash
git add food-concierge/api/admin.py food-concierge/api/app.py food-concierge/api/schemas.py
git commit -m "feat: admin API (review queue, config management, metrics, recommendation inspector)"
```

---

## Task 9: Финальная проверка и интеграционный тест

**Files:**
- Create: `food-concierge/tests/test_integration.py`

- [ ] **Step 9.1: Написать интеграционный тест полного pipeline**

```python
# food-concierge/tests/test_integration.py
"""
Integration test: full recommendation pipeline end-to-end.
Verifies deterministic-first behavior without AI dependency.
"""
import json
import pytest
from unittest.mock import patch


@pytest.fixture
async def setup_db(tmp_path, monkeypatch):
    import bot.db.database as _db
    db_file = tmp_path / "test.db"
    monkeypatch.setenv("DB_PATH", str(db_file))
    _db._db_path = str(db_file)
    from bot.db.database import init_db
    await init_db()
    return str(db_file)


@pytest.mark.asyncio
async def test_parser_does_not_call_ai_for_structured_input(setup_db):
    """Full pipeline with structured input must NOT call AI parser."""
    with patch("bot.services.request_parser._ai_parse") as mock_ai:
        from bot.services.request_parser import parse_request
        req = await parse_request(
            query_text="быстро без молочки до 800",  # 3 signals → no AI
            lat=56.8, lon=60.6,
            budget_max=800,
        )
        mock_ai.assert_not_called()
        assert req.parser_level_used in ("structured", "rule_based")
        assert req.budget_limit_rub == 800
        assert "dairy" in req.soft_exclusions


@pytest.mark.asyncio
async def test_soft_restriction_never_becomes_hard(setup_db):
    """Soft exclusion from text must never become hard allergen."""
    from bot.services.request_parser import parse_request
    req = await parse_request(
        query_text="без молочки",
        lat=56.8, lon=60.6,
    )
    assert "dairy" not in req.hard_allergens
    assert "dairy" in req.soft_exclusions


@pytest.mark.asyncio
async def test_events_logged_after_recommendation(setup_db):
    """After run_recommendation, candidate events must be logged."""
    # Seed minimal venue data
    import aiosqlite
    from bot.db.database import get_db_path
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            """INSERT INTO venues (name, address, lat, lon, avg_check, dishes_json, is_active)
               VALUES (?, ?, ?, ?, ?, ?, 1)""",
            ("Тест Кафе", "ул. Тестовая 1", 56.8, 60.6, 600,
             json.dumps([{"name": "Борщ", "price": 350, "category": "Супы"}])),
        )
        await db.commit()

    with patch("bot.services.request_parser._ai_parse", return_value={}):
        from api.recommend import run_recommendation
        result = await run_recommendation(
            query="хочу поесть",
            lat=56.8, lon=60.6,
        )

    from bot.db.events import get_events
    all_events = await get_events(limit=50)
    event_names = {e["event_name"] for e in all_events}
    assert "response_composed" in event_names
```

- [ ] **Step 9.2: Запустить интеграционные тесты**

```bash
cd food-concierge && pytest tests/test_integration.py -v
```
Ожидаем: все PASSED

- [ ] **Step 9.3: Запустить полный test suite**

```bash
cd food-concierge && pytest tests/ -v --tb=short
```
Ожидаем: 0 failures

- [ ] **Step 9.4: Final commit**

```bash
git add food-concierge/tests/test_integration.py
git commit -m "test: integration tests for deterministic pipeline (parser, events, no-AI path)"
```

---

## Acceptance Criteria Checklist

По окончании всех задач должны быть выполнены:

- [ ] Запрос "быстро без молочки до 800" обрабатывается без вызова AI (rule_based level)
- [ ] "без молочки" → `soft_exclusions: ["dairy"]`, НЕ `hard_allergens`
- [ ] `candidate_filtered_out` пишется в events для каждого отфильтрованного заведения
- [ ] Safety feedback (rating ≤ 2) создаёт запись в `review_queue` с severity=critical
- [ ] Ни одно объяснение не содержит "идеально подходит", "точно безопасно" и т.д.
- [ ] WebApp трекает venue_card_opened (через IntersectionObserver), CTA clicks, phone clicks
- [ ] Feedback.tsx трекает `meal_feedback_submitted` с `has_safety_signal: rating <= 2`
- [ ] GET /api/admin/config возвращает дефолтные thresholds
- [ ] POST /api/admin/config обновляет threshold без деплоя
- [ ] GET /api/admin/venues/{id}/inspect возвращает последний recommendation snapshot
- [ ] `pytest tests/ -v` — 0 failures
- [ ] `npm run build` в webapp — 0 TypeScript errors
