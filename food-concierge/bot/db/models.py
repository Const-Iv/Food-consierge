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
    yandex_maps_url TEXT,
    venue_type  TEXT,                 -- restaurant/cafe/bar/fastfood/delivery/darkstore/bakery/canteen
    dishes_json     TEXT,
    tags_json       TEXT DEFAULT '{}', -- JSON: {delivery, takeaway, dine_in, wifi, reservations, ...}
    menu_source_url TEXT,
    menu_photos_json TEXT,            -- JSON array of 2GIS photo URLs for manual/bot use
    rating_2gis     REAL,             -- e.g. 4.7
    rating_yandex   REAL,
    url_2gis        TEXT,             -- direct link to 2GIS reviews page
    url_yandex      TEXT,             -- direct link to Yandex Maps reviews
    review_snippet  TEXT,             -- short "what people praise" summary
    is_active       INTEGER DEFAULT 1,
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

CREATE TABLE IF NOT EXISTS menus (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    venue_id    INTEGER NOT NULL REFERENCES venues(id),
    version     INTEGER,
    source      TEXT,                   -- 'manual', 'parsed', 'api'
    fetched_at  DATETIME,
    is_current  INTEGER DEFAULT 1,
    raw_json    TEXT
);

CREATE TABLE IF NOT EXISTS dishes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    venue_id    INTEGER NOT NULL REFERENCES venues(id),
    menu_id     INTEGER REFERENCES menus(id),
    name        TEXT NOT NULL,
    description TEXT,
    category    TEXT,
    price       REAL,
    kcal        REAL,
    protein_g   REAL,
    fat_g       REAL,
    carbs_g     REAL,
    allergens   TEXT,                   -- JSON array
    tags        TEXT,                   -- JSON array
    is_available INTEGER DEFAULT 1,
    updated_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dish_modifiers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    dish_id     INTEGER NOT NULL REFERENCES dishes(id),
    name        TEXT,
    price_delta REAL DEFAULT 0,
    group_name  TEXT
);

CREATE TABLE IF NOT EXISTS recommendation_requests (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER REFERENCES users(id),
    query_text   TEXT,
    lat          REAL,
    lon          REAL,
    context_json TEXT,                  -- JSON: occasion, party_size, time_budget, service_mode
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS recommendation_responses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id  INTEGER NOT NULL REFERENCES recommendation_requests(id),
    cards_json  TEXT,                   -- full JSON of cards shown
    model_used  TEXT,
    latency_ms  INTEGER,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS recommendation_candidates (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id           INTEGER NOT NULL REFERENCES recommendation_requests(id),
    venue_id             INTEGER NOT NULL REFERENCES venues(id),
    rank                 INTEGER,
    total_score          REAL,
    score_breakdown_json TEXT,          -- JSON of all 9 component scores
    is_selected          INTEGER DEFAULT 0,
    rejection_reason     TEXT
);

CREATE TABLE IF NOT EXISTS menu_options (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    response_id INTEGER NOT NULL REFERENCES recommendation_responses(id),
    venue_id    INTEGER NOT NULL REFERENCES venues(id),
    option_role TEXT,                   -- 'lighter', 'filling', 'safest'
    items_json  TEXT,                   -- JSON array of {dish_id, name, price, qty}
    total_price REAL
);

CREATE TABLE IF NOT EXISTS visits (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL REFERENCES users(id),
    venue_id          INTEGER NOT NULL REFERENCES venues(id),
    recommendation_id INTEGER REFERENCES recommendation_responses(id),
    visited_at        DATETIME,
    rating            INTEGER,
    comment           TEXT,
    created_at        DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_venue_affinity (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                 INTEGER NOT NULL REFERENCES users(id),
    venue_id                INTEGER NOT NULL REFERENCES venues(id),
    visit_count             INTEGER DEFAULT 0,
    positive_feedback_count INTEGER DEFAULT 0,
    negative_feedback_count INTEGER DEFAULT 0,
    last_visited_at         DATETIME,
    last_recommended_at     DATETIME,
    affinity_score          REAL DEFAULT 0.0,
    UNIQUE(user_id, venue_id)
);

CREATE TABLE IF NOT EXISTS user_dish_affinity (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES users(id),
    dish_name       TEXT NOT NULL,
    cuisine         TEXT,
    order_count     INTEGER DEFAULT 0,
    positive_count  INTEGER DEFAULT 0,
    negative_count  INTEGER DEFAULT 0,
    affinity_score  REAL DEFAULT 0.0,
    UNIQUE(user_id, dish_name)
);

CREATE TABLE IF NOT EXISTS experiments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT UNIQUE NOT NULL,
    description TEXT,
    variants    TEXT NOT NULL,              -- JSON array: ["control", "variant_a"]
    traffic_pct INTEGER DEFAULT 100,
    is_active   INTEGER DEFAULT 1,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_experiments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL REFERENCES users(id),
    experiment_id INTEGER NOT NULL REFERENCES experiments(id),
    variant       TEXT NOT NULL,
    assigned_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, experiment_id)
);

