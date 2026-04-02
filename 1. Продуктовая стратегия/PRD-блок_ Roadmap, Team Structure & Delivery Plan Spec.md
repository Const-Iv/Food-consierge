# **PRD-блок: Roadmap, Team Structure & Delivery Plan Spec**

Этот блок опирается на базовую продуктовую рамку Food Concierge: decision engine для сценария “где поесть сейчас”, iOS-first, один город, один ключевой use case, ручная модерация качества данных на старте, confidence как обязательный слой, а не косметика.  

---

## **1\. Назначение**

Этот блок фиксирует:

* этапы разработки  
* состав команды  
* роли и зоны ответственности  
* приоритеты по кварталам  
* MVP scope freeze  
* порядок реализации  
* критерии перехода между этапами

Цель: чтобы команда не строила “все сразу”, а двигалась от **utility → learning → trust infrastructure**.

---

# **2\. Главный принцип delivery**

## **Делать не “максимальный продукт”, а “максимально полезную следующую версию”**

Правильный порядок такой:

### **1\. Сначала**

Доказать, что продукт **помогает выбрать сейчас**

### **2\. Потом**

Доказать, что продукт **учится и становится лучше для конкретного пользователя**

### **3\. Потом**

Строить **verified data / merchant / network effects**

Если перепрыгнуть сразу к сложной платформе, команда утонет в интеграциях, а не докажет ядро.

---

# **3\. Продуктовые стадии**

Ниже — рекомендуемая рамка на 12–18 месяцев.

## **Stage A — Discovery & Architecture Freeze**

Цель:

* зафиксировать продуктовый контур  
* заморозить MVP-границы  
* принять архитектурные решения

## **Stage B — MVP-1 Utility Build**

Цель:

* выпустить первую рабочую версию  
* дать пользователю 3 качественные карточки и 2 menu options

## **Stage C — Closed Pilot**

Цель:

* проверить полезность на реальных сценариях  
* стабилизировать данные и ранжирование

## **Stage D — MVP-2 Learning Build**

Цель:

* усилить персонализацию и повторное использование

## **Stage E — MVP-3 Verified City Build**

Цель:

* усилить trust-layer, top inventory quality и операционный контур

---

# **4\. Команда: минимальный рабочий состав**

## **4.1. Команда для MVP-1**

Минимально нужна такая core team:

### **Product Lead / Founder**

Отвечает за:

* JTBD  
* scope  
* приоритеты  
* компромиссы  
* launch decisions

### **Tech Lead / Architect**

Отвечает за:

* архитектуру  
* сервисные границы  
* runtime flow  
* качество backend-решений  
* технические trade-offs

### **iOS Engineer**

Отвечает за:

* клиентское приложение  
* Home / Clarifier / Results / Details / Feedback  
* клиентскую аналитику  
* UX-состояния

### **Backend Engineer 1**

Отвечает за:

* API  
* profile / request / response flow  
* orchestration  
* auth / sessions / persistence

### **Backend Engineer 2 / Data-lean Engineer**

Отвечает за:

* recommendation pipeline  
* scoring  
* composer  
* menu option generation  
* event schema / analytics plumbing

### **Data / ML Engineer**

Отвечает за:

* menu parsing pipeline  
* normalization  
* confidence/risk logic  
* feature generation  
* offline evaluation

### **Product Designer**

Отвечает за:

* UX flow  
* карточки  
* onboarding  
* admin panel IA  
* states / microcopy

### **Content / Ops Lead**

Отвечает за:

* каталог  
* меню  
* quality review  
* incident handling  
* ручную модерацию top venues

### **QA / Product Ops**

Отвечает за:

* e2e тестирование  
* regression  
* scenario quality  
* pre-launch checks

---

## **4.2. Что можно совмещать на ранней стадии**

Если команда компактная:

* Product Lead \+ Ops Strategy  
* Tech Lead \+ Backend  
* Data/ML \+ Data infra  
* QA \+ Product Ops  
* Content Ops \+ Support/Moderator

## **Ниже этого резать уже опасно**

Особенно нельзя оставлять без отдельного owner:

* данные меню  
* quality review  
* recommendation debugging

---

# **5\. Команда по стадиям роста**

