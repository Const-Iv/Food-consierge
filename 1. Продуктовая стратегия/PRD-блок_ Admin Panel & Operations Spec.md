# **PRD-блок: Admin Panel & Operations Spec**

## **1\. Назначение**

Этот блок описывает:

* какие внутренние интерфейсы нужны команде,  
* как загружать и редактировать заведения, меню и блюда,  
* как управлять confidence/risk,  
* как модерировать выдачу,  
* как разбирать ошибки рекомендаций,  
* как поддерживать качество каталога и ранжирования в MVP.

Цель: чтобы продукт не был “черным ящиком”, который красиво рекомендует, но внутри неуправляем.

---

# **2\. Главный принцип**

## **Продукт держится не только на алгоритме, а на операционном контуре**

Если нет админки и операционных процессов, быстро сломается:

* меню устареет,  
* confidence станет фикцией,  
* карточки будут без телефонов / CTA,  
* рекомендации начнут “умно ошибаться”,  
* команда не сможет понять, **почему система так решила**.

## **Значит, админка должна решать 5 задач**

1. Управление каталогом  
2. Управление меню  
3. Управление confidence/risk  
4. Контроль качества рекомендаций  
5. Поддержка операционных разборов

---

# **3\. Основные роли в админке**

Для MVP достаточно 5 ролей.

## **3.1. Admin**

Полный доступ.

Может:

* все читать,  
* все редактировать,  
* управлять правами,  
* менять системные настройки,  
* запускать массовые операции.

---

## **3.2. Content Operator**

Работает с каталогом и меню.

Может:

* создавать и редактировать заведения,  
* загружать меню,  
* править блюда,  
* выставлять source type,  
* работать с каналами и контактами.

Не может:

* менять продуктовые thresholds,  
* менять ranking profiles,  
* смотреть чувствительные пользовательские поля сверх нужного.

---

## **3.3. Quality Moderator**

Отвечает за confidence, risk и спорные карточки.

Может:

* подтверждать / отклонять блюда,  
* повышать / понижать confidence,  
* ставить risk flags,  
* смотреть problematic recommendations,  
* запускать re-review.

Не может:

* массово менять системные правила без прав admin.

---

## **3.4. Support / Analyst**

Разбирает пользовательские кейсы и деградации.

Может:

* искать recommendation request,  
* смотреть, что было показано,  
* видеть scoring trace,  
* смотреть feedback,  
* видеть fallback flags.

Не должен:

* напрямую редактировать каталог,  
* менять thresholds.

---

## **3.5. Data / Product Manager**

Работает с аналитикой и экспериментами.

Может:

* смотреть quality dashboards,  
* смотреть composition metrics,  
* смотреть acceptance by scenario,  
* сравнивать ranking/composer versions.

---

# **4\. Модули админки**

Для MVP рекомендую 8 модулей.

1. `Venue Catalog`  
2. `Menu Manager`  
3. `Dish Intelligence`  
4. `Confidence & Risk Review`  
5. `Recommendation Inspector`  
6. `Feedback & Incidents`  
7. `Operations Dashboard`  
8. `Config & Feature Flags`

---

# **5\. Модуль 1 — Venue Catalog**

## **Задача**

Управление карточками заведений.

## **Что должно быть видно в списке**

* название  
* город  
* статус  
* средний чек  
* кухня  
* primary CTA  
* телефон  
* active menu status  
* confidence summary  
* updated\_at

## **Фильтры**

* город  
* активность  
* есть/нет меню  
* есть/нет primary CTA  
* low confidence  
* recently updated  
* problematic

## **Карточка заведения должна содержать**

### **Базовые данные**

* название  
* нормализованное название  
* адрес  
* геокоординаты  
* телефон  
* сайт  
* price band  
* avg check

### **Теги**

* cuisine tags  
* atmosphere tags  
* service mode tags  
* meeting-friendly  
* family-friendly  
* quietness  
* service speed

### **Каналы**

* 2ГИС / Яндекс Карты / сайт / delivery / reservation  
* primary CTA

### **Часы работы**

* обычный график  
* special rules

### **Quality section**

* active menu  
* menu freshness  
* venue confidence  
* known issues

---

# **6\. Действия в Venue Catalog**

## **Обязательные действия**

* создать заведение  
* редактировать карточку  
* архивировать  
* объединить дубликаты  
* сменить primary CTA  
* пометить “needs review”  
* открыть историю изменений

## **Отдельно нужен merge flow**

Потому что дубликаты заведений неизбежны.

