# Task Conveyor User Guide

`Food-consierge` теперь использует repo-local task conveyor поверх существующего publish helper.

Цель конвейера: закрепить схему `один чат = одна задача = один worktree = одна ветка`, чтобы параллельные задачи не мешали друг другу и не требовали ручного переключения веток.

## Основные команды

1. Настройте owner один раз:
   - `git config --local codex.taskOwner <owner>`
2. Создайте задачу:
   - `npm run task:start -- --title "Название задачи"`
3. Посмотрите активные задачи:
   - `npm run task:list`
4. Завершите текущую задачу из task-worktree:
   - `npm run task:finish`
5. При необходимости запустите только publish helper вручную:
   - `npm run task:commit`
   - `npm run task:commit:dry-run`
6. При необходимости заранее подготовьте repo-local Python runtime:
   - `npm run python:bootstrap`

## Что делает `task:start`

1. Проверяет, что запуск идёт из primary control checkout на `main`.
2. Проверяет незавершённые git-операции и dirty-state control checkout.
3. Берёт свежий `origin/main`.
4. Создаёт отдельную ветку по шаблону `<owner>/<task-id>-<slug>`.
5. Создаёт отдельный worktree в `~/.codex/worktrees/food-consierge/*`.
6. Записывает task-state в `$(git rev-parse --git-common-dir)/codex-task-pipeline/tasks/*.json`.
7. Пробует открыть новый workspace через `codex app <worktreePath>`, затем регистрирует точный путь в Codex Desktop через `codex://new?path=<worktreePath>&prompt=<seed>`.
8. Сохраняет `openStatus=unverified`, если нет read-back подтверждения, вместо того чтобы выдавать best-effort запуск за гарантированно открытый чат.

## Что делает `task:finish`

1. Запускается из task-worktree, а не из `main`.
2. Не дублирует publish-логику, а вызывает `npm run task:commit`.
3. Publish helper автоматически:
   - делает commit;
   - пушит рабочую ветку;
   - создаёт или обновляет PR в `main`;
   - сохраняет ссылку на PR даже если более поздний publish step падает;
   - rebases ветку на актуальный `origin/main`;
   - повторно запускает impact-based QA;
   - использует Python 3.11+ через `scripts/repo_python.sh` и bootstrap'ит `food-concierge/.venv` при первом Python QA, если venv ещё не готов;
   - ждёт branch checks;
   - вливает задачу в удалённый `main`;
   - дожидается post-merge checks или auto-deploy на `main`, если scope затронул runtime-пути;
   - подтягивает локальный `main`.
   - для PR automation берёт GitHub auth из `--github-token`, `GITHUB_TOKEN` / `GH_TOKEN` / `GITHUB_PAT` или из настроенного `git credential helper` для `github.com`.
4. После успешного publish `task:finish` удаляет локальный worktree и локальную ветку.
5. Если publish или QA падают, cleanup не выполняется: worktree, ветка и task-state сохраняются для продолжения работы.
6. Если publish был завершён вручную и HEAD ветки уже вошёл в `origin/main`, повторный `npm run task:finish` выполняет recovery-cleanup без повторного publish.
7. Если при таком recovery-cleanup в task-worktree есть uncommitted changes, `task:finish` идёт через обычный publish flow вместо cleanup, чтобы не удалить незакоммиченную работу.

## Chat-команды

- `Создай новый worktree "..."` -> `npm run task:start -- --title "..."`
- `Заверши задачу` -> `npm run task:finish`
- `Покажи активные worktree` -> `npm run task:list`
- `коммит` -> `npm run task:commit`

## Deploy contract

- Отдельной ручной команды deploy в этой версии нет.
- Runtime-изменения в `food-concierge/api/`, `food-concierge/bot/`, `food-concierge/dashboard/`, `food-concierge/config.py`, `food-concierge/requirements.txt`, `food-concierge/webapp/` должны проходить через уже существующий GitHub Actions deploy на `push` в `main`.
- Docs-only, governance-only и repo-tooling изменения не должны запускать deploy.

## Operational notes

- Если task-worktree нужно временно сохранить после publish, используйте `npm run task:finish -- --keep-worktree`.
- Если нужен только список текущих task-state, достаточно `npm run task:list`; он читает machine-readable state из `.git/codex-task-pipeline/tasks/`.
- Если нужен явный bootstrap Python окружения до первого publish, используйте `npm run python:bootstrap`.
- Conveyor не должен копировать сложные preview/deploy-автомации из `gantt-bb`; единственный publish engine здесь — `scripts/commit_publish.py`.
