# Удалить утекшие секреты и защитить GitHub

Тип задачи: высокорисковый security bugfix  
Дата: 2026-07-13

## Цель

Удалить Firecrawl API key и Stitch API key из текущего `main` и всей доступной Git-истории `Const-Iv/Food-consierge`, перевести скрипты на локальную переменную окружения и включить доступную защиту GitHub от повторной публикации секретов.

## Контекст и воспроизведение

Полный удалённый аудит обнаружил:

- один Firecrawl API key в tracked-документе;
- один и тот же Stitch API key в трёх tracked-скриптах;
- все четыре вхождения присутствуют в текущей default-ветке и истории.

Значения секретов не фиксируются в плане, логах, тестах или отчётах.

## Root cause triage

- Defect class: реальные credentials были использованы как tracked-примеры и hardcoded runtime defaults.
- Broken invariant: секреты должны поступать только из локального окружения или secret storage и никогда не попадать в Git.
- Shared seam: загрузка обязательной переменной окружения для генераторных скриптов и GitHub pre-receive/CI secret scanning.
- Systemic fix: общий `requireEnv`, regression-тест, удаление tracked-значений, переписывание истории и включение доступных GitHub security features.
- Источники истории: все refs удалённого репозитория; аналогичные реальные секреты вне четырёх подтверждённых мест не обнаружены.

## Impact analysis / blast radius

- Затронутые потребители: три ручных Stitch-генератора, один исторический parser-backend plan, GitHub refs и настройки безопасности репозитория.
- Возможная регрессия: генератор без `STITCH_API_KEY` должен завершаться с понятной ошибкой; с локально заданным значением — продолжать запуск.
- История: commit SHA изменятся; старые клоны нельзя обновлять обычным merge/rebase.
- Вне scope: ротация/отзыв ключей, изменение продуктового runtime и использование найденных credentials для внешней проверки.

## Ожидаемый результат

- В tracked-файлах нет реальных Firecrawl/Stitch credentials.
- Stitch-скрипты требуют `STITCH_API_KEY` из локального окружения.
- Полная переписанная история не содержит двух обнаруженных значений.
- Все writable remote branches/tags обновлены очищенной историей.
- GitHub Secret Scanning и Push Protection включены, если тариф и API репозитория это разрешают; иначе зафиксирован точный blocker и включён CI fallback.

## Критерии приёмки

- [ ] Тест `requireEnv` проходит для present, missing и whitespace-only значений.
- [ ] Все три Stitch-скрипта проходят синтаксическую проверку.
- [ ] Поиск обоих исходных значений в текущем дереве даёт 0 совпадений.
- [ ] Gitleaks по текущему дереву и переписанной истории даёт 0 реальных findings.
- [ ] Force-push завершён, свежий удалённый клон повторно проверен.
- [ ] GitHub security settings прочитаны после записи.
- [ ] Временный replacement-файл уничтожен.

## Проверка

- `node --test scripts/require_env.test.mjs`
- `node --check scripts/gen_landing.mjs`
- `node --check scripts/gen_screen.mjs`
- `node --check scripts/gen_webapp_screens.mjs`
- `git grep` по fingerprint исходных значений без их печати
- Gitleaks current/history scan с `--redact=100`
- fresh-clone read-back и GitHub API read-back

## Подтверждение

- [x] Подтверждено пользователем запросом «сделай 2–4 пункты».

