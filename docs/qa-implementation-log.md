# QA implementation log

## 2026-06-01 17:48 — Task start deep link and dirty finish cleanup guard

- Plan: `N/A` (точечный tooling bugfix по подтверждённому cross-project scope)
- Commit: `pending`
- Scope:
  - `scripts/task_worktree.py`
  - `food-concierge/tests/test_task_worktree.py`
  - `.memory-bank/code-rules.md`
  - `docs/task-conveyor-user-guide.md`
  - `docs/triz-usage-log.md`
  - `docs/qa-implementation-log.md`

### Intent

- сделать Python `task:start` совместимым с общим Codex Desktop handoff fix;
- открывать/регистрировать точный созданный worktree через `codex://new?path=<worktreePath>`;
- не выдавать best-effort запуск `codex app` за подтверждённый открытый чат без read-back;
- защитить `task:finish` от удаления dirty task-worktree в already-published recovery path, отправляя такой worktree в обычный publish flow.

### Defect triage

- Situation: `task:start` создавал правильный worktree, но полагался только на `codex app <worktreePath>`; во время проверки также обнаружено, что `task:finish` может выполнить cleanup, если HEAD уже опубликован, даже при uncommitted diff.
- Defect class: process/tooling handoff verification gap plus cleanup data-loss guard gap.
- Broken invariant: best-effort launch не является opened-chat proof; recovery-cleanup не должен обходить publish flow при незакоммиченной работе.
- Shared seam: `scripts/task_worktree.py::open_codex_app` и published-branch branch in `finish_task`.
- Systemic fix: обновлены общие Python seam'ы открытия и cleanup recovery, а не отдельные call-sites.

### Stage history

1. Stage: Codex Desktop handoff fix
- Result: `PASS`
- Notes:
  - добавлен `codex://new?path=...&prompt=...` deep link после best-effort `codex app`;
  - task-state теперь сохраняет `openedChat`, `openAttempted`, `openCommand`, `openDiagnostics`;
  - без read-back `openStatus` остаётся `unverified`.

2. Stage: dirty cleanup guard
- Result: `PASS`
- Notes:
  - before published-branch cleanup, `task:finish` checks `git status --porcelain`;
  - dirty task-worktree skips recovery-cleanup and continues through the normal publish helper.

3. Stage: regression coverage and docs
- Result: `PASS`
- Notes:
  - добавлены tests на deep link exact path/prompt и dirty published-cleanup blocker;
  - `.memory-bank/code-rules.md`, task conveyor guide и TRIZ log синхронизированы.

### QA

- Deterministic checks run:
  - `python3 -m py_compile scripts/task_worktree.py` -> `PASS`
  - `python3 -m unittest discover -s food-concierge/tests -p 'test_task_worktree.py'` -> `PASS`
  - `git diff --check` -> `PASS`
  - `npm run task:commit:dry-run` -> `PASS`
- Wider baseline check:
  - `../scripts/repo_python.sh -m pytest` from `food-concierge/` -> `FAIL` (`1509 passed`, `4 failed`, `1 xfailed`, `1 xpassed`)
- Full-suite baseline failures observed:
  - `tests/test_exploration.py::TestCuisineSimilarity::test_no_user_prefs`
  - `tests/test_golden_engine.py::test_golden_engine_cases[T13-008]`
  - `tests/test_golden_engine.py::test_golden_engine_cases[T19-015]`
  - `tests/test_profile_parser.py::test_format_profile_for_confirmation_restrictions`
- Scope relation:
  - the 4 full-suite failures are product/parser/ranking expectations and do not touch `scripts/task_worktree.py` or `food-concierge/tests/test_task_worktree.py`.

### Standing Orders compliance (soft)

- Перед mutating-правками было дано краткое объяснение.
- Placeholder-реализация не использовалась.
- Секреты и env-значения не раскрывались.

### baseline debt changes

- `docs/qa-baseline.md` unchanged.
- New debt items added: `0`.

