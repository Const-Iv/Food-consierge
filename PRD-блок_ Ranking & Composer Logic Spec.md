# **PRD-блок: Ranking & Composer Logic Spec**

## **1\. Назначение**

Этот блок описывает:

* как система считает **релевантность заведений**,  
* как выбирает **знакомые** и **новые** места,  
* как формирует **2 варианта заказа** в каждом месте,  
* как собирает итоговую выдачу **3–4 карточек** без мусора и перекосов.

---

# **2\. Задача логики ранжирования**

Система должна ответить на 3 вопроса:

1. **Какие заведения вообще подходят сейчас?**  
2. **Какие из них показать как familiar / new?**  
3. **Что именно рекомендовать внутри каждого заведения?**

---

# **3\. Архитектурная схема**

## **Pipeline**

### **Stage 1\. Candidate generation**

Собрать первичный пул заведений по:

* геолокации,  
* открытому статусу,  
* доступному формату,  
* наличию меню,  
* базовому соответствию ограничениям.

### **Stage 2\. Hard filtering**

Отсечь заведения, которые:

* закрыты,  
* слишком далеко,  
* не имеют валидных блюд,  
* конфликтуют с hard restrictions,  
* не проходят минимальный confidence threshold.

### **Stage 3\. Venue scoring**

Посчитать итоговый `VenueScore`.

### **Stage 4\. Relationship scoring**

Для каждого заведения посчитать:

* `FamiliarScore`  
* `ExplorationScore`

### **Stage 5\. Composition**

Собрать финальный список из 3–4 карточек:

* с балансом familiar/new,  
* без потери релевантности,  
* без повторения однотипных вариантов.

### **Stage 6\. Menu option generation**

Для каждого выбранного места собрать:

* 2 готовых menu-option набора,  
* каждый валидный под текущий запрос.

### **Stage 7\. Response formatting**

Преобразовать результат в пользовательские карточки.

---

# **4\. Входные данные**

## **4.1. User Profile**

* dietary restrictions  
* allergies  
* avoided ingredients  
* favorite cuisines  
* disliked cuisines  
* budget bands  
* preferred formats  
* usual meal patterns  
* favorite venues  
* visit history  
* feedback history  
* health goals  
* sensitivity flags

## **4.2. Query Context**

* current location  
* current time  
* available time  
* occasion  
* dine-in / takeaway / delivery  
* budget limit  
* meal goal  
* constraints for today  
* current mood / objective if задано

## **4.3. Venue Data**

* coordinates  
* hours  
* avg check  
* cuisine tags  
* service speed estimate  
* atmosphere tags  
* menu coverage  
* menu freshness  
* CTA availability  
* phone  
* confidence metadata

## **4.4. Dish Data**

* ingredients  
* allergens  
* modifiers  
* price  
* kcal  
* macros  
* dietary tags  
* confidence  
* availability if known

---

# **5\. Hard filters**

Это **не скоринг**, а обязательные условия допуска.

## **5.1. Venue hard filters**

Заведение исключается, если:

* закрыто в expected arrival window,  
* нет меню или меню невалидно,  
* нет телефона или CTA, если это обязательный продуктовый стандарт,  
* слишком далеко при жестком time constraint,  
* формат не совпадает:  
  * нужен dine-in, а доступна только доставка,  
  * нужен takeaway, а место не поддерживает сценарий,  
* нет минимум 2 валидных наборов меню.

## **5.2. Dish hard filters**

Блюдо исключается, если:

* содержит hard-excluded allergen,  
* конфликтует с жестким ограничением пользователя,  
* confidence по составу ниже минимального порога для данного сценария,  
* цена блюда делает невозможным собрать допустимый набор.

## **5.3. Confidence thresholds**

Минимальный порог допуска:

### **Базовый сценарий**

* `venue_confidence >= 0.45`  
* `dish_confidence >= 0.50`

### **Чувствительный сценарий**

Например:

* аллергии,  
* severe intolerance,  
* “safe mode”

Тогда:

* `venue_confidence >= 0.65`  
* `dish_confidence >= 0.75`

---

# **6\. VenueScore — основной скоринг заведения**

## **6.1. Смысл**

`VenueScore` отвечает на вопрос:

**“Насколько это заведение подходит пользователю именно сейчас?”**

## **6.2. Формула**

