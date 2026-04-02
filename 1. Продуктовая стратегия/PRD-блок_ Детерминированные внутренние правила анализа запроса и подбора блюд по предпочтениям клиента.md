# **PRD-блок: Детерминированные внутренние правила анализа запроса и подбора блюд по предпочтениям клиента**

## **1\. Назначение**

Этот блок фиксирует, как Food Concierge должен анализировать пожелания клиента и подбирать заведения и блюда так, чтобы система была **максимально предсказуемой, управляемой и дешевой в эксплуатации**. Базовый продуктовый контур уже задан как decision-first: не каталог и не чат, а быстрый ответ “куда пойти и что взять сейчас” с 3 карточками, 2 готовыми наборами, risk/confidence и одним CTA. Этот блок уточняет: **ядро этой логики должно быть детерминированным**, а AI — только вспомогательным верхним слоем.

---

## **2\. Главный инженерный принцип**

Система строится по правилу:

**чем меньше AI в критическом контуре, тем выше**

* безопасность;  
* предсказуемость;  
* надежность;  
* стабильность;  
* скорость;  
* дешевизна.

Следствие:

* все, что можно решить правилами, кодом, конфигами и событиями, должно решаться ими;  
* AI используется только там, где без вероятностного слоя реально хуже;  
* критичный runtime не должен зависеть от “того, как сегодня ответила модель”. Это полностью согласуется с уже зафиксированной архитектурой, где hard filters, ranking, composition, confidence thresholds и fallback должны быть отдельными управляемыми слоями, а не одной “умной функцией”.

---

## **3\. Иерархия ответственности**

### **3.1 Hooks / Event handlers — уровень обязательного срабатывания**

Все, что должно происходить каждый раз, закрепляется за событием, а не за промптом и не за ручной логикой.

Через события обязаны запускаться:

* логирование recommendation request;  
* фиксация response shown;  
* фиксация CTA click / phone click;  
* создание incident при safety complaint;  
* пересчет affinity после confirmed visit / feedback;  
* перевод stale menu в review / suppress flow;  
* обновление confidence snapshot после menu update.

### **3.2 Скрипты / сервисы / rules engine — уровень жесткой логики**

Все точные вычисления и допуски выполняются кодом:

* ETA / distance;  
* open-now;  
* budget fit;  
* hard allergen checks;  
* hard restriction checks;  
* venue thresholds;  
* dish thresholds;  
* composition quotas;  
* diversity penalty;  
* total price / macros aggregation;  
* fallback selection.

### **3.3 Skills / workflow-модули — уровень стандартизации**

Повторяемые процессы оформляются как стандартные pipeline-модули:

* query interpretation;  
* profile structuring;  
* menu ingestion;  
* dish validation;  
* recommendation inspection;  
* incident triage;  
* feedback interpretation.  
  Они должны быть короткими, тестируемыми и вызываться как часть системы, а не как длинный ручной промпт.

### **3.4 Global instructions / config — уровень конституции**

В глобальных правилах остаются только:

* product principles;  
* safety rules;  
* scoring boundaries;  
* style rules для explanations;  
* правила версионирования и тестирования.

### **3.5 AI prompts — уровень намерений, а не фундамента**

AI может использоваться только после того, как все более надежные уровни уже сделали свою часть. Prompt не должен нести критичную бизнес-ответственность.

---

## **4\. Продуктовая цель правила**

Система должна за минимальное число шагов перевести вход пользователя:

“Хочу быстро и без молочки рядом с работой”

в структурированный decision package:

* 3 валидные карточки;  
* до 2 familiar \+ минимум 1 new, если качество позволяет;  
* 2 валидных menu options на карточку;  
* краткое объяснение по текущему контексту;  
* risk;  
* confidence;  
* 1 CTA и телефон.

---

## **5\. Что система должна понимать о пользователе**

Для подбора еды система работает не с “общим текстом”, а с жестко нормализованными типами сигналов.

### **5.1 Обязательные типы сигналов**

