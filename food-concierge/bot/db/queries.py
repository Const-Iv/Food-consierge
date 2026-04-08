# DB query functions do not catch exceptions.
# Callers (pipeline, handlers) are responsible for handling aiosqlite errors.

import logging
import aiosqlite
from datetime import datetime, timezone
from bot.db.database import get_db_path

logger = logging.getLogger(__name__)


async def get_or_create_user_by_platform(platform: str, platform_id: str, username: str = None) -> dict:
    """
    Find user by platform+platform_id, create if not exists.
    Returns user dict with internal id.
    """
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row

        # Check if platform mapping exists
        async with db.execute(
            "SELECT u.* FROM users u "
            "JOIN user_platforms up ON up.user_id = u.id "
            "WHERE up.platform = ? AND up.platform_id = ?",
            (platform, platform_id),
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return dict(row)

        # Create new user
        cursor = await db.execute(
            "INSERT INTO users (username) VALUES (?)",
            (username,),
        )
        user_id = cursor.lastrowid

        # Create platform mapping
        await db.execute(
            "INSERT INTO user_platforms (user_id, platform, platform_id, username) VALUES (?, ?, ?, ?)",
            (user_id, platform, platform_id, username),
        )
        await db.commit()

        async with db.execute("SELECT * FROM users WHERE id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row)


async def get_user_by_platform(platform: str, platform_id: str) -> dict | None:
    """Get user by platform identifier. Returns None if not found."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT u.* FROM users u "
            "JOIN user_platforms up ON up.user_id = u.id "
            "WHERE up.platform = ? AND up.platform_id = ?",
            (platform, platform_id),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def get_user_by_id(user_id: int) -> dict | None:
    """Get user by internal ID."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def update_user_phone(user_id: int, phone: str):
    """Save verified phone number for user."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET phone = ? WHERE id = ?",
            (phone, user_id),
        )
        await db.commit()


async def update_user_profile(user_id: int, **kwargs):
    """Update user profile fields."""
    if not kwargs:
        return
    fields = ", ".join(f"{k} = ?" for k in kwargs.keys())
    values = list(kwargs.values()) + [user_id]
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(f"UPDATE users SET {fields} WHERE id = ?", values)
        await db.commit()


async def get_venues_all() -> list[dict]:
    """Get all active venues."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM venues WHERE is_active = 1") as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def get_venue_by_id(venue_id: int) -> dict | None:
    """Get a single venue by ID."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM venues WHERE id = ? AND is_active = 1 LIMIT 1", (venue_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def get_venue_by_name(name: str) -> dict | None:
    """Get a single venue by exact name match."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM venues WHERE name = ? AND is_active = 1 LIMIT 1", (name,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def save_feedback(user_id: int, venue_name: str, rating: int, request_text: str):
    """Save user feedback after meal."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO feedback_events (user_id, venue_name, rating, request_text) VALUES (?, ?, ?, ?)",
            (user_id, venue_name, rating, request_text),
        )
        await db.commit()


KIROV_BBOX = {"lat_min": 58.3, "lat_max": 58.8, "lon_min": 49.3, "lon_max": 50.1}


async def upsert_venue(
    name: str,
    address: str,
    lat: float | None,
    lon: float | None,
    cuisine: str | None,
    avg_check: int | None,
    phone: str | None,
    maps_url: str,
    dishes_json: str,
) -> int:
    # Reject coordinates outside Kirov
    if lat is not None and lon is not None:
        if not (KIROV_BBOX["lat_min"] <= lat <= KIROV_BBOX["lat_max"]
                and KIROV_BBOX["lon_min"] <= lon <= KIROV_BBOX["lon_max"]):
            logger.warning("upsert_venue: coords outside Kirov (%.4f,%.4f) for %r — setting to None", lat, lon, name)
            lat, lon = None, None

    # Set menu_updated_at when we have actual dishes data
    menu_updated_at = None
    if dishes_json and dishes_json not in ("[]", "null", ""):
        menu_updated_at = datetime.now(timezone.utc).isoformat()

    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            """
            INSERT INTO venues (name, address, lat, lon, cuisine, avg_check, phone, maps_url, dishes_json, menu_updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(name, address) DO UPDATE SET
                lat=excluded.lat,
                lon=excluded.lon,
                cuisine=excluded.cuisine,
                avg_check=excluded.avg_check,
                phone=excluded.phone,
                maps_url=excluded.maps_url,
                dishes_json=excluded.dishes_json,
                menu_updated_at=CASE
                    WHEN excluded.menu_updated_at IS NOT NULL THEN excluded.menu_updated_at
                    ELSE menu_updated_at
                END
            """,
            (name, address, lat, lon, cuisine, avg_check, phone, maps_url, dishes_json, menu_updated_at),
        )
        await db.commit()
        async with db.execute(
            "SELECT id FROM venues WHERE name = ? AND address = ?", (name, address)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                raise ValueError(f"Venue not found after upsert: {name!r} / {address!r}")
            return row[0]


async def update_venue_socials(venue_id: int, **kwargs):
    """Update social media fields for a venue. Accepts: instagram, vk, telegram, website."""
    allowed = {"instagram", "vk", "telegram", "website"}
    fields = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
    if not fields:
        return
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [venue_id]
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(f"UPDATE venues SET {set_clause} WHERE id = ?", values)
        await db.commit()


async def get_venues_without_socials() -> list[dict]:
    """Get active venues missing social media links."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM venues WHERE is_active = 1 "
            "AND instagram IS NULL AND vk IS NULL AND telegram IS NULL AND website IS NULL"
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def get_venues_without_menu() -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM venues WHERE is_active = 1 AND (dishes_json IS NULL OR dishes_json = '[]')"
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def get_venue_count() -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute("SELECT COUNT(*) FROM venues WHERE is_active = 1") as cursor:
            row = await cursor.fetchone()
            return row[0]


async def save_recommendation_request(
    user_id: int, query_text: str, lat: float | None, lon: float | None, context_json: str | None
) -> int:
    """Save a recommendation request snapshot, return its id."""
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "INSERT INTO recommendation_requests (user_id, query_text, lat, lon, context_json) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, query_text, lat, lon, context_json),
        )
        await db.commit()
        return cursor.lastrowid


async def save_recommendation_response(
    request_id: int, cards_json: str, model_used: str | None, latency_ms: int | None
) -> int:
    """Save what was shown to the user, return response id."""
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "INSERT INTO recommendation_responses (request_id, cards_json, model_used, latency_ms) "
            "VALUES (?, ?, ?, ?)",
            (request_id, cards_json, model_used, latency_ms),
        )
        await db.commit()
        return cursor.lastrowid


async def save_recommendation_candidate(
    request_id: int,
    venue_id: int,
    rank: int,
    total_score: float,
    score_breakdown_json: str | None,
    is_selected: int = 0,
    rejection_reason: str | None = None,
):
    """Save a scored candidate venue for a recommendation request."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO recommendation_candidates "
            "(request_id, venue_id, rank, total_score, score_breakdown_json, is_selected, rejection_reason) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (request_id, venue_id, rank, total_score, score_breakdown_json, is_selected, rejection_reason),
        )
        await db.commit()


async def save_menu_option(
    response_id: int, venue_id: int, option_role: str, items_json: str, total_price: float | None
):
    """Save a composed menu option for a recommendation card."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO menu_options (response_id, venue_id, option_role, items_json, total_price) "
            "VALUES (?, ?, ?, ?, ?)",
            (response_id, venue_id, option_role, items_json, total_price),
        )
        await db.commit()


