# QA baseline debt register

Этот файл — единый реестр временных QA-исключений и baseline-долга для `Food-consierge`.

Любое новое исключение должно быть добавлено сюда в рамках той же задачи.

## Active debt items

| ID | Failure Class | Fingerprint | Match Pattern | Area | Scope | Why temporary | Owner | Remove by | Recommended action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| - | - | - | - | - | - | На 2026-04-02 активных baseline-исключений не зарегистрировано | - | - | Добавить запись при появлении первого временного долга |

## Update policy

1. Добавляйте новую запись до merge/завершения задачи.
2. Для каждой записи обязательны `Failure Class`, `Fingerprint`, `Match Pattern`, `Owner`, `Remove by`, `Recommended action`.
3. `Fingerprint` должен быть стабильным и пригодным для машинной классификации.
4. Удаление исключения должно сопровождаться удалением строки из этого файла.
