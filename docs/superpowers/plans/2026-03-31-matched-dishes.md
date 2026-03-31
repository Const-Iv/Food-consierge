# Matched Dishes + Combo Prices Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show 2–3 matching dishes with individual prices on result cards, plus per-item prices in combo options.

**Architecture:** Add `MatchedDishOut` to API schema, surface `card.matched_dishes[:3]` (already computed in `ranking.py`) through `_card_to_schema`, compute `avg_price_by_category` as fallback. Frontend renders new section + fixes combo pricing. No changes to ranking logic — the data is already there.

**Tech Stack:** Python 3.11, Pydantic v2, FastAPI, React 19, Vite/JSX

---

### Task 1: Update API schemas

**Files:**
- Modify: `food-concierge/api/schemas.py`
- Test: `food-concierge/tests/test_card_schema.py` (create)

- [ ] **Step 1: Write failing tests**

Create `food-concierge/tests/test_card_schema.py`:

```python
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from api.schemas import MatchedDishOut, VenueCardOut, MenuOptionItemOut, MenuOptionOut


def test_matched_dish_out_with_price():
    d = MatchedDishOut(name="Бургер BBQ", price=490, category="Бургеры")
    assert d.name == "Бургер BBQ"
    assert d.price == 490
    assert d.category == "Бургеры"


def test_matched_dish_out_no_price():
    d = MatchedDishOut(name="Чизбургер")
    assert d.price is None
    assert d.category is None


def test_venue_card_out_has_matched_dishes_default():
    card = VenueCardOut(name="Кафе")
    assert card.matched_dishes == []
    assert card.avg_price_by_category is None


def test_menu_option_item_price_optional():
    item = MenuOptionItemOut(name="Кола")
    assert item.price is None


def test_menu_option_total_price_optional():
    opt = MenuOptionOut(role="filling", role_label="Сытный", items=[])
    assert opt.total_price is None
```

- [ ] **Step 2: Run tests to confirm they fail**

```
cd food-concierge
pytest tests/test_card_schema.py -v
```

Expected: 5 failures — `MatchedDishOut` not defined, `VenueCardOut` missing fields, `price` required.

- [ ] **Step 3: Update `api/schemas.py`**

Add `MatchedDishOut` before `VenueCardOut`. Update `MenuOptionItemOut`, `MenuOptionOut`, and `VenueCardOut`:

```python
class MatchedDishOut(BaseModel):
    name: str
    price: int | None = None
    category: str | None = None


class MenuOptionItemOut(BaseModel):
    name: str
    price: float | None = None


class MenuOptionOut(BaseModel):
    role: str
    role_label: str
    items: list[MenuOptionItemOut]
    total_price: float | None = None


class VenueCardOut(BaseModel):
    venue_id: int | None = None
    name: str
    address: str | None = None
    cuisine: str | None = None
    avg_check: int | None = None
    distance_km: float | None = None
    eta_minutes: int | None = None
    rating_2gis: float | None = None
    rating_yandex: float | None = None
    relationship_type: str = "new"
    relationship_label: str = "Новое место"
    total_score: float = 0.0
    fit_explanation: str = ""
    fit_bullets: list[str] = []
    matched_dishes: list[MatchedDishOut] = []
    avg_price_by_category: int | None = None
    menu_options: list[MenuOptionOut] = []
    risk_note: str | None = None
    confidence_level: str = "medium"
    phone: str | None = None
    url_2gis: str | None = None
    url_yandex: str | None = None
    maps_url: str | None = None
    photo: str | None = None
```

- [ ] **Step 4: Run tests to confirm they pass**

```
cd food-concierge
pytest tests/test_card_schema.py -v
```

Expected: 5 passed.

- [ ] **Step 5: Run full test suite to check no regressions**

```
cd food-concierge
pytest --tb=short -q
```

Expected: all previously passing tests still pass.

- [ ] **Step 6: Commit**

```bash
git add food-concierge/api/schemas.py food-concierge/tests/test_card_schema.py
git commit -m "feat: add MatchedDishOut schema + optional prices in MenuOptionItemOut"
```

---

### Task 2: Populate matched_dishes in _card_to_schema

**Files:**
- Modify: `food-concierge/api/recommend.py`
- Test: `food-concierge/tests/test_card_schema.py` (extend)