### **Merge должен уметь**

* выбрать master record  
* перенести menu links  
* перенести channels  
* перенести history references  
* залогировать merge event

---

# **7\. Модуль 2 — Menu Manager**

## **Задача**

Управление версиями меню и импортами.

## **Список меню должен показывать**

* venue  
* source type  
* menu version  
* captured\_at  
* parsed\_at  
* freshness score  
* confidence score  
* active/inactive  
* parse status

## **Действия**

* загрузить новое меню  
* сделать меню активным  
* деактивировать меню  
* сравнить 2 версии  
* пересобрать parse  
* отправить на review  
* откатить активную версию

---

# **8\. Экран сравнения версий меню**

Это критичный экран.

## **Должен показывать**

### **Added**

* новые блюда

### **Removed**

* удаленные блюда

### **Changed**

* цена изменилась  
* состав изменился  
* confidence изменился  
* allergens changed  
* nutrition changed

## **Отдельные подсветки**

* сильное изменение цены  
* исчезновение блюда из menu options history  
* ухудшение confidence  
* новые risk flags

---

# **9\. Модуль 3 — Dish Intelligence**

## **Задача**

Работа с блюдами как с отдельными сущностями.

## **Список блюд**

* название  
* заведение  
* категория  
* цена  
* active/inactive  
* confidence  
* allergens completeness  
* nutrition completeness  
* risk flags

## **Фильтры**

* venue  
* low confidence  
* missing allergens  
* missing nutrition  
* high-risk  
* modified recently

## **Карточка блюда**

### **Базовые поля**

* название  
* описание  
* цена  
* категория  
* portion

### **Структура**

* ingredients\_structured  
* allergens\_structured  
* diet\_tags

### **Питательность**

* kcal  
* protein  
* fat  
* carbs

### **Метаданные**

* source\_type  
* extracted\_by  
* confidence  
* risk flags  
* review state

---

# **10\. Действия в Dish Intelligence**

## **Обязательные**

* редактировать ingredients  
* редактировать allergens  
* редактировать nutrition  
* добавить modifier  
* пометить dish inactive  
* повысить/понизить confidence  
* поставить manual override  
* отметить “safe only with clarification”

## **Manual override**

Должен быть отдельный флаг:

* `manual_override = true`  
* `override_reason`  
* `override_author`  
* `override_expires_at` optional

---

# **11\. Модуль 4 — Confidence & Risk Review**

## **Это один из самых важных модулей**

Его задача — не дать системе выглядеть умной там, где данные слабые.

## **Основной список review queue**

Показывает сущности, требующие внимания:

* venues with low confidence  
* menus with stale freshness  
* dishes with missing allergens  
* dishes with contradictory sources  
* high exposure low-confidence dishes  
* high-risk dishes in popular venues

## **Фильтры**

* entity type  
* severity  
* city  
* source type  
* recently exposed to users  
* tied to negative feedback

---

# **12\. Severity levels**

## **Предлагаю 4 уровня**

* `P0` — критично  
* `P1` — высокий риск  
* `P2` — средний  
* `P3` — информационный

### **Примеры**

#### **P0**

* блюдо с возможным аллергеном в popular venue и высоким exposure  
* primary CTA ведет в битую ссылку у top venue

#### **P1**

* stale menu в frequently recommended venue  
* conflicting allergens across sources

#### **P2**

* missing nutrition  
* incomplete modifiers

#### **P3**

* отсутствует secondary tag  
* неидеальная категоризация

---

# **13\. Что должен уметь Quality Moderator**

Для каждой сущности:

## **Действия**

* approve  
* reject  
* request re-parse  
* add risk flag  
* remove risk flag  
* set confidence band  
* add note  
* escalate severity  
* suppress from recommendations  
* require manual review before exposure

## **Очень важное действие**

### **`suppress_from_recommendations`**

Если данные плохие, сущность надо уметь убрать из выдачи без удаления из каталога.

---

# **14\. Модуль 5 — Recommendation Inspector**

## **Задача**

Разобрать любой конкретный ответ системы.

Это ключевой инструмент для:

* дебага,  
* поддержки,  
* product review,  
* тюнинга ranking/composer.

---

## **Поиск в инспекторе**

Можно искать по:

* request\_id  
* user\_id  
* venue\_id  
* дате/времени  
* session\_id  
* response version  
* ranking profile version

---

## **Что должен показывать экран request inspection**

### **Блок 1\. Snapshot запроса**

* location  
* time budget  
* budget  
* occasion  
* restrictions  
* goal  
* profile versions

