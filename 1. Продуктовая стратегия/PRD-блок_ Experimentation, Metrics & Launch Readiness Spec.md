# **PRD-блок: Experimentation, Metrics & Launch Readiness Spec**

## **1\. Назначение**

Этот блок фиксирует:

* как измерять качество продукта,  
* какие метрики считать основными,  
* какие метрики являются guardrails,  
* как запускать A/B-тесты,  
* по каким критериям считать MVP готовым к пилоту,  
* как принимать решение: масштабировать, дорабатывать или тормозить запуск.

Цель: чтобы продукт оценивался не по ощущениям команды, а по **качеству решений для пользователя** и **качеству данных/рекомендаций**.

---

# **2\. Главный принцип измерения**

## **Продукт оценивается не по “количеству показов”, а по качеству meal decision**

Нас интересует не то, сколько раз человек открыл экран, а то:

* помогли ли мы ему выбрать,  
* пошел ли он в заведение,  
* выбрал ли один из предложенных наборов,  
* остался ли доволен,  
* не было ли негативного safety/fit-сигнала.

---

# **3\. North Star Metric**

## **Основная North Star**

**Successful Meal Decisions per Active User**

### **Определение**

`Successful Meal Decision` — это сессия, в которой:

1. пользователь получил рекомендацию,  
2. выбрал одно из предложенных заведений или наборов,  
3. совершил meaningful action:  
   * открыл карту,  
   * позвонил,  
   * перешел к заказу,  
   * подтвердил визит,  
4. дал нейтральный или позитивный feedback  
   **и**  
5. не дал критичного негативного сигнала:  
   * не подошло по ограничениям,  
   * неверный состав,  
   * сильный mismatch,  
   * явная ошибка по цене/наличию.

---

# **4\. Вторичная North Star для ранней стадии**

Пока визиты и post-meal feedback будут покрываться не полностью, нужен промежуточный proxy.

## **Proxy North Star**

**Qualified Recommendation Acceptance Rate**

### **Определение**

Доля recommendation sessions, в которых пользователь:

* открыл карточку,  
* выбрал место или menu option,  
* сделал primary CTA action.

---

# **5\. Дерево метрик**

## **Уровень 1 — Business / product outcome**

* Successful Meal Decisions per WAU  
* Retained Active Users (D7 / D30)  
* Weekly recommendation-driven venue selections  
* Repeat usage frequency per active user

## **Уровень 2 — Decision quality**

* Recommendation acceptance rate  
* Venue selection rate  
* Menu option selection rate  
* Post-meal fit satisfaction rate  
* Would repeat rate

## **Уровень 3 — Recommendation quality**

* % responses with 3 valid cards  
* % responses with 1+ new place  
* % cards with 2 valid menu options  
* low-confidence exposure rate  
* degraded response rate  
* fallback rate

## **Уровень 4 — Data quality**

* active menu coverage  
* freshness coverage  
* allergen completeness  
* nutrition completeness  
* CTA validity rate  
* phone validity rate

---

# **6\. Основные KPI для MVP**

## **6.1. Core KPI**

### **Recommendation Acceptance Rate**

Доля сессий, где пользователь совершил meaningful next step после выдачи.

### **Целевой ориентир для пилота**

* **минимум 20–25%** как нижняя рабочая зона  
* **30%+** — сильный признак ценности

---

## **6.2. Venue Selection Rate**

Доля сессий, где пользователь выбрал одно из заведений из выдачи.

### **Ориентир**

* **15–20%+** на пилоте — нормальный старт  
* ниже — либо слабый ranking, либо плохой UX карточек

---

## **6.3. Menu Option Selection Rate**

Доля сессий, где пользователь выбрал один из двух предложенных наборов.

### **Ориентир**

* **10–15%+** на пилоте  
* хороший рост после улучшения карточек и опций

---

## **6.4. Post-Meal Positive Fit Rate**

Среди пользователей, оставивших feedback:

