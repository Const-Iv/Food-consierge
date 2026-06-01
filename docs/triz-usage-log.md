# TRIZ Usage Log

Общий журнал TRIZ для всех инструментов и агентов, работающих в этом репозитории.

TRIZ здесь ведётся вручную как shared artifact и не зависит от конкретного tool workflow.

## Entry Template

- Date:
- Task ID or task title:
- Why TRIZ was required:
- Contradiction:
- Principles or approach:
- What was resolved:
- Fallback or debt:

## Entries

- 2026-06-01
  - Task ID or task title: Codex worktree deep link and dirty finish guard
  - Why TRIZ was required: нетривиальный process/tooling bugfix на общем task conveyor seam, влияющий на будущие Codex handoff и безопасность cleanup
  - Contradiction: нужно автоматически переводить владельца в точный созданный worktree и уметь делать recovery-cleanup, но нельзя считать best-effort `codex app` доказательством открытого чата и нельзя удалять dirty task-worktree только потому, что HEAD уже опубликован
  - Principles or approach: сегментация launch attempt и verified chat state; guard-before-cleanup для published-branch recovery; точечное изменение Python conveyor без переноса тяжёлого JS-conveyor
  - What was resolved: `task:start` теперь делает exact-worktree deep link и сохраняет честный `openStatus=unverified`; `task:finish` не делает recovery-cleanup для dirty worktree и отправляет такую задачу в обычный publish flow
  - Fallback or debt: в `Food-consierge` пока нет Codex thread read-back API внутри Python conveyor, поэтому deep link остаётся unverified до внешней проверки

- 2026-04-04
  - Task ID or task title: auth fallback для `task:finish` / `task:commit`
  - Why TRIZ was required: нетривиальный process/tooling bugfix на общем publish seam с влиянием на все task-worktree publish flows
  - Contradiction: нужно сохранить строгий PR automation contract и не ослабить требования к GitHub auth, но нельзя валить `task:finish`, когда валидные credentials уже есть в локальном git credential store, а не в env
  - Principles or approach: использовать ближайший уже настроенный auth-source вместо добавления нового workflow; сначала explicit token/env, затем безопасный fallback в `git credential helper` без раскрытия секрета в логах
  - What was resolved: `commit_publish.py` теперь использует GitHub token из системного `git credential helper`, если env-переменные не заданы; `task:finish` может продолжить publish в типовой macOS setup с `osxkeychain`
  - Fallback or debt: publish helper всё ещё зависит от доступности GitHub API auth; если ни env, ни credential helper не настроены, flow по-прежнему корректно блокируется

- 2026-04-03
  - Task ID or task title: task worktree conveyor для схемы `один чат = одна задача`
  - Why TRIZ was required: нетривиальная process/tooling-задача с длительным влиянием на git-workflow, параллельную работу и user-facing chat commands
  - Contradiction: нужно убрать ручное переключение веток между чатами и изолировать параллельные задачи, но нельзя дублировать publish-логику, ломать существующий `task:commit` и тащить в `Food-consierge` тяжёлый conveyor из `gantt-bb`
  - Principles or approach: сегментация `control checkout` и task-worktree, посредник в виде machine-readable task-state в `.git/codex-task-pipeline/tasks/`, переиспользование уже существующего publish engine вместо второй merge/push логики
  - What was resolved: добавлены `task:start`, `task:finish`, `task:list`; каждая задача получает отдельный worktree и ветку, а `task:finish` публикует задачу через `task:commit`, синхронизирует локальный `main` и очищает временные сущности только после успешного publish
  - Fallback or debt: новый conveyor пока не создаёт новый chat через UI automation и не ведёт отдельный runtime-history log; если позже понадобится richer orchestration, её нужно наращивать поверх текущего state-layer, а не переписывать publish helper

- 2026-04-03
  - Task ID or task title: выравнивание репозитория под минимальный governance-план без task conveyor
  - Why TRIZ was required: нетривиальная process/tooling-задача с коррекцией уже появившегося drift между согласованным scope и фактическими локальными изменениями
  - Contradiction: нужно сохранить полезные улучшения publish helper и governance-слоя, но убрать лишний `task:*` conveyor, который усложняет процесс и выходит за пределы согласованного плана
  - Principles or approach: сегментация обязательного governance и optional tooling, локальное качество через точечную зачистку docs/rules/tests, сохранение только общего helper-слоя `task:commit`
  - What was resolved: удалены `task:start`/`task:finish` из shared contract, docs, package scripts и task-conveyor-specific tooling, при этом baseline/impact-analysis/cleanup/history-scan остались на месте
  - Fallback or debt: если позже появится реальная потребность в полном task-conveyor, его нужно будет проектировать отдельно как новую задачу, а не встраивать побочно в governance-hardening