## **MVP-1**

8–9 человек

## **MVP-2**

9–12 человек

Добавляются:

* второй iOS/мобильный инженер или frontend web/admin engineer  
* analyst / data product analyst  
* второй ops/moderation owner

## **MVP-3**

12–16 человек

Добавляются:

* merchant/partner integration owner  
* ops manager  
* support analyst  
* growth / CRM owner  
* возможно Android engineer

---

# **6\. Роли и ownership**

## **Product Lead**

* roadmap  
* scope freeze  
* hypothesis prioritization  
* launch readiness  
* KPI ownership

## **Tech Lead**

* system design  
* API/service boundaries  
* performance/SLA  
* architecture debt control

## **iOS**

* client implementation  
* telemetry correctness  
* fallback UX  
* release readiness

## **Backend**

* public/internal APIs  
* persistence  
* request/response orchestration  
* recommendation runtime

## **Data/ML**

* parsing  
* enrichment  
* scoring formulas  
* quality metrics  
* offline ranking analysis

## **Design**

* UX system  
* information hierarchy  
* onboarding conversion  
* result card clarity

## **Ops/Content**

* venue intake  
* menu freshness  
* confidence/risk review  
* incident triage

## **QA/Product Ops**

* acceptance criteria verification  
* scenario tests  
* pilot readiness  
* regression suite

---

# **7\. Порядок реализации по слоям**

Это ключевая часть.

Нельзя строить в случайном порядке.

## **Layer 1 — Product contract**

Сначала фиксируются:

* ICP  
* JTBD  
* response contract  
* ranking/composer logic  
* data model  
* API boundaries

## **Layer 2 — Thin end-to-end slice**

Потом собирается первый сквозной путь:

* onboarding  
* request  
* candidate venues  
* 3 results  
* 2 menu options  
* CTA  
* feedback

Даже если данные пока полу-ручные.

## **Layer 3 — Data/ops support**

Затем:

* menu ingestion  
* admin panel  
* confidence/risk review  
* inspector  
* event logging

## **Layer 4 — Optimization**

И только потом:

* ranking tuning  
* learning  
* experiments  
* proactive flows

---

# **8\. Приоритеты по кварталам**

Ниже — рекомендуемый план на 4 квартала.

---

## **Q1 — Foundation & MVP Scope Freeze**

### **Цель квартала**

Зафиксировать продукт и собрать рабочий pre-MVP контур.

### **Главные результаты**

* frozen PRD baseline  
* frozen MVP scope  
* architecture baseline  
* UX prototype  
* data model approved  
* event schema approved  
* admin IA approved  
* top city / top districts selected

### **Что делаем**

#### **Product**

* финализируем concept 2.0  
* фиксируем MVP-1 use case  
* фиксируем response format  
* фиксируем KPI и guardrails

#### **Design**

* Home  
* Clarifier  
* Results  
* Venue Details  
* Feedback  
* basic Profile  
* admin panel wireframes

#### **Backend/Data**

* сущности БД  
* request/response model  
* candidate pipeline stub  
* scoring/composer skeleton  
* event pipeline skeleton

#### **Ops**

* определить фокусный город/районы  
* сформировать seed-каталог  
* описать SOP на intake / review / suppression

### **Deliverables Q1**

* clickable prototype  
* architecture doc  
* schema doc  
* delivery backlog  
* sprint plan for Q2  
* initial top-100 venue inventory shortlist

---

## **Q2 — MVP-1 Build**

### **Цель квартала**

Собрать работающий продукт utility-уровня.

### **Главные результаты**

* iOS app v1  
* core backend  
* recommendation flow  
* admin v1  
* event logging  
* ручной/полуавтоматический каталог

### **Что входит в build**

#### **Client**

* onboarding v1  
* home  
* quick clarifier  
* results screen  
* venue details  
* feedback flow  
* history lite

#### **Backend**

* public API  
* profile service  
* venue search  
* menu metadata retrieval  
* recommendation service  
* composer  
* action link resolution

#### **Data**

* menu ingest v1  
* parser v1  
* normalized dishes  
* confidence score v1  
* menu option generation v1

#### **Admin/Ops**

* venue catalog  
* menu manager  
* dish review  
* recommendation inspector  
* incident queue lite  
* config flags lite