CREATE TABLE IF NOT EXISTS saved_recommendations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id),
    venue_id   INTEGER REFERENCES venues(id),
    venue_name TEXT NOT NULL,
    note       TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, venue_name)
);

CREATE TABLE IF NOT EXISTS venue_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    venue_id INTEGER REFERENCES venues(id),
    title TEXT NOT NULL,
    description TEXT,
    type TEXT DEFAULT 'event',
    category TEXT NOT NULL DEFAULT 'other',
    event_date TEXT,
    event_time TEXT,
    day_of_week INTEGER,
    day_of_week_name TEXT,
    is_recurring INTEGER DEFAULT 0,
    price TEXT,
    source TEXT,
    source_url TEXT,
    image_url TEXT,
    venue_name TEXT,
    venue_address TEXT,
    is_active INTEGER DEFAULT 1,
    status TEXT DEFAULT 'active',
    created_by INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS venue_owners (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL REFERENCES users(id),
    venue_id            INTEGER NOT NULL REFERENCES venues(id),
    verified_at         TEXT NOT NULL,
    verification_method TEXT NOT NULL DEFAULT 'sms',
    role                TEXT NOT NULL DEFAULT 'owner',
    is_active           INTEGER NOT NULL DEFAULT 1,
    UNIQUE(user_id, venue_id)
);

