# **PRD-блок: API & Service Boundary Spec**

## **1\. Назначение**

Этот блок фиксирует:

* какие сервисы нужны в системе,  
* за что отвечает каждый сервис,  
* какие API-контракты должны быть между ними,  
* какие запросы идут синхронно, а какие асинхронно,  
* где принимаются продуктовые решения:  
  * фильтрация,  
  * ranking,  
  * composition,  
  * menu option generation,  
  * confidence/risk,  
  * learning.

Цель: чтобы backend/architect/devops/data-команда одинаково понимали границы системы.

---

# **2\. Архитектурный принцип**

## **2.1. Главный принцип**

Система должна быть построена так:

* **критичные ограничения и бизнес-правила — детерминированно**  
* **AI — только там, где нужны извлечение, нормализация, обогащение или inference**

## **2.2. Что не должно решаться LLM**

LLM **не должен**:

* решать, можно ли блюдо при hard allergen,  
* финально определять безопасно/небезопасно,  
* считать расстояние,  
* применять бюджетные hard limits,  
* решать, открыто ли заведение,  
* определять попадание в обязательные продуктовые thresholds.

## **2.3. Что LLM может делать**

LLM **может**:

* парсить неструктурированное меню,  
* нормализовать ингредиенты,  
* извлекать аллергенные сигналы,  
* строить candidate explanations,  
* классифицировать атмосферу/тип блюд,  
* помогать в enrichment.

---

# **3\. Список сервисов**

Для MVP рекомендую 8 сервисов.

## **Основные runtime-сервисы**

1. `API Gateway`  
2. `User Profile Service`  
3. `Venue Catalog Service`  
4. `Menu Intelligence Service`  
5. `Recommendation Service`  
6. `Composer Service`  
7. `Action Link Service`  
8. `Feedback & Learning Service`

## **Вспомогательные async-сервисы**

9. `Ingestion Service`  
10. `Scoring Trace & Analytics Pipeline`

Для MVP часть можно держать в одном кодовом приложении, но **логически** границы должны быть такими.

---

# **4\. Границы ответственности сервисов**

## **4.1. API Gateway**

### **Отвечает за:**

* входящие клиентские запросы,  
* auth/session,  
* rate limit,  
* request validation,  
* orchestration верхнего уровня,  
* возврат финального ответа клиенту.

### **Не отвечает за:**

* ranking,  
* parsing,  
* scoring логики,  
* menu generation,  
* persistence бизнес-сущностей напрямую.

---

## **4.2. User Profile Service**

### **Отвечает за:**

* хранение профиля пользователя,  
* предпочтения,  
* ограничения,  
* favorite venues,  
* affinity aggregates,  
* текущую версию profile snapshot.

### **Не отвечает за:**

* каталог заведений,  
* ранжирование,  
* формирование ответа,  
* вычисление dish suitability на лету.

---

## **4.3. Venue Catalog Service**

### **Отвечает за:**

* заведения,  
* каналы перехода,  
* график работы,  
* базовые venue-tags,  
* avg check,  
* service metadata,  
* поиск кандидатов по гео/городу/статусу.

### **Не отвечает за:**

* parsing меню,  
* оценку ограничений пользователя,  
* ranking,  
* user history.

---

## **4.4. Menu Intelligence Service**

### **Отвечает за:**

* хранение активного меню,  
* блюда,  
* modifiers,  
* nutrition/allergen enrichment,  
* dish normalization,  
* confidence/risk signals на уровне блюда,  
* menu option candidate generation primitives.

### **Не отвечает за:**

* full venue ranking,  
* final response composition,  
* user profile logic.

---

## **4.5. Recommendation Service**

### **Отвечает за:**

* candidate generation,  
* hard filtering,  
* venue scoring,  
* familiar scoring,  
* exploration scoring,  
* shortlist generation.

### **Не отвечает за:**

* красивую композицию ответа,  
* финальный UI-shape,  
* CTA-link resolution,  
* feedback persistence.

---

## **4.6. Composer Service**

### **Отвечает за:**

