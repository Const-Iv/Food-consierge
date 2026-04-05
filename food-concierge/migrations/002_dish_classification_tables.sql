-- Migration 002: Dish classification tables
-- Additive-only, no drops. Idempotent via IF NOT EXISTS.

CREATE TABLE IF NOT EXISTS dish_classification (
  dish_id INTEGER PRIMARY KEY REFERENCES dishes(id) ON DELETE CASCADE,
  entity_type TEXT NOT NULL DEFAULT 'food',
  course_role TEXT NOT NULL DEFAULT 'other',
  can_be_primary_meal INTEGER NOT NULL DEFAULT 0,
  is_alcoholic INTEGER NOT NULL DEFAULT 0,
  meal_time_fit TEXT NOT NULL DEFAULT '[]',
  goal_tags TEXT NOT NULL DEFAULT '[]',
  created_at DATETIME NOT NULL DEFAULT (datetime('now')),
  updated_at DATETIME NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS dish_flags (
  dish_id INTEGER PRIMARY KEY REFERENCES dishes(id) ON DELETE CASCADE,
  contains_meat INTEGER NOT NULL DEFAULT 0,
  contains_poultry INTEGER NOT NULL DEFAULT 0,
  contains_fish INTEGER NOT NULL DEFAULT 0,
  contains_seafood INTEGER NOT NULL DEFAULT 0,
  contains_dairy INTEGER NOT NULL DEFAULT 0,
  contains_egg INTEGER NOT NULL DEFAULT 0,
  contains_gluten INTEGER NOT NULL DEFAULT 0,
  contains_nuts INTEGER NOT NULL DEFAULT 0,
  contains_sesame INTEGER NOT NULL DEFAULT 0,
  contains_onion INTEGER NOT NULL DEFAULT 0,
  contains_garlic INTEGER NOT NULL DEFAULT 0,
  contains_added_sugar INTEGER NOT NULL DEFAULT 0,
  contains_animal_broth INTEGER NOT NULL DEFAULT 0,
  contains_animal_fat INTEGER NOT NULL DEFAULT 0,
  contains_gelatin INTEGER NOT NULL DEFAULT 0,
  broth_base_uncertain INTEGER NOT NULL DEFAULT 0,
  updated_at DATETIME NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS dish_cooking_profile (
  dish_id INTEGER PRIMARY KEY REFERENCES dishes(id) ON DELETE CASCADE,
  fried_flag INTEGER NOT NULL DEFAULT 0,
  deep_fried_flag INTEGER NOT NULL DEFAULT 0,
  grilled_flag INTEGER NOT NULL DEFAULT 0,
  smoked_flag INTEGER NOT NULL DEFAULT 0,
  raw_flag INTEGER NOT NULL DEFAULT 0,
  updated_at DATETIME NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS dish_hidden_derivatives (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  dish_id INTEGER NOT NULL REFERENCES dishes(id) ON DELETE CASCADE,
  derivative_type TEXT NOT NULL,
  confidence_score REAL NOT NULL DEFAULT 0.5,
  created_at DATETIME NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS data_confidence_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entity_type TEXT NOT NULL,
  entity_id INTEGER NOT NULL,
  freshness_score REAL,
  completeness_score REAL,
  allergen_quality_score REAL,
  overall_confidence_score REAL,
  risk_flags TEXT NOT NULL DEFAULT '[]',
  created_at DATETIME NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS catalog_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_type TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id INTEGER,
  payload TEXT NOT NULL DEFAULT '{}',
  created_at DATETIME NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_dish_classification_entity_role ON dish_classification(entity_type, course_role);
CREATE INDEX IF NOT EXISTS idx_dish_flags_meat ON dish_flags(contains_meat, contains_fish, contains_dairy);
CREATE INDEX IF NOT EXISTS idx_confidence_entity ON data_confidence_snapshots(entity_type, entity_id, created_at);
CREATE INDEX IF NOT EXISTS idx_catalog_events_type ON catalog_events(event_type, created_at);
CREATE INDEX IF NOT EXISTS idx_hidden_derivatives_dish ON dish_hidden_derivatives(dish_id);

CREATE TABLE IF NOT EXISTS dish_components (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  dish_id INTEGER NOT NULL REFERENCES dishes(id) ON DELETE CASCADE,
  component_role TEXT NOT NULL DEFAULT 'ingredient',
  ingredient_name_normalized TEXT NOT NULL,
  ingredient_group TEXT,
  animal_origin_class TEXT NOT NULL DEFAULT 'none',
  is_primary_component INTEGER NOT NULL DEFAULT 0,
  is_hidden_component INTEGER NOT NULL DEFAULT 0,
  confidence_score REAL NOT NULL DEFAULT 0.5,
  created_at DATETIME NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_dish_components_dish ON dish_components(dish_id);
CREATE INDEX IF NOT EXISTS idx_dish_components_ingredient ON dish_components(ingredient_name_normalized);
