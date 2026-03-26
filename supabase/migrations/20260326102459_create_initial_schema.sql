/*
  # Initial Food Concierge Schema
  
  1. New Tables
    - `users`
      - `id` (uuid, primary key, references auth.users)
      - `created_at` (timestamptz)
      - `updated_at` (timestamptz)
      - `city_id` (text)
      - `timezone` (text)
      - `onboarding_completed` (boolean)
      - `telegram_id` (bigint, unique, nullable)
      
    - `user_preference_profiles`
      - `id` (uuid, primary key)
      - `user_id` (uuid, foreign key to users)
      - `version` (integer)
      - `budget_min_rub` (integer)
      - `budget_max_rub` (integer)
      - `preferred_cuisines` (jsonb)
      - `preferred_service_modes` (jsonb)
      - `novelty_preference_level` (numeric)
      - `speed_bias_level` (numeric)
      - `protein_bias_level` (numeric)
      - `updated_at` (timestamptz)
      
    - `user_restriction_profiles`
      - `id` (uuid, primary key)
      - `user_id` (uuid, foreign key to users)
      - `version` (integer)
      - `hard_allergens` (jsonb)
      - `soft_excluded_ingredients` (jsonb)
      - `diet_tags` (jsonb)
      - `safe_mode_enabled` (boolean)
      - `dairy_free` (boolean)
      - `gluten_free` (boolean)
      - `vegetarian` (boolean)
      - `vegan` (boolean)
      - `updated_at` (timestamptz)
      
    - `venues`
      - `id` (uuid, primary key)
      - `name` (text)
      - `normalized_name` (text)
      - `city_id` (text)
      - `lat` (numeric)
      - `lon` (numeric)
      - `address_text` (text)
      - `phone_primary` (text)
      - `avg_check_rub` (integer)
      - `cuisine_tags` (jsonb)
      - `atmosphere_tags` (jsonb)
      - `service_mode_tags` (jsonb)
      - `status` (text default 'active')
      - `created_at` (timestamptz)
      - `updated_at` (timestamptz)
      
    - `recommendation_requests`
      - `id` (uuid, primary key)
      - `user_id` (uuid, foreign key to users)
      - `requested_at` (timestamptz)
      - `lat` (numeric)
      - `lon` (numeric)
      - `time_budget_min` (integer)
      - `budget_limit_rub` (integer)
      - `occasion_type` (text)
      - `service_mode` (text)
      - `goal_type` (text)
      - `context_snapshot` (jsonb)
      
  2. Security
    - Enable RLS on all tables
    - Add policies for authenticated users to read/write their own data
*/

-- Users table
CREATE TABLE IF NOT EXISTS users (
  id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  created_at timestamptz DEFAULT now(),
  updated_at timestamptz DEFAULT now(),
  city_id text DEFAULT 'moscow',
  timezone text DEFAULT 'Europe/Moscow',
  onboarding_completed boolean DEFAULT false,
  telegram_id bigint UNIQUE
);

ALTER TABLE users ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Users can read own data"
  ON users FOR SELECT
  TO authenticated
  USING (auth.uid() = id);

CREATE POLICY "Users can update own data"
  ON users FOR UPDATE
  TO authenticated
  USING (auth.uid() = id)
  WITH CHECK (auth.uid() = id);

-- User preference profiles
CREATE TABLE IF NOT EXISTS user_preference_profiles (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid REFERENCES users(id) ON DELETE CASCADE NOT NULL,
  version integer DEFAULT 1,
  budget_min_rub integer DEFAULT 500,
  budget_max_rub integer DEFAULT 1200,
  preferred_cuisines jsonb DEFAULT '[]'::jsonb,
  preferred_service_modes jsonb DEFAULT '["dine_in"]'::jsonb,
  novelty_preference_level numeric DEFAULT 0.45,
  speed_bias_level numeric DEFAULT 0.7,
  protein_bias_level numeric DEFAULT 0.6,
  updated_at timestamptz DEFAULT now()
);