### **Блок 2\. Candidate pool**

* сколько мест было найдено  
* сколько отфильтровано  
* почему отфильтровано

### **Блок 3\. Scoring**

По каждому shortlisted venue:

* VenueScore  
* FamiliarScore  
* ExplorationScore  
* component scores  
* diversity penalty  
* final composer score

### **Блок 4\. Final response**

* какие 3–4 карточки попали  
* в каком порядке  
* почему  
* какие 2 menu options были показаны

### **Блок 5\. Outcome**

* открыл ли пользователь карточку  
* нажал ли CTA  
* выбрал ли набор  
* был ли feedback

---

# **15\. Обязательный explain mode в инспекторе**

У каждой карточки должен быть раздел:

## **“Почему место попало в ответ”**

Пример:

* прошел hard filters  
* высокий MenuCoverage  
* familiar for user  
* 8 минут пешком  
* подходит под “быстро и без молочки”

## **“Почему место не стало №1”**

Пример:

* хуже BudgetFit  
* ниже confidence  
* сильнее diversity penalty  
* не хватило ServiceFit

Это резко упрощает разбор.

---

# **16\. Модуль 6 — Feedback & Incidents**

## **Задача**

Собирать проблемные кейсы и пользовательские сигналы.

## **Основные сущности**

* негативный feedback  
* safety complaints  
* bad fit complaints  
* wrong price complaints  
* wrong availability complaints  
* broken CTA  
* wrong phone  
* no menu match

---

## **Очередь инцидентов должна показывать**

* severity  
* тип проблемы  
* город  
* venue  
* affected users count  
* first seen  
* last seen  
* current status  
* owner

## **Статусы**

* new  
* triaged  
* in\_review  
* fixed  
* suppressed  
* closed  
* wont\_fix

---

# **17\. Типы инцидентов**

## **Минимальный список**

* `wrong_allergen_signal`  
* `wrong_restriction_fit`  
* `wrong_price`  
* `dish_unavailable`  
* `menu_outdated`  
* `broken_cta`  
* `wrong_phone`  
* `bad_explanation`  
* `low_quality_new_place`  
* `familiar_bias_too_strong`  
* `exploration_bias_too_strong`

---

# **18\. Модуль 7 — Operations Dashboard**

## **Задача**

Дать операционной команде быстрый обзор здоровья системы.

## **Главный экран должен показывать**

### **Catalog health**

* total venues  
* venues with active menus  
* venues without primary CTA  
* stale menus %  
* low-confidence venues %

### **Recommendation health**

* total requests today  
* % responses with 3 cards  
* % responses with 1+ new  
* % responses with 2 valid menu options each  
* fallback rate  
* degraded response rate

### **Outcome health**

* CTR on cards  
* CTA click rate  
* venue selection rate  
* menu option selection rate  
* negative feedback rate  
* safety complaint rate

### **Ops queue**

* open P0  
* open P1  
* pending reviews  
* stale unresolved issues

---

# **19\. Ключевые operational dashboards**

## **19.1. Catalog quality dashboard**

Показывает:

* coverage by city  
* freshness by city  
* missing menu data  
* missing allergen data  
* missing nutrition data

## **19.2. Recommendation quality dashboard**

Показывает:

* acceptance rate by scenario  
* familiar vs new performance  
* low-confidence exposure  
* response composition distribution

## **19.3. Incident dashboard**

Показывает:

* incident volume  
* incident type split  
* mean time to triage  
* mean time to fix  
* repeated offenders by venue/source

---

# **20\. Модуль 8 — Config & Feature Flags**

## **Задача**

Управлять параметрами системы без релиза кода.

## **Что должно настраиваться**

* response target count  
* familiar max quota  
* new min quota  
* venue score threshold  
* response threshold  
* safe mode strictness  
* budget strictness  
* diversity penalty level  
* confidence thresholds  
* allow\_2\_results\_fallback  
* explanation template version

---

## **Важный принцип**

Есть 2 уровня конфигов:

### **Global**

Для всего продукта

### **Scoped**

Для:

* города  
* сегмента пользователей  
* A/B test cohort  
* safe mode only

---

# **21\. Audit log**

Все важные изменения должны логироваться.

## **Нужно логировать**

* кто изменил  
* что изменил  
* старое значение  
* новое значение  
* когда  
* по какой причине  
* через какой интерфейс

## **Особенно обязательно для**

* confidence changes  
* suppressions  
* overrides  
* config changes  
* venue merge  
* active menu switch  
* incident status change

