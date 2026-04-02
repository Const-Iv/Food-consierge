# TRIZ Usage Log

Общий журнал TRIZ для всех инструментов и агентов, работающих в этом репозитории.

TRIZ здесь ведётся вручную как shared artifact и не зависит от конкретного tool workflow.

## Entry Template

- Date:
- Task ID or task title:
- Why TRIZ was required:
- Contradiction:
- Principles or approach:
- What was resolved:
- Fallback or debt:

## Entries

- 2026-04-02
  - Task ID or task title: детерминированный `dish-first` pipeline для точного выбора блюд
  - Why TRIZ was required: нетривиальная feature-задача с изменением ingest, ранжирования, API-контракта, WebApp и inspector trace
  - Contradiction: нужно показывать гостю строго релевантные блюда под запрос вроде `веганский обед`, но при этом меню приходят шумные, классификация неполная, а выдача должна оставаться устойчивой, объяснимой и обратно совместимой по контрактам
  - Principles or approach: перенести классификацию блюда в ingest-слой через `signals`, нормализовать запрос в строгий `QueryIntent`, строить поиск от блюд к заведениям, расширять радиус поиска стадийно вместо semantic fallback, а публичные поля добавлять только аддитивно
  - What was resolved: primary selection теперь строится из exact matched dishes, food-first запросы перестали вытягивать drink-only карточки, `search_stage` и причины матча проходят сквозь API/UI/inspector
  - Fallback or debt: словари и rule-based классификация остаются эвристическими и потребуют расширения по мере появления новых меню и редких dietary/course кейсов