VenueScore \=  
W1 \* DistanceScore \+  
W2 \* BudgetFitScore \+  
W3 \* ContextFitScore \+  
W4 \* MenuCoverageScore \+  
W5 \* RestrictionSafetyScore \+  
W6 \* PreferenceMatchScore \+  
W7 \* ReliabilityScore \+  
W8 \* ServiceFitScore \+  
W9 \* PersonalAffinityScore

Все субскоринги нормализуются в диапазоне `0..1`.

---

# **7\. Субскоринги VenueScore**

## **7.1. DistanceScore**

Оценивает близость с учетом режима и времени.

Учитывает:

* ETA,  
* mode of travel,  
* time budget,  
* willingness to travel.

### **Пример**

Если пользователь готов идти до 10 минут:

* 4 минуты → 1.0  
* 8 минут → 0.8  
* 12 минут → 0.4  
* 20 минут → 0.0

---

## **7.2. BudgetFitScore**

Оценивает попадание в целевой бюджет.

Учитывает:

* avg check заведения,  
* возможность собрать 2 валидных набора в лимите,  
* жесткость бюджетного фильтра.

### **Принцип**

Не только “средний чек”, а реальная возможность заказать подходящие наборы.

---

## **7.3. ContextFitScore**

Оценивает соответствие сценарию:

* быстро,  
* встреча,  
* одному,  
* с детьми,  
* после тренировки,  
* “не хочу тяжести”,  
* “тихо и удобно”.

### **Источники**

* теги атмосферы,  
* формат заведения,  
* сервисная скорость,  
* тип посадки,  
* личная история пользователя.

---

## **7.4. MenuCoverageScore**

Оценивает, насколько у заведения вообще есть что предложить пользователю.

Сигналы:

* число валидных блюд,  
* число валидных комбинаций,  
* разнообразие категорий,  
* наличие хотя бы 2 сильных наборов.

### **Пример**

Если заведению доступно только 1 спорное блюдо — score низкий.

---

## **7.5. RestrictionSafetyScore**

Оценивает соответствие ограничениям.

Учитывает:

* hard exclusions,  
* soft exclusions,  
* аллергенный риск,  
* полноту ingredient data,  
* известные зоны неопределенности.

### **Важно**

Если есть сомнение — не повышать score, а снижать через risk penalty.

---

## **7.6. PreferenceMatchScore**

Оценивает совпадение с вкусовыми паттернами пользователя.

Сигналы:

* любимые кухни,  
* любимые категории блюд,  
* типичные успешные выборы,  
* disliked cuisines / ingredients.

---

## **7.7. ReliabilityScore**

Оценивает качество данных.

Учитывает:

* источник меню,  
* свежесть меню,  
* структурированность,  
* полноту ингредиентов,  
* полноту цен,  
* полноту аллергенов,  
* полноту nutrition data.

---

## **7.8. ServiceFitScore**

Оценивает, подходит ли место по скорости и удобству.

Учитывает:

* expected service time,  
* очередь / throughput если есть,  
* скорость выдачи,  
* пригодность для quick meal.

---

## **7.9. PersonalAffinityScore**

Оценивает личную связь пользователя с местом.

Сигналы:

* часто ходит,  
* любит,  
* хорошо оценивал,  
* часто выбирает из рекомендаций,  
* не было негативного опыта.

---

# **8\. Рекомендуемые стартовые веса VenueScore**

## **Базовый режим**

W1 DistanceScore            \= 0.18  
W2 BudgetFitScore           \= 0.14  
W3 ContextFitScore          \= 0.16  
W4 MenuCoverageScore        \= 0.14  
W5 RestrictionSafetyScore   \= 0.14  
W6 PreferenceMatchScore     \= 0.08  
W7 ReliabilityScore         \= 0.08  
W8 ServiceFitScore          \= 0.04  
W9 PersonalAffinityScore    \= 0.04

## **Почему так**

На старте:

* важнее **контекст, близость, бюджет, наличие подходящих блюд**;  
* история пользователя должна влиять, но не ломать текущий запрос.

---

# **9\. Профили весов по сценариям**

## **9.1. Быстро поесть**

Повышаем:

* DistanceScore  
* ServiceFitScore  
* MenuCoverageScore

Понижаем:

* atmosphere / preference-driven факторы

## **9.2. Для встречи**

Повышаем:

* ContextFitScore  
* ReliabilityScore  
* PersonalAffinityScore

## **9.3. Safe mode / ограничения**

Повышаем:

* RestrictionSafetyScore  
* ReliabilityScore  
* MenuCoverageScore

## **9.4. Discovery mode**

Повышаем:

* ExplorationScore на этапе composer  
* слегка снижаем Familiar dominance

---

# **10\. FamiliarScore — скоринг знакомого места**

## **10.1. Смысл**

`FamiliarScore` не определяет релевантность сам по себе.  
Он отвечает на вопрос:

**“Насколько это место пользователь воспринимает как свое?”**

## **10.2. Формула**

FamiliarScore \=  
F1 \* ExplicitFavorite \+  
F2 \* VisitFrequency \+  
F3 \* VisitRecency \+  
F4 \* PositiveFeedback \+  
F5 \* RecommendationAcceptance \+  
F6 \* HistoricalFitConsistency

---

## **10.3. Компоненты**

### **ExplicitFavorite**

* 1.0 если место вручную отмечено как любимое  
* 0.0 иначе

### **VisitFrequency**

Частота посещений за окно:

* 30 / 60 / 90 дней

### **VisitRecency**

Недавность последнего визита.

### **PositiveFeedback**

Оценки после посещения.

### **RecommendationAcceptance**

Как часто пользователь реально выбирал это место из выдачи.

### **HistoricalFitConsistency**

Насколько это место стабильно подходило по сценариям:

* быстрый обед,  
* встречи,  
* healthy meal,  
* safe option.

---

# **11\. ExplorationScore — скоринг нового места**

## **11.1. Смысл**

`ExplorationScore` отвечает на вопрос:

**“Насколько это новое место имеет шанс понравиться пользователю без ощущения случайности?”**

## **11.2. Формула**

ExplorationScore \=  
E1 \* SimilarityToSuccessfulPatterns \+  
E2 \* NoveltyValue \+  
E3 \* ContextRelevance \+  
E4 \* DataConfidence \+  
E5 \* MenuCoverage \+  
E6 \* TrendPenaltyOrBonus

---

## **11.3. Компоненты**

### **SimilarityToSuccessfulPatterns**

Похоже ли новое место на уже успешные выборы:

* кухня,  
* чек,  
* скорость,  
* формат,  
* тип блюд.

### **NoveltyValue**

Насколько место действительно новое:

* не был ни разу,  
* не выбирал раньше,  
* не видел в топе недавно.

### **ContextRelevance**

Насколько место подходит именно сегодня.

### **DataConfidence**

Можно ли безопасно рекомендовать.

### **MenuCoverage**

Есть ли что выбрать.

### **TrendPenaltyOrBonus**

Опционально:

* бонус, если место стабильно хорошее,  
* штраф, если хайп без качества.

---

# **12\. Composer logic — логика сборки ответа**

## **12.1. Почему нужен отдельный composer**

Если просто сортировать по `VenueScore`, получится:

* либо слишком много familiar,  
* либо слишком много похожих мест,  
* либо отсутствие новых открытий.

Composer нужен, чтобы **собрать выдачу, а не просто отсортировать**.

---

## **12.2. Вход composer**

На вход поступает shortlist заведений с полями:

* `VenueScore`  
* `FamiliarScore`  
* `ExplorationScore`  
* `relationship_type`  
* `menu_option_count`  
* `confidence`  
* `category/cuisine`  
* `cta availability`

---

## **12.3. Базовые правила composer**

По умолчанию:

* всего `3` карточки,  
* максимум `2 familiar`,  
* минимум `1 new`.

---

## **12.4. Порядок работы composer**

### **Шаг 1**

Отобрать только заведения выше `VenueScoreThreshold`.

### **Шаг 2**

Разделить пул на:

* `familiar_candidates`  
* `new_candidates`

### **Шаг 3**

Внутри familiar отсортировать по:

0.75 \* VenueScore \+ 0.25 \* FamiliarScore

### **Шаг 4**

Внутри new отсортировать по:

0.70 \* VenueScore \+ 0.30 \* ExplorationScore

### **Шаг 5**

Собрать выдачу:

* 1 лучший familiar  
* 1 лучший new  
* 1 лучший remaining candidate с учетом diversity

### **Шаг 6**

Проверить diversity constraints:

* не все одной кухни,  
* не все одного ценового сегмента,  
* не все одного формата,  
* не все слишком похожи по reason-to-choose.

### **Шаг 7**

Присвоить финальный порядок по:

* итоговому fit,  
* но с сохранением композиционного баланса.

---

