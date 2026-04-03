## Scope

These instructions apply only to the `Food-consierge` repository.

## Role Of This File

This file is a thin Codex entrypoint.

Shared mandatory rules live in `.memory-bank/*`.
If anything in this file conflicts with `.memory-bank/*`, `.memory-bank/*` wins.

## Language

- All assistant responses must be in Russian unless the user explicitly requests another language.
- All plan files in `plans/` must be written in Russian.
- Code, identifiers, and inline code comments must be in English.

## Required Read Order

1. Read `.memory-bank/index.md`.
2. Load only the relevant `.memory-bank/*.md` files for the task.
3. Read `CODEX_MEMORY.md` only for recent Codex operational notes when needed.

## Minimal Codex Notes

- `CODEX_MEMORY.md` is operational memory only and is not a source of truth for shared rules.
- Do not place unique mandatory rules into `AGENTS.md`; write them into `.memory-bank/*`.
- `.cursorrules` is a compatibility mirror only and must not define mandatory rules on its own.
- Repo-local task chat commands are documented in `.memory-bank/*` and `docs/task-conveyor-user-guide.md`; support explicit phrases `Создай новый worktree "..."`, `Заверши задачу`, `Покажи активные worktree`, and `коммит`.
