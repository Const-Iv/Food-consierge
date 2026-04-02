# QA implementation log

## 2026-04-02 16:45 — Dish-first deterministic matching for guest queries

- Plan: `chat-approved implementation`
- Commit: `pending`
- Scope:
  - `food-concierge/bot/services/dish_intelligence.py`
  - `food-concierge/bot/services/ranking.py`
  - `food-concierge/bot/services/menu_options.py`
  - `food-concierge/bot/services/menu_version.py`
  - `food-concierge/bot/services/composer.py`
  - `food-concierge/bot/handlers/recommend.py`
  - `food-concierge/api/recommend.py`
  - `food-concierge/api/schemas.py`
  - `food-concierge/bot/db/models.py`
  - `food-concierge/bot/db/queries.py`
  - `food-concierge/dashboard/routes/inspector.py`
  - `food-concierge/dashboard/templates/inspector_detail.html`
  - `food-concierge/webapp/src/screens/Results.tsx`
  - `food-concierge/webapp/src/screens/VenueDetail.tsx`
  - `food-concierge/webapp/src/App.tsx`
  - `food-concierge/webapp/src/api/client.ts`
  - `food-concierge/webapp/src/screens/Home.tsx`
  - `food-concierge/webapp/src/screens/Onboarding.tsx`
  - `food-concierge/webapp/src/telegram.ts`
  - `food-concierge/scripts/backfill_dish_signals.py`
  - `food-concierge/tests/test_dish_intelligence.py`
  - `food-concierge/tests/test_ranking.py`
  - `food-concierge/tests/test_menu_options.py`
  - `food-concierge/tests/test_card_schema.py`

### Intent

- перевести подбор из venue-first/loose matching в deterministic `dish-first` pipeline;
- исключить напитки и десерты из primary выдачи для food-first запросов без явного запроса на них;
- сохранить explainability через `query_intent`, `match_reasons`, `match_strength` и `search_stage`;
- сделать exact-match trace видимым не только в response, но и в inspector.

### Stage history

1. Stage: deterministic dish intelligence
- Result: `PASS`
- Notes:
  - added normalized `signals` profile for dishes with `item_type`, `meal_slots`, `dietary_flags`, `course_tags`, `source_groups`, and `confidence`;
  - integrated signal recomputation into menu ingest and DB persistence;
  - added backfill script for already loaded menus.

2. Stage: query normalization and exact matching
- Result: `PASS`
- Notes:
  - introduced strict `QueryIntent` parsing for dietary, meal, course, and item-type constraints;
  - replaced loose primary matching with exact/strong rule-based dish matching and staged search expansion;
  - prevented `drink-only` primary cards for queries like `веганский обед`.

3. Stage: contract and UI alignment
- Result: `PASS`
- Notes:
  - extended API schema with additive `match_reasons`, `match_strength`, and `search_stage`;
  - moved first fold in WebApp results/detail views to `matched_dishes` instead of combo-first rendering;
  - added deterministic trace rendering in dashboard inspector for `parsed intent -> dish filters -> venue selection`.

4. Stage: local environment compatibility
- Result: `PASS`
- Notes:
  - local Python runtime is `3.9.6`, so repo-wide annotations needed postponed evaluation support for the current environment;
  - installed `eval-type-backport` into `.venv` and added `from __future__ import annotations` where required to make the full backend test suite executable.

5. Stage: deterministic verification
- Result: `PASS`
- Notes:
  - ran full backend pytest suite after implementation and after final inspector changes;
  - ran WebApp `lint` and `build` after removing all current `any`-based type errors from the app sources.

### QA

- Deterministic checks run:
  - `cd food-concierge && .venv/bin/pytest`
  - `cd food-concierge/webapp && npm run lint`
  - `cd food-concierge/webapp && npm run build`
- Result:
  - backend: `353 passed`
  - webapp lint: `PASS`
  - webapp build: `PASS`