ALTER TABLE user_preference_profiles ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Users can read own preferences"
  ON user_preference_profiles FOR SELECT
  TO authenticated
  USING (user_id = auth.uid());

CREATE POLICY "Users can insert own preferences"
  ON user_preference_profiles FOR INSERT
  TO authenticated
  WITH CHECK (user_id = auth.uid());

CREATE POLICY "Users can update own preferences"
  ON user_preference_profiles FOR UPDATE
  TO authenticated
  USING (user_id = auth.uid())
  WITH CHECK (user_id = auth.uid());

-- User restriction profiles
CREATE TABLE IF NOT EXISTS user_restriction_profiles (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid REFERENCES users(id) ON DELETE CASCADE NOT NULL,
  version integer DEFAULT 1,
  hard_allergens jsonb DEFAULT '[]'::jsonb,
  soft_excluded_ingredients jsonb DEFAULT '[]'::jsonb,
  diet_tags jsonb DEFAULT '[]'::jsonb,
  safe_mode_enabled boolean DEFAULT false,
  dairy_free boolean DEFAULT false,
  gluten_free boolean DEFAULT false,
  vegetarian boolean DEFAULT false,
  vegan boolean DEFAULT false,
  updated_at timestamptz DEFAULT now()
);

ALTER TABLE user_restriction_profiles ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Users can read own restrictions"
  ON user_restriction_profiles FOR SELECT
  TO authenticated
  USING (user_id = auth.uid());

CREATE POLICY "Users can insert own restrictions"
  ON user_restriction_profiles FOR INSERT
  TO authenticated
  WITH CHECK (user_id = auth.uid());

CREATE POLICY "Users can update own restrictions"
  ON user_restriction_profiles FOR UPDATE
  TO authenticated
  USING (user_id = auth.uid())
  WITH CHECK (user_id = auth.uid());

-- Venues table
CREATE TABLE IF NOT EXISTS venues (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  normalized_name text NOT NULL,
  city_id text DEFAULT 'moscow',
  lat numeric NOT NULL,
  lon numeric NOT NULL,
  address_text text,
  phone_primary text,
  avg_check_rub integer DEFAULT 800,
  cuisine_tags jsonb DEFAULT '[]'::jsonb,
  atmosphere_tags jsonb DEFAULT '[]'::jsonb,
  service_mode_tags jsonb DEFAULT '["dine_in"]'::jsonb,
  status text DEFAULT 'active',
  created_at timestamptz DEFAULT now(),
  updated_at timestamptz DEFAULT now()
);

ALTER TABLE venues ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Anyone can read active venues"
  ON venues FOR SELECT
  TO authenticated
  USING (status = 'active');

-- Recommendation requests table
CREATE TABLE IF NOT EXISTS recommendation_requests (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid REFERENCES users(id) ON DELETE CASCADE NOT NULL,
  requested_at timestamptz DEFAULT now(),
  lat numeric,
  lon numeric,
  time_budget_min integer DEFAULT 35,
  budget_limit_rub integer DEFAULT 1000,
  occasion_type text,
  service_mode text DEFAULT 'dine_in',
  goal_type text DEFAULT 'quick_meal',
  context_snapshot jsonb DEFAULT '{}'::jsonb
);

ALTER TABLE recommendation_requests ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Users can read own requests"
  ON recommendation_requests FOR SELECT
  TO authenticated
  USING (user_id = auth.uid());

CREATE POLICY "Users can insert own requests"
  ON recommendation_requests FOR INSERT
  TO authenticated
  WITH CHECK (user_id = auth.uid());

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_venues_city ON venues(city_id);
CREATE INDEX IF NOT EXISTS idx_venues_location ON venues(lat, lon);
CREATE INDEX IF NOT EXISTS idx_recommendation_requests_user ON recommendation_requests(user_id, requested_at DESC);
CREATE INDEX IF NOT EXISTS idx_users_telegram ON users(telegram_id) WHERE telegram_id IS NOT NULL;