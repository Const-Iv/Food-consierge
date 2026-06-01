# Code Rules

## Shared Engineering Contract

- Do not use TypeScript `any` in new or modified code; use `unknown` and narrow explicitly.
- Do not swallow errors with empty `catch` blocks or silent broad `except` paths in new code.
- Do not change API response contracts without explicit scope and approval.
- Shared recommendation logic belongs in `food-concierge/bot/services/`; do not fork the same business logic separately across bot, API, and dashboard flows.
- Main UI source of truth is `food-concierge/webapp/`; do not modify the root `webapp/` prototype unless the task explicitly targets it.
- When changing request or response payloads, update all affected consumers in the same task:
  - FastAPI schemas and handlers
  - WebApp client
  - related tests
- For DB schema changes, update `food-concierge/bot/db/models.py`, `food-concierge/bot/db/database.py`, and regression tests together.
- Do not switch Claude calls away from the proxy configured in `food-concierge/config.py` unless explicitly requested.
- For import, parser, enrichment, and mapping flows, avoid one-off downstream hacks; normalize and validate the data in shared helpers.

## Systemic Fix Mindset

- For bugfixes, keep the change minimal and avoid unrelated refactors.
- For bugs and regressions, do not stop at the reported symptom by default:
  - identify the defect class
  - define the broken invariant
  - fix the shared seam when practical
  - add a reusable guard in the same task
- Prefer existing abstractions over creating duplicate logic.
- For repeated or systemic issues, scan `plans/*`, `docs/qa-implementation-log.md`, `docs/change-ledger.md`, `.memory-bank/*`, and `CODEX_MEMORY.md` before finalizing the strategy.
- For repeated, systemic, or otherwise high-risk bugs, record a compact pre-fix triage:
  - situation
  - defect class
  - broken invariant
  - shared seam
  - history sources scanned and whether similar cases were found
- This compact triage is mandatory only for repeated, systemic, or high-risk bug work; trivial local fixes may skip it.

## Assistant UX And Safety Rules

- Prefer the simplest viable implementation; avoid new heavy dependencies unless technically justified.
- Before mutating files, state briefly what will change and why.
- Do not output placeholder implementations for completed work.
- Default to diff-first output; provide full file contents only on explicit request.
- Never reveal secrets, credentials, or tokens in responses or logs.
- For security findings, prefix the warning with `WARNING:` and include a safe alternative.
- Do not implement insecure patterns even on explicit request; refuse the unsafe path briefly and propose a safe one.
- Treat files with real secrets or credentials as read-only.
- Do not delete, truncate, or rename-replace an existing file without explicit confirmation and a rollback-ready path.
- Do not delete user data or existing functionality without explicit instruction.
- Keep communication in Russian by default; keep code, identifiers, and inline comments in English.

## UI And Data Rules

- Every user-visible form or table must have explicit readable labels.
- For icon-only controls, provide explicit text label or accessible `aria-label`.
- Keep Telegram WebApp auth and header propagation intact when changing WebApp API flows.
- Preserve mobile-first behavior in the main WebApp unless the task explicitly changes layout requirements.
- When both primary and secondary WebApp surfaces contain similar screens, prefer updating the primary TypeScript WebApp first; mirror to the legacy prototype only when required by scope.
- Do not introduce data-shape drift between stored SQLite JSON fields and the code that reads them.

## Planning Workflow

- Feature, refactor, and behavior-change tasks require a plan and user agreement before implementation.
- Bugfix work may use a shorter and faster planning path, but the implementer must still capture:
  - defect class
  - invariant
  - shared seam
  - `Systemic fix` or `Exception`
  - adjacent regressions to verify
- Write all plan files in `plans/` in Russian.
- Plan files must remain tool-agnostic and use the shared templates in `plans/`.
- For non-trivial feature, refactor, and bugfix work, capture a short pre-change `Impact analysis / blast radius` in the plan or task notes before mutation.
- For any code mutation, rerun at least one deterministic check after each logical change batch.

## Branch And Worktree Policy

