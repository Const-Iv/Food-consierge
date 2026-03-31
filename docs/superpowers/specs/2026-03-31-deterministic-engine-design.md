# Food Concierge — Deterministic Engine: Full Implementation Spec

**Date:** 2026-03-31
**Status:** Approved
**Scope:** Rule-based parser, event logging, template explanations, WebApp event tracking, admin/ops

---

## 0. Context

Food Concierge — Telegram-бот + WebApp для персонализированных рекомендаций ресторанов.
Весь pipeline живёт в `food-concierge/bot/services/` и вызывается из двух точек входа:
- `api/recommend.py` — WebApp + REST
- `bot/handlers/recommend.py` — Telegram

Этот документ фиксирует реализацию принципа **deterministic-first, AI-second** в соответствии с PRD-блоками:
- `PRD-блок_ Deterministic Meal Decision Engine.md`
- `PRD-блок_ Детерминированные внутренние правила анализа запроса и подбора блюд.md`

---

## 1. Принцип: Shared Service Layer

**Бот и WebApp не содержат бизнес-логики** — только вызовы сервисов и трекинг событий.
Вся детерминированная логика в `bot/services/`. Оба клиента используют её через `api/recommend.py`.

```
Telegram Bot → bot/handlers/recommend.py ─┐
                                           ├→ bot/services/* → SQLite
WebApp       → api/recommend.py ──────────┘
```

---

## 2. Фаза 1 — Rule-based Request Parser

### 2.1 Новый файл: `bot/services/request_parser.py`

Заменяет `extract_keywords()` в `venue_filter.py`. Реализует 3-уровневый каскад.

### 2.2 Output: RecommendationRequest snapshot

```python
@dataclass
class RecommendationRequest:
    location: tuple[float, float] | None
    time_budget_min: int | None          # null если неизвестно
    budget_limit_rub: int | None
    occasion_type: str | None            # meeting / family / quick / date / solo
    service_mode: str | None             # dine_in / delivery / takeaway
    goal_type: str | None                # light / filling / high_protein / low_sugar
    party_size: int | None
    today_constraints: list[str]         # hard restrictions на сегодня
    query_text: str | None
    parser_level_used: str               # "structured" | "rule_based" | "ai_fallback"
    parser_confidence: float             # 0.0–1.0
    soft_exclusions: list[str]           # предпочтения (не hard)
    hard_allergens: list[str]            # строгие аллергены
```

### 2.3 Level A — Structured input (приоритет 1)

Берём как есть: chips, clarifier fields, saved profile, geo, time.
Пишем напрямую в snapshot без парсинга.

### 2.4 Level B — Rule dictionaries (приоритет 2)

Словари для текстовых запросов:

```python
RESTRICTION_RULES = {
    "без молочки": ("soft", "dairy"),
    "без лактозы": ("soft", "dairy"),
    "аллергия на молоко": ("hard", "dairy"),
    "аллергия на орехи": ("hard", "nuts"),
    "без глютена": ("soft", "gluten"),
    "целиакия": ("hard", "gluten"),
    "веган": ("hard", "vegan"),
    "вегетариан": ("soft", "vegetarian"),
    "халяль": ("hard", "halal"),
    "без свинины": ("hard", "pork"),
    "без рыбы": ("soft", "fish"),
    "аллергия на рыбу": ("hard", "fish"),
}

BUDGET_PATTERNS = {
    r"дёшево|недорого|бюджетно": 500,
    r"в пределах (\d+)": lambda m: int(m.group(1)),
    r"до (\d+)": lambda m: int(m.group(1)),
    r"(\d+)\s*₽": lambda m: int(m.group(1)),
    r"средн": 1200,
    r"не дороже (\d+)": lambda m: int(m.group(1)),
}

TIME_PATTERNS = {
    r"быстро|срочно|перекус": 25,
    r"не спешу|неспешно|спокойно": 90,
    r"обед за (\d+)": lambda m: int(m.group(1)),
    r"(\d+)\s*мин": lambda m: int(m.group(1)),
}

SERVICE_MODE_RULES = {
    "доставка|привезти|привезите": "delivery",
    "с собой|навынос|на вынос": "takeaway",
    "посидеть|сесть|зайти|в ресторан|в кафе": "dine_in",
}

OCCASION_RULES = {
    "встреча|деловой|переговоры|клиент": "meeting",
    "с детьми|с ребёнком|детское меню": "family",
    "свидание|романтик": "date",
    "один|одна|соло": "solo",
    "с друзьями|компани": "friends",
    "после работы|отдохнуть": "after_work",
}

NUTRITION_RULES = {
    "полегче|лёгкое|лёгкий|лёгкая|диет": "light",
    "сытно|сытный|наесться|плотно": "filling",
    "белок|протеин|спорт": "high_protein",
    "без сахара|диабет": "low_sugar",
    "пп|правильное питание": "healthy",
}
```

