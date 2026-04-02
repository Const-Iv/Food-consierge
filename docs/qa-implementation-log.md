# QA implementation log

## 2026-04-02 00:30 — Governance unification: общий source of truth для Codex и Claude

- Plan: `chat-approved implementation`
- Commit: `pending`
- Scope:
  - `AGENTS.md`
  - `CLAUDE.md`
  - `.cursorrules`
  - `CODEX_MEMORY.md`
  - `.memory-bank/index.md`
  - `.memory-bank/project-context.md`
  - `.memory-bank/code-rules.md`
  - `.memory-bank/qa-playbook.md`
  - `plans/_template.md`
  - `README.md`
  - `DEPLOY.md`
  - `docs/triz-usage-log.md`

### Intent

- сделать `.memory-bank/*` единственным mandatory source of truth для общих правил;
- превратить `AGENTS.md` и `CLAUDE.md` в thin wrappers;
- зафиксировать строгий общий QA contract;
- сделать TRIZ обязательным cross-tool стандартом для нетривиальных задач;
- убрать deploy/server-частности из shared governance.

### Stage history

1. Stage: governance audit
- Result: `PASS`
- Notes:
  - reviewed shared rule files, thin wrappers, operational notes, and templates;
  - confirmed remaining drift: Codex-centric wording, deploy references in shared layer, and governance content inside `CODEX_MEMORY.md`.

2. Stage: source-of-truth consolidation
- Result: `PASS`
- Notes:
  - `.memory-bank/*` promoted to the only mandatory shared governance layer;
  - `AGENTS.md`, `CLAUDE.md`, and `.cursorrules` reduced to entrypoint or mirror roles.

3. Stage: QA and TRIZ policy unification
- Result: `PASS`
- Notes:
  - strengthened shared QA wording to make deterministic checks mandatory for all code changes;
  - added shared TRIZ contract, shared log usage, and final-response expectation.

4. Stage: deploy separation
- Result: `PASS`
- Notes:
  - removed deploy/source-of-truth references from shared memory files;
  - marked `DEPLOY.md` as operational note only.

### QA

- Product-code deterministic QA was not required because the change set is governance and documentation only.
- Structural verification required:
  - thin wrappers contain no unique mandatory engineering rules;
  - shared files no longer use tool-centric authority wording for common process;
  - shared files no longer treat deploy notes as part of the common engineering contract;
  - shared QA and TRIZ policy is expressed in `.memory-bank/*`.

### Standing Orders compliance (soft)

- Перед mutating-правками было дано краткое объяснение.
- Placeholder-реализация не использовалась.
- Секреты и env-значения не раскрывались.

### baseline debt changes

- `docs/qa-baseline.md` unchanged.

## 2026-04-02 00:45 — Governance extension: общая branch/worktree policy

- Plan: `chat-approved follow-up`
- Commit: `pending`
- Scope:
  - `.memory-bank/code-rules.md`
  - `.memory-bank/project-context.md`
  - `docs/task-conveyor-user-guide.md`
  - `CODEX_MEMORY.md`
  - `docs/triz-usage-log.md`

### Intent

- зафиксировать единые правила работы с ветками и `worktree` для параллельной работы через Codex и Claude Code;
- убрать неявные договорённости и сделать ownership веток формальной частью shared governance.

### Stage history

1. Stage: rule gap audit
- Result: `PASS`
- Notes:
  - confirmed that shared governance contained almost no mandatory branch or `worktree` policy;
  - found only a generic manual workflow note in `docs/task-conveyor-user-guide.md`.

2. Stage: shared policy introduction
- Result: `PASS`
- Notes:
  - added branch naming, ownership, handoff, sync-before-merge, and cleanup rules into `.memory-bank/code-rules.md`;
  - added compact workflow reflection into `.memory-bank/project-context.md` and `docs/task-conveyor-user-guide.md`.

### QA

- Product-code deterministic QA was not required because the change set is governance and documentation only.
- Structural verification required:
  - branch and `worktree` rules now live in the shared governance layer;
  - rules are tool-agnostic and do not depend on Codex- or Claude-specific workflow.

## 2026-04-02 00:00 — Governance sync: перенос rule-каркаса из `gantt-bb` в `Food-consierge`

- Plan: `N/A` (документационная синхронизация по прямому запросу пользователя)
- Commit: `pending`
- Scope:
  - `AGENTS.md`
  - `CLAUDE.md`
  - `.cursorrules`
  - `CODEX_MEMORY.md`
  - `.memory-bank/*`
  - `plans/*`
  - `.claude/*`
  - `DEPLOY.md`
  - `docs/*`
  - `README.md`

### Intent

- перенести в этот репозиторий тот же governance-каркас, что используется в `gantt-bb`;
- адаптировать его к реальной структуре `Food-consierge`;
- не переносить несуществующие `task:*` и `qa:agent` команды, чтобы не создавать ложные правила.

### Stage history

1. Stage: source audit
- Result: `PASS`
- Notes:
  - inventoried `AGENTS.md`, `CLAUDE.md`, `.cursorrules`, `CODEX_MEMORY.md`, `.memory-bank/*`, `plans/*`, `.claude/*`, `DEPLOY.md`, `Docs/*` in `gantt-bb`;
  - verified actual commands, runtime surfaces, and directory layout in `Food-consierge`.

2. Stage: governance adaptation
- Result: `PASS`
- Notes:
  - created Codex-primary and shared-memory files with repository-specific commands and paths;
  - preserved the same governance model: agent files + memory bank + templates + operational docs.

3. Stage: operational docs scaffold
- Result: `PASS`
- Notes:
  - created `docs/*` operational files in lowercase to match the existing repository layout and avoid `Docs`/`docs` case-conflicts on macOS.

### QA

- Deterministic code/runtime QA was not required for this task because the scope is governance/documentation only.
- Structural verification required:
  - files exist;
  - cross-references point to real repository paths;
  - no copied rule references a nonexistent `Food-consierge` command.

### Standing Orders compliance (soft)

- Перед mutating-изменениями было дано краткое объяснение.
- Placeholder-реализация не использовалась.
- Секреты и env-значения не раскрывались.

### baseline debt changes

- `docs/qa-baseline.md` initialized.
- New debt items added: `0`.
