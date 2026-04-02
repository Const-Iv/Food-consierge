# **PRD-блок: Data Model & Event Schema Spec**

## **1\. Назначение**

Этот блок описывает:

* какие сущности нужны продукту,  
* какие поля должны храниться,  
* как связаны пользователь, заведение, меню, блюдо, запрос и рекомендация,  
* какие события логировать,  
* как хранить confidence, risk и историю выбора.

Цель: чтобы команда могла без фантазий спроектировать:

* БД,  
* API,  
* аналитику,  
* recommendation pipeline,  
* feedback loop.

---

# **2\. Принципы модели данных**

## **2.1. Разделяем 4 уровня данных**

Нужно хранить отдельно:

1. **User layer**  
   Кто пользователь, что ему подходит, что он любит, какие у него ограничения.  
2. **Catalog layer**  
   Что мы знаем о заведениях, меню, блюдах, ценах, ингредиентах.  
3. **Decision layer**  
   Что пользователь запросил в конкретный момент, что система посчитала и что показала.  
4. **Learning layer**  
   Что пользователь реально выбрал, как оценил, чему система на этом научилась.

---

## **2.2. Жестко разделяем:**

* **факты**,  
* **оценки модели**,  
* **предположения**.

### **Пример**

Факт:

* цена блюда 620 ₽

Оценка модели:

* блюдо вероятно подходит под low dairy

Предположение:

* пользовательу, скорее всего, понравится это блюдо

Это нельзя смешивать в одном поле.

---

# **3\. Базовые сущности**

Нужны 10 основных сущностей:

1. `User`  
2. `UserPreferenceProfile`  
3. `UserRestrictionProfile`  
4. `Venue`  
5. `VenueChannel`  
6. `Menu`  
7. `Dish`  
8. `DishModifier`  
9. `RecommendationRequest`  
10. `RecommendationResponse`

И 8 служебных:

11. `RecommendationCandidate`  
12. `MenuOption`  
13. `MenuOptionItem`  
14. `UserVenueAffinity`  
15. `UserDishAffinity`  
16. `VisitEvent`  
17. `MealFeedback`  
18. `DataConfidenceSnapshot`

---

# **4\. Основные таблицы**

## **4.1. `users`**

Базовая карточка пользователя.

### **Поля**

* `id`  
* `created_at`  
* `updated_at`  
* `status`  
* `city_id`  
* `home_geo_hash` nullable  
* `work_geo_hash` nullable  
* `default_language`  
* `timezone`  
* `onboarding_completed`  
* `is_premium`  
* `last_active_at`

### **Не хранить без крайней необходимости**

* медицинские диагнозы как свободный текст  
* “социальный статус”  
* лишние чувствительные данные

---

## **4.2. `user_preference_profiles`**

Вкусовые и поведенческие предпочтения.

### **Поля**

* `id`  
* `user_id`  
* `version`  
* `budget_min_rub`  
* `budget_max_rub`  
* `preferred_cuisines` JSONB  
* `disliked_cuisines` JSONB  
* `preferred_meal_types` JSONB  
* `preferred_atmosphere_tags` JSONB  
* `preferred_service_modes` JSONB  
* `spice_tolerance_level`  
* `novelty_preference_level`  
* `healthy_bias_level`  
* `speed_bias_level`  
* `protein_bias_level`  
* `updated_at`

### **Примечание**

Это не “истина”, а **текущее представление о предпочтениях**.

---

## **4.3. `user_restriction_profiles`**

Жесткие и мягкие ограничения.

### **Поля**

* `id`  
* `user_id`  
* `version`  
* `hard_allergens` JSONB  
* `hard_excluded_ingredients` JSONB  
* `soft_excluded_ingredients` JSONB  
* `diet_tags` JSONB  
* `nutrition_goals` JSONB  
* `safe_mode_enabled`  
* `dairy_free`  
* `gluten_free`  
* `sugar_sensitive`  
* `vegetarian`  
* `vegan`  
* `halal_preference`  
* `fodmap_sensitive`  
* `notes_structured` JSONB  
* `updated_at`

### **Важно**

Хранить в **структурированном** виде, а не простым текстом.

---

## **4.4. `venues`**