* баланс familiar/new,  
* diversity constraints,  
* выбор финальных 3–4 карточек,  
* генерацию 2 menu options на карточку,  
* fit explanation,  
* final structured response model.

### **Не отвечает за:**

* raw catalog retrieval,  
* deep parsing блюд,  
* хранение профиля пользователя.

---

## **4.7. Action Link Service**

### **Отвечает за:**

* выбор primary CTA,  
* нормализацию ссылок,  
* fallback по каналам,  
* проверку наличия phone / maps / reservation / delivery entrypoints.

### **Не отвечает за:**

* ranking,  
* menu logic,  
* scoring.

---

## **4.8. Feedback & Learning Service**

### **Отвечает за:**

* прием feedback,  
* logging visit / meal outcome,  
* обновление affinity aggregates,  
* генерацию signals для re-ranking,  
* публикацию learning events.

### **Не отвечает за:**

* синхронный ответ на запрос “где поесть?”,  
* каталог,  
* menu parsing.

---

## **4.9. Ingestion Service**

### **Отвечает за:**

* загрузку данных по заведениям и меню,  
* website/QR/merchant/manual ingestion,  
* deduplication,  
* menu versioning,  
* запуск parsing/enrichment pipeline.

### **Не отвечает за:**

* runtime recommendation,  
* UI response,  
* user personalization.

---

# **5\. Минимальная deployment-реальность для MVP**

Чтобы не раздувать систему раньше времени:

## **Логические сервисы можно физически собрать так:**

### **Приложение 1**

* API Gateway  
* Recommendation Service  
* Composer Service

### **Приложение 2**

* User Profile Service  
* Feedback & Learning Service

### **Приложение 3**

* Venue Catalog Service  
* Menu Intelligence Service  
* Ingestion Service

Это нормальный компромисс:

* не монолит-свалка,  
* но и не 10 микросервисов ради моды.

---

# **6\. Синхронные и асинхронные потоки**

## **6.1. Синхронно должно работать**

То, что нужно пользователю “сейчас”:

* получение профиля,  
* candidate retrieval,  
* filtering,  
* scoring,  
* composition,  
* построение 2 menu options,  
* возврат ответа.

## **6.2. Асинхронно должно работать**

То, что не нужно блокировать UI:

* ingestion меню,  
* OCR/LLM parsing,  
* enrichment nutrition/allergens,  
* recompute affinity,  
* recompute venue metadata,  
* event shipping,  
* analytics aggregation,  
* A/B experiment logging.

---

# **7\. Главный runtime flow**

## **Сценарий: пользователь нажимает “Где сегодня поесть?”**

### **Step 1\. Client → API Gateway**

`POST /v1/recommendations/search`

### **Step 2\. API Gateway → User Profile Service**

Получить:

* preference profile,  
* restriction profile,  
* affinity summary,  
* familiar venues shortlist.

### **Step 3\. API Gateway → Venue Catalog Service**

Получить географический candidate pool:

* nearby/open/format-compatible venues.

### **Step 4\. API Gateway → Menu Intelligence Service**

Для candidate pool получить:

* menu coverage,  
* active dishes,  
* dish confidence,  
* restriction-ready metadata.

### **Step 5\. API Gateway → Recommendation Service**

Передать:

* user snapshot,  
* context,  
* candidate venues,  
* menu metadata.

Recommendation Service считает:

* hard filters,  
* VenueScore,  
* FamiliarScore,  
* ExplorationScore,  
* shortlist.

### **Step 6\. API Gateway → Composer Service**

Передать shortlist.

Composer Service:

* собирает 3–4 карточки,  
* балансирует familiar/new,  
* применяет diversity,  
* строит 2 menu options,  
* пишет risk/confidence/explanations.

### **Step 7\. API Gateway → Action Link Service**

Подставляет:

* primary CTA,  
* phone,  
* fallback link.

### **Step 8\. API Gateway → RecommendationResponse**

Сохраняет request/response/candidates/events.

### **Step 9\. API Gateway → Client**

Возвращает готовый ответ.

---