### **Q2 non-goals**

* social graph  
* proactive notifications  
* merchant console  
* Android  
* delivery checkout  
* table booking engine  
* deep health integrations

### **Exit criteria Q2**

* end-to-end flow works  
* 3-card response works in happy path  
* 2 menu options per card supported  
* request traceability exists  
* admin can fix top data issues without DB access

---

## **Q3 — Closed Pilot & Hardening**

### **Цель квартала**

Не наращивать фичи, а доказать, что продукт реально полезен и управляем.

### **Главные результаты**

* closed pilot in 1 city  
* 50–300 users  
* quality dashboards  
* stabilized inventory  
* ranking tuning  
* operational playbooks

### **Что делаем**

#### **Product**

* daily quality review  
* analyze acceptance / fit / degraded responses  
* tune familiar/new balance  
* tune confidence thresholds  
* tighten onboarding friction

#### **Data**

* offline evaluation  
* score recalibration  
* menu freshness controls  
* exposure-based review queue

#### **Ops**

* top venues reviewed manually  
* stale menu handling  
* broken CTA handling  
* safety incident triage

#### **Tech**

* performance hardening  
* caching  
* fallback behavior  
* bugfixing  
* observability

### **Exit criteria Q3**

* 80%+ запросов дают 3 валидные карточки  
* 90%+ запросов дают минимум 2 валидные карточки  
* low-confidence exposure в целевой зоне  
* recommendation acceptance в рабочей зоне  
* нет системных P0/P1 по trust layer

---

## **Q4 — MVP-2 Learning Release**

### **Цель квартала**

Сделать продукт заметно умнее на повторном использовании.

### **Главные результаты**

* ✅ favorites
* ✅ stronger user affinity
* ✅ history improvements
* ✅ learning from outcomes
* ✅ progressive profiling
* ✅ safer personalization

### **Что делаем**

#### **Product**

* ✅ favorites flows — `/favorites`, кнопка ⭐ Save/Unsave, clear
* ✅ familiar/new controls — `/discovery` команда: more_new / balanced / more_familiar
* ✅ “показывать больше нового / привычного” — через A/B experiment `composition_balance`
* ✅ pattern-aware explanations — через experiment `explanation_style` + prompt injection
* ✅ first light proactive prompts — daily personalized notifications (favorites/affinity/generic)

#### **Data**

* ✅ user\_venue\_affinity — таблица + upsert + affinity\_score
* ✅ user\_dish\_affinity — таблица + upsert по фидбеку
* ✅ feedback-driven reweighting — learning pipeline: +0.2/−0.3 per feedback, clamped at −1.0, injected into ranking
* ✅ cohort metrics by scenario — `/metrics` с разбивкой по morning/lunch/dinner/night, WAU, latency

#### **Client**

* ✅ history screen v2 — `/history` с последними 10 запросами
* ✅ saved places — `/favorites` + save/unsave inline buttons
* ✅ richer feedback — granular negative reasons (price/taste/far/menu/restrictions), positive follow-up (visited/will go/saved)
* ✅ profile management improvements — `/profile` view, `/discovery` toggle, `/safemode` toggle, progressive profiling questions

#### **Ops**

* ✅ incident tagging by root cause — `/incident <tag> <desc>`, `/incidents`, `/close_incident <id>`
* better review queue prioritization

#### **Infra (добавлено)**

* ✅ RBAC — 3 роли (user/moderator/admin), `/stats`, `/setrole`, `/broadcast`
* ✅ A/B experiment framework — deterministic assignment, traffic gating, sticky variants
* ✅ Recommendation logging — request/response/candidates saved to DB

### **Exit criteria Q4**

* repeat usage растет  
* new-to-familiar conversion появляется  
* familiar logic помогает, а не просто увеличивает bias  
* feedback coverage выше baseline

---

# **9\. MVP scope freeze**

Это обязательный раздел.

Без него проект разъедется.

## **9.1. Что входит в MVP-1**

### **Обязательно**