* “точно попало” / “нормально” / “would repeat”

### **Ориентир**

* **60%+** нейтрально-позитивных fit-оценок  
* **70%+** — сильный сигнал качества

---

## **6.5. Weekly Repeat Usage**

Доля активных пользователей, которые используют продукт 2+ раза в неделю.

### **Ориентир**

* **25%+** для хорошего utility-продукта  
* **35%+** — очень сильный сигнал привычки

---

# **7\. Guardrail metrics**

Это метрики, которые нельзя “ломать ради роста CTR”.

## **7.1. Safety Complaint Rate**

Доля сессий / feedback, где пользователь отметил:

* не подошло по ограничениям,  
* возможная ошибка по аллергенам,  
* небезопасная рекомендация.

### **Жесткое правило**

Это критический guardrail.

### **Порог**

* целевой ориентир: **\<1% от feedback-covered sessions**  
* все, что выше, требует разбирательства

---

## **7.2. Low-Confidence Exposure Rate**

Доля показов карточек/наборов с low confidence.

### **Порог**

* в MVP лучше держать **\<10–15%**  
* в safe mode — существенно ниже

---

## **7.3. Broken CTA Rate**

Доля карточек с неработающим CTA.

### **Порог**

* целевой: **\<0.5%**  
* выше 1% — уже системная проблема

---

## **7.4. Outdated Menu Exposure Rate**

Доля карточек, построенных на stale menu.

### **Порог**

* ориентир: **\<10%**  
* для frequently recommended venues — еще строже

---

## **7.5. Empty / Poor Response Rate**

Доля запросов, где:

* нет 3 хороших карточек,  
* или response сильно деградировал.

### **Порог**

* ориентир: **\<15–20%**  
* при запуске в одном городе это надо держать под контролем вручную

---

# **8\. Quality score продукта**

Чтобы у команды был единый сводный показатель, нужен composite health score.

## **Recommendation Quality Index (RQI)**

### **Компоненты**

* acceptance rate  
* menu option selection rate  
* positive fit rate  
* low-confidence penalty  
* safety penalty  
* degraded response penalty

### **Формула**

Не как публичная истина, а как internal health score.

Пример:

RQI \=  
0.30 \* RecommendationAcceptanceRate \+  
0.15 \* VenueSelectionRate \+  
0.15 \* MenuOptionSelectionRate \+  
0.20 \* PositiveFitRate \-  
0.10 \* LowConfidenceExposureRate \-  
0.10 \* SafetyComplaintRate

## **Зачем**

Не заменяет отдельные метрики, но дает быстрый срез:

* улучшаемся или деградируем

---

# **9\. Метрики по воронке**

## **9.1. Onboarding funnel**

* onboarding started  
* location granted  
* restrictions selected  
* preferences selected  
* onboarding completed  
* first recommendation shown

## **9.2. Recommendation funnel**

* recommendation shown  
* card opened  
* menu option expanded  
* CTA clicked  
* venue selected  
* visit confirmed  
* meal feedback submitted

## **9.3. Feedback funnel**

* feedback prompt shown  
* feedback started  
* feedback submitted  
* negative signal submitted

---

# **10\. Метрики familiar vs new**

Это отдельный обязательный срез.

## **По familiar recommendations**

* impression rate  
* card open rate  
* CTA rate  
* selection rate  
* repeat satisfaction rate

## **По new recommendations**

* impression rate  
* card open rate  
* CTA rate  
* first-try selection rate  
* repeat after first visit rate

## **Главный вопрос**

Новые места должны проигрывать familiar по conversion, но не слишком сильно.

### **Healthy pattern**

* familiar conversion выше,  
* new conversion ниже, но стабильный,  
* есть доля new places, которые становятся familiar.

## **Очень важная метрика**

### **New-to-Familiar Conversion**

Сколько новых мест через 2–4 недели:

* получают повторный выбор,  
* становятся любимыми,  
* входят в stable rotation пользователя.