# **13\. Diversity rules**

## **13.1. Зачем**

Без diversity система может выдать:

* 3 поке-бара подряд,  
* 3 кофейни,  
* 3 одинаковых “быстрых и дешевых”.

Это снижает perceived value.

## **13.2. Ограничения разнообразия**

На финальную выдачу вводятся штрафы за:

* одинаковую кухню,  
* одинаковый price band,  
* одинаковый service mode,  
* одинаковый explanation pattern.

## **13.3. Diversity penalty**

При добавлении новой карточки в shortlist:

AdjustedScore \= BaseScore \- DiversityPenalty

Где `DiversityPenalty` зависит от сходства с уже выбранными карточками.

---

# **14\. Venue thresholds**

## **14.1. Threshold 1 — admission**

Минимум для попадания в shortlist:

* `VenueScore >= 0.52`

## **14.2. Threshold 2 — premium admission**

Для top response:

* `VenueScore >= 0.62`

## **14.3. Threshold 3 — safe mode**

Для чувствительных сценариев:

* `VenueScore >= 0.70`

---

# **15\. Menu option generation**

## **15.1. Задача**

Для каждого выбранного заведения система должна выдать **2 готовых набора**, а не просто 2 блюда.

## **15.2. Pipeline**

### **Step 1**

Отобрать все валидные блюда.

### **Step 2**

Собрать допустимые комбинации:

* основное \+ напиток  
* основное \+ салат  
* суп \+ основное  
* боул \+ напиток  
* другое правило по типу заведения

### **Step 3**

Посчитать `MenuOptionScore`.

### **Step 4**

Выбрать 2 лучших, но не одинаковых набора.

---

# **16\. MenuOptionScore**

## **16.1. Формула**

MenuOptionScore \=  
M1 \* RestrictionFit \+  
M2 \* GoalFit \+  
M3 \* PriceFit \+  
M4 \* SatietyFit \+  
M5 \* TasteMatch \+  
M6 \* Confidence \+  
M7 \* Simplicity \-  
M8 \* RiskPenalty

---

## **16.2. Компоненты**

### **RestrictionFit**

Соответствие ограничениям.

### **GoalFit**

Подходит ли под цель:

* белковый,  
* легкий,  
* не тяжелый,  
* сытный,  
* low sugar.

### **PriceFit**

Попадает ли набор в бюджет.

### **SatietyFit**

Достаточен ли набор для цели:

* быстрый перекус,  
* полноценный обед,  
* встреча.

### **TasteMatch**

Совпадает ли с паттернами пользователя.

### **Confidence**

Достаточно ли надежны данные по набору.

### **Simplicity**

Набор не должен быть слишком сложным или искусственным.

### **RiskPenalty**

Штраф за:

* возможные скрытые ингредиенты,  
* соусы,  
* недостаток данных.

---

# **17\. Правила выбора двух меню-вариантов**

## **17.1. Оба варианта обязательны**

Если не удалось собрать 2 валидных набора — заведение отбрасывается.

## **17.2. Оба варианта должны быть различимы**

Минимум одно различие по:

* цене,  
* цели,  
* насыщенности,  
* роли.

## **17.3. Рекомендуемая логика пар**

### **Базовые пары**

* cheaper / better experience  
* lighter / more filling  
* safest / most enjoyable  
* fastest / best for meeting

## **17.4. Нельзя**

* два почти одинаковых салата,  
* два одинаково дорогих варианта с разницей в 20 ₽,  
* набор с неподтвержденным аллергенным риском.

---

# **18\. Fallback logic**

## **18.1. Нет familiar выше порога**

Тогда:

* возвращаем 3 new,  
* помечаем session flag: `low_familiar_inventory`.

## **18.2. Нет new выше порога**

Тогда:

* возвращаем familiar-only response,  
* помечаем `low_exploration_inventory`.

## **18.3. Нет 3 сильных мест**

Тогда:

* разрешаем 2 карточки,  
* но только если качество высокое.

## **18.4. Нет 2 валидных меню-опций**

Тогда:

* заведение не попадает в выдачу,  
* если это массовый случай — проблема в данных, а не в ранжировании.

---

# **19\. Псевдокод composer**

