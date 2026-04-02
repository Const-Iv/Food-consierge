# Architecture Map

## High-Level Modules

- Shared business logic:
  - `food-concierge/bot/services/*.py`
- Telegram bot entrypoints and handlers:
  - `food-concierge/bot/main.py`
  - `food-concierge/bot/handlers/*.py`
- Database layer:
  - `food-concierge/bot/db/*.py`
- API surface:
  - `food-concierge/api/app.py`
  - `food-concierge/api/recommend.py`
  - `food-concierge/api/admin.py`
  - `food-concierge/api/schemas.py`
- Admin dashboard:
  - `food-concierge/dashboard/app.py`
  - `food-concierge/dashboard/routes/*.py`
  - `food-concierge/dashboard/templates/*.html`
- Main WebApp:
  - `food-concierge/webapp/src/*`
- Legacy prototype WebApp:
  - `webapp/src/*`

## Runtime Data Flow

1. User input enters through Telegram bot, main WebApp, or dashboard/API flows.
2. API and bot load user, venue, and history data from SQLite through `bot/db/*`.
3. Shared domain services in `bot/services/*` parse, filter, rank, score confidence, compose recommendations, and log feedback/events.
4. API serializes the result for WebApp consumers.
5. Dashboard reuses the same DB and service data for operations, moderation, and metrics.

## Database Layer

- SQLite path is controlled by `DB_PATH`.
- DB bootstrapping happens in `food-concierge/bot/db/database.py`.
- Table definitions and migration snippets come from `food-concierge/bot/db/models.py`.
- Current migration style is append-in-code plus guarded execution during startup; schema work is therefore especially sensitive to idempotency and tests.

## API Surface Pointers

- Recommendations: `POST /api/recommend`
- Venue details: `GET /api/venues/{venue_id}`
- Feedback: `POST /api/feedback`
- Events: `POST /api/events`
- User profile: `/api/profile`, `/api/user/{user_id}/profile`
- Admin/API operations: `/api/admin/*`
- Dashboard pages: `/dashboard`, `/review`, `/menus`, `/venues`, `/dishes`, `/audit`, `/flags`, `/readiness`, `/inspector`

## Risk Hotspots

- Shared logic drift between bot handlers, API flows, and dashboard consumers.
- Contract drift between `api/schemas.py` and `food-concierge/webapp/src/api/client.ts`.
- SQLite migration/idempotency issues caused by startup-applied schema changes.
- Secret handling and proxy boundary around Claude calls.
- Divergence between the main TypeScript WebApp and the legacy root prototype.
- CORS and admin/auth behavior in API and dashboard surfaces.

## Change Impact Checklist

When touching `food-concierge/bot/services/*`:
- Check affected bot handlers, API flows, and tests.

When touching `food-concierge/bot/db/*`:
- Check schema/init logic, query helpers, and regression tests.

When touching `food-concierge/api/*`:
- Check API schemas, related tests, and WebApp client usage.

When touching `food-concierge/dashboard/*`:
- Check route wiring, template expectations, and any shared API/data contract.

When touching `food-concierge/webapp/*`:
- Check API client contracts and the production base-path assumptions.

When touching `webapp/*`:
- Confirm that the task explicitly includes the legacy prototype.