* iOS-first  
* 1 город  
* 1 основной сценарий: “где поесть сейчас”  
* 3 карточки в ответе  
* до 2 familiar \+ минимум 1 new, если качество позволяет  
* 2 menu options на карточку  
* CTA \+ phone  
* risk \+ confidence  
* guest-first onboarding  
* feedback loop  
* admin panel v1  
* recommendation inspector  
* базовая event analytics

---

## **9.2. Что явно не входит в MVP-1**

### **Freeze out**

* полноценный social graph  
* семейные профили  
* friends recommendations  
* auto social notifications  
* delivery checkout  
* reservation engine  
* voice interface  
* generative weekly meal planning  
* advanced chat experience  
* Android  
* white-label  
* merchant portal  
* full B2B reporting  
* complex HealthKit logic

---

## **9.3. Что можно держать behind flag**

* safe mode  
* 4-я карточка в ответе  
* proactive feedback timing  
* expanded venue details  
* alternate composer strategies

---

# **10\. Порядок реализации в спринтах**

Ниже — практический порядок, не идеологический.

## **Sprint 0**

* repo / infra / environments  
* analytics conventions  
* coding standards  
* API contracts  
* design system primitives

## **Sprint 1**

* data model skeleton  
* user/profile entities  
* venue entities  
* basic client shell  
* onboarding stub

## **Sprint 2**

* venue candidate retrieval  
* request context handling  
* results skeleton  
* admin venue CRUD

## **Sprint 3**

* menu entities  
* dish normalization v1  
* menu ingest v1  
* basic composer output

## **Sprint 4**

* ranking logic v1  
* familiar/new logic v1  
* menu options v1  
* details screen

## **Sprint 5**

* confidence/risk v1  
* CTA resolution  
* feedback submission  
* event logging

## **Sprint 6**

* admin review queue  
* recommendation inspector  
* config flags  
* bug fixing

## **Sprint 7**

* polish  
* performance  
* QA hardening  
* pilot prep

---

# **11\. Delivery model**

## **Рекомендуемый ритм**

* 2-недельные спринты  
* weekly product-quality review  
* weekly tech-risk review  
* weekly ops/data review  
* demo в конце каждого спринта

## **Обязательные артефакты на каждый спринт**

* sprint goal  
* accepted scope  
* explicit non-goals  
* demoable output  
* quality notes  
* risks / blockers  
* instrumentation status

---

# **12\. Артефакты, которые должны появляться по ходу**

## **Product**

* updated PRD baseline  
* experiment log  
* launch checklist  
* decision log

## **Design**

* clickable prototype  
* UI spec  
* state library  
* copy guidelines

## **Tech**

* architecture decision records  
* API spec  
* schema migrations  
* observability dashboard

## **Ops**

* intake SOP  
* menu review SOP  
* incident triage SOP  
* suppression policy

---

# **13\. Quality gates между этапами**

## **Gate 1 — Design/Architecture Ready**

Переход к build только если:

* scope frozen  
* flows agreed  
* API/data model agreed  
* no critical ambiguity in runtime path

## **Gate 2 — MVP Build Complete**

Переход к pilot только если:

* end-to-end flow stable  
* instrumentation live  
* admin can operate without engineers  
* core runtime latency acceptable

## **Gate 3 — Pilot Quality Gate**

Переход к MVP-2 только если:

* product useful  
* degraded responses manageable  
* trust incidents controlled  
* ops loop functioning

---

# **14\. Основные риски delivery**

## **1\. Scope creep**

Самый вероятный риск.

### **Источники**

* “давайте сразу social”  
* “давайте сразу Android”  
* “давайте сразу delivery”  
* “давайте добавим чат”

### **Антидот**

MVP scope freeze \+ explicit non-goals.

---

## **2\. Data debt**

Если команда сосредоточится только на клиенте и ranking, а каталог/меню/ops запустит слабо, качество быстро рухнет.

### **Антидот**

Ops owner \+ review queue \+ top venues manual review.

---

## **3\. LLM overuse**

Соблазн засунуть LLM в критический runtime-путь.

### **Антидот**

LLM только в enrichment/parsing/explanation assist, не в hard rules.

---

## **4\. Weak instrumentation**

Продукт нельзя улучшать без нормального tracing.

### **Антидот**

Event schema и dashboards делаются не “потом”, а в MVP build.

---

## **5\. No owner for quality**