- [ ] **Step 1: Write failing tests**

Append to `food-concierge/tests/test_card_schema.py`:

```python
from api.recommend import _card_to_schema
from bot.services.composer import RecommendationCard


def _make_card(matched_dishes=None, dishes_json="[]"):
    venue = {
        "id": 1,
        "name": "Бургер Хаус",
        "dishes_json": dishes_json,
    }
    return RecommendationCard(
        venue=venue,
        relationship_type="new",
        relationship_label="Новое место",
        total_score=0.8,
        distance_km=0.5,
        eta_minutes=20,
        avg_check=800,
        fit_explanation="Хорошо подходит",
        fit_bullets=["В бюджете"],
        matched_dishes=matched_dishes or [],
    )


def test_card_to_schema_matched_dishes_top3():
    """Takes only top 3 matched dishes."""
    dishes = [
        {"name": f"Бургер {i}", "price": 400 + i * 10, "category": "Бургеры"}
        for i in range(5)
    ]
    card = _make_card(matched_dishes=dishes)
    result = _card_to_schema(card)
    assert len(result.matched_dishes) == 3
    assert result.matched_dishes[0].name == "Бургер 0"
    assert result.matched_dishes[0].price == 400


def test_card_to_schema_matched_dish_no_price():
    """Dish with missing price → price=None in output."""
    card = _make_card(matched_dishes=[{"name": "Бургер", "category": "Бургеры"}])
    result = _card_to_schema(card)
    assert result.matched_dishes[0].price is None


def test_card_to_schema_avg_price_by_category_fallback():
    """When matched_dishes empty, compute avg from venue dishes."""
    import json
    dishes = [
        {"name": "Бургер Classic", "price": 400, "category": "Бургеры"},
        {"name": "Бургер BBQ", "price": 600, "category": "Бургеры"},
    ]
    card = _make_card(
        matched_dishes=[],
        dishes_json=json.dumps(dishes),
    )
    # Need query context — patch the card's venue with a matching category hint
    # avg_price_by_category should be median of [400, 600] = 500
    result = _card_to_schema(card)
    # When no matched dishes and venue has dishes, avg_price_by_category is set
    assert result.avg_price_by_category is not None
    assert result.avg_price_by_category > 0


def test_card_to_schema_menu_option_item_price_zero_becomes_none():
    """item.price == 0 → MenuOptionItemOut.price is None."""
    import json
    card = _make_card()
    card.menu_options = [{
        "role": "filling",
        "role_label": "Сытный",
        "items": [{"name": "Бургер", "price": 0}],
        "total_price": 0,
    }]
    result = _card_to_schema(card)
    assert result.menu_options[0].items[0].price is None
    assert result.menu_options[0].total_price is None
```

- [ ] **Step 2: Run to confirm failures**

```
cd food-concierge
pytest tests/test_card_schema.py::test_card_to_schema_matched_dishes_top3 \
       tests/test_card_schema.py::test_card_to_schema_matched_dish_no_price \
       tests/test_card_schema.py::test_card_to_schema_avg_price_by_category_fallback \
       tests/test_card_schema.py::test_card_to_schema_menu_option_item_price_zero_becomes_none \
       -v
```

Expected: 4 failures.

- [ ] **Step 3: Update `_card_to_schema` in `food-concierge/api/recommend.py`**

Replace the `_card_to_schema` function (lines 60–104) with:

```python
def _avg_price_from_dishes(dishes: list[dict]) -> int | None:
    """Compute median price from a list of dish dicts. Returns None if no prices."""
    prices = [d["price"] for d in dishes if d.get("price") and d["price"] > 0]
    if not prices:
        return None
    prices.sort()
    mid = len(prices) // 2
    if len(prices) % 2 == 0:
        return round((prices[mid - 1] + prices[mid]) / 2)
    return prices[mid]


def _card_to_schema(card: RecommendationCard) -> VenueCardOut:
    """Convert internal RecommendationCard to API response schema."""
    venue = card.venue

    # Menu options — pass None for price=0 (unknown)
    menu_options = []
    for opt in card.menu_options:
        raw_items = opt.get("items", [])
        items = []
        all_prices_known = True
        total = 0.0
        for item in raw_items:
            raw_price = item.get("price") or 0
            price = float(raw_price) if raw_price > 0 else None
            if price is None:
                all_prices_known = False
            else:
                total += price
            items.append(MenuOptionItemOut(name=item["name"], price=price))
        menu_options.append(MenuOptionOut(
            role=opt.get("role", ""),
            role_label=opt.get("role_label", opt.get("role", "")),
            items=items,
            total_price=round(total, 2) if all_prices_known and items else None,
        ))

    # Matched dishes — top 3 from card.matched_dishes
    matched_dishes = []
    for dish in (card.matched_dishes or [])[:3]:
        raw_price = dish.get("price") or 0
        matched_dishes.append(MatchedDishOut(
            name=dish.get("name", ""),
            price=int(raw_price) if raw_price > 0 else None,
            category=dish.get("category"),
        ))

    # Fallback: avg_price_by_category when no matched dishes
    avg_price_by_category = None
    if not matched_dishes:
        try:
            all_dishes = json.loads(venue.get("dishes_json") or "[]")
        except Exception:
            all_dishes = []
        if all_dishes:
            avg_price_by_category = _avg_price_from_dishes(all_dishes)

    return VenueCardOut(
        venue_id=venue.get("id"),
        name=venue.get("name", ""),
        address=venue.get("address"),
        cuisine=_parse_cuisine(venue),
        avg_check=card.avg_check if card.avg_check else venue.get("avg_check"),
        distance_km=round(card.distance_km, 2) if card.distance_km else None,
        eta_minutes=card.eta_minutes,
        rating_2gis=venue.get("rating_2gis"),
        rating_yandex=venue.get("rating_yandex"),
        relationship_type=card.relationship_type,
        relationship_label=card.relationship_label,
        total_score=round(card.total_score, 4),
        fit_explanation=card.fit_explanation or "",
        fit_bullets=card.fit_bullets or [],
        matched_dishes=matched_dishes,
        avg_price_by_category=avg_price_by_category,
        menu_options=menu_options,
        risk_note=card.risk_note,
        confidence_level=card.confidence_level,
        phone=card.phone,
        url_2gis=card.url_2gis or venue.get("url_2gis"),
        url_yandex=card.url_yandex or venue.get("url_yandex"),
        maps_url=card.maps_url or venue.get("maps_url"),
        photo=_first_photo(venue.get("menu_photos_json")),
    )
```

Also add `MatchedDishOut` to the import from `api.schemas` (line 23–25):

```python
from api.schemas import (
    VenueCardOut, MenuOptionOut, MenuOptionItemOut, MatchedDishOut, RecommendResponse,
)
```

- [ ] **Step 4: Run tests to confirm they pass**

```
cd food-concierge
pytest tests/test_card_schema.py -v
```

Expected: all 9 tests pass.

- [ ] **Step 5: Run full test suite**

```
cd food-concierge
pytest --tb=short -q
```

Expected: all previously passing tests still pass.

- [ ] **Step 6: Commit**

```bash
git add food-concierge/api/recommend.py food-concierge/tests/test_card_schema.py
git commit -m "feat: surface matched_dishes and avg_price_by_category in API response"
```

---

### Task 3: Frontend — "Найдено по запросу" section

**Files:**
- Modify: `webapp/src/pages/Results.jsx`

- [ ] **Step 1: Locate the card body in Results.jsx**

Open `webapp/src/pages/Results.jsx`. The card body starts at line 133 (`<div className="p-6">`). The current structure is:
1. Name + meta (lines 134–139)
2. fit_bullets quote (lines 141–145)
3. menu_options combos (lines 147–161)
4. risk_note (lines 163–168)
5. Buttons (lines 170–188)

We'll insert the new section between name/meta (1) and the existing fit_bullets (2).

- [ ] **Step 2: Add "Найдено по запросу" section**

Replace lines 141–145 (the fit_bullets block) with:

```jsx
{/* Matched dishes — что нашлось по запросу */}
{(card.matched_dishes?.length > 0 || card.avg_price_by_category) && (
  <div className="bg-surface-container-highest/40 rounded-[1rem] p-4 mb-4">
    <p className="text-xs font-bold text-on-surface-variant uppercase tracking-widest mb-2">
      Найдено по запросу
    </p>
    {card.matched_dishes?.length > 0 ? (
      <div className="space-y-1">
        {card.matched_dishes.map((dish, i) => (
          <div key={i} className="flex justify-between items-baseline">
            <span className="text-sm text-on-surface">{dish.name}</span>
            {dish.price != null && (
              <span className="text-sm font-semibold text-on-surface ml-2 shrink-0">
                {dish.price} ₽
              </span>
            )}
          </div>
        ))}
      </div>
    ) : (
      <p className="text-sm text-on-surface-variant">
        Средний чек по категории ~{card.avg_price_by_category} ₽
      </p>
    )}
  </div>
)}

{card.fit_bullets?.length > 0 && (
  <div className="bg-surface-container-highest/40 p-4 rounded-[1rem] mb-4 italic text-on-surface-variant text-sm leading-relaxed">
    "{card.fit_bullets[0]}"
  </div>
)}
```

- [ ] **Step 3: Start dev server and verify visually**

```
cd webapp
npm run dev
```

Open `http://localhost:5173` in the IDE browser. Run a search query (e.g. "бургер"). Confirm the new section appears on cards that have matched dishes with prices.

- [ ] **Step 4: Commit**

```bash
git add webapp/src/pages/Results.jsx
git commit -m "feat: add Найдено по запросу section to result cards"
```

---

### Task 4: Frontend — combo item prices

**Files:**
- Modify: `webapp/src/pages/Results.jsx`

- [ ] **Step 1: Locate and replace the menu_options rendering block**

In `webapp/src/pages/Results.jsx`, find lines 147–161 (the combo options block):

```jsx
{card.menu_options?.length > 0 && (
  <div className="space-y-4 mb-6">
    {card.menu_options.slice(0, 2).map((dish, i) => (
      <div key={i} className="flex justify-between items-center">
        <div>
          <p className="font-bold text-on-surface">{dish.role_label}</p>
          <p className="text-xs text-on-surface-variant">
            {dish.total_price ? `${dish.total_price} ₽ · ` : ''}{dish.items?.slice(0, 2).map(it => it.name).join(', ') || ''}
          </p>
        </div>
        <span className="material-symbols-outlined text-primary">add_circle</span>
      </div>
    ))}
  </div>
)}
```

Replace with:

```jsx
{card.menu_options?.length > 0 && (
  <div className="space-y-4 mb-6">
    {card.menu_options.slice(0, 2).map((opt, i) => (
      <div key={i}>
        <p className="font-bold text-on-surface mb-1">{opt.role_label}</p>
        <div className="space-y-0.5">
          {opt.items?.map((item, j) => (
            <div key={j} className="flex justify-between items-baseline">
              <span className="text-sm text-on-surface-variant">{item.name}</span>
              {item.price != null && item.price > 0 && (
                <span className="text-sm text-on-surface-variant ml-2 shrink-0">
                  {Math.round(item.price)} ₽
                </span>
              )}
            </div>
          ))}
          {opt.total_price != null && (
            <>
              <div className="border-t border-outline-variant my-1" />
              <div className="flex justify-between items-baseline">
                <span className="text-sm font-semibold text-on-surface">Итого</span>
                <span className="text-sm font-semibold text-on-surface">
                  {Math.round(opt.total_price)} ₽
                </span>
              </div>
            </>
          )}
        </div>
      </div>
    ))}
  </div>
)}
```

- [ ] **Step 2: Verify visually**

In the running dev server, check that combo options show per-item prices and a total row. Confirm that combos with unknown prices (price=null) don't show a total row.

- [ ] **Step 3: Run lint**

```
cd webapp
npm run lint
```

Expected: no errors.

- [ ] **Step 4: Commit**

```bash
git add webapp/src/pages/Results.jsx
git commit -m "feat: show per-item prices and total in combo options"
```

---

## Post-implementation checklist

- [ ] Backend: `pytest --tb=short -q` — all tests pass
- [ ] Frontend: `npm run lint` — no errors
- [ ] Manual: search "бургер" → result cards show "Найдено по запросу" section with burger prices
- [ ] Manual: combo options show individual item prices + итого row
- [ ] Manual: card without matched dishes shows "Средний чек по категории" fallback (or section hidden)
- [ ] Manual: combo with all-zero prices shows no итого row