## 2026-04-04 21:27 — Task finish auth fallback: use git credential helper before failing publish

- Plan: `plans/2026-04-04-fix-task-finish-auth.md`
- Commit: `pending`
- Scope:
  - `scripts/commit_publish.py`
  - `food-concierge/tests/test_commit_publish.py`
  - `docs/task-conveyor-user-guide.md`
  - `docs/triz-usage-log.md`
  - `docs/qa-implementation-log.md`
  - `docs/change-ledger.md`
  - `plans/2026-04-04-fix-task-finish-auth.md`

### Intent

- убрать ложный auth-block в `task:finish`, когда GitHub credentials уже доступны локально через `git credential helper`;
- сохранить текущий publish-contract без замены PR automation на другой инструмент;
- добавить regression coverage на общий auth seam.

### Impact analysis / blast radius

- Затронут только repo-local publish/tooling layer и его документация.
- Product runtime surfaces (`bot`, `api`, `dashboard`, `webapp`) не менялись.
- Основной риск: нарушить текущий happy-path с env token или зависнуть на интерактивном credential prompt.

### Defect triage

- Situation: `npm run task:finish` из task worktree завершался ошибкой `publish-auth`, хотя на машине уже был настроен `credential.helper=osxkeychain`.
- Defect class: process/tooling auth-source gap.
- Broken invariant: доступный локальный GitHub auth source должен использоваться publish helper до hard-fail по отсутствию env token.
- Shared seam: `scripts/commit_publish.py::find_github_token`.
- History scan:
  - checked `docs/change-ledger.md`, `docs/qa-implementation-log.md`, `docs/triz-usage-log.md`, `.memory-bank/code-rules.md`, `.memory-bank/qa-playbook.md`
  - found related debt: предыдущий TRIZ-entry уже фиксировал зависимость PR automation от GitHub token; реальный баг подтвердил, что fallback source не был реализован.

### Stage history

1. Stage: auth fallback implementation
- Result: `PASS`
- Notes:
  - added a non-interactive `git credential fill` fallback for `github.com`;
  - kept precedence explicit: `--github-token` -> env -> `git credential helper`;
  - disabled terminal prompting via `GIT_TERMINAL_PROMPT=0`, so missing credentials do not hang the flow.

2. Stage: regression coverage
- Result: `PASS`
- Notes:
  - added tests for successful credential-helper fallback and for the hard-fail path when neither env nor git credentials exist;
  - preserved the existing publish ordering contract (`QA -> stage -> commit -> publish`).

3. Stage: user-facing sync
- Result: `PASS`
- Notes:
  - updated the task conveyor guide to document supported GitHub auth sources for PR automation;
  - logged the systemic fix in TRIZ and change ledger.

### QA

- Deterministic checks run:
  - `git diff --check` -> `PASS`
  - `python3 -m py_compile scripts/commit_publish.py` -> `PASS`
  - `python3 -m unittest discover -s food-concierge/tests -p 'test_commit_publish.py'` -> `PASS` (`Ran 14 tests`)
- Manual / operational verification:
  - safe credential presence probe: `printf 'protocol=https\nhost=github.com\n\n' | git credential fill | grep -q '^password='` -> `PASS` (`has_github_password`, token value not printed)
- Residual risk:
  - full remote publish/merge still depends on GitHub-side permissions, branch protection, and remote checks; this task changes only local auth discovery.

### Standing Orders compliance (soft)

- Перед mutating-правками было дано краткое объяснение.
- Placeholder-реализация не использовалась.
- Секреты и env-значения не раскрывались.

### baseline debt changes

- `docs/qa-baseline.md` unchanged.
- New debt items added: `0`.

## 2026-04-03 20:35 — Task worktree conveyor: one chat = one task