Это одна из самых сильных метрик ценности продукта.

---

# **11\. Метрики по сценариям**

Нельзя смотреть продукт только “в среднем”.

## **Обязательные сегменты**

* быстрый обед  
* для встречи  
* safe mode  
* без молочки  
* до 700 / 1000 / 1500 ₽  
* dine-in / takeaway / delivery  
* один / вдвоем / с детьми  
* familiar-heavy user / new user

## **Почему**

Проблема может быть скрыта внутри одного сценария, хотя средние цифры нормальные.

---

# **12\. Metrics by city / area / inventory quality**

Для пилота в одном городе надо отдельно смотреть:

* coverage by district  
* stale menu by district  
* response quality by district  
* CTA health by district  
* top problematic venues  
* top overexposed venues  
* top high-conversion venues

---

# **13\. Эксперименты: что тестировать**

## **13.1. Не тестировать все сразу**

На MVP важно тестировать не “цвет кнопки”, а продуктовую механику.

## **Приоритетные зоны A/B-тестов**

1. composition logic  
2. familiar/new balance  
3. explanation style  
4. menu option strategy  
5. CTA presentation  
6. onboarding depth  
7. feedback timing

---

# **14\. Основные типы A/B-тестов**

## **14.1. Composition experiments**

### **Что тестировать**

* 2 familiar \+ 1 new  
* 1 familiar \+ 2 new  
* 2 familiar \+ 2 new  
* более жесткий / более мягкий diversity

### **Основные метрики**

* acceptance rate  
* new selection rate  
* overall fit satisfaction  
* exploration success

---

## **14.2. Explanation experiments**

### **Что тестировать**

* короткая строка \+ 3 bullets  
* только короткая строка  
* более “деловое” объяснение  
* explanation с акцентом на историю пользователя vs на текущий контекст

### **Метрики**

* card open rate  
* CTA click rate  
* trust proxy  
* time to decision

---

## **14.3. Menu option experiments**

### **Что тестировать**

* lighter \+ filling  
* safest \+ tastiest  
* cheapest \+ best overall  
* fastest \+ best fit

### **Метрики**

* menu option expand rate  
* option selection rate  
* post-meal satisfaction

---

## **14.4. CTA experiments**

### **Что тестировать**

* CTA text:  
  * Открыть маршрут  
  * Открыть в 2ГИС  
  * Перейти к месту  
* phone placement  
* CTA above vs below menu options

### **Метрики**

* CTA CTR  
* venue selection rate

---

## **14.5. Onboarding experiments**

### **Что тестировать**

* 4 шага vs 6 шагов  
* location earlier vs later  
* restrictions-first vs cuisines-first  
* guest-first vs sign-up earlier

### **Метрики**

* onboarding completion rate  
* time to first recommendation  
* D7 retention  
* first-session acceptance rate

---

# **15\. Guardrails для A/B-тестов**

Любой эксперимент должен автоматически или вручную останавливаться, если:

* растет safety complaint rate,  
* растет low-confidence exposure,  
* растет broken CTA rate,  
* падает positive fit rate,  
* слишком растет degraded response rate,  
* падает response completeness.

## **Жесткое правило**

Нельзя выигрывать CTR ценой ухудшения безопасности и качества fit.

---

# **16\. Правила дизайна экспериментов**

## **16.1. Один главный вопрос на эксперимент**

Не надо одновременно тестировать:

* composition,  
* CTA,  
* explanation,  
* onboarding.

Иначе невозможно понять причину эффекта.

## **16.2. Ясная гипотеза**

Формат:  
**Если мы изменим X, то метрика Y вырастет, потому что Z.**

### **Пример**

Если мы покажем 1 familiar \+ 2 new вместо 2 familiar \+ 1 new, то new place selection rate вырастет, потому что пользователь получит больше релевантных discovery opportunities.

## **16.3. Primary metric \+ guardrails**

У каждого теста должны быть:

* primary metric  
* secondary metrics  
* guardrails

