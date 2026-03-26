CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    phone               TEXT UNIQUE,          -- основной идентификатор (может быть NULL до верификации)
    username            TEXT,
    preferred_cuisines  TEXT,                 -- JSON array: ["asian", "italian"]
    restrictions        TEXT,                 -- JSON array: ["no_dairy"]
    budget_min          INTEGER DEFAULT 0,
    budget_max          INTEGER DEFAULT 2000,
    home_lat            REAL,
    home_lon            REAL,
    home_address        TEXT,
    onboarding_done     INTEGER DEFAULT 0,
    created_at          DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_platforms (
    user_id     INTEGER NOT NULL REFERENCES users(id),
    platform    TEXT NOT NULL,    -- 'telegram', 'vk', 'whatsapp'
    platform_id TEXT NOT NULL,    -- telegram_id (as text), vk_user_id, etc.
    username    TEXT,             -- platform-specific username
    PRIMARY KEY (platform, platform_id)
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
    tags        TEXT,             -- JSON array: ["dog_friendly", "outdoor", "quiet"]
    is_active   INTEGER DEFAULT 1,
    UNIQUE(name, address)
);

CREATE TABLE IF NOT EXISTS feedback_events (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER REFERENCES users(id),
    venue_name   TEXT,
    rating       INTEGER,
    request_text TEXT,
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""