- Plan: `chat-approved implementation`
- Commit: `pending`
- Scope:
  - `scripts/task_worktree.py`
  - `food-concierge/tests/test_task_worktree.py`
  - `package.json`
  - `AGENTS.md`
  - `.memory-bank/project-context.md`
  - `.memory-bank/code-rules.md`
  - `README.md`
  - `docs/task-conveyor-user-guide.md`
  - `docs/triz-usage-log.md`
  - `docs/qa-implementation-log.md`
  - `docs/change-ledger.md`

### Intent

- вернуть в репозиторий task-conveyor осознанно и в согласованном scope;
- закрепить схему `один чат = одна задача = один worktree = одна ветка`;
- переиспользовать текущий `task:commit` как единственный publish engine без дублирования merge/push/PR логики;
- сделать новый workflow discoverable через memory-bank, README, user guide и task-state layer.

### Impact analysis / blast radius

- Затронута только repo-local tooling и governance/documentation layer.
- Product runtime surfaces (`bot`, `api`, `dashboard`, `webapp`) не менялись.
- Основной риск: drift между новым conveyor-слоем, старым publish helper и shared rules.

### Stage history

1. Stage: conveyor core
- Result: `PASS`
- Notes:
  - added `scripts/task_worktree.py` with `start`, `finish`, and `list` subcommands;
  - `task:start` creates a dedicated worktree and branch from fresh `origin/main`, saves machine-readable task-state, and best-effort opens the workspace in Codex;
  - `task:finish` reuses `scripts/commit_publish.py`, then removes the local task worktree and branch only after successful publish.

2. Stage: targeted coverage
- Result: `PASS`
- Notes:
  - added `food-concierge/tests/test_task_worktree.py` for branch naming, state loading, start flow, publish failure retention, cleanup after success, list filtering, and missing `codex` binary handling;
  - kept existing `test_commit_publish.py` unchanged as the publish-engine contract.

3. Stage: governance sync
- Result: `PASS`
- Notes:
  - updated `.memory-bank/*`, `README.md`, `AGENTS.md`, and `docs/task-conveyor-user-guide.md` to make the new commands part of the documented repo workflow;
  - aligned branch naming contract to `<owner>/<task-id>-<short-task-slug>`.

### QA

- Product runtime gates were not required because the scope is repo-local tooling and governance, not bot/API/dashboard/WebApp behavior.
- Deterministic and structural checks run:
  - `git diff --check` -> `PASS`
  - `python3 -m py_compile scripts/task_worktree.py scripts/commit_publish.py` -> `PASS`
  - `python3 -m unittest discover -s food-concierge/tests -p 'test_task_worktree.py'` -> `PASS` (`Ran 8 tests`)
  - `python3 -m unittest discover -s food-concierge/tests -p 'test_commit_publish.py'` -> `PASS` (`Ran 12 tests`)
  - `python3 scripts/task_worktree.py list --all` -> `PASS` (`{"tasks": []}`)
  - `python3 scripts/task_worktree.py start --help` -> `PASS`
  - `python3 scripts/task_worktree.py finish --help` -> `PASS`
- Residual risk:
  - `task:start` uses `codex app <path>` only; it does not create a new chat via OS-level UI automation.
  - Full end-to-end publish through GitHub was not executed in this task because that would require a real working branch, remote push, PR merge, and deploy side effects.

### Standing Orders compliance (soft)

- Перед mutating-правками было дано краткое объяснение.
- Placeholder-реализация не использовалась.
- Секреты и env-значения не раскрывались.

### baseline debt changes

- `docs/qa-baseline.md` unchanged.
- New debt items added: `0`.

## 2026-04-03 18:40 — Governance scope correction: remove unintended task conveyor drift

- Plan: `follow-up to the approved minimal governance plan`
- Commit: `pending`
- Scope:
  - `.memory-bank/code-rules.md`
  - `README.md`
  - `docs/task-conveyor-user-guide.md`
  - `docs/task-history.md`
  - `docs/change-ledger.md`
  - `docs/qa-implementation-log.md`
  - `docs/triz-usage-log.md`
  - `food-concierge/tests/test_commit_publish.py`
  - `scripts/commit_publish.py`

### Intent

