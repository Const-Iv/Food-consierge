# Memory Bank Index

Purpose: keep the shared engineering contract outside tool-specific wrappers and prompt context.

`.memory-bank/*` is the only mandatory source of truth for shared governance in this repository.

`AGENTS.md`, `CLAUDE.md`, and `.cursorrules` are entrypoint or compatibility files only.

## Retrieval Rules

1. Always read this file first.
2. Load only the memory files needed for the current task.
3. Prefer targeted reads over loading the whole memory bank.
4. Keep durable shared rules here.
5. Keep short-lived tool notes out of this layer.

## Routing Matrix

| Task Type | Required Reads | Optional Reads | Output Expectation |
| --- | --- | --- | --- |
| New feature (bot/API/dashboard) | `project-context.md`, `architecture-map.md`, `code-rules.md`, `qa-playbook.md` | - | Contract-safe implementation with deterministic verification and TRIZ pass |
| New feature (main webapp) | `project-context.md`, `code-rules.md`, `qa-playbook.md` | `architecture-map.md` | UI change with deterministic checks, manual smoke, and TRIZ pass |
| Bugfix | `architecture-map.md`, `code-rules.md`, `qa-playbook.md` | `project-context.md` | Root-cause-driven fix with regression guard; TRIZ required if bugfix is non-trivial |
| Refactor | `architecture-map.md`, `code-rules.md`, `qa-playbook.md` | `project-context.md` | No-behavior-regression implementation with plan, QA evidence, and TRIZ pass |
| Docs-only governance change | `code-rules.md`, `qa-playbook.md` | `project-context.md` | Structural verification and cross-file consistency evidence |

## Update Policy

- Add shared coding and planning constraints to `code-rules.md`.
- Add stable architecture and repository-shape decisions to `architecture-map.md`.
- Add shared QA procedures and evidence rules to `qa-playbook.md`.
- Add stack, runtime-surface, and command context to `project-context.md`.
- Keep deploy/server-specific procedures out of the mandatory common layer; place them in separate operational notes.
- Keep entries concise, deduplicated, and enforceable.