# **8\. API-контуры для клиента**

## **8.1. Recommendations API**

### **`POST /v1/recommendations/search`**

Основной endpoint.

### **Request**

{  
  "location": {  
    "lat": 55.7522,  
    "lon": 37.6156  
  },  
  "context": {  
    "time\_budget\_min": 35,  
    "budget\_limit\_rub": 1000,  
    "occasion\_type": "quick\_meal",  
    "service\_mode": "dine\_in",  
    "party\_size": 1,  
    "goal\_type": "light\_and\_safe"  
  },  
  "today\_constraints": \[  
    "no\_dairy"  
  \],  
  "query\_text": "Где сегодня можно быстро поесть без молочки?"  
}

### **Response**

{  
  "request\_id": "req\_123",  
  "summary": {  
    "title": "3 подходящих варианта рядом",  
    "subtitle": "2 надежных \+ 1 новое место под ваш запрос"  
  },  
  "results": \[  
    {  
      "venue\_id": "v\_1",  
      "venue\_name": "Joly",  
      "relationship\_type": "familiar",  
      "relationship\_label": "Ваше место",  
      "eta\_minutes": 8,  
      "avg\_check\_rub": 950,  
      "fit\_explanation\_short": "Рядом, быстро, есть блюда без молочки",  
      "fit\_explanation\_bullets": \[  
        "8 минут пешком",  
        "можно уложиться в 35 минут",  
        "есть 4 блюда без молочки",  
        "вы были здесь 6 раз за 2 месяца"  
      \],  
      "menu\_options": \[  
        {  
          "menu\_option\_id": "mo\_1",  
          "title": "Легкий белковый",  
          "total\_price\_rub": 860,  
          "total\_kcal": 540,  
          "total\_protein\_g": 38,  
          "items": \[  
            {"dish\_name": "Курица с рисом", "price\_rub": 620},  
            {"dish\_name": "Овощной салат", "price\_rub": 240}  
          \]  
        },  
        {  
          "menu\_option\_id": "mo\_2",  
          "title": "Сытный без перегруза",  
          "total\_price\_rub": 830,  
          "total\_kcal": 410,  
          "total\_protein\_g": 31,  
          "items": \[  
            {"dish\_name": "Салат с лососем", "price\_rub": 710},  
            {"dish\_name": "Вода", "price\_rub": 120}  
          \]  
        }  
      \],  
      "risk\_note": "Соусы лучше уточнить",  
      "confidence\_level": "high",  
      "primary\_cta": {  
        "type": "open\_in\_2gis",  
        "url": "https://..."  
      },  
      "phone\_number": "+7..."  
    }  
  \]  
}

---

## **8.2. Venue details API**

### **`GET /v1/venues/{venue_id}`**

Возвращает подробную карточку места.

### **Нужен для:**

* второго экрана,  
* просмотра остальных блюд,  
* дополнительных каналов,  
* extended explanation.

---

## **8.3. Feedback API**

### **`POST /v1/feedback/venue-selection`**

Пользователь выбрал заведение.

### **`POST /v1/feedback/menu-option-selection`**

Пользователь выбрал набор.

### **`POST /v1/feedback/meal-outcome`**

Пользователь дал оценку после еды.

---

## **8.4. User profile API**

### **`GET /v1/profile`**

Получить профиль.

### **`PUT /v1/profile/preferences`**

Обновить предпочтения.

### **`PUT /v1/profile/restrictions`**

Обновить ограничения.

### **`POST /v1/profile/favorites/venues`**

Добавить любимое место.

### **`DELETE /v1/profile/favorites/venues/{venue_id}`**

Убрать из любимых.

---

# **9\. Internal service APIs**

Ниже — логические контракты между сервисами.

---

## **9.1. User Profile Service API**

### **`GET /internal/profile-snapshot/{user_id}`**

Возвращает готовый snapshot для ранжирования.

### **Response**

