# Deploy

Operational note only.
This file is not part of the shared engineering governance contract.

Ниже приведён минимальный deploy baseline для `Food Concierge`.

В репозитории сейчас есть четыре отдельных runtime-поверхности:

- Telegram bot
- FastAPI API
- FastAPI dashboard
- Main WebApp (`food-concierge/webapp`)

## Требования

- Python 3.11+ и `pip`
- Node.js 20+ и `npm`
- SQLite
- systemd и/или reverse proxy для production-окружения

## Подготовка backend-окружения

Из `food-concierge/`:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Создайте `.env` в `food-concierge/` и задайте минимум:

```bash
TELEGRAM_TOKEN=...
CLAUDE_PROXY_API_KEY=...
CLAUDE_PROXY_BASE_URL=https://console.kubn8n.store/api/v1/claude
DB_PATH=/absolute/path/to/food_concierge.db
WEBAPP_URL=https://your-domain/tdc/
```

## Telegram Bot

Базовый systemd unit уже лежит в:

- `food-concierge/deploy/food-concierge.service`

Перед использованием проверьте и адаптируйте:

- `WorkingDirectory`
- путь к виртуальному окружению
- `DB_PATH`
- секреты и токены

Запуск вручную из `food-concierge/`:

```bash
python bot/main.py
```

## API

Локальный/production baseline запуск из `food-concierge/`:

```bash
python -m uvicorn api.app:app --host 0.0.0.0 --port 8000
```

Если API выкатывается за reverse proxy, проксируйте `/api/*` на этот процесс.

## Dashboard

Запуск из `food-concierge/`:

```bash
python -m uvicorn dashboard.app:app --host 0.0.0.0 --port 8080
```

Dashboard может монтировать собранный WebApp из `food-concierge/webapp/dist`.

## Main WebApp

Сборка из `food-concierge/webapp/`:

```bash
npm ci
npm run build
```

Выходная папка:

- `food-concierge/webapp/dist`

Важно:

- production base path сейчас задан как `/tdc/` в `food-concierge/webapp/vite.config.ts`;
- при деплое статики нужно сохранить этот путь в nginx/CDN-конфигурации;
- dev proxy ожидает API на `http://localhost:8000`.

## Деплой-проверки

Перед выкладкой:

```bash
cd food-concierge && pytest
cd food-concierge/webapp && npm run lint && npm run build
```

Если менялся legacy prototype:

```bash
cd webapp && npm run lint && npm run build
```

## GitHub Actions Auto-Deploy

В репозитории теперь есть workflow:

- `.github/workflows/deploy.yml`

Текущий contract:

- trigger на `push` в `main` только для runtime-изменений в:
  - `food-concierge/api/`
  - `food-concierge/bot/`
  - `food-concierge/dashboard/`
  - `food-concierge/config.py`
  - `food-concierge/requirements.txt`
  - `food-concierge/webapp/`
- доступен `workflow_dispatch` для ручного запуска;
- workflow собирает `food-concierge/webapp/dist`;
- workflow синхронизирует `api/`, `bot/`, `dashboard/`, `config.py`, `requirements.txt` и собранный фронтенд на сервер;
- на сервере вызывается `/root/food-concierge/deploy.sh`, который должен оставаться совместимым с этим входным контрактом.

Важно:

- если server-side `deploy.sh` не синхронизирует `dashboard/`, Admin будет расходиться с кодом из репозитория; это нужно держать в sync с workflow contract;
- repo-local publish helper `npm run task:commit` должен ждать post-merge deploy/checks на `main`, если scope затронул перечисленные runtime-пути;
- docs-only, governance-only и repo-tooling изменения не должны запускать deploy.

## Замечания

- Нет отдельного health endpoint, поэтому smoke после deploy должен использовать реальный маршрут и успешный старт процесса.
- Секреты и production-specific значения не должны попадать в git.
