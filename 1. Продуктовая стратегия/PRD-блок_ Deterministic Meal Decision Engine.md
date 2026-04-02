# **PRD-блок: Deterministic Meal Decision Engine**

## **Functional Requirements / Non-Functional Requirements / Open Questions / Implementation Notes**

---

## **1\. Objective**

Система должна анализировать запрос клиента и подбирать заведения и блюда так, чтобы:

* решение было **предсказуемым**;  
* критичные части были **детерминированными**;  
* AI использовался **только там, где без него реально хуже**;  
* качество рекомендаций не зависело от “удачного ответа модели”;  
* продукт сохранял decision-first UX: 3 карточки, 2 готовых набора на карточку, risk/confidence, 1 CTA.

---

## **2\. Product Principle**

### **2.1 Core principle**

**Deterministic-first, AI-second.**

### **2.2 Engineering principle**

Ответственность должна спускаться вниз по стеку:

1. event hooks / event handlers  
2. deterministic services / rules / scripts  
3. reusable workflows / skills  
4. global instructions / config  
5. AI prompts

### **2.3 Product consequence**

AI не является ядром recommendation engine.  
AI — это вспомогательный слой для:

* parsing,  
* normalization,  
* explanation,  
* feedback interpretation.

Все критичные решения по:

* safety,  
* hard filters,  
* thresholds,  
* ranking,  
* composition,  
* fallback

должны приниматься кодом и конфигами. Это согласуется с уже зафиксированными service boundaries, ranking/composer logic и response contract.

---

# **3\. Functional Requirements**

## **FR-1. Request intake**

Система должна принимать запрос пользователя из двух типов источников:

### **FR-1.1 Structured input**

* quick chips;  
* clarifier fields;  
* saved profile;  
* saved locations;  
* current geo;  
* current time.

### **FR-1.2 Free-form input**

Текстовый запрос пользователя:

* “хочу быстро и без молочки”;  
* “нужен спокойный обед рядом с офисом”;  
* “хочу место для встречи”.

### **FR-1.3 Parsing priority**

Приоритет разбора:

1. structured input;  
2. rule-based parser;  
3. AI parser fallback.

### **FR-1.4 Output contract**

На выходе request intake должен формироваться `RecommendationRequest snapshot` с полями:

* location;  
* time\_budget\_min;  
* budget\_limit\_rub;  
* occasion\_type;  
* service\_mode;  
* goal\_type;  
* party\_size;  
* today\_constraints;  
* query\_text;  
* context\_snapshot.

---

## **FR-2. Rule-based interpretation of user intent**

Система должна иметь детерминированный слой интерпретации пользовательского намерения.

### **FR-2.1 Rule dictionaries**

Должны существовать словари и правила для:

* ограничений;  
* аллергенов;  
* бюджетных паттернов;  
* временных ограничений;  
* service mode;  
* сценариев: быстро / встреча / спокойно / с детьми / safe option;  
* nutrition goals: легкий / сытный / белковый / low sugar.

### **FR-2.2 Mandatory behavior**

Если rule-based parser может извлечь сигнал надежно, AI не вызывается.

### **FR-2.3 Prohibited behavior**

Parser не может:

* превращать preference в medical restriction;  
* придумывать hard allergen;  
* придумывать budget/time/location.

---

## **FR-3. Profile handling**

Система должна использовать профиль пользователя как структурированный источник данных, а не как свободный текст.

### **FR-3.1 Profile layers**

Отдельно должны храниться:

* preference profile;  
* restriction profile;  
* favorites / affinity;  
* saved locations;  
* feedback-derived signals.

### **FR-3.2 Priority order**

Приоритет сигналов:

1. hard restrictions;  
2. today constraints;  
3. time/budget/service mode;  
4. safety / confidence;  
5. personal history;  
6. taste preferences;  
7. novelty preference.

### **FR-3.3 Guest mode**

Система должна полноценно работать без обязательной регистрации до first value.

---

## **FR-4. Candidate retrieval**

Система должна получать пул кандидатов детерминированно через catalog service.

### **FR-4.1 Candidate constraints**

В первичный пул попадают только заведения, совместимые по:

* гео;  
* open-now status;  
* service mode;  
* город / район / радиус;  
* базовому статусу активности.

### **FR-4.2 No AI dependency**

Candidate retrieval не должен зависеть от AI.

---

## **FR-5. Hard filtering**

Система должна иметь обязательный deterministic hard filter layer.

### **FR-5.1 Venue hard filters**

Заведение исключается, если:

* закрыто;  
* слишком далеко при time constraint;  
* не поддерживает нужный формат;  
* нет активного меню;  
* нет minimum data completeness;  
* нет CTA/phone по product standard;  
* не удается собрать 2 валидных menu options;  
* venue confidence ниже threshold.

### **FR-5.2 Dish hard filters**

Блюдо исключается, если:

* содержит hard allergen;  
* конфликтует с hard excluded ingredient;  
* conflict with restriction profile;  
* dish confidence ниже threshold;  
* dish делает невозможным валидный набор по цене/контексту.

### **FR-5.3 Safe mode**

При safe mode thresholds должны ужесточаться, а не заменяться AI-логикой.

---

## **FR-6. Ranking**

Система должна считать релевантность rule-based scoring логикой.

### **FR-6.1 Required scores**

Обязательные типы score:

* `VenueScore`  
* `FamiliarScore`  
* `ExplorationScore`

### **FR-6.2 VenueScore**

Должен считаться из нормализованных компонент:

* distance;  
* budget fit;  
* context fit;  
* menu coverage;  
* restriction safety;  
* preference match;  
* reliability;  
* service fit;  
* personal affinity.

### **FR-6.3 Familiar vs new**

Familiar и new должны считаться отдельно от общей релевантности.

### **FR-6.4 No AI scoring**

Ни один score не должен вычисляться LLM.

---

## **FR-7. Composition**

Система должна собирать выдачу через отдельный composer layer.

### **FR-7.1 Default composition**

По умолчанию:

* 3 карточки;  
* максимум 2 familiar;  
* минимум 1 new, если quality позволяет.

### **FR-7.2 Quality over quota**

Если квоту нельзя соблюсти без мусора, composer обязан предпочесть качество.

### **FR-7.3 Diversity**

Composer обязан применять diversity constraints:

* cuisine diversity;  
* price band diversity;  
* service mode diversity;  
* explanation pattern diversity.

---

## **FR-8. Menu option generation**

Каждое место в финальном ответе должно содержать 2 валидных menu options.

### **FR-8.1 Mandatory requirements**

Каждый набор должен:

* соответствовать ограничениям;  
* соответствовать текущему контексту;  
* иметь итоговую цену;  
* быть достаточно различимым от второго набора.

### **FR-8.2 Allowed contrast pairs**

Рекомендуемые пары:

* lighter / more filling;  
* cheapest / better overall;  
* safest / tastiest;  
* fastest / meeting-friendly.

### **FR-8.3 Exclusion rule**

Если 2 валидных набора не собраны, заведение не попадает в ответ.

---

## **FR-9. Response formatting**

Финальный response должен соответствовать фиксированному UI contract.

### **FR-9.1 Mandatory card fields**

Каждая карточка обязана содержать:

* venue\_name;  
* relationship\_type;  
* relationship\_label;  
* eta\_minutes;  
* avg\_check\_rub;  
* fit\_explanation\_short;  
* fit\_explanation\_bullets;  
* 2 menu options;  
* risk\_note;  
* confidence\_level;  
* primary\_cta;  
* phone\_number.

### **FR-9.2 Explanation style**

Объяснение должно быть:

* коротким;  
* конкретным;  
* основанным на фактах;  
* привязанным к текущему запросу.

### **FR-9.3 Forbidden language**

Нельзя использовать:

* “идеально подходит”;  
* “точно безопасно”;  
* “лучшее место”;  
* “вам точно понравится”.

---

## **FR-10. Confidence and risk**

Система должна показывать uncertainty честно.

### **FR-10.1 Confidence levels**

Обязательны:

* high;  
* medium;  
* low.

### **FR-10.2 Risk notes**

При любой неопределенности карточка обязана содержать краткий risk note.

### **FR-10.3 No fake certainty**

Unknown должен понижать confidence и усиливать risk, а не маскироваться текстом.

---

## **FR-11. Event-driven execution**

Все критичные post-actions должны запускаться по событиям.

### **FR-11.1 Mandatory events**

* recommendation\_request\_created  
* candidate\_generated  
* candidate\_filtered\_out  
* candidate\_scored  
* response\_composed  
* response\_shown  
* venue\_card\_opened  
* menu\_option\_expanded  
* primary\_cta\_clicked  
* phone\_clicked  
* visit\_confirmed  
* meal\_feedback\_submitted

### **FR-11.2 Mandatory event reactions**

* menu.updated → confidence recompute / review queue;  
* meal\_feedback\_submitted with safety signal → incident creation;  
* visit.confirmed → affinity recompute;  
* broken\_cta → action-link incident;  
* menu\_outdated → stale review flow.

---

## **FR-12. Admin and ops control**

Система должна быть управляемой без прямого доступа в БД.