### 2.5 Level C — AI fallback (только если A+B дали < 2 сигналов)

- Claude возвращает строгий JSON по схеме `RecommendationRequest`
- Обязательная schema validation через Pydantic
- AI **не может**: апгрейдить soft → hard, выдумывать бюджет/локацию/аллергию
- Вызывается асинхронно, лёгкий промпт (не vision, не длинный контекст)

### 2.6 Жёсткие правила парсера

- `soft_exclusion` никогда не становится `hard_allergen` — ни через rule-based, ни через AI
- Если поле неизвестно → `null`, не догадка
- `parser_level_used` логируется в каждом запросе

---

## 3. Фаза 2 — Event Logging

### 3.1 Расширяем `bot/db/events.py`

Таблица `events` уже существует. Добавляем новые типы событий.

### 3.2 Pipeline events (server-side)

| event_name | payload |
|---|---|
| `candidate_filtered_out` | `{venue_id, reason}` |
| `candidate_scored` | `{venue_id, total_score, breakdown_json}` |
| `response_composed` | `{venue_ids, familiar_count, new_count}` |
| `menu_options_generated` | `{venue_id, option_1_role, option_2_role, total_price_1, total_price_2}` |

Reason values для `candidate_filtered_out`:
`allergen_risk | no_menu | low_confidence | insufficient_menu_options | too_far | closed | no_cta | low_score`

### 3.3 User interaction events (client-side → POST /api/events)

| event_name | payload |
|---|---|
| `venue_card_opened` | `{venue_id, rank}` |
| `menu_option_expanded` | `{venue_id, option_index}` |
| `primary_cta_clicked` | `{venue_id, cta_type: maps\|site\|phone}` |
| `phone_clicked` | `{venue_id}` |
| `visit_confirmed` | `{venue_id}` |
| `meal_feedback_submitted` | `{venue_id, rating, has_safety_signal}` |

### 3.4 Safety trigger

```python
if event_name == "meal_feedback_submitted" and payload.get("has_safety_signal"):
    await create_review_queue_item(
        entity_type="feedback",
        severity="critical",
        issue_type="safety_complaint"
    )
```

### 3.5 Новый эндпоинт

```
POST /api/events
Body: {event_name, venue_id?, request_id?, payload?}
Auth: Telegram initData header (уже есть в других эндпоинтах)
Response: 204 No Content
```

---

## 4. Фаза 3 — Template Explanations

### 4.1 Новый файл: `bot/services/explainer.py`

Заменяет AI-генерацию объяснений в `composer.py`. Принимает уже посчитанные факты (scores, confidence, venue data) и оформляет текст по шаблонам.

### 4.2 Output structure

```python
@dataclass
class Explanation:
    short: str              # 1 фраза — главная причина
    bullets: list[str]      # 2–4 конкретных факта
    risk_note: str | None   # только если есть риск
    confidence_phrase: str  # "уверены" / "в основном подходит" / "стоит уточнить"
```

### 4.3 Шаблоны

**short (выбирается по главному сигналу scoring):**
```
distance:  "{eta} мин пешком от вас"
budget:    "укладывается в {budget} ₽"
familiar:  "вы здесь уже бывали"
new:       "новое место с похожей кухней"
occasion:  "подходит для {occasion_label}"
```

**bullets (топ-4 из доступных по фактам):**
```
"есть {N} блюд без {restriction}"
"{eta} мин пешком"
"средний чек {avg_check} ₽"
"рейтинг {rating} на 2ГИС"
"открыто ещё {hours} ч"
"подходит для {occasion}"
"меню обновлено {days_ago} дн. назад"
"кухня: {cuisine}"
```

**risk_note по типу риска:**
```
allergen_uncertain: "соусы лучше уточнить"
menu_outdated:      "меню могло измениться"
price_missing:      "цены не указаны — уточните на месте"
no_contact:         "контакты не найдены"
restriction_conflict: "часть блюд может содержать {ingredient}"
```

**confidence_phrase:**
```
HIGH:         "уверены в рекомендации"
MEDIUM:       "в основном подходит"
LOW:          "стоит уточнить детали"
INSUFFICIENT: "данных мало — проверьте перед визитом"
```

### 4.4 Запрещённые фразы

```python
FORBIDDEN_PHRASES = [
    "идеально подходит", "точно безопасно",
    "лучшее место", "вам точно понравится",
    "гарантируем", "100%",
]
# assert при сборке любого объяснения
```

### 4.5 AI assist за флагом

```python
# config.py
USE_AI_EXPLANATIONS: bool = False  # default: шаблоны

# Если True — AI получает уже посчитанные факты (не сырые данные)
# и только оформляет текст в рамках тех же ограничений
```

---

## 5. Фаза 4 — WebApp Event Tracking

### 5.1 Расширяем `webapp/src/api/client.ts`

