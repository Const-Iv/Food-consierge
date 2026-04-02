# Claude Code — Project Instructions

## Scope

These instructions apply only to the `Food-consierge` repository.

## Role Of This File

This file is a thin Claude Code entrypoint.

Shared mandatory rules live in `.memory-bank/*`.
If anything in this file conflicts with `.memory-bank/*`, `.memory-bank/*` wins.

## Language

- All assistant responses must be in Russian unless the user explicitly requests another language.
- All plan files in `plans/` must be written in Russian.
- Code, identifiers, and inline code comments must be in English.

## Required Read Order

1. Read `.memory-bank/index.md`.
2. Load only the relevant `.memory-bank/*.md` files for the task.

## Minimal Claude Notes

- Do not place unique mandatory rules into `CLAUDE.md`; write them into `.memory-bank/*`.
- `CODEX_MEMORY.md` is Codex operational memory and is not a shared governance source.
- `.cursorrules` is a compatibility mirror only and must not define mandatory rules on its own.