Карточка заведения.

### **Поля**

* `id`  
* `external_source_id`  
* `source_system`  
* `name`  
* `normalized_name`  
* `city_id`  
* `lat`  
* `lon`  
* `address_text`  
* `phone_primary`  
* `website_url`  
* `avg_check_rub`  
* `price_band`  
* `cuisine_tags` JSONB  
* `atmosphere_tags` JSONB  
* `service_mode_tags` JSONB  
* `family_friendly`  
* `meeting_friendly`  
* `quietness_level`  
* `service_speed_level`  
* `status`  
* `created_at`  
* `updated_at`

---

## **4.5. `venue_channels`**

Куда можно вести пользователя.

### **Поля**

* `id`  
* `venue_id`  
* `channel_type`  
  * `2gis`  
  * `yandex_maps`  
  * `website`  
  * `delivery`  
  * `reservation`  
* `channel_url`  
* `is_primary`  
* `is_active`  
* `updated_at`

### **Для MVP**

Один `primary`:

* либо `2gis`  
* либо `yandex_maps`

---

## **4.6. `venue_hours`**

График работы.

### **Поля**

* `id`  
* `venue_id`  
* `weekday`  
* `open_time_local`  
* `close_time_local`  
* `is_closed`  
* `special_rules` JSONB  
* `updated_at`

---

## **4.7. `menus`**

Версия меню заведения.

### **Поля**

* `id`  
* `venue_id`  
* `source_type`  
  * `merchant`  
  * `website_parse`  
  * `ocr`  
  * `aggregator`  
  * `manual`  
* `source_ref`  
* `menu_version`  
* `currency`  
* `is_active`  
* `captured_at`  
* `parsed_at`  
* `valid_from`  
* `valid_to`  
* `freshness_score`  
* `confidence_score`  
* `updated_at`

### **Важно**

Меню должно быть **версируемым**.  
Не перезаписывать без следа.

---

## **4.8. `dishes`**

Карточка блюда.

### **Поля**

* `id`  
* `menu_id`  
* `venue_id`  
* `category_id`  
* `name`  
* `normalized_name`  
* `description`  
* `portion_size_g`  
* `price_rub`  
* `currency`  
* `ingredients_structured` JSONB  
* `allergens_structured` JSONB  
* `diet_tags` JSONB  
* `nutrition_kcal`  
* `protein_g`  
* `fat_g`  
* `carbs_g`  
* `sugar_g` nullable  
* `fiber_g` nullable  
* `confidence_score`  
* `availability_status`  
* `is_active`  
* `updated_at`

---

## **4.9. `dish_modifiers`**

Модификаторы блюда.

### **Поля**

* `id`  
* `dish_id`  
* `modifier_type`  
  * remove  
  * add  
  * swap  
  * sauce\_choice  
  * side\_choice  
* `name`  
* `price_delta_rub`  
* `impact_on_nutrition` JSONB  
* `impact_on_allergens` JSONB  
* `is_recommended_for_restrictions`  
* `confidence_score`

---

## **4.10. `recommendation_requests`**

Снимок запроса пользователя.

### **Поля**

* `id`  
* `user_id`  
* `session_id`  
* `requested_at`  
* `lat`  
* `lon`  
* `time_budget_min`  
* `budget_limit_rub`  
* `occasion_type`  
* `service_mode`  
* `goal_type`  
* `party_size`  
* `today_constraints` JSONB  
* `query_text`  
* `context_snapshot` JSONB  
* `ranking_profile_version`  
* `composer_profile_version`

### **Это критично**

Нужно сохранять **именно тот контекст**, на котором была сделана рекомендация.

---

## **4.11. `recommendation_responses`**

Итог ответа системы.

### **Поля**

* `id`  
* `request_id`  
* `generated_at`  
* `total_results`  
* `familiar_count`  
* `new_count`  
* `response_version`  
* `composition_summary` JSONB  
* `fallback_flags` JSONB

---

## **4.12. `recommendation_candidates`**

Все кандидаты, которые система оценивала.

### **Поля**