* геолокация / район / сохраненная точка;  
* time budget;  
* budget limit;  
* service mode;  
* occasion;  
* party size;  
* hard allergens;  
* hard excluded ingredients;  
* soft exclusions;  
* nutrition goal;  
* taste preferences;  
* familiar history.

### **5.2 Иерархия сигналов**

Порядок приоритета:

1. hard restrictions;  
2. текущий контекст здесь и сейчас;  
3. budget / time / service mode;  
4. safety and confidence;  
5. личная история;  
6. вкусовые предпочтения;  
7. novelty / exploration.

Это важно: familiar place не может попасть в топ только потому, что пользователь там часто ел, если оно не проходит текущий запрос.

---

## **6\. Что AI делать не должен**

AI запрещено:

* решать, можно ли блюдо при hard allergen;  
* финально определять safe / unsafe;  
* считать score и thresholds;  
* считать бюджетную совместимость;  
* считать время и расстояние;  
* определять, проходит ли место hard filters;  
* решать, можно ли показывать карточку в safe mode;  
* заменять ranking/composer одной генерацией.

---

## **7\. Где AI все-таки допустим**

AI разрешен только в 4 типах задач.

### **7.1 Parsing свободного текста**

Когда пользователь пишет в свободной форме, AI может перевести это в structured fields:

* “без молочки”;  
* “быстро”;  
* “рядом с офисом”;  
* “для встречи”;  
* “с детьми”.  
  Но результат обязан пройти schema validation и не может сам по себе менять hard rules. Это соответствует flow со свободным запросом и подтверждением распознанного профиля.

### **7.2 Menu normalization**

AI может разбирать сырое меню, нормализовать ингредиенты, выделять вероятные allergen signals и классифицировать блюда. Но итог хранится как структурированные данные с confidence и risk flags, review queue и manual override.

### **7.3 Explainability**

AI может помочь коротко сформулировать:

* почему место подошло;  
* что уточнить;  
* как корректно описать риск.  
  Но explanation должен строиться на уже посчитанных фактах, а не на фантазии модели.

### **7.4 Feedback interpretation**

AI может классифицировать свободный текст feedback в incident tags или learning hints, но не должен обходить incident flow и ops review.

---

## **8\. Основной runtime без зависимости от AI**

## **8.1 Step 1 — захват входного контекста**

Система сначала пытается собрать запрос **без AI** из:

* выбранных chips;  
* полей clarifier;  
* сохраненного профиля;  
* геолокации;  
* времени;  
* текущего режима.  
  AI вызывается только если пользователь дал свободный текст и rule-based parser не смог получить достаточно контекста. Это согласуется с Home → Clarifier → Results и с требованием не делать сложный “умный чат” главным UX.

## **8.2 Step 2 — deterministic query normalization**

Запрос переводится в строгий request snapshot:

* `time_budget_min`  
* `budget_limit_rub`  
* `occasion_type`  
* `service_mode`  
* `today_constraints`  
* `goal_type`  
* `party_size`  
* `location`  
  Если поля неизвестны — ставится `null`, а не догадка.

## **8.3 Step 3 — candidate retrieval**

Venue Catalog возвращает nearby/open/format-compatible venues. Это всегда детерминированный сервисный вызов.

## **8.4 Step 4 — hard filtering по заведениям**

Заведение исключается, если:

* закрыто;  
* слишком далеко;  
* не поддерживает нужный формат;  
* нет меню;  
* нет CTA/phone по product standard;  
* не проходит confidence threshold;  
* не может собрать 2 валидных набора.

## **8.5 Step 5 — hard filtering по блюдам**

Блюдо исключается, если:

* содержит hard allergen;  
* конфликтует с hard restriction;  
* имеет слишком низкий confidence;  
* делает невозможным сбор валидного набора по цене/контексту.

## **8.6 Step 6 — scoring заведений**

Recommendation Service считает `VenueScore`, `FamiliarScore`, `ExplorationScore` по формуле и фиксированным весам/конфигам. Это rule-based scoring, а не AI-вызов.

