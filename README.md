# Food Concierge

Food Concierge — репозиторий продукта для персонализированных рекомендаций по еде вне дома.

Основные runtime-поверхности:

- Telegram bot: `food-concierge/bot/`
- FastAPI API: `food-concierge/api/`
- Admin dashboard: `food-concierge/dashboard/`
- Main Telegram WebApp: `food-concierge/webapp/`

Root `webapp/` — secondary legacy prototype и не считается основным фронтендом по умолчанию.

## Быстрый старт

### Python surfaces

Из `food-concierge/`:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn api.app:app --host 0.0.0.0 --port 8000 --reload
```

Дополнительные команды:

```bash
python -m uvicorn dashboard.app:app --host 0.0.0.0 --port 8080 --reload
python bot/main.py
pytest
```

### Main WebApp

Из `food-concierge/webapp/`:

```bash
npm ci
npm run dev
```

Для quality gate:

```bash
npm run lint
npm run build
```

### Secondary legacy WebApp

Из `webapp/`, только если задача явно затрагивает этот прототип:

```bash
npm ci
npm run dev
npm run lint
npm run build
```

## QA

Обязательный impact-based closing gate:

```bash
cd food-concierge && pytest
cd food-concierge/webapp && npm run lint && npm run build
```

Если менялся `webapp/` в корне:

```bash
cd webapp && npm run lint && npm run build
```

Для UI и API runtime-изменений добавляйте manual smoke поверх этих проверок.

Если задача временно опирается на lint, test или infra-исключение, его нужно зарегистрировать в `docs/qa-baseline.md` в рамках той же задачи.

Если во время smoke или QA были созданы временные данные или сущности, cleanup обязателен, а результат нужно зафиксировать в `docs/qa-implementation-log.md`.

## Task Conveyor

Основной workflow задачи теперь такой:

```bash
npm run task:start -- "конвейер publish"
cd ../Food-consierge-konveyer-publish
npm run task:finish -- --smoke-ok "manual smoke passed"
```

Что делают команды:

- `npm run task:start -- "<task-name>"` создаёт свежую ветку `<owner>/<task-slug>` и отдельный sibling-worktree от актуального `origin/main`.
- `npm run task:finish` прогоняет QA, делает versioned commit, push’ит ветку, создаёт или обновляет PR, merge’ит его в удалённый `main`, синхронизирует локальный `main` и удаляет завершённый task-worktree.
- `npm run task:commit` остаётся low-level publish helper, если нужен publish без полного cleanup-workflow.

## Ключевые заметки

- Shared бизнес-логика живёт в `food-concierge/bot/services/` и переиспользуется ботом и API.
- SQLite-конфиг и runtime env vars описаны в `food-concierge/config.py`.
- Основной production base path WebApp сейчас `/tdc/`.