* `id`  
* `request_id`  
* `venue_id`  
* `stage`  
* `passed_hard_filters`  
* `hard_filter_fail_reasons` JSONB  
* `venue_score`  
* `familiar_score`  
* `exploration_score`  
* `relationship_type`  
* `distance_score`  
* `budget_fit_score`  
* `context_fit_score`  
* `menu_coverage_score`  
* `restriction_safety_score`  
* `preference_match_score`  
* `reliability_score`  
* `service_fit_score`  
* `personal_affinity_score`  
* `diversity_penalty`  
* `final_composer_score`  
* `selected_for_response`  
* `selected_position`

### **Это таблица не для UI, а для:**

* дебага,  
* аналитики,  
* offline tuning.

---

## **4.13. `menu_options`**

Готовый набор заказа внутри конкретного ответа.

### **Поля**

* `id`  
* `response_id`  
* `venue_id`  
* `option_rank`  
* `option_title`  
* `option_role`  
  * lighter  
  * filling  
  * safest  
  * cheapest  
  * meeting\_friendly  
  * fastest  
* `total_price_rub`  
* `total_kcal`  
* `total_protein_g`  
* `total_fat_g`  
* `total_carbs_g`  
* `option_score`  
* `risk_note`  
* `confidence_score`

---

## **4.14. `menu_option_items`**

Позиции внутри набора.

### **Поля**

* `id`  
* `menu_option_id`  
* `dish_id`  
* `item_rank`  
* `dish_name_snapshot`  
* `price_rub_snapshot`  
* `modifier_snapshot` JSONB  
* `nutrition_snapshot` JSONB  
* `risk_snapshot` JSONB

### **Почему snapshot**

Меню меняется.  
А рекомендация должна быть воспроизводима постфактум.

---

# **5\. Сущности обучения и персонализации**

## **5.1. `user_venue_affinity`**

Агрегированная связь пользователя с заведением.

### **Поля**

* `id`  
* `user_id`  
* `venue_id`  
* `is_explicit_favorite`  
* `visit_count_30d`  
* `visit_count_90d`  
* `last_visit_at`  
* `recommendation_accept_count`  
* `positive_feedback_count`  
* `negative_feedback_count`  
* `historical_fit_consistency`  
* `affinity_score`  
* `updated_at`

---

## **5.2. `user_dish_affinity`**

Агрегированная связь пользователя с блюдами/типами блюд.

### **Поля**

* `id`  
* `user_id`  
* `dish_cluster_id` или `dish_signature`  
* `like_score`  
* `avoid_score`  
* `times_chosen`  
* `last_chosen_at`  
* `goal_contexts` JSONB  
* `updated_at`

---

## **5.3. `visits`**

Факт посещения / заказа.

### **Поля**

* `id`  
* `user_id`  
* `venue_id`  
* `request_id` nullable  
* `response_id` nullable  
* `visit_started_at`  
* `visit_confirmed_at`  
* `visit_source`  
  * clicked\_cta  
  * manual\_log  
  * imported  
  * inferred  
* `service_mode`  
* `is_recommendation_driven`

---

## **5.4. `meal_feedback`**

Обратная связь после еды.

### **Поля**

* `id`  
* `user_id`  
* `venue_id`  
* `response_id`  
* `menu_option_id` nullable  
* `rating_overall`  
* `rating_taste`  
* `rating_fit`  
* `rating_speed`  
* `rating_value`  
* `felt_heavy` boolean  
* `felt_safe` boolean nullable  
* `would_repeat` boolean  
* `free_text_feedback` nullable  
* `submitted_at`

---

# **6\. Confidence и risk model**

## **6.1. Зачем выносить отдельно**

Confidence меняется:

* при обновлении меню,  
* при смене источника,  
* при ручной модерации,  
* при конфликте данных.

Его нельзя зашивать один раз навсегда.

---

## **6.2. `data_confidence_snapshots`**

Снимок уверенности для сущности на момент расчета.

### **Поля**

* `id`  
* `entity_type`  
  * venue  
  * menu  
  * dish  
  * menu\_option  
* `entity_id`  
* `source_type`  
* `freshness_score`  
* `completeness_score`  
* `structure_score`  
* `nutrition_quality_score`  
* `allergen_quality_score`  
* `overall_confidence_score`  
* `risk_flags` JSONB  
* `created_at`

