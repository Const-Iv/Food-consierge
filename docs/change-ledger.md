# Change Ledger

В `Food-consierge` пока не настроен автоматический генератор change ledger уровня `gantt-bb`.

Этот файл резервируется под сводную историю стабильных и заметных изменений.

## Template

| Date | Type | Scope | QA | Notes |
| --- | --- | --- | --- | --- |

## Entries

| 2026-04-02 | docs | governance scaffold | structural verification | Инициализирован rule-каркас по образцу `gantt-bb`, адаптированный к текущему репозиторию |
| 2026-04-02 | tooling | commit publish flow | targeted helper checks | Добавлен repo-local helper `task:commit` с `Ver`-нумерацией, QA-gate, PR automation и fast-forward publish workflow |
| 2026-04-02 | ci | deploy integration | helper + workflow verification | GitHub Actions deploy согласован с publish-flow: runtime-only trigger, включён `dashboard/`, добавлено post-merge ожидание deploy/checks |
