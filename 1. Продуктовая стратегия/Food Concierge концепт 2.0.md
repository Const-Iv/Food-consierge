# **Food Concierge v2.0 consolidated**

---

## **1\. Суть продукта**

**Food Concierge** — персональная система принятия решений о еде вне дома.

Отвечает на вопрос:  
**«Где мне поесть сейчас и что именно там взять?»**

Учитывает:

* геолокацию  
* время  
* бюджет  
* контекст (встреча / быстро / с детьми и т.д.)  
* предпочтения  
* ограничения по здоровью  
* цели по питанию  
* историю пользователя  
  ---

  ## **2\. Позиционирование**

  ### **Формула**

Не:

* поиск ресторанов  
* диетолог  
* агрегатор доставки

А:  
**Personal Food OS / Decision Infrastructure for Eating Out**

---

### **Обещание пользователю**

Открой приложение → получи 3 лучших варианта → сразу увидишь, что взять

---

### **Ключевое отличие**

У конкурентов:

* сначала выбор ресторана → потом блюда

Здесь:

1. система выбирает места  
2. внутри — блюда  
3. объясняет выбор \+ риски \+ уверенность  
   ---

   ## **3\. Главный JTBD**

**Когда я хочу поесть вне дома — помоги быстро выбрать место и конкретное блюдо, подходящее именно сейчас.**

Под-JTBD:

* 35 минут и встреча  
* без молочки  
* уложиться в бюджет  
* белковый ужин  
* с ребенком / клиентом  
* минимизировать риск  
  ---

  ## **4\. Категория продукта**

**Decision OS, а не discovery.**

Единица ценности:

### **Meal Decision Package**

* место  
* почему подходит  
* 2–3 варианта заказа  
* сумма / КБЖУ / белок / риск  
* уровень уверенности  
* 1 CTA  
* пост-фидбек  
  ---

  ## **5\. Почему это имеет смысл**

Рынок уже имеет:

* dietary personalization (Picknic)  
* menu scanning (Menu AI, Forkr)  
* POI инфраструктуру (Foursquare API)  
* health-данные (HealthKit)

**Вывод:**  
Не делать очередной tool → делать **decision engine**:

1. куда пойти  
2. что взять  
3. почему  
4. насколько надежно  
   ---

   ## **6\. Целевая аудитория**

   ### **ICP 1 — основной**

* 25–45  
* едят вне дома 3+ раза/нед  
* ценят время

  ### **ICP 2 — ограничения**

* аллергии  
* ЖКТ  
* диеты  
* спорт / цели

  ### **ICP 3 — B2B2C**

* сети  
* корпоративное питание  
* superapp  
  ---

  ## **7\. Идеальный UX (целевая модель)**

  ### **7.1 Instant**

* 2 familiar  
* 1 new  
* готовые заказы  
* 1 CTA

  ### **7.2 Proactive**

* уведомления по контексту  
* предупреждения (перегруз / stale menu)

  ### **7.3 Routine**

* паттерны:  
  * обед  
  * ужин  
  * тренировка

  ### **7.4 Group**

* команда / семья / пара  
* компромисс

  ### **7.5 Safety**

* жесткий фильтр  
* высокий confidence  
* risk-first логика  
  ---

  ## **8\. Контекст решения**

Сервис отвечает на:

* где я  
* сколько времени  
* бюджет  
* с кем  
* ограничения  
* привычки  
* когда familiar / когда new  
  ---

  ## **9\. Стандарт ответа (ядро продукта)**

  ### **3–4 карточки:**

* 1–2 familiar (если проходят порог)  
* 1–2 new

  ### **В каждой карточке:**

* название \+ статус (familiar/new)  
* ETA  
* чек  
* объяснение (под текущий запрос)  
* 2 варианта заказа  
* итоговая сумма  
* КБЖУ (желательно)  
* риск  
* confidence  
* 1 CTA (например, 2ГИС)  
* телефон  
  ---

  ## **10\. Recommendation Engine**

  ### **Place Score**

Формула:

`Place Score = W1*distance + W2*fit_to_budget + W3*fit_to_context + W4*menu_coverage + W5*health_safety + W6*preference_match + W7*reliability + W8*popularity/personal_history`

* distance  
* budget fit  
* context fit  
* menu coverage  
* health safety  
* preference match  
* reliability  
* history  
  ---

  ### **Dish Score**

Формула:

`Dish Score = A1*restriction_match + A2*goal_match + A3*price_fit + A4*taste_match + A5*nutrition_score + A6*confidence - A7*risk_penalty`

* ограничения  
* цели  
* цена  
* вкус  
* nutrition  
* confidence  
* риск  
  ---

  ### **Confidence Layer**