---

## **6.3. Risk flags**

Хранить как структуру, а не текст.

### **Примеры**

* `sauce_uncertain`  
* `ingredient_list_incomplete`  
* `nutrition_estimated`  
* `menu_outdated`  
* `possible_cross_contact`  
* `modifier_unknown`

---

# **7\. Event schema: что логируем**

Нужен event-log, а не только таблицы состояния.

## **7.1. Базовые события**

Минимум 12 событий:

1. `recommendation_request_created`  
2. `candidate_generated`  
3. `candidate_filtered_out`  
4. `candidate_scored`  
5. `response_composed`  
6. `response_shown`  
7. `venue_card_opened`  
8. `menu_option_expanded`  
9. `primary_cta_clicked`  
10. `phone_clicked`  
11. `visit_confirmed`  
12. `meal_feedback_submitted`

---

## **7.2. Стандартная структура event**

У каждого события должны быть:

* `event_id`  
* `event_name`  
* `event_time`  
* `user_id`  
* `session_id`  
* `request_id`  
* `response_id` nullable  
* `venue_id` nullable  
* `menu_option_id` nullable  
* `client_platform`  
* `app_version`  
* `payload` JSONB

---

# **8\. Payload ключевых событий**

## **8.1. `recommendation_request_created`**

### **payload**

* location  
* budget\_limit  
* time\_budget  
* service\_mode  
* occasion\_type  
* today\_constraints  
* query\_text  
* profile\_versions\_used

---

## **8.2. `candidate_scored`**

### **payload**

* venue\_score  
* familiar\_score  
* exploration\_score  
* all component scores  
* confidence  
* selected\_for\_response

---

## **8.3. `response_shown`**

### **payload**

* total\_results  
* familiar\_count  
* new\_count  
* result\_venue\_ids  
* result\_positions  
* response\_version  
* fallback\_flags

---

## **8.4. `venue_card_opened`**

### **payload**

* venue\_id  
* card\_position  
* relationship\_type  
* venue\_score  
* time\_since\_response\_ms

---

## **8.5. `menu_option_expanded`**

### **payload**

* venue\_id  
* menu\_option\_id  
* option\_rank  
* option\_role  
* total\_price  
* total\_kcal

---

## **8.6. `primary_cta_clicked`**

### **payload**

* venue\_id  
* cta\_type  
* card\_position  
* relationship\_type

---

## **8.7. `meal_feedback_submitted`**

### **payload**

* venue\_id  
* chosen\_menu\_option\_id  
* ratings  
* safety\_signal  
* repeat\_intent

---

# **9\. Нормализация vs JSONB**

## **Что лучше хранить нормализованно**

* users  
* venues  
* menus  
* dishes  
* requests  
* responses  
* candidates  
* visits  
* feedback

## **Что допустимо хранить в JSONB**

* cuisine\_tags  
* atmosphere\_tags  
* hard exclusions  
* risk\_flags  
* fit explanation bullets  
* context snapshot  
* modifier snapshot

## **Правило**

Если поле:

* участвует в фильтрах,  
* сортировках,  
* join’ах,  
* аналитике,

его лучше не прятать целиком в JSONB.

---

# **10\. Версионирование**

## **10.1. Что обязательно версионировать**

* user preference profile  
* user restriction profile  
* ranking formula version  
* composer version  
* menu version  
* confidence snapshot version  
* response version

## **10.2. Зачем**

Чтобы можно было ответить на вопросы:

* почему система тогда так рекомендовала,  
* что поменялось после релиза,  
* какой ranking profile дал лучший conversion.

---

# **11\. Индексы и ключи**

## **Ключевые индексы**

### **`venues`**

* `(city_id, status)`  
* geo index по `(lat, lon)`

### **`menus`**

* `(venue_id, is_active)`  
* `(venue_id, menu_version)`

### **`dishes`**

* `(venue_id, is_active)`  
* `(menu_id)`  
* GIN по `diet_tags`  
* GIN по `allergens_structured`

### **`recommendation_requests`**

* `(user_id, requested_at desc)`

### **`recommendation_candidates`**

* `(request_id)`  
* `(request_id, selected_for_response)`