## **16.4. Fixed exposure window**

Сравнивать cohorts на одинаковом окне:

* по времени  
* по числу пользователей  
* по сценариям

---

# **17\. Launch readiness: что значит “готово к пилоту”**

Продукт нельзя запускать по принципу “ну вроде работает”.

Нужен чек-лист готовности.

---

# **18\. Product readiness criteria**

## **18.1. Functional readiness**

Перед пилотом должно работать:

* onboarding  
* поиск по гео  
* results screen  
* 3-card composition  
* 2 menu options per venue  
* CTA \+ phone  
* feedback loop  
* profile editing  
* basic admin panel  
* recommendation inspector

## **18.2. Reliability readiness**

* API стабильна  
* нет критичных падений runtime flow  
* кеши и fallback работают  
* traceability request→response есть

## **18.3. Data readiness**

* достаточное покрытие заведений в пилотном городе  
* достаточное покрытие активных меню  
* acceptable freshness  
* CTA links заполнены  
* phone coverage заполнен  
* acceptable confidence coverage

---

# **19\. Launch readiness thresholds для пилота**

Ниже — рабочие ориентиры для MVP-пилота в одном городе.

## **Каталог**

* **не менее 300–500 заведений** в фокусных зонах  
* **70%+** заведений с активным меню  
* **85%+** top-exposed venues с валидным CTA  
* **90%+** top-exposed venues с валидным телефоном

## **Меню**

* **70%+** frequently recommended venues с menu freshness в целевой зоне  
* **80%+** frequently recommended venues имеют минимум 2 валидных menu options

## **Рекомендации**

* **80%+** запросов дают 3 валидные карточки  
* **90%+** запросов дают минимум 2 валидные карточки  
* **90%+** карточек содержат 2 валидных набора  
* **low-confidence exposure \< 15%**

## **UX / behavior**

* onboarding completion **40%+** для cold traffic  
* first recommendation shown after onboarding **90%+**  
* recommendation acceptance **20%+** в пилоте

## **Risk**

* broken CTA **\<1%**  
* severe safety complaints: near-zero tolerance  
* no systemic critical incident open at launch

---

# **20\. Launch readiness checklist**

## **Данные**

*  каталог собран  
*  активные меню загружены  
*  stale venues промаркированы  
*  CTA и phone заполнены  
*  top venues reviewed вручную

## **Продукт**

*  core flow работает end-to-end  
*  empty/degraded states реализованы  
*  feedback работает  
*  history работает  
*  profile editing работает

## **Операции**

*  review queue работает  
*  inspector работает  
*  incident flow работает  
*  есть owner на P0/P1 кейсы

## **Аналитика**

* ✅ все ключевые события логируются — recommendation\_requests/responses/candidates + feedback\_events
*  dashboards собраны
*  cohort analysis доступен
* ✅ A/B framework готов хотя бы минимально — experiments + user\_experiments, deterministic assignment, traffic gating (реализовано 2026-03-26)

## **Команда**

*  понятны SLA по инцидентам  
*  назначены owners  
*  есть ритуал ежедневного качества в пилоте

---

# **21\. Launch stages**

## **Stage 0 — Internal dogfooding**

Кто:

* команда  
* друзья команды  
* ограниченный пул

Цель:

* найти грубые UX/data bugs  
* проверить inspector и admin loop  
* проверить incident triage

### **Критерии выхода**

* нет блокирующих P0  
* response pipeline стабилен  
* рекомендации не выглядят откровенно сломанными

---

## **Stage 1 — Closed pilot**

Кто:

* 50–200 пользователей  
* 1 город  
* 1–2 района / зоны активности

Цель:

* проверить utility  
* получить реальные behavioral metrics  
* откалибровать composer/ranking  
* проверить familiar/new balance

### **Что смотреть особенно**

* acceptance  
* fit satisfaction  
* degraded response rate  
* data gaps by venue

---

## **Stage 2 — Expanded pilot**

