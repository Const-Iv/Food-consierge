# CODEX Project Memory

This file is operational memory for Codex sessions in this repository.

Use it for recent lessons and short project notes.
Do not use it as a source of truth for shared governance rules.

## How To Use

1. Read `.memory-bank/index.md` first.
2. Use this file only for short-lived Codex notes.
3. Promote any durable shared rule into `.memory-bank/*`.

## Learned Rules

Template:

- Date:
- Context:
- Root cause pattern:
- Prevention rule:
- Verification check:

Entries:
- 2026-04-02
  - Context: Governance rules were transferred here from another repository with a different automation surface.
  - Root cause pattern: Blind copying between repositories creates fake process assumptions and weakens trust in the rule layer.
  - Prevention rule: Keep `.memory-bank/*` as the only shared governance source of truth and adapt all commands, workflows, and examples to the actual repository.
  - Verification check: Shared rule files reference only real `Food-consierge` commands and no longer inherit foreign conveyor or deploy assumptions.
- 2026-04-02
  - Context: The repository now supports parallel work by Codex and Claude Code on the same governance layer.
  - Root cause pattern: Tool-specific wrappers tend to accumulate duplicated rules and drift unless ownership is explicit.
  - Prevention rule: Keep `AGENTS.md` and `CLAUDE.md` as thin entrypoints and store all mandatory shared rules in `.memory-bank/*`.
  - Verification check: `AGENTS.md` and `CLAUDE.md` contain no unique mandatory engineering rules absent from `.memory-bank/*`.

## Project Notes

- 2026-04-02: Primary runtime surfaces are `food-concierge/bot`, `food-concierge/api`, `food-concierge/dashboard`, and `food-concierge/webapp`.
- 2026-04-02: Root `webapp/` remains a secondary legacy prototype and is not the default UI source of truth.
- 2026-04-02: Shared QA and TRIZ policy is now tool-agnostic and owned by `.memory-bank/*`.
- 2026-04-02: Branch and `worktree` policy is shared and tool-agnostic: one active owner per branch, one dedicated `worktree` per active branch, no direct work in `main`.