- довести репозиторий до точного соответствия минимальному governance-плану;
- убрать из shared rules и user-facing docs `task:start` / `task:finish`, которые были шире согласованного scope;
- сохранить только repo-local helper `task:commit` и убрать связанный conveyor-дрифт из tooling и журналов.

### Stage history

1. Stage: drift audit
- Result: `PASS`
- Notes:
  - confirmed that minimal baseline, blast-radius, cleanup, and history-scan rules were already in place;
  - found remaining drift in `.memory-bank/code-rules.md`, `README.md`, `docs/task-conveyor-user-guide.md`, `docs/task-history.md`, `package.json`, untracked conveyor files, and task-conveyor-specific helper tests.

2. Stage: scope correction
- Result: `PASS`
- Notes:
  - restored shared governance and docs to the low-level `task:commit` contract;
  - removed untracked `scripts/task_conveyor.py` and `food-concierge/tests/test_task_conveyor.py`;
  - removed explicit task-conveyor summary heuristics from `scripts/commit_publish.py` and aligned `food-concierge/tests/test_commit_publish.py`.

3. Stage: structural verification
- Result: `PASS`
- Notes:
  - confirmed that `task:start`, `task:finish`, and related chat-command wording no longer appear in shared governance, user-facing docs, package scripts, or current helper tests;
  - kept generic worktree-safe logic inside `scripts/commit_publish.py`, because it remains valid for the existing publish helper and does not reintroduce the conveyor contract.

### QA

- Deterministic checks run:
  - `git diff --check` -> `PASS`
  - `python3 -m py_compile scripts/commit_publish.py` -> `PASS`
  - `python3 -m unittest discover -s food-concierge/tests -p 'test_commit_publish.py'` -> `PASS` (`Ran 12 tests`)
  - `rg -n 'task:start|task:finish|Создай новый worktree|заверши задачу|task worktree conveyor|start/finish task worktree conveyor|scripts/task_conveyor.py|test_task_conveyor.py' -S .memory-bank README.md docs package.json scripts food-concierge/tests plans` -> `PASS` (matches only inside this QA log before correction; after correction current project docs/rules/tooling are clean)
- Residual risk:
  - no live publish to GitHub was executed, because this follow-up only corrected local governance/tooling scope and did not change product runtime behavior.

### Standing Orders compliance (soft)

- Перед mutating-правками было дано краткое объяснение.
- Placeholder-реализация не использовалась.
- Секреты и env-значения не раскрывались.

### baseline debt changes

- `docs/qa-baseline.md` unchanged.
- New debt items added: `0`.

## 2026-04-02 17:45 — Governance hardening: minimal baseline, impact-analysis, cleanup, and history-scan contract

- Plan: `chat-approved implementation`
- Commit: `pending`
- Scope:
  - `.memory-bank/code-rules.md`
  - `.memory-bank/qa-playbook.md`
  - `plans/_template.md`
  - `plans/_bugfix_template.md`
  - `README.md`
  - `docs/task-conveyor-user-guide.md`
  - `docs/qa-implementation-log.md`
  - `docs/triz-usage-log.md`
  - `docs/change-ledger.md`

### Intent

- добавить в shared governance только недостающие lightweight-правила из `gantt-bb`;
- закрепить baseline debt register, cleanup-учёт и pre-change impact-analysis без переноса `qa:agent`, `task:*` conveyor и других тяжёлых automation-процессов;
- сделать шаблоны планов достаточно полными для UI, API и DB-задач, не превращая их в громоздкий AI-QA-отчёт.

### Stage history

1. Stage: governance gap audit
- Result: `PASS`
- Notes:
  - confirmed that `Food-consierge` already had thin wrappers, shared memory rules, impact-based QA, branch/worktree policy, `Ver` publish helper, and manual TRIZ;
  - isolated only four lightweight gaps worth adopting now: baseline register, explicit blast-radius field, cleanup recording, and compact history-scan for repeated or high-risk bugs.