async def get_user_venue_affinity(user_id: int, venue_id: int) -> dict | None:
    """Get affinity record for a specific user-venue pair."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM user_venue_affinity WHERE user_id = ? AND venue_id = ?",
            (user_id, venue_id),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def update_user_venue_affinity(user_id: int, venue_id: int, **kwargs):
    """Upsert user-venue affinity. Creates row if missing, then updates given fields."""
    async with aiosqlite.connect(get_db_path()) as db:
        # Ensure row exists
        await db.execute(
            "INSERT OR IGNORE INTO user_venue_affinity (user_id, venue_id) VALUES (?, ?)",
            (user_id, venue_id),
        )
        if kwargs:
            fields = ", ".join(f"{k} = ?" for k in kwargs.keys())
            values = list(kwargs.values()) + [user_id, venue_id]
            await db.execute(
                f"UPDATE user_venue_affinity SET {fields} WHERE user_id = ? AND venue_id = ?",
                values,
            )
        await db.commit()


async def get_user_affinities(user_id: int) -> list[dict]:
    """Get all venue affinities for a user."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM user_venue_affinity WHERE user_id = ?",
            (user_id,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def save_visit(
    user_id: int,
    venue_id: int,
    recommendation_id: int | None = None,
    rating: int | None = None,
    comment: str | None = None,
):
    """Record a confirmed visit."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO visits (user_id, venue_id, recommendation_id, visited_at, rating, comment) "
            "VALUES (?, ?, ?, CURRENT_TIMESTAMP, ?, ?)",
            (user_id, venue_id, recommendation_id, rating, comment),
        )
        await db.commit()


async def get_dishes_by_venue(venue_id: int) -> list[dict]:
    """Get all available dishes for a venue."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM dishes WHERE venue_id = ? AND is_available = 1",
            (venue_id,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def get_current_menu(venue_id: int) -> dict | None:
    """Get the current (latest active) menu for a venue."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM menus WHERE venue_id = ? AND is_current = 1 ORDER BY version DESC LIMIT 1",
            (venue_id,),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


# ── Learning Pipeline ────────────────────────────────────────────


async def increment_venue_affinity(user_id: int, venue_name: str, rating: int):
    """Update user_venue_affinity after feedback. rating: 1=positive, -1=negative."""
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT id FROM venues WHERE name = ? AND is_active = 1", (venue_name,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return
            venue_id = row[0]
        await db.execute(
            "INSERT OR IGNORE INTO user_venue_affinity (user_id, venue_id) VALUES (?, ?)",
            (user_id, venue_id),
        )
        if rating > 0:
            await db.execute(
                "UPDATE user_venue_affinity "
                "SET positive_feedback_count = positive_feedback_count + 1, "
                "    affinity_score = affinity_score + 0.2 "
                "WHERE user_id = ? AND venue_id = ?",
                (user_id, venue_id),
            )
        else:
            await db.execute(
                "UPDATE user_venue_affinity "
                "SET negative_feedback_count = negative_feedback_count + 1, "
                "    affinity_score = MAX(affinity_score - 0.3, -1.0) "
                "WHERE user_id = ? AND venue_id = ?",
                (user_id, venue_id),
            )
        await db.commit()


async def get_user_affinity_map(user_id: int) -> dict[int, float]:
    """Return {venue_id: affinity_score} for a user."""
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT venue_id, affinity_score FROM user_venue_affinity WHERE user_id = ?",
            (user_id,),
        ) as cursor:
            rows = await cursor.fetchall()
            return {row[0]: row[1] for row in rows}


async def update_dish_affinity(user_id: int, dish_name: str, cuisine: str, rating: int):
    """Update user_dish_affinity after feedback."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT OR IGNORE INTO user_dish_affinity (user_id, dish_name, cuisine) VALUES (?, ?, ?)",
            (user_id, dish_name, cuisine),
        )
        if rating > 0:
            await db.execute(
                "UPDATE user_dish_affinity "
                "SET positive_count = positive_count + 1, "
                "    affinity_score = affinity_score + 0.2 "
                "WHERE user_id = ? AND dish_name = ?",
                (user_id, dish_name),
            )
        else:
            await db.execute(
                "UPDATE user_dish_affinity "
                "SET negative_count = negative_count + 1, "
                "    affinity_score = MAX(affinity_score - 0.3, -1.0) "
                "WHERE user_id = ? AND dish_name = ?",
                (user_id, dish_name),
            )
        await db.commit()


# ── A/B Experiments ──────────────────────────────────────────────


async def create_experiment(name: str, description: str, variants: str, traffic_pct: int = 100) -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "INSERT INTO experiments (name, description, variants, traffic_pct) VALUES (?, ?, ?, ?)",
            (name, description, variants, traffic_pct),
        )
        await db.commit()
        return cursor.lastrowid