### **FR-12.1 Mandatory admin capabilities**

* venue edit;  
* menu versioning;  
* dish review;  
* confidence/risk review;  
* recommendation inspector;  
* feedback & incidents queue;  
* config flags;  
* audit log.

### **FR-12.2 Prompt-related controls**

Если AI используется в parsing/enrichment, админка должна показывать:

* parser version;  
* source type;  
* confidence;  
* risk flags;  
* manual override state;  
* suppression state.

---

## **FR-13. AI usage policy**

AI допустим только в ограниченных подсистемах.

### **FR-13.1 Allowed AI use cases**

* free-form query parsing;  
* free-form profile structuring;  
* raw menu parsing / normalization;  
* ingredient extraction;  
* explanation assist;  
* feedback text interpretation.

### **FR-13.2 Forbidden AI use cases**

* final safety approval;  
* hard restriction validation;  
* score computation;  
* final card admission;  
* budget/time calculations;  
* core fallback logic.

### **FR-13.3 Invocation policy**

AI вызывается только:

* после structured/rule-based attempt;  
* с schema-constrained output;  
* с confidence/ambiguity markers;  
* вне критичного performance path, если это не lightweight parsing.

---

# **4\. Non-Functional Requirements**

## **NFR-1. Predictability**

Одинаковый вход должен приводить к воспроизводимому output при одной версии:

* profile snapshot;  
* ranking profile;  
* composer profile;  
* menu version;  
* thresholds config.

## **NFR-2. Determinism**

Hard filters, thresholds, scoring, composition и menu-option admission должны быть deterministic и unit-testable.

## **NFR-3. Reliability**

Система должна сохранять работоспособность при частичной деградации AI-помощников:

* запрос обрабатывается по rules/profile/clarifier;  
* explanation строится шаблонами;  
* response может быть короче, но не мусорнее.

## **NFR-4. Performance**

Runtime recommendation flow должен укладываться в зафиксированный latency budget. Тяжелые LLM-вызовы не допускаются в основном sync path.

## **NFR-5. Cost efficiency**

AI usage должен быть минимизирован:

* prompt only where needed;  
* parsing/enrichment preferably async;  
* explanations template-first by default.

## **NFR-6. Observability**

Каждый recommendation request должен быть traceable end-to-end:

* request snapshot;  
* candidates;  
* scores;  
* final response;  
* feedback / outcome.

## **NFR-7. Safety**

Критичные restriction-related ошибки должны попадать в incident flow с near-zero tolerance.

## **NFR-8. Data governance**

Факты, inferred fields, risk flags и confidence snapshots должны храниться раздельно.

## **NFR-9. Versioning**

Должны версионироваться:

* parser logic;  
* profile version;  
* menu version;  
* ranking version;  
* composer version;  
* response version;  
* config thresholds.

---

# **5\. Acceptance Criteria**

## **AC-1**

Система должна уметь обработать типовой запрос без AI, если хватает structured signals и rule-based parsing.

## **AC-2**

Ни один AI-модуль не может принимать final hard-safety decision.

## **AC-3**

Все hard filters должны быть формализованы и покрыты тестами.

## **AC-4**

Ranking и composition должны быть rule-based и config-driven.

## **AC-5**

Каждая финальная карточка должна иметь 2 валидных menu options, risk, confidence, CTA и phone.

## **AC-6**

Safety-negative feedback обязан создавать incident.

## **AC-7**

Система должна иметь fallback mode при недоступности AI parser / explanation assist.

## **AC-8**

Каждый response должен быть воспроизводим по snapshots и versions.

## **AC-9**

Admin panel должна позволять review, override, suppress и incident triage без участия инженеров.

---

# **6\. Implementation Notes**

## **6.1 Recommended architecture**

Практически это означает такой порядок реализации:

1. request schema;  
2. rule dictionaries and parser;  
3. deterministic hard filters;  
4. scoring engine;  
5. composer;  
6. menu option builder;  
7. template explanation layer;  
8. AI fallback parsers;  
9. admin review tools.  
   Это соответствует общему delivery principle: сначала utility и управляемость, потом learning и усложнение.

## **6.2 Explanation strategy**

Рекомендуем:

* template-first;  
* AI-assisted only behind flag;  
* no free-form narrative in core MVP.

## **6.3 AI containment**

Если AI применяется:

* только typed JSON output;  
* mandatory schema validation;  
* no direct UI rendering without post-processing;  
* no direct impact on hard filters.

## **6.4 Ops-first launch**

Перед пилотом важно сначала стабилизировать:

* top venues;  
* active menus;  
* CTA validity;  
* confidence coverage;  
* incident flow.