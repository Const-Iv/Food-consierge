Название bugfix-задачи: Починить auth fallback в task:finish / task:commit
Тип задачи: bugfix
Дата создания: 2026-04-04 21:23

Статус задачи (отметить один пункт):
- [ ] Не начато
- [x] В процессе
- [ ] Завершено

Приёмка:
- Источник: пользовательский отчёт из task worktree
- Кто сообщил: пользователь
- Окружение: локальный macOS checkout + repo-local task conveyor
- Версия / Commit: `main` + task worktree `263301306-const-iv/20260404-182527-9076-testy`
- Критичность: `P1`

Цель:
- убрать ложный hard-stop `publish-auth`, когда GitHub credentials уже есть в системном `git credential helper`, но не выставлены в env

Область:
- repo-local publish helper и task finish workflow

Вне scope:
- изменение publish-contract, PR/merge semantics и runtime-кода продукта
- замена GitHub API automation на `gh`

Воспроизведение:
Шаги:
1. Иметь task worktree с готовыми изменениями и без `GITHUB_TOKEN/GH_TOKEN/GITHUB_PAT` в env.
2. Иметь рабочие GitHub credentials в системном `git credential helper`.
3. Запустить `npm run task:finish`.

Ожидаемое поведение:
- publish helper использует доступную GitHub auth из поддерживаемого источника и не падает только из-за отсутствия env-переменной

Фактическое поведение:
- `task:finish` падает с `GITHUB_TOKEN, GH_TOKEN, or GITHUB_PAT is required for PR automation.`

Анализ первопричины:
- Гипотеза: `scripts/commit_publish.py` ищет токен только в explicit arg и env, игнорируя уже настроенный `git credential helper`
- Подтверждение: в коде `find_github_token()` проверяет только `GITHUB_TOKEN/GH_TOKEN/GITHUB_PAT`; локально `git credential fill` для `github.com` возвращает credential

Класс дефекта:
- process/tooling auth-source gap

Инвариант:
- если publish flow может аутентифицироваться к GitHub через уже настроенный локальный credential source, `task:finish` не должен падать раньше PR automation

Общий seam / точка системного исправления:
- `scripts/commit_publish.py::find_github_token` и его вызов из `prepare_publish`

Impact analysis / blast radius:
- Затронутые модули / потребители: `scripts/commit_publish.py`, `food-concierge/tests/test_commit_publish.py`, `docs/task-conveyor-user-guide.md`
- Что может регрессировать рядом: dry-run, обработка отсутствующих credential helper, publish helper tests
- Минимальный seam для проверки: helper-level token resolution + targeted unit tests + CLI dry-run/help behavior

История похожих случаев:
- Источники проверены: `.memory-bank/code-rules.md`, `.memory-bank/qa-playbook.md`, `docs/change-ledger.md`, `docs/qa-implementation-log.md`, `docs/triz-usage-log.md`, `CODEX_MEMORY.md` не потребовался
- Найдены похожие случаи: в `docs/triz-usage-log.md` уже зафиксирован debt `remote PR/check automation зависит от GitHub token`; текущий баг подтверждает этот debt и сужает его до отсутствующего fallback

План Test-First:
- [x] Добавить падающий тест(ы), воспроизводящий баг
- [ ] Если невозможно, описать ограничение:

Шаги реализации:
- [ ] Реализовать системный фикс на общем seam с минимальным риском
- [ ] Не затрагивать non-goals
- [ ] Обновить документацию/конфиг только при необходимости

Затронутые зоны:
- [ ] bot
- [ ] api
- [ ] dashboard
- [ ] webapp
- [ ] legacy-webapp
- [ ] db
- [x] scripts
- [x] docs

Формат исправления:
- [x] Systemic fix
- [ ] Exception

Exception (если применимо):
- Причина:
- Риск:
- План снятия долга:

Матрица QA:
- [ ] Исходный сценарий бага
- [ ] Счастливый путь
- [ ] Граничный случай 1
- [ ] Граничный случай 2
- [ ] Проверка ближайших регрессионных зон
- [ ] Тот же класс проблемы с другой формой входных данных

Проверка UX/Safety правил (soft):
- [x] Краткое объяснение перед изменениями зафиксировано.
- [ ] Заглушки/placeholder-фрагменты в реализации отсутствуют.
- [x] Чувствительные данные не раскрыты.
- [x] Формат выдачи соблюден: `diff` по умолчанию, полный файл только по явному запросу.
- [x] Удаление пользовательских данных/функционала без явного запроса не выполнялось.

Выкатка / Откат:
- Стратегия выкатки: опубликовать tooling-fix через обычный `task:finish`, затем повторно запустить `task:finish` в зависшем task-worktree
- Триггер отката: regression в token resolution или неожиданный auth-failure при env token
- Шаги отката: revert publish-helper change и вернуть предыдущую auth policy

Подтверждение (опционально, если bugfix выполняется через planning mode):
- [x] Не требуется
- [ ] Ожидает подтверждения
- [ ] Подтверждено пользователем
Подтвердил: -
Подтверждено в: -

Лог выполнения:
- [x] Начато: 2026-04-04 21:23
- [ ] Завершено: <YYYY-MM-DD HH:MM>

Результаты QA:
Автоматические проверки:
- Команда:
  - Ожидалось:
  - Факт:

Ручные проверки:
- Проверка:
  - Ожидалось:
  - Факт:

Baseline exception ID:
- `none`

Temporary QA data cleanup:
- Требовалось: нет
- Что было создано: нет
- Что было удалено: нет
- Результат: n/a

Итог:
- в работе

Критерии готовности:
- [ ] Шаги воспроизведения больше не приводят к ошибке
- [ ] Релевантные тесты проходят
- [ ] Результаты QA зафиксированы
- [ ] Список изменённых файлов заполнен

Изменённые файлы:
- `plans/2026-04-04-fix-task-finish-auth.md`