async def get_active_experiments() -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM experiments WHERE is_active = 1") as cursor:
            return [dict(r) for r in await cursor.fetchall()]


async def get_user_variant(user_id: int, experiment_id: int) -> str | None:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT variant FROM user_experiments WHERE user_id = ? AND experiment_id = ?",
            (user_id, experiment_id),
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else None


async def assign_user_variant(user_id: int, experiment_id: int, variant: str):
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT OR IGNORE INTO user_experiments (user_id, experiment_id, variant) VALUES (?, ?, ?)",
            (user_id, experiment_id, variant),
        )
        await db.commit()


async def deactivate_experiment(name: str):
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE experiments SET is_active = 0 WHERE name = ?", (name,))
        await db.commit()


# ── RBAC ─────────────────────────────────────────────────────────


async def get_user_role(user_id: int) -> str:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute("SELECT role FROM users WHERE id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row and row[0] else "user"


async def set_user_role(user_id: int, role: str):
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
        await db.commit()


async def get_all_users_count() -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cursor:
            row = await cursor.fetchone()
            return row[0]


async def get_feedback_stats() -> dict:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute("SELECT rating, COUNT(*) FROM feedback_events GROUP BY rating") as cursor:
            rows = await cursor.fetchall()
            return {row[0]: row[1] for row in rows}


# ── History & Favorites ─────────────────────────────────────────


async def get_user_history(user_id: int, limit: int = 10) -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT rr.id, rr.query_text, rr.created_at, resp.cards_json "
            "FROM recommendation_requests rr "
            "LEFT JOIN recommendation_responses resp ON resp.request_id = rr.id "
            "WHERE rr.user_id = ? ORDER BY rr.created_at DESC LIMIT ?",
            (user_id, limit),
        ) as cursor:
            return [dict(r) for r in await cursor.fetchall()]