### **`user_venue_affinity`**

* `(user_id, affinity_score desc)`

### **`events`**

* `(user_id, event_time desc)`  
* `(request_id)`  
* `(event_name, event_time)`

---

# **12\. Рекомендуемое хранилище по слоям**

## **OLTP база**

Например Postgres.

Туда:

* users  
* venues  
* menus  
* dishes  
* requests  
* responses  
* visits  
* feedback

## **Event storage / analytics**

Например ClickHouse / BigQuery / Snowflake.

Туда:

* raw events  
* scoring traces  
* response exposure  
* behavioral analytics

## **Search / retrieval**

Если нужен быстрый поиск по меню и тегам:

* OpenSearch / Elasticsearch / pgvector / hybrid layer

---

# **13\. Privacy и чувствительные данные**

## **13.1. Что считать чувствительным**

* аллергии  
* ограничения по здоровью  
* геолокация  
* история посещений  
* health-linked preferences

## **13.2. Обязательные правила**

* минимизация данных  
* явное согласие на чувствительные поля  
* удаляемость профиля  
* разделение user-facing и internal notes  
* аудит доступа к чувствительным полям

## **13.3. Не хранить без нужды**

* диагнозы свободным текстом  
* ненужные биометрические данные  
* слишком точные персональные медицинские комментарии

---

# **14\. Snapshot strategy**

## **Что обязательно снапшотить в момент ответа**

* текущий request context  
* ranking version  
* candidate scores  
* финальный список мест  
* меню-варианты с ценами и макросами  
* risk/confidence

Иначе потом нельзя будет:

* разбирать ошибки,  
* обучать ranking,  
* объяснять поведение системы.

---

# **15\. Связи сущностей**

## **Главные связи**

* `users 1:N recommendation_requests`  
* `recommendation_requests 1:1 recommendation_responses`  
* `recommendation_requests 1:N recommendation_candidates`  
* `venues 1:N menus`  
* `menus 1:N dishes`  
* `recommendation_responses 1:N menu_options`  
* `menu_options 1:N menu_option_items`  
* `users 1:N visits`  
* `users 1:N meal_feedback`  
* `users 1:N user_venue_affinity`

---

# **16\. Минимальный ER-срез для MVP**

Если урезать до практичного старта, достаточно таких таблиц:

* `users`  
* `user_preference_profiles`  
* `user_restriction_profiles`  
* `venues`  
* `venue_channels`  
* `menus`  
* `dishes`  
* `recommendation_requests`  
* `recommendation_responses`  
* `recommendation_candidates`  
* `menu_options`  
* `menu_option_items`  
* `user_venue_affinity`  
* `meal_feedback`  
* `events`

Этого хватит, чтобы:

* работать,  
* логировать,  
* учиться,  
* дебажить.

---

# **17\. Acceptance criteria**

## **AC-1**

Система должна хранить отдельные сущности для:

* пользователя,  
* ограничений,  
* заведений,  
* меню,  
* блюд,  
* запросов,  
* ответов,  
* кандидатов,  
* menu options,  
* feedback.

## **AC-2**

Каждый `recommendation_request` должен хранить snapshot контекста.

## **AC-3**

Каждый `recommendation_response` должен быть воспроизводим:

* список мест,  
* их позиции,  
* scores,  
* menu options,  
* risk,  
* confidence.

## **AC-4**

Каждый выбранный menu option должен храниться как snapshot, а не только ссылкой на текущее меню.

## **AC-5**

Система должна логировать ключевые product events.

## **AC-6**

Confidence и risk должны храниться структурированно.

## **AC-7**

Все scoring/composer алгоритмы должны быть версионируемыми.

---

# **18\. Жесткий практический вывод**

Если сделать слабую модель данных, сломается все:

* ranking,  
* аналитика,  
* объяснимость,  
* обучение на фидбэке,  
* расследование ошибок.

Поэтому основа должна быть такой:

### **Каталог**

`Venue / Menu / Dish`

### **Контекст решения**

`RecommendationRequest / Candidate / Response`

### **Персонализация**

`UserProfile / RestrictionProfile / UserVenueAffinity`

### **Обучение**

`Visit / MealFeedback / EventLog`

