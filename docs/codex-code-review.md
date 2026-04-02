# Codex Code Review: настройка для этого репозитория

## Где включить

1. Откройте [chatgpt.com/codex](https://chatgpt.com/codex).
2. Подключите GitHub-аккаунт.
3. Включите `Code review`.
4. Выберите режим:
   - все PR;
   - только ваши PR;
   - вручную через `@codex review this`.

Рекомендованный стартовый режим для этого репозитория: `только ваши PR` или `вручную`.

## Что считается high-priority issue

Source of truth: `AGENTS.md` и `.memory-bank/qa-playbook.md`.

Codex должен считать high-priority только такие находки:

- регрессии пользовательского поведения в bot, API, dashboard или main WebApp;
- нарушение API-контрактов между FastAPI и фронтенд/бот-клиентами;
- риск потери, порчи или несовместимой миграции SQLite-данных;
- security-ошибки в секретах, прокси-доступе к Claude, admin/auth и deploy-конфигах;
- поломка moderation/safety/guardrails-потоков;
- flaky или ложные QA-результаты, которые делают проверку недостоверной.

Не считать high-priority:

- stylistic/nit замечания;
- naming/formatting/comment-only предложения;
- необязательные refactor-идеи без прямого влияния на корректность, надежность или безопасность.

Если high-priority issues не найдены, предпочитать короткое резюме без шума.

## Как это связано с текущим QA

Codex review дополняет, а не заменяет обязательные проверки:

- `cd food-concierge && pytest`
- `cd food-concierge/webapp && npm run lint && npm run build`
- `cd webapp && npm run lint && npm run build` только если тронут legacy prototype

Для UI/API изменений review не заменяет ручной runtime smoke.