{  
  "user\_id": "u\_1",  
  "preferences\_version": 5,  
  "restrictions\_version": 3,  
  "preferences": {  
    "budget\_min\_rub": 500,  
    "budget\_max\_rub": 1200,  
    "preferred\_cuisines": \["asian", "european"\],  
    "novelty\_preference\_level": 0.45,  
    "speed\_bias\_level": 0.7,  
    "protein\_bias\_level": 0.6  
  },  
  "restrictions": {  
    "hard\_allergens": \[\],  
    "hard\_excluded\_ingredients": \[\],  
    "soft\_excluded\_ingredients": \["milk"\],  
    "diet\_tags": \["dairy\_free\_preference"\],  
    "safe\_mode\_enabled": false  
  },  
  "affinity\_summary": {  
    "favorite\_venue\_ids": \["v\_1", "v\_7"\],  
    "top\_familiar\_venue\_ids": \["v\_1", "v\_3", "v\_7"\]  
  }  
}

---

## **9.2. Venue Catalog Service API**

### **`POST /internal/venues/search-nearby`**

Поиск кандидатов по гео и базовым параметрам.

### **Request**

{  
  "location": {"lat": 55.7522, "lon": 37.6156},  
  "radius\_meters": 1800,  
  "service\_mode": "dine\_in",  
  "open\_at": "2026-03-25T13:10:00+03:00",  
  "limit": 100  
}

### **Response**

* список venue-кандидатов с базовыми полями.

---

## **9.3. Menu Intelligence Service API**

### **`POST /internal/menu/batch-coverage`**

Возвращает condensed metadata по меню для списка venue\_ids.

### **Request**

{  
  "venue\_ids": \["v\_1", "v\_2", "v\_3"\],  
  "user\_restrictions": {  
    "soft\_excluded\_ingredients": \["milk"\],  
    "hard\_allergens": \[\]  
  },  
  "goal\_type": "light\_and\_safe"  
}

### **Response**

{  
  "coverage": \[  
    {  
      "venue\_id": "v\_1",  
      "active\_menu\_id": "m\_18",  
      "valid\_dish\_count": 12,  
      "valid\_combo\_count": 7,  
      "coverage\_score": 0.82,  
      "menu\_confidence": 0.88,  
      "risk\_flags": \["sauce\_uncertain"\]  
    }  
  \]  
}

---

## **9.4. Recommendation Service API**

### **`POST /internal/recommendations/rank`**

Главный scoring endpoint.

### **Request**

* user snapshot,  
* context,  
* venue candidates,  
* menu coverage metadata.

### **Response**

{  
  "request\_trace\_id": "trace\_1",  
  "shortlist": \[  
    {  
      "venue\_id": "v\_1",  
      "venue\_score": 0.79,  
      "familiar\_score": 0.84,  
      "exploration\_score": 0.22,  
      "relationship\_type": "familiar",  
      "component\_scores": {  
        "distance\_score": 0.90,  
        "budget\_fit\_score": 0.82,  
        "context\_fit\_score": 0.78,  
        "menu\_coverage\_score": 0.84,  
        "restriction\_safety\_score": 0.81,  
        "preference\_match\_score": 0.76,  
        "reliability\_score": 0.88,  
        "service\_fit\_score": 0.72,  
        "personal\_affinity\_score": 0.94  
      },  
      "hard\_filter\_fail\_reasons": \[\]  
    }  
  \]  
}

---

## **9.5. Composer Service API**

### **`POST /internal/composer/build-response`**

Принимает shortlist и возвращает финальную композицию.

### **Делает:**

* balance,  
* diversity,  
* 2 menu options,  
* explanation text structure,  
* risk/confidence packaging.

### **Response**

{  
  "composition\_summary": {  
    "total\_results": 3,  
    "familiar\_count": 2,  
    "new\_count": 1  
  },  
  "results": \[  
    {  
      "venue\_id": "v\_1",  
      "position": 1,  
      "relationship\_type": "familiar",  
      "relationship\_label": "Ваше место",  
      "menu\_options": \[  
        {  
          "title": "Легкий белковый",  
          "total\_price\_rub": 860  
        },  
        {  
          "title": "Сытный без перегруза",  
          "total\_price\_rub": 830  
        }  
      \],  
      "risk\_note": "Соусы лучше уточнить",  
      "confidence\_level": "high"  
    }  
  \]  
}

