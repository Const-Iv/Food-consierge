# Task Conveyor User Guide

В `Food-consierge` теперь есть repo-local task-конвейер из двух основных шагов:

- `npm run task:start -- "<task-name>"`
- `npm run task:finish`

Этот файл фиксирует один канонический workflow, чтобы start, QA, publish, merge и cleanup не расползались по чату.

## Chat Commands

- `Создай новый worktree` -> `npm run task:start -- "<task-name>"`
- `заверши задачу` -> `npm run task:finish`
- `коммит` -> `npm run task:commit`

`task:commit` остаётся low-level publish helper. Полный task lifecycle с cleanup живёт в `task:start` + `task:finish`.

## Start Flow

Используйте из корня репозитория:

```bash
npm run task:start -- "конвейер publish"
```

Что делает команда:

1. Делает `fetch origin main`.
2. Вычисляет `owner` из `git config user.name`, fallback — из `$USER`.
3. Строит slug задачи из текста, включая транслитерацию кириллицы.
4. Создаёт ветку `<owner>/<task-slug>` от свежего `origin/main`.
5. Создаёт sibling-worktree вида `../Food-consierge-<task-slug>`.

Dry run:

```bash
npm run task:start -- --dry-run "конвейер publish"
```

## Finish Flow

Используйте из task-worktree:

```bash
npm run task:finish
```

Для runtime/UI/API задач обязательно передайте manual smoke результат:

```bash
npm run task:finish -- --smoke-ok "manual smoke passed on changed flow"
```

Если smoke осознанно пропущен:

```bash
npm run task:finish -- --smoke-skip "docs-only backend refactor, no runnable local route"
```

Порядок `task:finish`:

1. Проверяет, что команда запущена не из `main` и что diff не пустой.
2. Проверяет secret-like paths, mixed diff guardrails и отсутствие активного merge/rebase/cherry-pick.
3. Определяет scope и релевантные QA-команды.
4. Для runtime/UI/API задач требует явный smoke-status.
5. Прогоняет deterministic QA на незафиксированном состоянии.
6. Stage’ит только intended scope.
7. Создаёт `Ver NN.NN <type>: <english summary>` commit.
8. Push’ит ветку и создаёт или обновляет PR в `main`.
9. Rebases ветку на свежий `origin/main`, перенумеровывает unpublished `Ver` commits и повторно гоняет QA.
10. Force-push’ит ветку и ждёт branch checks.
11. Merge’ит PR в удалённый `main` методом `rebase`.
12. Синхронизирует локальный `main` с уже слитым `origin/main`.
13. Удаляет завершённый task-worktree и task-ветку, если не указан keep-режим.

Почему порядок именно такой:

- QA идёт до commit, чтобы не фиксировать заведомо плохое состояние.
- PR создаётся до merge, чтобы GitHub успел прогнать branch checks.
- Сначала обновляется удалённый `main`, и только потом локальный `main`, чтобы локальная история не расходилась с GitHub.
- Cleanup идёт только в самом конце, чтобы при любой ошибке осталась рабочая точка восстановления.

## Low-Level Publish Helper

Если нужен только publish helper без полного cleanup-workflow, используйте:

```bash
npm run task:commit
```

Dry run:

```bash
npm run task:commit:dry-run
```

Этот helper:

- использует тот же `Ver` commit format;
- публикует через PR и `rebase` merge;
- синхронизирует локальный `main`;
- может быть использован отдельно, но полное удаление task-worktree считается обязанностью `task:finish`.

## Requirements

- локальный git-доступ к `origin`;
- `GITHUB_TOKEN`, `GH_TOKEN` или `GITHUB_PAT` для PR/check automation;
- чистый intended scope без secret-like файлов;
- отдельный `worktree` на активную ветку.

## Failure Behavior

- Если `task:start` не может безопасно создать branch/worktree, он не делает частичных изменений.
- Если `task:finish` падает до финального PASS, task-worktree и branch сохраняются для ручного разбора.
- Cleanup не выполняется до завершения remote merge и sync локального `main`.