Если никто не владеет качеством меню и incident loop — проект сломается тихо.

### **Антидот**

Отдельный ops/content owner.

---

# **15\. Приоритеты по функциям**

## **Приоритет P0 — must build**

* recommendation response  
* ranking/composer  
* menu options  
* confidence/risk  
* onboarding  
* results UX  
* admin basics  
* analytics/events

## **Приоритет P1 — next**

* ✅ favorites — `/favorites`, save/unsave buttons (реализовано 2026-03-26)
* ✅ history — `/history` команда (реализовано 2026-03-26)
* ✅ affinity — user\_venue\_affinity + user\_dish\_affinity + feedback reweighting (реализовано 2026-03-26)
* ✅ better feedback — granular negative reasons + positive follow-up (реализовано 2026-03-26)
* ✅ scenario tuning — auto-detect 5 сценариев (lunch/dinner/meeting/family/budget) + weight adjustment (реализовано 2026-03-26)
* ✅ safe mode — `/safemode` toggle, confidence thresholds 0.65/0.75 (реализовано 2026-03-26)
* ✅ progressive profiling — periodic questions (spice/health/service) every 3rd rec (реализовано 2026-03-26)

## **Приоритет P2 — later**

* family mode
* friends/colleagues graph
* ✅ proactive suggestions — daily notifications из favorites/affinity (реализовано 2026-03-26)
* merchant tools
* verified menu program  
* B2B2C integrations

---

# **16\. Командные ритуалы**

## **Еженедельно**

### **Product review**

* что улучшает decision quality  
* где scope creep  
* какие гипотезы next

### **Quality review**

* degraded responses  
* low-confidence exposure  
* broken CTA  
* top bad fits

### **Ops review**

* stale menus  
* suppressed venues  
* open incidents  
* queue load

### **Tech review**

* latency  
* failures  
* logging gaps  
* architecture debt

---

# **17\. Кто за что отвечает в launch**

## **Product Lead**

Go / no-go recommendation

## **Tech Lead**

Technical readiness

## **Ops Lead**

Catalog and review readiness

## **Data/ML**

Ranking quality and confidence behavior

## **Design/Product**

UX readiness and fallback completeness

## **QA**

Regression and acceptance sign-off

---

# **18\. Рекомендуемый staffing по фазам**

## **До pilot**

* 1 Product Lead  
* 1 Tech Lead  
* 1 iOS  
* 2 Backend/Data engineers  
* 1 Designer  
* 1 Ops/Content  
* 1 QA/Product Ops

## **На pilot**

Добавить:

* 1 analyst or data-minded PM/analyst  
* 1 more ops/moderation capacity part-time/full-time

## **После pilot**

Добавить:

* second mobile/frontend  
* growth/CRM  
* merchant/integration owner

---

# **19\. Критерий хорошего delivery плана**

Хороший delivery plan — это когда команда в любой момент может ответить на 5 вопросов:

1. Что мы строим сейчас?  
2. Что мы сознательно не строим сейчас?  
3. Какой артефакт должен быть готов в конце этапа?  
4. Какая метрика или quality gate докажет, что этап пройден?  
5. Кто owner каждого критичного контура?

Если на любой из этих вопросов начинается “ну примерно”, delivery-план плохой.

---

# **20\. Жестко рекомендуемая версия roadmap**

## **Фаза 0**

2–4 недели

Concept freeze \+ architecture \+ design prototype \+ seed catalog plan

## **Фаза 1**

8–10 недель

MVP-1 build

## **Фаза 2**

6–8 недель

Closed pilot \+ hardening

## **Фаза 3**

8–10 недель

MVP-2 learning features

## **Фаза 4**

8–12 недель

MVP-3 verified city / trust infrastructure

---

# **21\. Короткая формулировка**

**Roadmap Food Concierge должен строиться по принципу utility → learning → trust infrastructure. Команда сначала доказывает, что продукт помогает принять решение “где и что поесть сейчас”, затем учится на истории пользователя, и только после этого расширяет moat через verified data, операционный контур и более сложные социальные и B2B-сценарии. MVP scope должен быть жестко заморожен, а delivery — организован вокруг сквозного end-to-end пути, качества данных и измеримого качества рекомендаций.**