Кто:

* 200–1000 пользователей

Цель:

* проверить repeat behavior  
* проверить retention  
* выявить inventory/ops bottlenecks  
* запустить первые controlled experiments

---

# **22\. Ежедневный и еженедельный ритм управления качеством**

## **Daily review в пилоте**

Смотреть каждый день:

* requests  
* acceptance  
* empty/degraded rate  
* low-confidence exposure  
* safety complaints  
* broken CTA  
* top incident queue

## **Weekly review**

Смотреть раз в неделю:

* familiar vs new performance  
* scenario split  
* best/worst venues  
* strongest/weakest districts  
* onboarding funnel  
* retention and repeats  
* experiment readout

---

# **23\. Decision rules after pilot**

## **Масштабировать**

Если:

* acceptance стабильно в рабочей зоне,  
* positive fit высокий,  
* guardrails под контролем,  
* repeat usage растет,  
* operations справляются.

## **Дорабатывать и не расширять**

Если:

* ценность есть,  
* но data/ops/quality еще нестабильны,  
* слишком много degraded responses,  
* слишком много ручного firefighting.

## **Тормозить запуск**

Если:

* acceptance низкий,  
* severe mismatch частый,  
* safety complaints выше допустимого,  
* продукт держится только на ручных костылях.

---

# **24\. Anti-metrics: что может обмануть команду**

## **Опасные ложные сигналы**

* высокий opens rate без выбора  
* высокий CTA CTR без подтвержденных визитов  
* рост карточек на пользователя без роста successful decisions  
* рост new exposure без роста new conversion  
* низкий negative feedback rate просто потому, что feedback не оставляют

## **Вывод**

Нельзя оценивать продукт по vanity metrics.

---

# **25\. Must-have dashboards**

## **Exec / product dashboard**

* WAU  
* Successful Meal Decisions  
* acceptance  
* repeat usage  
* fit satisfaction  
* safety complaints  
* degraded response rate

## **Ranking / quality dashboard**

* familiar/new split  
* performance by scenario  
* performance by ranking version  
* menu option performance  
* low-confidence exposure

## **Ops dashboard**

* stale menus  
* broken CTA  
* review queue volume  
* incident SLA  
* city/district data health

---

# **26\. Acceptance criteria**

## **AC-1**

У продукта должна быть одна основная North Star и набор вторичных KPI.

## **AC-2**

Для каждого ключевого продуктового этапа должны логироваться события и собираться воронки.

## **AC-3**

Guardrail metrics должны быть определены до запуска экспериментов и пилота.

## **AC-4**

Каждый эксперимент должен иметь:

* гипотезу,  
* primary metric,  
* secondary metrics,  
* guardrails,  
* критерии остановки.

## **AC-5**

Перед пилотом должен существовать формальный checklist launch readiness.

## **AC-6**

Решение о масштабировании должно приниматься по заранее зафиксированным критериям, а не по ощущениям команды.

---

# **27\. Жесткая рекомендованная версия для MVP**

## **Фиксировать сразу**

* North Star \= Successful Meal Decisions per Active User  
* Proxy North Star \= Qualified Recommendation Acceptance Rate  
* Guardrails:  
  * safety complaints  
  * low-confidence exposure  
  * broken CTA  
  * degraded response rate  
* Главные пилотные KPI:  
  * acceptance  
  * menu option selection  
  * positive fit  
  * repeat usage  
* Launch gates:  
  * 3 valid cards in 80%+ requests  
  * 2 valid cards in 90%+ requests  
  * low-confidence exposure \<15%  
  * broken CTA \<1%

---

# **28\. Короткая продуктовая формулировка**

**Food Concierge должен измеряться через качество принятого решения, а не через поверхностную вовлеченность. Система считается готовой к пилоту, если она стабильно выдает валидные рекомендации, удерживает guardrail-метрики под контролем, а поведение пользователей подтверждает, что продукт реально помогает выбирать, куда и что поесть.**