---

# **22\. Права доступа**

## **Минимальные правила**

### **Content Operator**

* edit catalog/menu  
* no config changes  
* no access to sensitive user-level detail beyond needed case review

### **Quality Moderator**

* edit risk/confidence  
* suppress entities  
* no product config changes

### **Analyst**

* read-only inspector and dashboards  
* no catalog edits

### **Admin**

* full access

---

# **23\. Bulk operations**

Для операционной реальности нужны массовые действия.

## **Обязательные bulk actions**

* re-parse selected menus  
* refresh CTA links  
* mark stale menus  
* suppress selected dishes  
* assign review queue owner  
* export incident list  
* mass tag source quality issue

---

# **24\. SLA для операций**

Нужны внутренние ожидания по скорости реакции.

## **Рекомендуемые SLA**

### **P0**

* triage: до 2 часов  
* mitigation: до 4 часов

### **P1**

* triage: до 1 рабочего дня  
* mitigation: до 2 рабочих дней

### **P2**

* triage: до 3 рабочих дней

### **P3**

* по плану

---

# **25\. Основные операционные процессы**

## **25.1. Новый venue intake**

1. создать venue  
2. заполнить базовую карточку  
3. добавить channels  
4. добавить/подтянуть меню  
5. прогнать parse  
6. review confidence/risk  
7. publish

---

## **25.2. Menu refresh**

1. поступило новое меню  
2. создать menu version  
3. parse \+ enrich  
4. diff against active  
5. manual review if needed  
6. activate  
7. trigger menu.updated

---

## **25.3. Negative safety complaint**

1. incident created  
2. severity assigned  
3. affected dish/venue inspected  
4. if needed → suppress  
5. re-review menu/dish  
6. fix / update confidence  
7. close incident with root cause

---

## **25.4. Broken recommendation investigation**

1. find request in inspector  
2. read snapshot  
3. inspect filtered candidates  
4. inspect scoring  
5. inspect composition  
6. inspect final menu options  
7. classify root cause:  
   * data issue  
   * ranking issue  
   * composer issue  
   * stale menu  
   * CTA issue  
8. assign owner

---

# **26\. UI-структура админки**

## **Рекомендуемая левая навигация**

* Dashboard  
* Venues  
* Menus  
* Dishes  
* Review Queue  
* Recommendations  
* Feedback & Incidents  
* Config  
* Audit Log

---

# **27\. Acceptance criteria**

## **AC-1**

Команда должна иметь возможность создать и отредактировать заведение без прямого доступа в БД.

## **AC-2**

Команда должна иметь возможность загружать меню, версионировать его и переключать активную версию.

## **AC-3**

Quality Moderator должен иметь возможность ставить risk flags, менять confidence и suppress entities from recommendations.

## **AC-4**

Support/Analyst должен иметь возможность открыть любой recommendation request и увидеть:

* snapshot,  
* candidate pool,  
* scores,  
* final response,  
* outcome.

## **AC-5**

Система должна иметь очередь проблемных сущностей и инцидентов с severity/status/owner.

## **AC-6**

Операционная команда должна видеть dashboard по качеству каталога и качеству рекомендаций.

## **AC-7**

Все критичные изменения должны быть записаны в audit log.

## **AC-8**

Конфиги ranking/composer должны меняться через admin config, а не ручной правкой в коде.

---

# **28\. Что обязательно делать в MVP, а что можно отложить**

## **Обязательно в MVP**

* Venue Catalog  
* Menu Manager  
* Dish review  
* Confidence & Risk queue  
* Recommendation Inspector  
* Feedback & Incident queue  
* Basic dashboard  
* Config flags  
* Audit log

## **Можно отложить**

* сложный workflow engine  
* автоматический root cause classifier  
* сложные approval chains  
* multi-team RBAC enterprise-grade  
* advanced BI-constructor inside admin

---

# **29\. Жесткий практический вывод**

Для Food Concierge админка — это не “служебная штука потом”.  
Это часть продукта.

Потому что реальная ценность строится на трех вещах:

* хороший каталог,  
* управляемый confidence,  
* разбор ошибок рекомендаций.

Без этого получится не food-concierge, а генератор убедительных ошибок.

---

# **30\. Короткая продуктовая формулировка**

**Admin Panel Food Concierge должна позволять команде управлять каталогом заведений и меню, модерировать confidence и risk, разбирать конкретные рекомендации, обрабатывать инциденты и настраивать поведение ranking/composer без изменения кода.**