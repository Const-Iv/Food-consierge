# Change Ledger

В `Food-consierge` пока не настроен автоматический генератор change ledger уровня `gantt-bb`.

Этот файл резервируется под сводную историю стабильных и заметных изменений.

## Template

| Date | Type | Scope | QA | Notes |
| --- | --- | --- | --- | --- |

## Entries

| 2026-04-04 | tooling | task finish auth fallback | helper tests + credential verification | `task:commit` и `task:finish` теперь берут GitHub auth не только из env, но и из настроенного `git credential helper` для `github.com`, поэтому типовой macOS setup с `osxkeychain` больше не упирается в ложный `publish-auth` block |
| 2026-04-03 | tooling | task worktree conveyor | helper tests + CLI verification | Добавлены `task:start`, `task:finish`, `task:list`, machine-readable task-state и user-facing workflow для схемы `один чат = одна задача`; publish по-прежнему идёт через существующий `task:commit` |
| 2026-04-03 | docs | governance scope correction | structural verification + targeted helper tests | Убран unintended drift с `task:start`/`task:finish`; репозиторий снова соответствует минимальному governance-плану и сохраняет только helper `task:commit` |
| 2026-04-02 | docs | governance minimal hardening | structural verification | Добавлены lightweight-правила для `docs/qa-baseline.md`, `Impact analysis / blast radius`, history-scan и cleanup-учёта без переноса тяжёлого conveyor из `gantt-bb` |
| 2026-04-02 | docs | governance scaffold | structural verification | Инициализирован rule-каркас по образцу `gantt-bb`, адаптированный к текущему репозиторию |
| 2026-04-02 | tooling | commit publish flow | targeted helper checks | Добавлен repo-local helper `task:commit` с `Ver`-нумерацией, QA-gate, PR automation и fast-forward publish workflow |
| 2026-04-02 | ci | deploy integration | helper + workflow verification | GitHub Actions deploy согласован с publish-flow: runtime-only trigger, включён `dashboard/`, добавлено post-merge ожидание deploy/checks |