## **8.7 Step 7 — deterministic composition**

Composer собирает 3 карточки:

* максимум 2 familiar;  
* минимум 1 new, если есть качественный new;  
* diversity penalty обязателен;  
* качество важнее квоты.

## **8.8 Step 8 — deterministic menu option generation**

На каждое место система обязана собрать **ровно 2 валидных набора**.  
Сборка набора идет по правилам:

* allowed dish pool;  
* допустимые типы комбинаций;  
* score набора;  
* различимость двух опций по роли.  
  Если два набора не собраны — место исключается.

## **8.9 Step 9 — explanation layer**

Только после этого система добавляет:

* fit explanation short;  
* 2–4 bullets;  
* risk note;  
* confidence phrasing.  
  Этот слой может быть template-based по умолчанию и AI-assisted только как дополнительный режим.

---

## **9\. Правила анализа пожеланий клиента**

## **9.1 Rule-first, AI-second**

Парсинг пожеланий идет в 3 уровня:

### **Уровень A — explicit structured input**

Если пользователь выбрал chips / кнопки / профиль, используется только это.

### **Уровень B — rule-based parser**

Если есть текст, сначала запускаются:

* словари ограничений;  
* словари целей;  
* словари сценариев;  
* правила по бюджету;  
* правила по времени;  
* правила по “с детьми”, “для встречи”, “без молочки” и т.д.

### **Уровень C — AI fallback parser**

Только если A+B не дали достаточной полноты, запускается AI-parser, который возвращает строгое schema output.

### **Жесткое правило**

AI-parser не имеет права:

* апгрейдить soft restriction в hard;  
* выдумывать бюджет;  
* выдумывать location;  
* приписывать аллергию, если пользователь писал только про нелюбовь.

---

## **10\. Правила подбора блюд**

## **10.1 Блюдо — не рекомендация, пока не прошло rule engine**

Даже если блюдо “похоже подходит”, оно не может попасть в recommendation, пока не прошло:

* hard restriction validation;  
* confidence threshold;  
* budget compatibility;  
* menu option feasibility.

## **10.2 Hard и soft ограничения разделяются всегда**

Примеры:

* “аллергия на молоко” → hard;  
* “без молочки” → чаще soft или diet preference;  
* “не люблю острое” → taste preference;  
* “хочу полегче” → current goal.

## **10.3 Safety mode усиливает пороги, а не меняет архитектуру**

При safe mode:

* повышаются confidence thresholds;  
* снижается допуск на спорные блюда;  
* risk penalties сильнее;  
* degraded fallback строже.  
  Но логика остается rule-based.

## **10.4 Unknown \> fake certainty**

Если ингредиенты или соусы неясны:

* блюдо либо получает penalty,  
* либо исключается,  
* либо попадает только с усиленным risk note.  
  Система не имеет права симулировать знание.

---

## **11\. Правила объяснимости**

Объяснение карточки должно быть коротким, конкретным и строиться по шаблону:

1. **главная причина попадания;**  
2. **2–4 конкретных факта;**  
3. **краткая заметка о риске;**  
4. **уровень уверенности.**

Разрешено:

* “7 минут пешком”  
* “можно уложиться в 35 минут”  
* “есть 4 блюда без молочки”  
* “соусы лучше уточнить”

Запрещено:

* “идеально подходит”  
* “точно безопасно”  
* “лучшее место”  
* “вам точно понравится”

---

## **12\. Event-driven правила**

Следующие события обязательны:

* `recommendation_request_created`  
* `candidate_generated`  
* `candidate_filtered_out`  
* `candidate_scored`  
* `response_composed`  
* `response_shown`  
* `venue_card_opened`  
* `menu_option_expanded`  
* `primary_cta_clicked`  
* `phone_clicked`  
* `visit_confirmed`  
* `meal_feedback_submitted`

Следующие реакции системы обязательны:

* после `menu.updated` → confidence recompute \+ stale diff review;  
* после `meal_feedback_submitted` с safety signal → incident create;  
* после `visit.confirmed` → affinity recompute;  
* после `wrong_allergen_signal` → suppress / re-review queue;  
* после `broken_cta` → action link validation incident.

---

## **13\. Требования к данным**

Система обязана хранить отдельно:

* пользовательские предпочтения;  
* ограничения;  
* заведения;  
* меню;  
* блюда;  
* request snapshot;  
* response snapshot;  
* candidate traces;  
* menu options;  
* feedback;  
* confidence snapshots.

### **Жесткое правило**

Нельзя смешивать в одном поле:

* факт;  
* модельную оценку;  
* предположение;  
* риск.

---

## **14\. Правила деградации**

Если AI-нормализация недоступна, система не должна падать.

### **Должны работать fallback-режимы:**

* запрос обрабатывается только по chips / profile / clarifier;  
* explanations строятся template-based;  
* новые слабые блюда не добавляются;  
* карточек может быть 2 вместо 3, если это честнее;  
* confidence понижается там, где меньше данных.

---

## **15\. Метрики качества системы**

Система оценивается не по “умности текста”, а по качеству решения:

* Successful Meal Decisions per Active User;  
* Qualified Recommendation Acceptance Rate;  
* venue selection rate;  
* menu option selection rate;  
* positive fit rate;  
* repeat usage;  
* low-confidence exposure;  
* safety complaint rate;  
* degraded response rate;  
* broken CTA rate.

### **Дополнительные метрики именно для минимизации AI**

* share of requests solved without AI parser;  
* AI fallback invocation rate;  
* schema validation failure rate;  
* manual override rate;  
* prompt-induced incident rate;  
* explanation template usage vs AI usage;  
* deterministic path success rate.

---

## **16\. Acceptance criteria**

### **AC-1**

Запрос пользователя должен обрабатываться без AI, если достаточно structured input и rule-based parsing.

### **AC-2**

Ни один AI-модуль не может принимать финальное решение по hard safety.

### **AC-3**

Все hard filters должны жить в коде и быть тестируемыми.

### **AC-4**

VenueScore, FamiliarScore, ExplorationScore и composer logic должны быть rule-based и versioned.

### **AC-5**

Каждая финальная карточка обязана содержать:

* relation label;  
* ETA;  
* avg check;  
* short why it fits;  
* 2 menu options;  
* risk;  
* confidence;  
* 1 CTA;  
* phone.

### **AC-6**

Если 2 валидных menu options не собраны, место не попадает в ответ.

### **AC-7**

Safety complaint должен автоматически создавать incident и запускать review.

### **AC-8**

Система должна иметь рабочий режим деградации при недоступности AI-помощников.

### **AC-9**

Все critical outputs должны быть traceable по версии правил, scoring и parser chain.

---

## **17\. Жестко рекомендуемая MVP-версия**

Для MVP фиксировать так:

* decision-first UX;  
* 3 карточки по умолчанию;  
* до 2 familiar \+ минимум 1 new, если quality позволяет;  
* 2 menu options mandatory;  
* 1 CTA mandatory;  
* prompting только как fallback для свободного текста;  
* AI вне critical scoring path;  
* AI вне hard safety path;  
* template-first explanations, AI-assisted only optionally;  
* event-driven incident and review loop mandatory;  
* config-driven thresholds and feature flags mandatory.

---

## **18\. Короткая формулировка**

Система анализа пожеланий клиента и подбора блюд в Food Concierge должна быть построена по принципу **deterministic-first**: все критичные ограничения, расчеты, фильтры, scoring, composition и fallback работают на правилах, сервисах, событиях и конфигурациях. AI допускается только как вспомогательный слой для parsing, normalization, explanation и interpretation — и никогда не должен быть единственной опорой для safety, релевантности и финального продуктового решения.

Могу сразу сделать вторую версию этого же блока в более формальном стиле CPO/CTO-документа: `Functional Requirements / Non-Functional Requirements / Open Questions / Implementation Notes`.

