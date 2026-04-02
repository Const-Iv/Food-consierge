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