async def save_favorite(user_id: int, venue_name: str, venue_id: int | None = None, note: str | None = None):
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT OR REPLACE INTO saved_recommendations (user_id, venue_id, venue_name, note) VALUES (?, ?, ?, ?)",
            (user_id, venue_id, venue_name, note),
        )
        await db.commit()


async def remove_favorite(user_id: int, venue_name: str):
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "DELETE FROM saved_recommendations WHERE user_id = ? AND venue_name = ?",
            (user_id, venue_name),
        )
        await db.commit()


async def get_favorites(user_id: int) -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT sr.*, v.address, v.avg_check, v.rating_2gis "
            "FROM saved_recommendations sr "
            "LEFT JOIN venues v ON v.id = sr.venue_id "
            "WHERE sr.user_id = ? ORDER BY sr.created_at DESC",
            (user_id,),
        ) as cursor:
            return [dict(r) for r in await cursor.fetchall()]


async def get_favorite_venue_ids(user_id: int) -> set[int]:
    """Return set of venue_ids that the user has favorited."""
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT venue_id FROM saved_recommendations WHERE user_id = ? AND venue_id IS NOT NULL",
            (user_id,),
        ) as cursor:
            return {row[0] for row in await cursor.fetchall()}


async def is_favorite(user_id: int, venue_name: str) -> bool:
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT 1 FROM saved_recommendations WHERE user_id = ? AND venue_name = ?",
            (user_id, venue_name),
        ) as cursor:
            return await cursor.fetchone() is not None


# ── Proactive Notifications ─────────────────────────────────────


async def get_active_users_for_notification(min_requests: int = 2) -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT u.*, up.platform_id "
            "FROM users u "
            "JOIN user_platforms up ON up.user_id = u.id AND up.platform = 'telegram' "
            "WHERE u.onboarding_done = 1 "
            "AND u.id IN ("
            "  SELECT user_id FROM recommendation_requests "
            "  GROUP BY user_id HAVING COUNT(*) >= ?"
            ")",
            (min_requests,),
        ) as cursor:
            return [dict(r) for r in await cursor.fetchall()]


async def get_user_top_venues(user_id: int, limit: int = 3) -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT uva.*, v.name, v.address, v.cuisine "
            "FROM user_venue_affinity uva "
            "JOIN venues v ON v.id = uva.venue_id "
            "WHERE uva.user_id = ? AND uva.affinity_score > 0 "
            "ORDER BY uva.affinity_score DESC LIMIT ?",
            (user_id, limit),
        ) as cursor:
            return [dict(r) for r in await cursor.fetchall()]


