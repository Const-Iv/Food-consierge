# Task Conveyor User Guide

`Food-consierge` всё ещё не имеет полного `task:*`-конвейера уровня `gantt-bb`, но теперь содержит один repo-local publish helper для финализации задачи.

Этот файл нужен как аналог и как фиксированная точка для будущего внедрения, чтобы workflow был описан заранее и не расползался по чату.

## Current State

Для publish-шага используйте `npm run task:commit` из корня репозитория.

Явная chat-команда `коммит` означает, что агент должен запустить именно этот flow.

Что делает helper:

1. Проверяет ветку, git-state и наличие diff.
2. Проверяет scope на секреты и слишком смешанный diff.
3. Stage’ит только выбранный scope и создаёт provisional commit по шаблону `Ver NN.NN <type>: <english summary>`.
4. Прогоняет impact-based QA по затронутым зонам.
5. Push’ит рабочую ветку и открывает или обновляет ready PR в `main`.
6. Делает `fetch` актуального `origin/main`, rebases ветку, автоматически разрешает конфликты, если git может привести их к проверяемому состоянию.
7. Перенумеровывает все unpublished commits ветки от последнего `Ver` в `origin/main`.
8. Повторно прогоняет impact-based QA.
9. Force-push’ит обновлённую ветку, ждёт branch checks если они есть, fast-forward’ит `main` и push’ит результат в `origin`.
10. Если scope затрагивает runtime-поверхности деплоя, ждёт post-merge GitHub Actions deploy/checks на `main`.
11. Удаляет рабочую ветку локально и на remote только после финального PASS, если не указан режим сохранения ветки.

## Requirements

- локальный git-доступ к `origin`;
- `GITHUB_TOKEN`, `GH_TOKEN` или `GITHUB_PAT` для PR/check automation;
- актуальный `.github/workflows/deploy.yml` в ветке, если нужно учитывать post-merge deploy;
- чистый intended scope без secret-like файлов;
- чистый intent по scope: helper не должен публиковать заведомо смешанный diff без явного override.

Ручной workflow вокруг helper:

1. Создать рабочую ветку от `main` по шаблону `<owner>/<short-task-slug>`.
2. Использовать отдельный `worktree` для этой ветки.
3. Не работать вдвоём в одной активной ветке одновременно; если нужен параллелизм, разделять работу на отдельные ветки.
4. Выполнить задачу.
5. При необходимости сначала проверить план публикации через `npm run task:commit:dry-run`.
6. Запустить `npm run task:commit`.
7. При runtime-изменениях дополнить автоматический flow ручным smoke-check там, где это реально нужно.
8. Если задача использовала временное lint, test или infra-исключение, добавить запись в `docs/qa-baseline.md`.
9. Если smoke или QA создавали временные данные или сущности, выполнить cleanup и зафиксировать результат в `docs/qa-implementation-log.md`.
10. Зафиксировать итоговый QA-результат и при необходимости обновить `docs/qa-implementation-log.md`.

Автодеплой сейчас должен запускаться только для runtime-изменений в:

- `food-concierge/api/`
- `food-concierge/bot/`
- `food-concierge/dashboard/`
- `food-concierge/config.py`
- `food-concierge/requirements.txt`
- `food-concierge/webapp/`

Docs-only, governance-only и repo-tooling изменения не должны запускать deploy в `main`.

## Future Target Contract

Когда для этого репозитория появятся остальные автоматические `task:*`-скрипты, они должны:

- не противоречить `AGENTS.md` и `.memory-bank/*`;
- переиспользовать `scripts/commit_publish.py` или совместимый contract вместо создания второй publish-логики;
- использовать существующие реальные QA-команды репозитория;
- не копировать слепо conveyor-логику из `gantt-bb` без адаптации под Python/FastAPI + Vite стек;
- логировать runtime-историю в отдельный машиночитаемый слой, а `docs/task-history.md` держать snapshot-слоем.
