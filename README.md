# Food Concierge

Food Concierge — репозиторий продукта для персонализированных рекомендаций по еде вне дома.

Основные runtime-поверхности:

- Telegram bot: `food-concierge/bot/`
- FastAPI API: `food-concierge/api/`
- Admin dashboard: `food-concierge/dashboard/`
- Main Telegram WebApp: `food-concierge/webapp/`

Root `webapp/` — secondary legacy prototype и не считается основным фронтендом по умолчанию.

## Быстрый старт

Из корня репозитория можно один раз подготовить стабильный Python runtime для task tooling и QA:

```bash
npm run python:bootstrap
```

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

`task:*` scripts из корня репозитория автоматически выбирают Python 3.11+ через `scripts/repo_python.sh`.
Если `food-concierge/.venv` ещё не создан, publish helper подготовит его сам при первом Python QA; вручную это можно сделать через `npm run python:bootstrap`.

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

## Workflow задач

- Держите один основной checkout на локальном `main`.
- Для новой задачи запускайте `npm run task:start -- --title "Название задачи"`.
- Для стабильных имён веток один раз задайте owner: `git config --local codex.taskOwner <owner>`.
- Каждая задача получает отдельный `worktree` и отдельную ветку от свежего `origin/main`.
- Работайте в новом чате внутри этого `worktree`, а не в `main`.
- Для публикации и cleanup используйте `npm run task:finish` из task-worktree.
- Для обзора активных задач используйте `npm run task:list`.
- Если publish упал после открытия PR, `task-state` сохранит ссылку на PR, а повторный `npm run task:finish` сможет дочистить worktree после ручного merge в `main`.

## Ключевые заметки

- Shared бизнес-логика живёт в `food-concierge/bot/services/` и переиспользуется ботом и API.
- SQLite-конфиг и runtime env vars описаны в `food-concierge/config.py`.
- Основной production base path WebApp сейчас `/tdc/`.