2. Stage: shared governance update
- Result: `PASS`
- Notes:
  - updated `.memory-bank/qa-playbook.md` with baseline-register rule, cleanup rule, risk matrix, and expanded QA evidence contract;
  - updated `.memory-bank/code-rules.md` with compact pre-fix triage and mandatory pre-change impact analysis for non-trivial work;
  - updated `plans/_template.md` and `plans/_bugfix_template.md` with `Impact analysis / blast radius`, `История похожих случаев`, `Baseline exception ID`, and `Temporary QA data cleanup`;
  - synced `README.md` and `docs/task-conveyor-user-guide.md` with baseline and cleanup expectations.

3. Stage: structural verification
- Result: `PASS`
- Notes:
  - verified there are no new references to nonexistent commands such as `qa:agent`, `task:qa:agent`, `task:finish:core`, `task:merge:main`, `qa:smoke:pr`, or `qa:e2e:nightly` in the updated files;
  - verified new baseline, impact-analysis, history-scan, and cleanup fields are present in the shared layer and templates;
  - confirmed wrappers were not touched, so mandatory rules remain in `.memory-bank/*` and shared templates rather than tool-specific entrypoints.

### QA

- Product-code deterministic QA was not required because the change set is governance and documentation only.
- Structural verification commands run:
  - `git diff --check` -> `PASS`
  - `rg -n 'qa:agent|task:qa:agent|task:finish:core|task:merge:main|qa:smoke:pr|qa:e2e:nightly' .memory-bank/qa-playbook.md .memory-bank/code-rules.md plans/_template.md plans/_bugfix_template.md README.md docs/task-conveyor-user-guide.md` -> `PASS` (`no matches`)
  - `rg -n 'docs/qa-baseline.md|Impact analysis / blast radius|История похожих случаев|Baseline exception ID|Temporary QA data cleanup|cleanup is mandatory|cleanup обязателен|cleanup и' .memory-bank/qa-playbook.md plans/_template.md plans/_bugfix_template.md README.md docs/task-conveyor-user-guide.md` -> `PASS`
  - `rg -n 'Main or legacy UI only|Shared business logic or Python runtime behavior|API or schema contract|DB schema or persistence' .memory-bank/qa-playbook.md` -> `PASS`
  - `git diff --name-only` -> `PASS`
- Structural dry-review scenarios:
  - UI change in `food-concierge/webapp/`: covered by risk-matrix row `Main or legacy UI only`, plan templates now require blast radius, and README preserves manual smoke as additive evidence.
  - API or schema change in `food-concierge/api/`: covered by risk-matrix row `API or schema contract` with consumer-update confirmation and existing `pytest` gate.
  - DB or persistence change in `food-concierge/bot/db/`: covered by risk-matrix row `DB schema or persistence` with migration or idempotency note and existing `pytest` gate.

### Standing Orders compliance (soft)

- Перед mutating-правками было дано краткое объяснение.
- Placeholder-реализация не использовалась.
- Секреты и env-значения не раскрывались.

### baseline debt changes

- `docs/qa-baseline.md` unchanged.
- New debt items added: `0`.

## 2026-04-02 16:45 — Publish flow integration: GitHub Actions auto-deploy without duplicated triggers

- Plan: `chat-approved implementation`
- Commit: `pending`
- Scope:
  - `.github/workflows/deploy.yml`
  - `scripts/commit_publish.py`
  - `food-concierge/tests/test_commit_publish.py`
  - `.memory-bank/code-rules.md`
  - `docs/task-conveyor-user-guide.md`
  - `DEPLOY.md`
  - `docs/qa-implementation-log.md`
  - `docs/triz-usage-log.md`
  - `docs/change-ledger.md`

### Intent

- встроить уже существующий GitHub Actions auto-deploy в repo-local publish flow;
- убрать лишние deploy-trigger’ы для docs/governance/tooling изменений;
- закрыть пробел с `dashboard/`, чтобы runtime surfaces были полными;
- заставить publish helper ждать post-merge deploy/checks на `main`, когда они реально ожидаются.