- Do not work directly in `main`.
- Keep one primary control checkout on local `main`; do not use it for task implementation.
- Create each work branch from the latest `main`.
- Branch naming must follow `<owner>/<task-id>-<short-task-slug>`, where `owner` is a stable short identifier of the responsible person, not the tool name.
- One active branch has one active owner.
- If two people need to work in parallel, split the work into separate branches; do not code concurrently in the same branch.
- Sequential handoff of a branch is allowed only by explicit agreement, and ownership must become singular again after handoff.
- Prefer one dedicated `worktree` per active branch.
- Do not reuse one active `worktree` for multiple active branches.
- The repo-local task conveyor uses:
  - `npm run task:start -- --title "..."`
  - `npm run task:finish`
  - `npm run task:list`
- In chat, explicit commands `Создай новый worktree "..."`, `Заверши задачу`, `Покажи активные worktree`, and `коммит` map to the repo-local task conveyor and publish flows.
- `task:start` must create a dedicated task worktree from the latest `origin/main`.
- `task:start` must open/register the exact created worktree through Codex Desktop's `codex://new?path=<worktreePath>` deep link after the best-effort `codex app <worktreePath>` launch; without read-back verification it must report `openStatus=unverified` instead of claiming the chat is opened.
- `task:finish` must run from the task worktree, reuse `npm run task:commit` as the publish engine, sync local `main`, and clean up the task worktree only after successful publish.
- `task:finish` must not remove a task worktree when the branch HEAD is already in `origin/main` but the worktree has uncommitted changes; it must route the dirty worktree through the normal publish flow instead of recovery-cleanup.
- Before merge, the branch owner must sync with the latest `main`, resolve conflicts, and rerun the relevant QA gate on the final branch state.
- Merge into `main` only after the relevant QA gate passes.
- After merge or abandonment, remove the local `worktree` and delete or close the branch unless there is an explicit reason to keep it.

## Commit And Publish Policy

- The repo-local publish helper is `npm run task:commit`; `task:finish` must reuse it instead of duplicating publish logic.
- The helper must run only from a non-default work branch and only when there is a non-empty intended diff.
- Commit subject format is mandatory: `Ver NN.NN <type>: <english summary>`.
- Allowed `<type>` values are `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `build`, `ci`, `perf`.
- `Ver` numbering uses hundredths, not floating point math:
  - first versioned commit is `Ver 0.00`
  - every next published commit increments by `0.01`
  - `0.99` rolls over to `1.00`
- Official `Ver` numbering is assigned from the latest `Ver` already present in `origin/main`.
- If the branch has multiple unpublished commits ahead of `origin/main`, all of them must be renumbered sequentially before the final merge.
- The publish helper must block when:
  - the current branch is `main` or `master`
  - merge, rebase, or cherry-pick is already in progress
  - the scoped diff is empty
  - the scoped diff contains `.env`, key, certificate, or similar secret-like files
  - the diff looks mixed enough that one safe logical publish unit cannot be inferred
- Publish flow contract:
  - stage only the intended scope
  - create a provisional `Ver` commit
  - run impact-based QA before push
  - push the branch, open or update a ready PR into `main`, sync with the latest `origin/main`, resolve conflicts, renumber commits from the latest `origin/main`, rerun QA, force-push the branch, wait for branch checks when they exist, fast-forward `main`, push the final result to `origin`, then wait for post-merge checks or deploy on `main` when the changed scope should trigger them
- Use `rebase` plus `fast-forward` publish; do not introduce merge commits for this flow.
- Delete the local and remote task branch only after the final `main` checks or deploy pass, unless there is an explicit reason to keep it.

## TRIZ Standard

- TRIZ is mandatory for every non-trivial task.
- Non-trivial means any task that satisfies at least one of the following:
  - feature, refactor, or behavior-change work
  - bugfix that is not an obvious local one-line correction
  - repeated or historically recurring issue
  - more than one viable implementation path
  - more than one affected subsystem or seam
  - architecture or process decision with lasting impact
- The minimum TRIZ output contract is:
  - contradiction
  - chosen principles or approach
  - what was resolved
  - fallback or debt
- Record the TRIZ note in `docs/triz-usage-log.md`.
- Include a short `TRIZ-вклад` block in the final completion response.
- If TRIZ is intentionally skipped, explicitly state that the task was trivial and why.

## Code Hygiene

- Keep comments concise and only where needed for non-obvious logic.
- Preserve existing project patterns unless there is a strong reason to change them.
- Avoid broad formatting-only changes in feature or bugfix tasks.