```typescript
export async function trackEvent(
  eventName: string,
  payload?: Record<string, unknown>
): Promise<void> {
  try {
    await apiPost('/api/events', { event_name: eventName, ...payload })
  } catch {
    // fire-and-forget: ошибка трекинга не ломает UI
  }
}
```

### 5.2 Где вешаем трекинг

**Results.tsx:**
- Карточка попала в viewport (IntersectionObserver, threshold 0.5) → `venue_card_opened {venue_id, rank}`
- Клик "Развернуть набор" → `menu_option_expanded {venue_id, option_index}`
- Клик CTA (маршрут/сайт) → `primary_cta_clicked {venue_id, cta_type}`
- Клик на телефон → `phone_clicked {venue_id}`

**VenueDetail.tsx:**
- Клик CTA → `primary_cta_clicked {venue_id, cta_type}`
- Клик на телефон → `phone_clicked {venue_id}`

**Feedback.tsx:**
- Сабмит формы → `meal_feedback_submitted {venue_id, rating, has_safety_signal: rating <= 2}`

### 5.3 IntersectionObserver

```typescript
// Results.tsx — per-card ref
useEffect(() => {
  if (!cardRef.current) return
  const observer = new IntersectionObserver(
    (entries) => entries.forEach(e => {
      if (e.isIntersecting)
        trackEvent('venue_card_opened', { venue_id: venue.id, rank })
    }),
    { threshold: 0.5 }
  )
  observer.observe(cardRef.current)
  return () => observer.disconnect()
}, [venue.id, rank])
```

---

## 6. Фаза 5 — Admin/Ops

### 6.1 Новый файл: `api/admin.py`

Auth: `X-Admin-Key` header из env `ADMIN_API_KEY`.

### 6.2 Эндпоинты

```
GET  /api/admin/review-queue                → pending issues из review_queue
POST /api/admin/review-queue/{id}/resolve   → закрыть issue (status = resolved)
GET  /api/admin/venues/{id}/inspect         → полный recommendation snapshot
GET  /api/admin/config                      → текущие thresholds и feature flags
POST /api/admin/config                      → обновить без деплоя
GET  /api/admin/metrics                     → guardrails метрики
```

### 6.3 Config flags (таблица `config` в БД)

| key | type | default | описание |
|---|---|---|---|
| `venue_min_confidence_threshold` | float | 0.3 | минимальный confidence для включения |
| `allergen_safety_threshold` | float | 0.3 | порог restriction_safety |
| `max_radius_km` | float | 5.0 | максимальный радиус поиска |
| `use_ai_explanations` | bool | false | AI-assist для объяснений |
| `use_ai_parser` | bool | true | включить AI fallback парсер |
| `min_menu_options_required` | int | 2 | минимум валидных наборов на заведение |

### 6.4 Recommendation Inspector

```json
{
  "request_snapshot": { "...": "все поля RecommendationRequest" },
  "parser_level_used": "rule_based",
  "candidates": [
    {
      "venue_id": 1, "venue_name": "...",
      "status": "included",
      "score": 0.82,
      "breakdown": { "distance": 0.9, "budget_fit": 0.8, "..." : "..." }
    },
    {
      "venue_id": 2, "venue_name": "...",
      "status": "filtered_out",
      "reason": "allergen_risk"
    }
  ],
  "response": { "cards": ["..."] },
  "events": ["..."]
}
```

---

## 7. Порядок реализации

1. `bot/services/request_parser.py` — rule dictionaries + 3-level cascade
2. Интеграция парсера в `api/recommend.py` и `bot/handlers/recommend.py`
3. `bot/db/events.py` — pipeline events (candidate_filtered_out, candidate_scored, etc.)
4. `POST /api/events` — эндпоинт для клиентских событий + safety trigger
5. `bot/services/explainer.py` — template engine + forbidden phrases
6. Замена AI-объяснений в `composer.py` на `explainer.py`
7. `webapp/src/api/client.ts` — trackEvent utility
8. Трекинг в `Results.tsx`, `VenueDetail.tsx`, `Feedback.tsx`
9. `api/admin.py` — review queue, inspector, config
10. Миграция БД: таблица `config`

---

## 8. Acceptance Criteria

- [ ] Запрос обрабатывается без AI, если достаточно structured input + rule-based
- [ ] AI-парсер не может апгрейдить soft restriction в hard
- [ ] `candidate_filtered_out` логируется с причиной для каждого отфильтрованного заведения
- [ ] Safety complaint (rating ≤ 2) автоматически создаёт запись в `review_queue`
- [ ] Ни одно объяснение не содержит запрещённых фраз
- [ ] WebApp трекает venue_card_opened, CTA clicks, phone clicks, feedback
- [ ] Config thresholds обновляются через admin API без деплоя
- [ ] Recommendation Inspector возвращает полный snapshot с pipeline trace