### Stage history

1. Stage: remote audit
- Result: `PASS`
- Notes:
  - fetched `origin/main` and inspected commits `54d69e9..e0847f1`;
  - confirmed that CI/CD was added remotely in `.github/workflows/deploy.yml`.

2. Stage: contract reconciliation
- Result: `PASS`
- Notes:
  - detected mismatch: deploy workflow was broad enough to trigger on tooling changes but did not cover `food-concierge/dashboard/`;
  - aligned runtime deploy scope with actual repository surfaces.

3. Stage: helper integration
- Result: `PASS`
- Notes:
  - helper now decides whether post-merge checks are expected from publish scope;
  - branch cleanup happens only after final `main` checks/deploy pass.

### QA

- Deterministic checks run:
  - `python3 -m py_compile scripts/commit_publish.py`
  - `python3 -m unittest discover -s food-concierge/tests -p 'test_commit_publish.py'`
  - `npm run task:commit:dry-run`
- Structural verification required:
  - `.github/workflows/deploy.yml` triggers only on runtime surfaces plus manual dispatch;
  - runtime deploy scope includes `dashboard/` and does not include docs-only/tooling-only paths;
  - publish helper and deploy contract describe the same post-merge wait behavior.

## 2026-04-02 16:20 — Commit publish flow: `Ver` numbering + auto push/PR/merge helper

- Plan: `chat-approved implementation`
- Commit: `pending`
- Scope:
  - `package.json`
  - `scripts/commit_publish.py`
  - `food-concierge/tests/test_commit_publish.py`
  - `.memory-bank/code-rules.md`
  - `.memory-bank/project-context.md`
  - `docs/task-conveyor-user-guide.md`
  - `docs/triz-usage-log.md`
  - `docs/change-ledger.md`

### Intent

- превратить команду `коммит` в repo-local publish flow, а не только в `git commit`;
- закрепить обязательный формат `Ver NN.NN <type>: <english summary>`;
- автоматизировать push, PR, remote-check ожидание, rebase, перенумерацию и fast-forward publish в `main`;
- оставить shared source of truth в `.memory-bank/*`, а реализацию положить в repo-local helper.

### Stage history

1. Stage: workflow audit
- Result: `PASS`
- Notes:
  - confirmed that repository had no automated publish helper and no local `.github/workflows`;
  - confirmed that `gh` CLI is absent in the environment, so PR automation must rely on GitHub API or connector logic.

2. Stage: helper implementation
- Result: `PASS`
- Notes:
  - added `scripts/commit_publish.py` with `Ver` subject generation, QA gating, push, PR sync, rebase, renumber, remote check wait, and fast-forward publish logic;
  - exposed helper via `npm run task:commit` and `npm run task:commit:dry-run`.

3. Stage: governance sync
- Result: `PASS`
- Notes:
  - recorded commit/publish contract in `.memory-bank/code-rules.md`;
  - documented usage and prerequisites in `.memory-bank/project-context.md` and `docs/task-conveyor-user-guide.md`.

4. Stage: deterministic verification
- Result: `PASS`
- Notes:
  - added targeted unit coverage for version parsing, subject formatting helpers, repo parsing, summary inference, and QA command selection;
  - ran focused compile, unit, and dry-run checks for the new helper.

### QA

- Deterministic checks run:
  - `python3 -m py_compile scripts/commit_publish.py`
  - `python3 -m unittest discover -s food-concierge/tests -p 'test_commit_publish.py'`
  - `python3 scripts/commit_publish.py --dry-run`
- Product runtime gates were not required because the scope is repo-local tooling and governance, not bot/API/dashboard/WebApp behavior.
- Structural verification required:
  - `Commit And Publish Policy` lives in `.memory-bank/*`;
  - tool-specific wrappers still do not own unique mandatory shared rules;
  - task conveyor guide documents the same `Ver` and publish contract as the helper implementation.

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