- 2026-04-02
  - Task ID or task title: минимальная донастройка governance для baseline, impact-analysis, cleanup и history-scan
  - Why TRIZ was required: нетривиальная process-задача с долгосрочным влиянием на общий engineering contract
  - Contradiction: нужно не упустить полезные governance-правила из `gantt-bb`, но нельзя переносить в `Food-consierge` тяжёлый conveyor и automation, которые усложнят реальный рабочий процесс
  - Principles or approach: сегментация shared contract до lightweight-правил, локальное качество через risk-matrix и компактные шаблонные поля, отделение обязательной evidence-части от несуществующих automation-команд
  - What was resolved: baseline debt register, blast-radius, cleanup capture и history-scan закреплены в shared layer и шаблонах без ссылок на `qa:agent`, `task:*` и E2E-conveyor
  - Fallback or debt: history-scan и cleanup по-прежнему ведутся вручную; автоматизация нужна только если репозиторий реально дорастёт до более сложного QA-conveyor

- 2026-04-02
  - Task ID or task title: интеграция publish-flow с GitHub Actions auto-deploy
  - Why TRIZ was required: нетривиальная orchestration-задача между локальным publish helper, удалённым GitHub Actions workflow и post-merge проверками
  - Contradiction: нужно автоматически выкатывать runtime-изменения после publish в `main`, но нельзя запускать deploy на docs/tooling-изменениях и нельзя пропустить runtime-зону вроде `dashboard/`
  - Principles or approach: сужение deploy-trigger до реальных runtime-путей, явное ожидание post-merge checks только когда они ожидаются, разделение branch-check и main-deploy стадий
  - What was resolved: publish helper и auto-deploy workflow теперь описывают один и тот же процесс без лишних запусков и без пропуска `dashboard/`
  - Fallback or debt: server-side `/root/food-concierge/deploy.sh` остаётся вне репозитория и должен поддерживать тот же sync-contract вручную

- 2026-04-02
  - Task ID or task title: автоматизация publish-flow для команды `коммит` с `Ver`-нумерацией
  - Why TRIZ was required: нетривиальная process/tooling-задача с переписыванием commit history, PR automation и конфликтом между скоростью публикации и безопасностью ветки
  - Contradiction: нужно публиковать задачу одной командой и без ручной рутины, но при этом нельзя терять QA-gate, версионную последовательность `Ver`, PR-прозрачность и защиту от грязного/mixed diff
  - Principles or approach: выделение отдельного repo-local helper, стадийность publish-flow, перенумерация от `origin/main`, rebase+fast-forward вместо merge commit, секретные и mixed-diff guardrails
  - What was resolved: в репозитории появился единый helper и shared contract для `коммит` -> push -> PR -> verify -> merge; `Ver` стал формальным publish-идентификатором
  - Fallback or debt: remote PR/check automation зависит от GitHub token; heuristics mixed-diff и auto-conflict resolution остаются консервативными и могут требовать явного override или ручного вмешательства

- 2026-04-02
  - Task ID or task title: унификация governance-слоя для Codex и Claude
  - Why TRIZ was required: нетривиальная архитектурная задача с долгосрочным process impact
  - Contradiction: нужны общие обязательные правила для нескольких инструментов, но сами tool-specific файлы не должны становиться независимыми источниками правил и расходиться между собой
  - Principles or approach: сегментация shared governance в `.memory-bank/*`, thin wrappers для инструментов, отделение operational deploy notes от общего engineering contract
  - What was resolved: общий QA, planning и TRIZ contract перенесён в tool-agnostic слой; `AGENTS.md` и `CLAUDE.md` сокращены до entrypoint-ролей
  - Fallback or debt: deploy и review operational docs остаются отдельными вспомогательными документами и при необходимости будут доочищаться отдельно
- 2026-04-02
  - Task ID or task title: общая branch/worktree policy для совместной работы
  - Why TRIZ was required: нетривиальная process-задача для параллельной работы двух исполнителей
  - Contradiction: нужно работать параллельно и быстро, но нельзя допускать гонки изменений, shared-ветки и неясную ответственность за итоговый branch state
  - Principles or approach: сегментация по branch-owner, выделение отдельного `worktree` на каждую активную ветку, явный handoff вместо одновременной работы в одной ветке
  - What was resolved: branch/worktree policy закреплён в shared governance слое и больше не зависит от инструмента
  - Fallback or debt: пока это ручной workflow без автоматического контроля на уровне скриптов