CREATE TABLE IF NOT EXISTS venue_integrations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    venue_id         INTEGER NOT NULL REFERENCES venues(id),
    type             TEXT NOT NULL,
    config_json      TEXT NOT NULL DEFAULT '{}',
    status           TEXT NOT NULL DEFAULT 'active',
    last_sync_at     TEXT,
    last_sync_result TEXT,
    sync_interval    TEXT DEFAULT 'daily',
    created_at       TEXT NOT NULL,
    UNIQUE(venue_id, type)
);
"""

MIGRATIONS_SQL = [
    "ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user'",
    "ALTER TABLE venues ADD COLUMN yandex_maps_url TEXT",
    "ALTER TABLE venues ADD COLUMN venue_type TEXT",
    "ALTER TABLE venues ADD COLUMN tags_json TEXT DEFAULT '{}'",
    "ALTER TABLE venues ADD COLUMN menu_source_url TEXT",
    "ALTER TABLE users ADD COLUMN spice_tolerance TEXT",
    "ALTER TABLE users ADD COLUMN health_goal TEXT",
    "ALTER TABLE users ADD COLUMN service_pref TEXT",
    "ALTER TABLE users ADD COLUMN profile_questions_asked INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN discovery_pref TEXT DEFAULT 'balanced'",
    "ALTER TABLE users ADD COLUMN safe_mode INTEGER DEFAULT 0",
    "ALTER TABLE feedback_events ADD COLUMN feedback_type TEXT",
    "ALTER TABLE feedback_events ADD COLUMN detail TEXT",
    "CREATE TABLE IF NOT EXISTS incidents (id INTEGER PRIMARY KEY AUTOINCREMENT, reported_by INTEGER REFERENCES users(id), request_id INTEGER REFERENCES recommendation_requests(id), tag TEXT NOT NULL, description TEXT, status TEXT DEFAULT 'open', created_at DATETIME DEFAULT CURRENT_TIMESTAMP)",
    "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, event_name TEXT NOT NULL, event_time DATETIME DEFAULT CURRENT_TIMESTAMP, user_id INTEGER, request_id INTEGER, response_id INTEGER, venue_id INTEGER, platform TEXT DEFAULT 'telegram', payload TEXT)",
    "CREATE INDEX IF NOT EXISTS idx_events_name_time ON events(event_name, event_time)",
    "CREATE INDEX IF NOT EXISTS idx_events_user ON events(user_id, event_time)",
    "CREATE INDEX IF NOT EXISTS idx_events_request ON events(request_id)",
    "CREATE TABLE IF NOT EXISTS review_queue (id INTEGER PRIMARY KEY AUTOINCREMENT, entity_type TEXT NOT NULL, entity_id INTEGER NOT NULL, severity TEXT DEFAULT 'P2', issue_type TEXT NOT NULL, status TEXT DEFAULT 'new', description TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP, resolved_at DATETIME)",
    "CREATE INDEX IF NOT EXISTS idx_review_severity ON review_queue(severity, status)",
    "ALTER TABLE menus ADD COLUMN freshness_score REAL DEFAULT 1.0",
    "ALTER TABLE menus ADD COLUMN dish_count INTEGER DEFAULT 0",
    "ALTER TABLE menus ADD COLUMN checksum TEXT",
    "CREATE TABLE IF NOT EXISTS menu_diffs (id INTEGER PRIMARY KEY AUTOINCREMENT, venue_id INTEGER NOT NULL, old_menu_id INTEGER, new_menu_id INTEGER NOT NULL, added_json TEXT, removed_json TEXT, changed_json TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)",
    "CREATE TABLE IF NOT EXISTS venue_channels (id INTEGER PRIMARY KEY AUTOINCREMENT, venue_id INTEGER NOT NULL REFERENCES venues(id), channel_type TEXT NOT NULL, channel_url TEXT, is_primary INTEGER DEFAULT 0, is_active INTEGER DEFAULT 1, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)",
    "CREATE TABLE IF NOT EXISTS venue_hours (id INTEGER PRIMARY KEY AUTOINCREMENT, venue_id INTEGER NOT NULL REFERENCES venues(id), weekday INTEGER NOT NULL, open_time TEXT, close_time TEXT, is_closed INTEGER DEFAULT 0, special_rules TEXT, UNIQUE(venue_id, weekday))",
    "CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, entity_type TEXT NOT NULL, entity_id INTEGER NOT NULL, old_value TEXT, new_value TEXT, reason TEXT, actor TEXT DEFAULT 'system', created_at DATETIME DEFAULT CURRENT_TIMESTAMP)",
    "CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_log(entity_type, entity_id)",
    "CREATE TABLE IF NOT EXISTS feature_flags (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, value TEXT NOT NULL, description TEXT, scope TEXT DEFAULT 'global', updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)",
    # Social media links for venues (for parsing & display)
    "ALTER TABLE venues ADD COLUMN instagram TEXT",
    "ALTER TABLE venues ADD COLUMN vk TEXT",
    "ALTER TABLE venues ADD COLUMN telegram TEXT",
    "ALTER TABLE venues ADD COLUMN website TEXT",
    # Work location, consents and guest flag
    "ALTER TABLE users ADD COLUMN work_lat REAL",
    "ALTER TABLE users ADD COLUMN work_lon REAL",
    "ALTER TABLE users ADD COLUMN work_address TEXT",
    "ALTER TABLE users ADD COLUMN consent_terms INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN consent_data INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN consent_food_prefs INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN consent_marketing INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN is_guest INTEGER DEFAULT 1",
    "ALTER TABLE users ADD COLUMN profile_notes TEXT",
    "CREATE TABLE IF NOT EXISTS venue_intents (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, venue_id INTEGER NOT NULL, venue_name TEXT, source TEXT DEFAULT 'route', survey_result TEXT, rating INTEGER, tags_json TEXT, will_return INTEGER, comment TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP, surveyed_at DATETIME)",
    # Menu freshness tracking
    "ALTER TABLE venues ADD COLUMN menu_updated_at TEXT",
    # Delivery prices stored separately (often higher than dine-in prices)
    "ALTER TABLE venues ADD COLUMN delivery_dishes_json TEXT",
    # Config table for runtime-adjustable thresholds and feature flags
    """CREATE TABLE IF NOT EXISTS config (
        key        TEXT PRIMARY KEY,
        value      TEXT NOT NULL,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )""",
    # Seed default config values (INSERT OR IGNORE — safe to run multiple times)
    "INSERT OR IGNORE INTO config (key, value) VALUES ('venue_min_confidence_threshold', '0.3')",
    "INSERT OR IGNORE INTO config (key, value) VALUES ('allergen_safety_threshold', '0.3')",
    "INSERT OR IGNORE INTO config (key, value) VALUES ('max_radius_km', '5.0')",
    "INSERT OR IGNORE INTO config (key, value) VALUES ('use_ai_explanations', 'false')",
    "INSERT OR IGNORE INTO config (key, value) VALUES ('use_ai_parser', 'true')",
    "INSERT OR IGNORE INTO config (key, value) VALUES ('min_menu_options_required', '2')",
    # Yandex Eda delivery URL for venues
    "ALTER TABLE venues ADD COLUMN yandex_eda_url TEXT",
    # Venue self-description from VK/website
    "ALTER TABLE venues ADD COLUMN description TEXT",
    # Cabinet: user auth fields
    "ALTER TABLE users ADD COLUMN email TEXT",
    "ALTER TABLE users ADD COLUMN password_hash TEXT",
    # Cabinet: venue enrichment fields
    "ALTER TABLE venues ADD COLUMN gallery_json TEXT DEFAULT '[]'",
    "ALTER TABLE venues ADD COLUMN delivery_links_json TEXT DEFAULT '[]'",
    # Cabinet: dish management fields
    "ALTER TABLE dishes ADD COLUMN is_hidden INTEGER DEFAULT 0",
    "ALTER TABLE dishes ADD COLUMN manual_overrides_json TEXT",
    "ALTER TABLE dishes ADD COLUMN sort_order INTEGER DEFAULT 0",
    # Cabinet: event management fields
    "ALTER TABLE venue_events ADD COLUMN status TEXT DEFAULT 'active'",
    "ALTER TABLE venue_events ADD COLUMN created_by INTEGER",
    # 2GIS description (raw, before merge)
    "ALTER TABLE venues ADD COLUMN description_2gis TEXT",
    # Recommendation decision log (FR-14.1, NFR-6)
    """CREATE TABLE IF NOT EXISTS recommendation_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trace_id TEXT,
    user_id INTEGER,
    query_text TEXT,
    request_family TEXT,
    hard_restrictions TEXT,
    strictness_level TEXT,
    card_count INTEGER,
    status TEXT,
    rejection_reasons TEXT,
    engine_versions TEXT,
    created_at DATETIME DEFAULT (datetime('now'))
)""",
    "CREATE INDEX IF NOT EXISTS idx_reclog_user ON recommendation_log(user_id)",
    "CREATE INDEX IF NOT EXISTS idx_reclog_created ON recommendation_log(created_at)",
    # Safety incidents from dietary restriction violations (AC-9)
    """CREATE TABLE IF NOT EXISTS safety_incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_type TEXT NOT NULL DEFAULT 'safety',
    venue_id INTEGER,
    user_id INTEGER,
    restriction TEXT,
    severity TEXT DEFAULT 'high',
    status TEXT DEFAULT 'open',
    details TEXT,
    created_at DATETIME DEFAULT (datetime('now')),
    resolved_at DATETIME
)""",
    "CREATE INDEX IF NOT EXISTS idx_safety_inc_status ON safety_incidents(status, created_at)",
    # Separate user restrictions layer (FR-4.1)
    """CREATE TABLE IF NOT EXISTS user_restrictions (
    user_id INTEGER PRIMARY KEY,
    hard_restrictions TEXT DEFAULT '[]',
    soft_exclusions TEXT DEFAULT '[]',
    strictness_level TEXT,
    updated_at DATETIME DEFAULT (datetime('now'))
)""",
]