def build\_response(user, context, candidate\_venues):  
    filtered \= hard\_filter(candidate\_venues, user, context)

    for v in filtered:  
        v.venue\_score \= calc\_venue\_score(v, user, context)  
        v.familiar\_score \= calc\_familiar\_score(v, user)  
        v.exploration\_score \= calc\_exploration\_score(v, user, context)

    shortlist \= \[v for v in filtered if v.venue\_score \>= VENUE\_THRESHOLD\]

    familiar \= \[v for v in shortlist if is\_familiar(v, user)\]  
    new \= \[v for v in shortlist if not is\_familiar(v, user)\]

    familiar \= sort\_desc(familiar, key=lambda v: 0.75\*v.venue\_score \+ 0.25\*v.familiar\_score)  
    new \= sort\_desc(new, key=lambda v: 0.70\*v.venue\_score \+ 0.30\*v.exploration\_score)

    selected \= \[\]  
    selected \= add\_best\_if\_valid(selected, familiar, max\_count=1)  
    selected \= add\_best\_if\_valid(selected, new, max\_count=1)

    remaining \= merge\_and\_sort\_with\_diversity(familiar, new, selected)  
    selected \= fill\_until\_target(selected, remaining, target\_count=3, max\_familiar=2, min\_new=1)

    for v in selected:  
        v.menu\_options \= build\_two\_menu\_options(v, user, context)

    selected \= \[v for v in selected if len(v.menu\_options) \== 2\]

    return format\_response(selected, user, context)

---

# **20\. Feature flags**

Для гибкой настройки логики нужны флаги.

## **Обязательные**

* `enable_familiar_boost`  
* `enable_exploration_quota`  
* `enable_diversity_penalty`  
* `strict_budget_mode`  
* `strict_safety_mode`  
* `allow_2_results_fallback`  
* `menu_option_pairing_strategy_v2`

---

# **21\. Что тюним на старте вручную**

На MVP веса не должны учиться полностью автоматически.

## **Сначала руками задаем:**

* веса VenueScore,  
* пороги confidence,  
* пороги familiarity,  
* квоту familiar/new,  
* diversity penalty,  
* budget strictness.

## **Потом начинаем дообучать:**

* acceptance rate,  
* chosen venue rate,  
* chosen menu option rate,  
* post-meal satisfaction.

---

# **22\. Метрики качества ранжирования**

## **Output quality**

* % выдач с 3 валидными карточками  
* % выдач с 1+ new  
* % выдач с 2 валидными menu options на карточку  
* low-confidence exposure rate

## **User behavior**

* recommendation open rate  
* venue selection rate  
* menu option selection rate  
* CTA click rate  
* call click rate  
* visit confirmation rate

## **Learning quality**

* familiar acceptance rate  
* new acceptance rate  
* exploration success rate  
* post-meal positive feedback rate  
* mismatch rate

---

# **23\. Acceptance criteria**

## **AC-1**

Система должна исключать из выдачи любые заведения, не проходящие hard filters.

## **AC-2**

Система должна считать `VenueScore` для каждого валидного кандидата.

## **AC-3**

Система должна считать `FamiliarScore` и `ExplorationScore` отдельно от `VenueScore`.

## **AC-4**

Composer должен по умолчанию собирать:

* 3 карточки,  
* не более 2 familiar,  
* минимум 1 new,  
  если такие кандидаты есть.

## **AC-5**

Если quality constraints не позволяют сохранить композицию, система должна предпочесть **качество**, а не квоту.

## **AC-6**

Для каждого выбранного заведения система должна сгенерировать ровно 2 валидных menu-option набора.

## **AC-7**

Если 2 набора не собраны, заведение не попадает в финальный ответ.

## **AC-8**

Финальный порядок карточек должен отражать fit, но не ломать diversity и balance.

---

# **24\. Рекомендованная стартовая версия для MVP**

## **Что фиксируем**

* 3 карточки  
* shortlist radius: 10–15 минут пешком  
* familiar quota: до 2  
* new quota: минимум 1  
* Venue threshold: 0.52  
* response threshold: 0.62  
* strict budget mode: on  
* confidence penalties: on  
* diversity penalty: light  
* 2 menu options required: on

---

# **25\. Жесткий практический вывод**

Логика должна строиться не как:

**“найти лучшие рестораны”**

а как:

**“собрать лучший ответ пользователю в текущем контексте”**

Это значит:

* `VenueScore` отвечает за **релевантность**,  
* `FamiliarScore` отвечает за **доверие и привычность**,  
* `ExplorationScore` отвечает за **контролируемое открытие нового**,  
* `Composer` отвечает за **финальную ценность ответа**.