* Verified  
* Structured  
* Estimated  
* Low confidence  
  ---

  ### **Доп. баланс:**

* relevance  
* familiarity  
* exploration  
  ---

  ## **11\. Что НЕ делать**

Не превращать в:

* health AI  
* соцсеть  
* каталог  
* маркетплейс

Принцип:

сокращать выбор, а не расширять

---

## **12\. Данные (минимальная модель)**

### **User**

* профиль питания  
* ограничения  
* предпочтения  
* история  
* бюджет

  ### **Venue**

* geo  
* кухня  
* чек  
* скорость  
* атмосфера  
* reliability

  ### **Dish**

* состав  
* аллергены  
* КБЖУ  
* цена  
* tags  
* confidence

  ### **Recommendation Event**

* контекст  
* что показали  
* что выбрал  
* фидбек  
  ---

  ## **13\. Архитектура**

  ### **Frontend**

* iOS first

  ### **Backend**

* API  
* profile service  
* ingestion  
* ranking  
* feedback  
  ---

  ### **Data sources**

* карты / POI  
* сайты ресторанов  
* QR меню  
* OCR  
* ручная модерация  
  ---

  ### **AI используется для:**

* парсинга меню  
* ингредиентов  
* аллергенов  
* explainability  
* learning  
  ---

  ### **AI НЕ используется для:**

* гео  
* фильтров  
* аллергенных блоков  
* расстояний  
  ---

  ## **14\. API**

* POST /user/profile  
* POST /user/context  
* GET /venues/recommendations  
* GET /dishes/recommendations  
* POST /feedback  
* POST /ingest/menu  
* POST /parse/menu  
  ---

  ## **15\. Онбординг (≤90 сек)**

1. приоритеты  
2. ограничения  
3. кухни  
4. бюджет  
5. гео  
6. optional health  
   ---

   ## **16\. Метрики**

   ### **North Star**

**Successful Meal Decisions**

---

### **Product:**

* CTR  
* conversion  
* time to decision  
* repeat usage  
* mismatch rate  
* negative health feedback  
* confidence coverage  
  ---

  ## **17\. Ключевые риски**

1. Качество меню  
2. Ложная медицинская точность  
3. Сложный onboarding  
4. Слишком много вариантов  
   ---

   ## **18\. Moat (реальная защита)**

1. User graph  
2. Venue/Menu graph  
3. Outcome graph  
4. Trust layer  
   ---

   ## **19\. Где живет продукт**

Не одно приложение:

### **Поверхности:**

* mobile  
* wearable  
* car  
* messenger

  ### **Интеграции:**

* карты  
* QR меню  
* loyalty  
* superapp  
* travel  
  ---

  ## **20\. Двусторонняя модель**

  ### **Пользователь**

* быстрый выбор  
* меньше ошибок

  ### **Ресторан**

* verified menu  
* аналитика  
* quality score  
* visibility  
  ---

  ## **21\. Бизнес-модель**

  ### **B2C**

* free  
* premium (learning / safe / family)

  ### **B2B**

* меню  
* аналитика  
* консоль

  ### **B2B2C**

* white-label  
* интеграции  
  ---

  ## **22\. MVP стратегия**

  ---

  ### **MVP-1 — Utility**

“Помогаю выбрать сейчас”

* 3 карточки  
* 2 menu options  
* basic confidence  
* manual data  
  ---

  ### **MVP-2 — Learning**

“Знаю тебя”

* favorites  
* history  
* affinity  
* proactive  
  ---

  ### **MVP-3 — Verified City**

“Знаю город”

* verified menus  
* merchant layer  
* trust infrastructure  
  ---

  ## **23\. Roadmap (первичный)**

  ### **Фаза 0**

* ICP  
* JTBD  
* модель

  ### **Фаза 1**

* прототип

  ### **Фаза 2**

* backend

  ### **Фаза 3**

* пилот  
  ---

  ## **24\. Стратегический порядок**

1. Utility  
2. Learning  
3. Trust infrastructure  
   ---

   ## **25\. Итоговая формула**

**Food Concierge — это персональная операционная система выбора еды вне дома, которая вместо списка вариантов выдает готовое решение (место \+ заказ) с объяснением, рисками и уровнем уверенности, обучаясь на реальном поведении пользователя и опираясь на verified данные.**

---

## **26\. Жесткий итог**

Ядро уже сформировано правильно:

* decision-first UX  
* 3–4 карточки  
* 2 menu options  
* familiar/new  
* confidence \+ risk  
* feedback loop  
* метрика \= successful decisions  
* 