---

## **9.6. Action Link Service API**

### **`POST /internal/action-links/resolve`**

Находит лучший CTA на карточку.

### **Правило для MVP**

Возвращает только один primary CTA.

### **Response**

{  
  "venue\_id": "v\_1",  
  "primary\_cta": {  
    "type": "open\_in\_2gis",  
    "url": "https://..."  
  },  
  "phone\_number": "+7..."  
}

---

# **10\. Асинхронные pipelines**

## **10.1. Menu ingestion pipeline**

### **Источники**

* сайт заведения,  
* merchant upload,  
* QR menu,  
* агрегатор,  
* ручной ввод.

### **Flow**

1. `menu_source_received`  
2. raw storage  
3. parse  
4. normalize  
5. enrich  
6. confidence scoring  
7. version save  
8. publish `menu_updated`

---

## **10.2. Affinity recompute pipeline**

### **Запускается по событиям**

* выбор заведения,  
* выбор menu option,  
* feedback,  
* confirmed visit.

### **Flow**

1. consume events  
2. recompute user\_venue\_affinity  
3. recompute user\_dish\_affinity  
4. publish `affinity_updated`

---

## **10.3. Venue metadata enrichment pipeline**

Заполняет:

* cuisine tags,  
* atmosphere tags,  
* speed hints,  
* meeting-friendliness,  
* quietness estimates.

---

# **11\. Event bus / message contracts**

Для async-сценариев нужен event bus.

## **Рекомендуемые доменные события**

* `menu.updated`  
* `dish.updated`  
* `user.profile.updated`  
* `user.restrictions.updated`  
* `recommendation.response.created`  
* `recommendation.venue.selected`  
* `recommendation.menu_option.selected`  
* `visit.confirmed`  
* `meal.feedback.submitted`  
* `affinity.updated`

## **Минимальный payload события**

* `event_id`  
* `event_name`  
* `occurred_at`  
* `entity_type`  
* `entity_id`  
* `user_id` nullable  
* `request_id` nullable  
* `payload`

---

# **12\. Service ownership по решениям**

Это критично, чтобы потом не было каши.

## **Кто принимает решение о hard filters**

**Recommendation Service**

## **Кто решает familiar/new**

**Recommendation Service** считает score,  
**Composer Service** решает композицию.

## **Кто строит 2 menu options**

**Composer Service**, используя данные **Menu Intelligence Service**.

## **Кто считает confidence блюда**

**Menu Intelligence Service**

## **Кто считает confidence карточки**

**Composer Service**, на основе downstream signals.

## **Кто формирует explanation**

**Composer Service**

## **Кто выбирает CTA**

**Action Link Service**

## **Кто обновляет affinity**

**Feedback & Learning Service**

---

# **13\. SLA и latency budget**

Для продукта “где поесть сейчас” ответ должен быть быстрым.

## **Целевой SLA**

* p50: до **800 мс**  
* p95: до **1800 мс**  
* p99: до **3000 мс**

## **Разбивка latency budget**

* API Gateway orchestration: 100–150 мс  
* Profile snapshot: 80–120 мс  
* Venue candidate retrieval: 120–200 мс  
* Menu coverage batch: 120–250 мс  
* Recommendation ranking: 120–250 мс  
* Composer: 120–300 мс  
* Action links: 50–100 мс

## **Важный вывод**

Composer нельзя делать тяжелым LLM-вызовом на каждый запрос.  
Иначе UX умрет.

---

# **14\. Fallback behavior**

## **14.1. Если недоступен User Profile Service**

Использовать:

* cached profile snapshot,  
* либо anonymous defaults.

## **14.2. Если недоступен Menu Intelligence Service**

Можно показать только те места, где:

* высокая catalog confidence,  
* есть cached menu coverage.

Иначе лучше уменьшить количество карточек, чем выдать мусор.

## **14.3. Если недоступен Action Link Service**

