# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Food Concierge — Telegram-бот + WebApp для персонализированных рекомендаций ресторанов. Использует Claude AI для генерации рекомендаций + детерминированный scoring-движок для ранжирования.

**Три платформы из одного бэкенда:**
- Telegram Bot (`food-concierge/bot/`) — текстовый диалог
- WebApp (`food-concierge/webapp/`) — Telegram WebApp (React)
- REST API (`food-concierge/api/`) — общий бэкенд

## Commands

### Backend

```bash
# Запуск API (из food-concierge/)
python -m uvicorn api.app:app --host 0.0.0.0 --port 8000 --reload

# Запуск Telegram-бота (из food-concierge/)
python bot/main.py

# Тесты (из food-concierge/)
pytest
pytest tests/test_ranking.py -v          # один модуль
pytest tests/ -k "affinity" -v          # по маске
```

### Frontend (из food-concierge/webapp/)

```bash
npm run dev       # dev-сервер на :5173, proxy /api → :8000
npm run build     # tsc + vite build → dist/
npm run lint      # ESLint
```

## Architecture

### Recommendation Pipeline

Ядро системы — pipeline в `bot/services/` и `api/recommend.py`:

1. **Venue Filter** (`venue_filter.py`) — радиус 2 км → 5 км при нехватке, validity checks
2. **Ranking** (`ranking.py`) — 9 компонентов с весами: distance(0.20), budget_fit(0.15), menu_coverage(0.15), restriction_safety(0.15), context_fit(0.10), preference_match(0.10), reliability(0.05), service_fit(0.05), personal_affinity(0.05)
3. **Confidence** (`confidence.py`) — оценка уверенности рекомендации
4. **Composer** (`composer.py`) — генерация карточек
5. **Menu Options** (`menu_options.py`) — топ-блюда
6. **Prompt Builder** (`prompt_builder.py`) — system + user контекст для Claude
7. **Claude Client** (`claude_client.py`) — вызов через прокси-эндпоинт Management Console
8. **Feedback Logging** → `affinity.py` — обновление аффинити пользователя

### Key Services (shared by Bot & API)

Все сервисы в `bot/services/` используются и ботом, и API:
- `claude_client.py` — Claude через прокси (URL из `config.py`, не напрямую через Anthropic)
- `geocoder.py` — Nominatim для геокодинга адресов
- `affinity.py` — score с decay для учёта предпочтений
- `profile_parser.py` — AI-парсинг произвольного текста профиля
- `feature_flags.py` + `experiment.py` — A/B фичи и варианты

### Database

SQLite через `aiosqlite` (async). Миграции в `bot/db/database.py`:
- `users` — профили (cuisines, restrictions, budget, addresses)
- `venues` — рестораны (dishes_json, tags_json как JSON-поля)
- `recommendation_requests/responses/candidates` — история и аналитика
- `affinity_scores` — персональные score по каждому заведению
- `feedback_events` — обратная связь

### Frontend State Machine

`App.tsx` управляет экранами через состояние:
- **Tabs**: `search | history | profile`
- **Screens**: `home → clarifier → loading → results → venue-detail → feedback`
- Telegram WebApp API для auth (`window.Telegram.WebApp.initDataUnsafe`)
- API клиент в `api/client.ts` с Telegram-заголовками авторизации

## Configuration

`food-concierge/config.py` читает из env:
- `TELEGRAM_TOKEN` — токен бота
- `CLAUDE_PROXY_BASE_URL` — `https://console.kubn8n.store/api/v1/claude`
- `CLAUDE_PROXY_API_KEY` — ключ прокси (НЕ Anthropic напрямую)
- `CLAUDE_MODEL` — модель (default: `claude-sonnet-4-6`)
- `DB_PATH` — путь к SQLite (default: `food_concierge.db`)
- `VENUE_RADIUS_KM` — радиус поиска (default: `2.0`)
- `WEBAPP_URL` — URL WebApp для кнопок бота

`.env` файл в `food-concierge/` (не коммитить).

## Important Notes

- **Claude вызывается через прокси** Management Console, не через Anthropic SDK напрямую. Ключ `CLAUDE_PROXY_API_KEY`, эндпоинт `/api/v1/claude`.
- **Данные заведений** загружаются из JSON файлов в `data/` при старте (`venue_data.py`).
- **Два webapp**: `food-concierge/webapp/` — основной (TypeScript + Vite), `webapp/` в корне — старый (JavaScript), разрабатывается основной.
- **Тесты** нужно запускать из директории `food-concierge/` с `asyncio_mode = auto` (уже в `pytest.ini`).
- **vite.config** задаёт `base: '/webapp/'` — статика отдаётся по этому пути в production.
