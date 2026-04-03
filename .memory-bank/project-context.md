# Project Context

## Repository Layout

- Repository root: shared governance files, product docs, PRD blocks, and helper scripts.
- Primary runtime surfaces:
  - `food-concierge/bot/`
  - `food-concierge/api/`
  - `food-concierge/dashboard/`
  - `food-concierge/webapp/`
- Secondary legacy surface:
  - `webapp/`
- Product/design docs:
  - `docs/`
  - `food-concierge/docs/`
  - `PRD-блок_*.md`
  - `Food Concierge концепт 2.0.md`

## Governance Ownership

- Shared source of truth: `.memory-bank/*`
- Tool entrypoints: `AGENTS.md`, `CLAUDE.md`
- Compatibility mirror: `.cursorrules`
- Tool-local operational memory: `CODEX_MEMORY.md`

## Tech Stack

- Backend/API: Python, FastAPI, `aiosqlite`
- Telegram bot: `python-telegram-bot`
- Shared domain logic: `food-concierge/bot/services/`
- Admin dashboard: FastAPI + Jinja templates
- Main WebApp: React 19, TypeScript, Vite, ESLint
- Legacy prototype WebApp: React, JavaScript, Vite
- Database: SQLite
- Deterministic checks: `pytest` for Python surfaces, lint/build gates for frontends

## Source Files Of Truth

- Shared engineering rules: `.memory-bank/*`
- Product and flow specs:
  - `docs/superpowers/specs/*`
  - `docs/superpowers/plans/*`
  - `food-concierge/docs/superpowers/*`
  - `PRD-блок_*.md`
- Runtime config: `food-concierge/config.py`

## Common Commands

### Python surfaces

Run from `food-concierge/`:

- Install dependencies: `pip install -r requirements.txt`
- Run API: `python -m uvicorn api.app:app --host 0.0.0.0 --port 8000 --reload`
- Run dashboard: `python -m uvicorn dashboard.app:app --host 0.0.0.0 --port 8080 --reload`
- Run Telegram bot: `python bot/main.py`
- Run tests: `pytest`
- Run one test module: `pytest tests/test_ranking.py -v`
- Run filtered tests: `pytest tests/ -k "affinity" -v`

### Main WebApp

Run from `food-concierge/webapp/`:

- Install dependencies: `npm ci`
- Dev server: `npm run dev`
- Lint: `npm run lint`
- Build: `npm run build`

### Secondary legacy WebApp

Run from `webapp/` only if that prototype is in scope:

- Install dependencies: `npm ci`
- Dev server: `npm run dev`
- Lint: `npm run lint`
- Build: `npm run build`

### Repo-local publish helper

Run from repository root:

- Set stable task owner once: `git config --local codex.taskOwner <owner>`
- Start a dedicated task worktree: `npm run task:start -- --title "Task title"`
- Finish and publish the current task worktree: `npm run task:finish`
- List tracked task worktrees: `npm run task:list`
- Publish flow dry run: `npm run task:commit:dry-run`
- Full publish flow: `npm run task:commit`

## Working Conventions

- Do not develop in `main`; use a dedicated task branch.
- Branch naming pattern: `<owner>/<task-id>-<short-task-slug>`.
- `owner` identifies the responsible person, not the tool.
- Prefer one dedicated `worktree` per active branch.
- Keep one primary control checkout on local `main`; start new task worktrees from there.
- Use `task:start` to create task branches from the latest `origin/main`.
- Use `task:finish` from inside the task worktree; it delegates publish to `task:commit`, then syncs local `main` and cleans up the task worktree when publish succeeds.
- If parallel work is needed, split it into separate branches instead of sharing one active branch.
- Before merge, sync the branch with the latest `main` and rerun the relevant QA gate.

## Environment Notes

- Python env and secrets belong in `food-concierge/.env` and must not be committed.
- Important env vars in `food-concierge/config.py`:
  - `TELEGRAM_TOKEN`
  - `CLAUDE_PROXY_BASE_URL`
  - `CLAUDE_PROXY_API_KEY`
  - `CLAUDE_MODEL`
  - `DB_PATH`
  - `WEBAPP_URL`
  - `DASHBOARD_HOST`
  - `DASHBOARD_PORT`
- Default local ports:
  - API: `8000`
  - Dashboard: `8080`
  - Main WebApp: `5173`
  - Secondary legacy WebApp: `3000`

## Operational Constraints

- Keep `food-concierge/api/schemas.py`, `food-concierge/api/*.py`, `food-concierge/dashboard/routes/api.py`, and `food-concierge/webapp/src/api/client.ts` contract-compatible.
- Shared recommendation, ranking, parsing, and safety logic belongs in `food-concierge/bot/services/`.
- Database setup and migrations currently happen in `food-concierge/bot/db/database.py`; schema changes must be accompanied by tests.
- There is no dedicated health endpoint yet. Runtime smoke checks must target successful startup plus a real impacted route.