async def save_rich_feedback(user_id: int, venue_name: str, rating: int, request_text: str, feedback_type: str | None = None, detail: str | None = None):
    """Save rich feedback with type and detail."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO feedback_events (user_id, venue_name, rating, request_text, feedback_type, detail) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, venue_name, rating, request_text, feedback_type, detail),
        )
        await db.commit()


# ── Progressive Profiling ──────────────────────────────────────


async def get_user_request_count(user_id: int) -> int:
    """Count total recommendation requests for a user."""
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM recommendation_requests WHERE user_id = ?", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return row[0]


# ── Metrics & Incidents ──────────────────────────────────────────


async def get_cohort_metrics() -> dict:
    """Get metrics broken down by time-of-day cohort."""
    async with aiosqlite.connect(get_db_path()) as db:
        metrics = {}
        # Total requests by hour bucket
        async with db.execute(
            "SELECT "
            "  CASE "
            "    WHEN CAST(strftime('%H', created_at) AS INTEGER) BETWEEN 6 AND 11 THEN 'morning' "
            "    WHEN CAST(strftime('%H', created_at) AS INTEGER) BETWEEN 12 AND 16 THEN 'lunch' "
            "    WHEN CAST(strftime('%H', created_at) AS INTEGER) BETWEEN 17 AND 21 THEN 'dinner' "
            "    ELSE 'night' "
            "  END as cohort, COUNT(*) as cnt "
            "FROM recommendation_requests GROUP BY cohort"
        ) as cursor:
            metrics["requests_by_time"] = {row[0]: row[1] for row in await cursor.fetchall()}

        # Feedback by rating
        async with db.execute(
            "SELECT rating, COUNT(*) FROM feedback_events GROUP BY rating"
        ) as cursor:
            metrics["feedback"] = {row[0]: row[1] for row in await cursor.fetchall()}

        # Avg latency
        async with db.execute(
            "SELECT AVG(latency_ms) FROM recommendation_responses WHERE latency_ms IS NOT NULL"
        ) as cursor:
            row = await cursor.fetchone()
            metrics["avg_latency_ms"] = round(row[0]) if row[0] else 0

        # Active users (made request in last 7 days)
        async with db.execute(
            "SELECT COUNT(DISTINCT user_id) FROM recommendation_requests "
            "WHERE created_at > datetime('now', '-7 days')"
        ) as cursor:
            metrics["wau"] = (await cursor.fetchone())[0]

        # Total favorites
        async with db.execute("SELECT COUNT(*) FROM saved_recommendations") as cursor:
            metrics["total_favorites"] = (await cursor.fetchone())[0]

        return metrics


async def create_incident(reported_by: int, request_id: int | None, tag: str, description: str) -> int:
    """Create an incident report."""
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "INSERT INTO incidents (reported_by, request_id, tag, description) VALUES (?, ?, ?, ?)",
            (reported_by, request_id, tag, description),
        )
        await db.commit()
        return cursor.lastrowid


async def get_open_incidents(limit: int = 10) -> list[dict]:
    """Get open incidents."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM incidents WHERE status = 'open' ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ) as cursor:
            return [dict(r) for r in await cursor.fetchall()]


async def close_incident(incident_id: int):
    """Close an incident."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE incidents SET status = 'closed' WHERE id = ?", (incident_id,))
        await db.commit()


async def update_user_consents(
    user_id: int,
    consent_terms: int,
    consent_data: int,
    consent_food_prefs: int,
    consent_marketing: int,
):
    """Save user consent choices."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET consent_terms=?, consent_data=?, "
            "consent_food_prefs=?, consent_marketing=? WHERE id=?",
            (consent_terms, consent_data, consent_food_prefs, consent_marketing, user_id),
        )
        await db.commit()


async def update_work_location(user_id: int, lat: float | None, lon: float | None, address: str):
    """Save user work location."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET work_lat=?, work_lon=?, work_address=? WHERE id=?",
            (lat, lon, address, user_id),
        )
        await db.commit()


async def set_user_guest_flag(user_id: int, is_guest: int):
    """Set or clear guest flag (1=guest, 0=registered)."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET is_guest=? WHERE id=?",
            (is_guest, user_id),
        )
        await db.commit()


async def get_user_by_phone(phone: str) -> dict | None:
    """Get user by phone number. Returns None if not found."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE phone = ?", (phone,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def create_user_with_phone(phone: str, telegram_id: str) -> int:
    """Create user with phone as primary identifier + telegram platform link. Returns user_id.
    Raises IntegrityError if phone already exists — caller must check get_user_by_phone first.
    """
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "INSERT INTO users (phone, is_guest) VALUES (?, 1)",
            (phone,),
        )
        user_id = cursor.lastrowid
        if telegram_id:
            await db.execute(
                "INSERT OR IGNORE INTO user_platforms (user_id, platform, platform_id) VALUES (?, 'telegram', ?)",
                (user_id, str(telegram_id)),
            )
        await db.commit()
        return user_id


async def ensure_platform_link(user_id: int, platform: str, platform_id: str) -> None:
    """Create platform→user link if it doesn't exist yet. Idempotent."""
    if not platform_id:
        return
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT OR IGNORE INTO user_platforms (user_id, platform, platform_id) VALUES (?, ?, ?)",
            (user_id, platform, str(platform_id)),
        )
        await db.commit()
