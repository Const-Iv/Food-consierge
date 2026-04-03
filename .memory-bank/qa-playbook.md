# QA Playbook

## Shared QA Contract

- QA is mandatory for any code-changing task.
- There is no discretionary bypass based on agent judgment alone.
- Model reasoning, visual inspection, or code reading are not QA evidence without deterministic checks.
- Manual smoke checks supplement deterministic checks and do not replace them.
- If a temporary lint, test, or infra exception is used, register it in `docs/qa-baseline.md` in the same task.
- If QA or smoke creates temporary data in SQLite, API, dashboard, or WebApp flows, cleanup is mandatory and must be recorded.

Docs-only governance changes are the only exception: structural verification is sufficient when no runtime or repo-tracked product code changes.

## Deterministic Closing Gate

Run all gates relevant to the touched zones.

Mandatory commands by area:

1. Backend, API, bot, dashboard, DB, or Python scripts:
   - `cd food-concierge && pytest`
2. Main TypeScript WebApp:
   - `cd food-concierge/webapp && npm run lint`
   - `cd food-concierge/webapp && npm run build`
3. Secondary legacy WebApp, only if touched:
   - `cd webapp && npm run lint`
   - `cd webapp && npm run build`

Rules:

- If multiple zones changed, run all relevant gates.
- After each logical change batch, rerun at least one targeted deterministic check for the impacted seam before the final gate.
- Before finishing, run the full impacted closing gate.

## Minimum Verification Baseline

Run the narrowest relevant deterministic checks first, then the full impacted gate.

Examples:

- Shared recommendation logic:
  - `cd food-concierge && pytest tests/test_ranking.py -v`
  - `cd food-concierge && pytest`
- API or schema change:
  - focused pytest on affected modules if available
  - `cd food-concierge && pytest`
  - manual service startup and endpoint smoke
- Main WebApp UI change:
  - `cd food-concierge/webapp && npm run lint`
  - `cd food-concierge/webapp && npm run build`
  - manual browser smoke on the affected flow
- Secondary legacy WebApp change:
  - `cd webapp && npm run lint`
  - `cd webapp && npm run build`
  - manual browser smoke if user-facing behavior changed

## Impact-Based Risk Matrix

Choose the smallest matching row first, then escalate when multiple rows apply.

| Change class | Minimum deterministic checks | Extra evidence |
| --- | --- | --- |
| Main or legacy UI only | `npm run lint` + `npm run build` in the touched WebApp | manual smoke if user-visible behavior changed |
| Shared business logic or Python runtime behavior | focused `pytest` on the seam if available, then `cd food-concierge && pytest` | note affected consumers: bot, API, dashboard, or WebApp |
| API or schema contract | focused backend tests if available, then `cd food-concierge && pytest` | manual endpoint smoke and confirmation that affected consumers were updated |
| DB schema or persistence | focused regression tests for the DB seam if available, then `cd food-concierge && pytest` | startup or route smoke on the impacted flow, plus migration or idempotency note |

## Runtime Smoke Guidance

- API: start `python -m uvicorn api.app:app --host 0.0.0.0 --port 8000 --reload` and exercise the changed route.
- Dashboard: start `python -m uvicorn dashboard.app:app --host 0.0.0.0 --port 8080 --reload` and open the affected page.
- Bot: start `python bot/main.py` when the change affects startup, handlers, or integration wiring and a local run is feasible.
- Main WebApp: run `npm run dev` in `food-concierge/webapp/` and verify the affected UI flow in a browser.
- There is no dedicated health endpoint yet, so smoke checks must use successful startup plus a real impacted route.

## Evidence Capture

For every non-trivial completed task, record:

- touched zones and a short `Impact analysis / blast radius`
- exact commands that were run
- PASS or FAIL result for each command
- manual smoke steps and result
- residual risk if the full gate could not be completed
- `Baseline exception ID` from `docs/qa-baseline.md` or explicit `none`
- temporary QA data cleanup result when data or entities were created during verification
- defect class, invariant, shared seam, and `Systemic fix` or `Exception` for bugfixes
- for repeated or systemic bugfixes, a short history-scan note with checked sources and whether similar cases were found

Store the evidence in `plans/*` and or `docs/qa-implementation-log.md`, depending on task size and workflow.

## QA And TRIZ

- TRIZ does not replace QA.
- For non-trivial tasks, do not close the task without both:
  - deterministic QA evidence
  - a TRIZ record in `docs/triz-usage-log.md`
- If the task is trivial enough to skip TRIZ, explicitly record why it is trivial.

## Review Severity Baseline

Treat the following as high-priority findings:

- user-visible regressions in bot, API, dashboard, or primary WebApp behavior
- API contract breaks between backend and frontend consumers
- SQLite data loss, corruption, or unsafe schema behavior
- secret-handling or proxy-boundary security issues
- broken, missing, or misleading QA evidence
- auth, moderation, or safety regressions in operator flows

Do not escalate style-only, naming-only, formatting-only, or comment-only feedback as high-priority.
