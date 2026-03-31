# Matched Dishes + Combo Prices — Design Spec

**Date:** 2026-03-31
**Status:** Approved

## Problem

When a user searches "бургер", the results card shows a venue that matches but doesn't display which specific burgers are available or their prices. Combo options show only a combined total price, not individual item prices. The user has no way to quickly evaluate whether the venue is worth visiting for their specific request.

## Solution

Add a "Найдено по запросу" section to each result card showing 2–3 top matching dishes with individual prices. Fix combo options to show per-item prices alongside the total.

## Backend Changes

### 1. `bot/services/ranking.py` — Surface matched dishes

In `rank_venues()`, when computing `menu_coverage` score for each venue, the top scored dishes are already computed via `_score_dish`. Capture the top 3 by score and attach to `ScoredVenue` as `top_matched_dishes`.

```python
@dataclass
class MatchedDishEntry:
    name: str
    price: int | None
    category: str | None

# Added to ScoredVenue:
top_matched_dishes: list[MatchedDishEntry] = field(default_factory=list)
```

Selection: dishes with `_score_dish() > 0`, sorted descending, take top 3.

### 2. `api/schemas.py` — New output models

```python
class MatchedDishOut(BaseModel):
    name: str
    price: int | None = None
    category: str | None = None

# Added to VenueCardOut:
matched_dishes: list[MatchedDishOut] = []
avg_price_by_category: int | None = None  # fallback if matched_dishes is empty
```

`MenuOptionItemOut` already has a `price` field — no schema change needed there, only frontend was ignoring it.

### 3. `api/recommend.py` — Pass through to VenueCardOut

When converting `ScoredVenue` → `VenueCardOut`, map `top_matched_dishes` → `matched_dishes`.

**Fallback:** if `matched_dishes` is empty after conversion, compute `avg_price_by_category`:
- Look at all venue dishes
- Find the category most relevant to the query (highest keyword overlap)
- Compute median price of dishes in that category
- Attach as `avg_price_by_category`

## Frontend Changes

### `webapp/src/pages/Results.jsx` — Card layout

New card structure inside `<article>`, top to bottom:

1. **Photo / placeholder** — unchanged
2. **Name + meta line** (cuisine · eta · avg_check) — unchanged
3. **"Найдено по запросу" section** — NEW
4. **Combo options** — existing, fixed rendering
5. **fit_bullets quote** — moved below combo
6. **Risk note** — unchanged
7. **Buttons** — unchanged

#### "Найдено по запросу" section

Renders when `matched_dishes.length > 0` OR `avg_price_by_category` is set.

```
┌─────────────────────────────────┐
│ 🔍 Найдено по запросу           │
│ Бургер BBQ              490 ₽   │
│ Бургер с грибами        420 ₽   │
│ Чизбургер               350 ₽   │
└─────────────────────────────────┘
```

Fallback (no matched_dishes but avg_price_by_category):
```
┌─────────────────────────────────┐
│ 🔍 Найдено по запросу           │
│ Средний чек по категории ~450 ₽ │
└─────────────────────────────────┘
```

If neither — section hidden entirely.

Rules:
- Show max 3 dishes
- Dish with `price: null` → render name only, no price column
- No placeholder dashes for missing prices

#### Combo options — fixed rendering

Replace current single-line format with per-item rows + total:

```
Сытный вариант
  Бургер BBQ       490 ₽
  Кола             150 ₽
  ──────────────────────
  Итого            640 ₽
```

Rules:
- If any item has `price: null` → omit the total row entirely for that combo
- Items without price: show name only
- Keep `role_label` as the combo header

## Edge Cases

| Situation | Behaviour |
|-----------|-----------|
| `matched_dishes` empty, no `avg_price_by_category` | Hide "Найдено по запросу" section |
| Matched dish has `price: null` | Show name, no price |
| Combo item has `price: null` | Show name, skip total row |
| Query is not food-specific ("кальян", "бар") | matched_dishes returns drinks/items from matching category — same logic |
| Venue has no menu data at all | Section hidden, existing "Меню уточняется" confidence note covers it |

## Files to Change

| File | Change |
|------|--------|
| `food-concierge/bot/services/ranking.py` | Add `MatchedDishEntry` dataclass, populate `top_matched_dishes` in `rank_venues()` |
| `food-concierge/api/schemas.py` | Add `MatchedDishOut`, add fields to `VenueCardOut` |
| `food-concierge/api/recommend.py` | Map `top_matched_dishes` → `matched_dishes`, compute fallback `avg_price_by_category` |
| `webapp/src/pages/Results.jsx` | Add "Найдено по запросу" section, fix combo item price rendering |

## Out of Scope

- VenueDetail page changes (separate task if needed)
- Backend ranking algorithm changes
- Allergen display on matched dishes