Показывать:

* phone,  
* fallback maps link из Venue Catalog.

## **14.4. Если Composer не смог собрать 3 карточки**

Разрешить:

* 2 карточки высокого качества.

---

# **15\. Caching strategy**

## **Что кэшировать**

### **Можно**

* profile snapshot на короткое время,  
* venue nearby results,  
* menu coverage summary,  
* CTA resolution,  
* active menu digest.

### **Нельзя бездумно кэшировать**

* final response целиком на долгий срок,  
* live availability,  
* time-sensitive open/closed state без TTL.

## **Рекомендуемый TTL**

* profile snapshot: 5–15 минут  
* venue nearby search: 2–5 минут  
* menu coverage summary: 5–15 минут  
* action link resolution: 1 день  
* open/closed state: 1–5 минут

---

# **16\. Versioning API**

## **Публичное API**

Версионировать через `/v1/`

## **Внутренние scoring/composer профили**

Версионировать в payload:

* `ranking_profile_version`  
* `composer_profile_version`  
* `response_version`

## **Зачем**

Чтобы:

* откатывать модель,  
* проводить A/B,  
* разбирать инциденты.

---

# **17\. Безопасность и доступ**

## **Публичные клиентские методы**

Требуют user/session auth.

## **Internal APIs**

Только service-to-service auth:

* mTLS / signed tokens / service identity.

## **Ограничить доступ к чувствительным данным**

Особенно:

* restriction profile,  
* геолокация,  
* affinity history,  
* feedback.

---

# **18\. Observability**

## **Логи**

Нужны structured logs по:

* request\_id  
* user\_id  
* trace\_id  
* service\_name  
* latency  
* fallback flags

## **Metrics**

По каждому сервису:

* request count  
* error rate  
* timeout rate  
* p50/p95/p99 latency  
* cache hit rate

## **Traces**

Нужен end-to-end trace для одного recommendation request.

Иначе дебажить pipeline будет больно.

---

# **19\. Acceptance criteria**

## **AC-1**

Клиентский endpoint `POST /v1/recommendations/search` должен возвращать финальный ответ без обращения клиента к внутренним сервисам напрямую.

## **AC-2**

Логика профиля, каталога, меню, ranking, composition и feedback должна быть логически разделена по сервисным границам.

## **AC-3**

Recommendation Service должен принимать решение о hard filters и scoring.

## **AC-4**

Composer Service должен принимать решение о финальной композиции и двух menu options.

## **AC-5**

Action Link Service должен возвращать ровно один primary CTA для карточки в MVP.

## **AC-6**

Асинхронные процессы ingestion/enrichment/affinity update не должны блокировать пользовательский ответ.

## **AC-7**

Каждый recommendation request должен иметь traceable pipeline:

* request  
* candidate retrieval  
* scoring  
* composition  
* response  
* feedback.

## **AC-8**

Система должна иметь fallback-режимы при частичной деградации downstream-сервисов.

---

# **20\. Рекомендуемая MVP-архитектура без лишней боли**

## **Делать так**

### **Runtime**

* один публичный backend  
* внутри него:  
  * profile module  
  * recommendation module  
  * composer module

### **Catalog layer**

* отдельный catalog/menu backend

### **Async layer**

* ingestion worker  
* feedback/analytics worker

## **Не делать пока**

* отдельный микросервис на каждую таблицу,  
* LLM в синхронном критическом пути,  
* сложный service mesh ради 500 пользователей.

---

# **21\. Жесткий практический вывод**

Правильное разделение такое:

* **User Profile Service** знает пользователя  
* **Venue Catalog Service** знает места  
* **Menu Intelligence Service** знает блюда  
* **Recommendation Service** знает, что релевантно  
* **Composer Service** знает, как собрать лучший ответ  
* **Action Link Service** знает, куда вести пользователя  
* **Feedback & Learning Service** знает, чему система научилась

Если смешать это в одну “умную функцию”, потом будет невозможно:

* дебажить,  
* масштабировать,  
* тестировать,  
* делать A/B,  
* контролировать качество.