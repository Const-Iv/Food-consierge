CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS users (
    telegram_id      INTEGER PRIMARY KEY,
    username         TEXT,
    preferred_cuisines TEXT,
    restrictions     TEXT,
    budget_min       INTEGER,
    budget_max       INTEGER,
    home_lat         REAL,
    home_lon         REAL,
    home_address     TEXT,
    onboarding_done  INTEGER DEFAULT 0,
    created_at       DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS venues (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    address     TEXT,
    lat         REAL,
    lon         REAL,
    cuisine     TEXT,
    avg_check   INTEGER,
    phone       TEXT,
    maps_url    TEXT,
    dishes_json TEXT,
    is_active   INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS feedback_events (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id  INTEGER,
    venue_name   TEXT,
    rating       INTEGER,
    request_text TEXT,
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""
