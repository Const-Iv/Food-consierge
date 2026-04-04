"""
Auth query functions for the venue owner cabinet.

Password hashing uses bcrypt.  All functions are async and use the
shared aiosqlite connection pattern (get_db_path).
"""

import bcrypt
import aiosqlite
from datetime import datetime, timezone

from bot.db.database import get_db_path


async def register_venue_owner(email: str, password: str) -> int:
    """
    Create a new user with role='venue_owner' and a bcrypt-hashed password.

    Returns the new user's id.
    Raises ValueError if the email already exists.
    """
    email = email.strip().lower()
    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row

        # Check duplicate
        async with db.execute(
            "SELECT id FROM users WHERE email = ?", (email,)
        ) as cursor:
            if await cursor.fetchone():
                raise ValueError(f"Email already registered: {email}")

        cursor = await db.execute(
            "INSERT INTO users (email, password_hash, role) VALUES (?, ?, 'venue_owner')",
            (email, password_hash),
        )
        user_id = cursor.lastrowid
        await db.commit()
        return user_id


async def get_venue_owner_by_email(email: str) -> dict | None:
    """
    Fetch a user row by email.

    Returns a dict or None if not found.
    """
    email = email.strip().lower()
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def verify_venue_owner_password(email: str, password: str) -> dict | None:
    """
    Verify bcrypt password for the given email.

    Returns the user dict on success, None on failure (wrong password or
    email not found).
    """
    user = await get_venue_owner_by_email(email)
    if not user:
        return None
    stored_hash = user.get("password_hash")
    if not stored_hash:
        return None
    if not bcrypt.checkpw(password.encode(), stored_hash.encode()):
        return None
    return user


async def get_owned_venues(user_id: int) -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT v.id, v.name, v.address, v.venue_type, v.is_active,
                      v.cover_photo_url, vo.role as owner_role
               FROM venues v
               JOIN venue_owners vo ON vo.venue_id = v.id
               WHERE vo.user_id = ? AND vo.is_active = 1
               ORDER BY v.name""",
            (user_id,),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def search_venues_for_claim(query: str) -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT id, name, address, phone FROM venues
               WHERE is_active = 1 AND (name LIKE ? OR address LIKE ?)
               ORDER BY name LIMIT 20""",
            (f"%{query}%", f"%{query}%"),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def create_venue_ownership(user_id: int, venue_id: int, method: str = "sms") -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            """INSERT OR IGNORE INTO venue_owners (user_id, venue_id, verified_at, verification_method)
               VALUES (?, ?, ?, ?)""",
            (user_id, venue_id, datetime.now(timezone.utc).isoformat(), method),
        )
        await db.commit()
        return cursor.lastrowid


async def get_venue_phone(venue_id: int) -> str | None:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT phone FROM venues WHERE id = ?", (venue_id,)) as cur:
            row = await cur.fetchone()
    return row["phone"] if row else None


async def get_venue_for_edit(venue_id: int) -> dict | None:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM venues WHERE id = ?", (venue_id,)) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None


async def update_venue_card(venue_id: int, **fields) -> None:
    allowed = {
        "name", "address", "lat", "lon", "phone", "venue_type", "description",
        "avg_check", "cuisine", "tags_json", "instagram", "vk", "telegram",
        "website", "cover_photo_url", "gallery_json", "delivery_links_json",
    }
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    values = list(updates.values()) + [venue_id]
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(f"UPDATE venues SET {set_clause} WHERE id = ?", values)
        await db.commit()


async def get_venue_hours(venue_id: int) -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM venue_hours WHERE venue_id = ? ORDER BY weekday", (venue_id,)
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def upsert_venue_hours(venue_id: int, hours: list[dict]) -> None:
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("DELETE FROM venue_hours WHERE venue_id = ?", (venue_id,))
        for h in hours:
            await db.execute(
                """INSERT INTO venue_hours (venue_id, weekday, open_time, close_time, is_closed, special_rules)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (venue_id, h["weekday"], h.get("open_time", ""), h.get("close_time", ""),
                 h.get("is_closed", 0), h.get("special_rules", "")),
            )
        await db.commit()


# ─── Dish query functions ──────────────────────────────────────────────────────

async def get_venue_dishes(venue_id: int, category: str | None = None) -> list[dict]:
    """Return all dishes for a venue, optionally filtered by category."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        if category:
            async with db.execute(
                """SELECT * FROM dishes
                   WHERE venue_id = ? AND category = ?
                   ORDER BY category, sort_order, name""",
                (venue_id, category),
            ) as cur:
                return [dict(r) for r in await cur.fetchall()]
        else:
            async with db.execute(
                """SELECT * FROM dishes
                   WHERE venue_id = ?
                   ORDER BY category, sort_order, name""",
                (venue_id,),
            ) as cur:
                return [dict(r) for r in await cur.fetchall()]


async def get_dish_by_id(dish_id: int) -> dict | None:
    """Fetch a single dish by primary key."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM dishes WHERE id = ?", (dish_id,)) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None


async def create_dish(
    venue_id: int,
    name: str,
    price: float | None,
    category: str | None,
    **extra,
) -> int:
    """Insert a new dish. Returns the new dish id.

    Extra kwargs: description, kcal, protein_g, fat_g, carbs_g, allergens, tags
    """
    allowed_extra = {"description", "kcal", "protein_g", "fat_g", "carbs_g", "allergens", "tags"}
    filtered = {k: v for k, v in extra.items() if k in allowed_extra and v is not None}
    cols = ["venue_id", "name", "price", "category"] + list(filtered.keys())
    placeholders = ", ".join("?" for _ in cols)
    values = [venue_id, name, price, category] + list(filtered.values())
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            f"INSERT INTO dishes ({', '.join(cols)}) VALUES ({placeholders})",
            values,
        )
        dish_id = cursor.lastrowid
        await db.commit()
    return dish_id


async def update_dish(dish_id: int, **fields) -> None:
    """Update allowed dish fields. Always sets updated_at=datetime('now')."""
    allowed = {
        "name", "price", "category", "description",
        "kcal", "protein_g", "fat_g", "carbs_g",
        "allergens", "tags", "is_available", "is_hidden",
        "sort_order", "manual_overrides_json",
    }
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    set_clause += ", updated_at = datetime('now')"
    values = list(updates.values()) + [dish_id]
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(f"UPDATE dishes SET {set_clause} WHERE id = ?", values)
        await db.commit()


async def set_dish_hidden(dish_id: int, hidden: bool) -> None:
    """Set or unset the is_hidden flag on a dish."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE dishes SET is_hidden = ?, updated_at = datetime('now') WHERE id = ?",
            (1 if hidden else 0, dish_id),
        )
        await db.commit()


async def delete_dish(dish_id: int) -> None:
    """Permanently delete a dish."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("DELETE FROM dishes WHERE id = ?", (dish_id,))
        await db.commit()


async def bulk_dishes_action(
    dish_ids: list[int],
    action: str,
    value: str = "",
    venue_id: int | None = None,
) -> None:
    """Apply a bulk action to multiple dishes.

    Actions: hide, stoplist, available, delete, category

    When venue_id is provided, only dishes belonging to that venue are
    affected (prevents cross-venue manipulation).
    """
    if not dish_ids:
        return
    placeholders = ", ".join("?" for _ in dish_ids)
    # SECURITY: scope all mutations to the owner's venue
    venue_clause = " AND venue_id = ?" if venue_id is not None else ""
    venue_param = [venue_id] if venue_id is not None else []
    async with aiosqlite.connect(get_db_path()) as db:
        if action == "hide":
            await db.execute(
                f"UPDATE dishes SET is_hidden = 1, updated_at = datetime('now') WHERE id IN ({placeholders}){venue_clause}",
                dish_ids + venue_param,
            )
        elif action == "stoplist":
            await db.execute(
                f"UPDATE dishes SET is_available = 0, updated_at = datetime('now') WHERE id IN ({placeholders}){venue_clause}",
                dish_ids + venue_param,
            )
        elif action == "available":
            await db.execute(
                f"UPDATE dishes SET is_available = 1, is_hidden = 0, updated_at = datetime('now') WHERE id IN ({placeholders}){venue_clause}",
                dish_ids + venue_param,
            )
        elif action == "delete":
            await db.execute(
                f"DELETE FROM dishes WHERE id IN ({placeholders}){venue_clause}",
                dish_ids + venue_param,
            )
        elif action == "category" and value:
            await db.execute(
                f"UPDATE dishes SET category = ?, updated_at = datetime('now') WHERE id IN ({placeholders}){venue_clause}",
                [value] + dish_ids + venue_param,
            )
        await db.commit()


async def get_venue_dish_categories(venue_id: int) -> list[str]:
    """Return distinct non-null categories for a venue's dishes, sorted."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT DISTINCT category FROM dishes
               WHERE venue_id = ? AND category IS NOT NULL AND category != ''
               ORDER BY category""",
            (venue_id,),
        ) as cur:
            return [row["category"] for row in await cur.fetchall()]


# ─── Event query functions ─────────────────────────────────────────────────────

async def get_venue_events(venue_id: int, event_type: str | None = None) -> list[dict]:
    """Return all events for a venue, optionally filtered by type, newest first."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        if event_type:
            async with db.execute(
                """SELECT * FROM venue_events
                   WHERE venue_id = ? AND type = ?
                   ORDER BY event_date DESC""",
                (venue_id, event_type),
            ) as cur:
                return [dict(r) for r in await cur.fetchall()]
        else:
            async with db.execute(
                """SELECT * FROM venue_events
                   WHERE venue_id = ?
                   ORDER BY event_date DESC""",
                (venue_id,),
            ) as cur:
                return [dict(r) for r in await cur.fetchall()]


async def get_event_by_id(event_id: int) -> dict | None:
    """Fetch a single event by primary key."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM venue_events WHERE id = ?", (event_id,)) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None


async def create_event(
    venue_id: int,
    title: str,
    description: str,
    event_type: str,
    category: str,
    event_date: str,
    event_time: str,
    price: str,
    created_by: int,
    is_recurring: bool = False,
    day_of_week: str = "",
    image_url: str = "",
    status: str = "active",
) -> int:
    """Insert a new event. Fetches venue name/address for denormalized fields.

    Returns the new event id.
    """
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        # Fetch venue name/address for denormalized storage
        venue_name = ""
        venue_address = ""
        async with db.execute(
            "SELECT name, address FROM venues WHERE id = ?", (venue_id,)
        ) as cur:
            row = await cur.fetchone()
            if row:
                venue_name = row["name"] or ""
                venue_address = row["address"] or ""

        cursor = await db.execute(
            """INSERT INTO venue_events
               (venue_id, title, description, type, category, event_date, event_time,
                price, created_by, is_recurring, day_of_week, image_url, status,
                venue_name, venue_address, source, is_active)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'cabinet', 1)""",
            (
                venue_id, title, description, event_type, category,
                event_date, event_time, price, created_by,
                1 if is_recurring else 0,
                day_of_week, image_url, status,
                venue_name, venue_address,
            ),
        )
        event_id = cursor.lastrowid
        await db.commit()
    return event_id


async def update_event(event_id: int, **fields) -> None:
    """Update allowed event fields. Always sets updated_at=datetime('now')."""
    allowed = {
        "title", "description", "type", "category",
        "event_date", "event_time", "price",
        "is_recurring", "day_of_week", "image_url", "status",
    }
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    set_clause += ", updated_at = datetime('now')"
    values = list(updates.values()) + [event_id]
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(f"UPDATE venue_events SET {set_clause} WHERE id = ?", values)
        await db.commit()


async def delete_event(event_id: int) -> None:
    """Permanently delete an event."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("DELETE FROM venue_events WHERE id = ?", (event_id,))
        await db.commit()


# ─── Integration query functions ───────────────────────────────────────────────

async def get_venue_integrations(venue_id: int) -> list[dict]:
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM venue_integrations WHERE venue_id = ?", (venue_id,)
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def upsert_integration(
    venue_id: int,
    int_type: str,
    config_json: str,
    sync_interval: str = "daily",
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT id FROM venue_integrations WHERE venue_id = ? AND type = ?",
            (venue_id, int_type),
        ) as cur:
            existing = await cur.fetchone()
        if existing:
            await db.execute(
                "UPDATE venue_integrations SET config_json = ?, sync_interval = ?, status = 'active' WHERE id = ?",
                (config_json, sync_interval, existing[0]),
            )
            await db.commit()
            return existing[0]
        else:
            cursor = await db.execute(
                "INSERT INTO venue_integrations (venue_id, type, config_json, sync_interval, created_at) VALUES (?, ?, ?, ?, ?)",
                (venue_id, int_type, config_json, sync_interval, now),
            )
            await db.commit()
            return cursor.lastrowid


async def delete_integration(integration_id: int) -> None:
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("DELETE FROM venue_integrations WHERE id = ?", (integration_id,))
        await db.commit()


async def update_delivery_links(venue_id: int, links_json: str) -> None:
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE venues SET delivery_links_json = ? WHERE id = ?",
            (links_json, venue_id),
        )
        await db.commit()


# ─── Stats query functions ─────────────────────────────────────────────────────

def _period_clause(period: str) -> str:
    """Return a SQL fragment for filtering by period. Uses :col: placeholder replaced by caller."""
    if period == "today":
        return "AND {col} >= date('now')"
    elif period == "week":
        return "AND {col} >= date('now', '-7 days')"
    elif period == "month":
        return "AND {col} >= date('now', '-30 days')"
    return ""


async def get_venue_stats(venue_id: int, period: str = "week") -> dict:
    """Return aggregate stats for a venue over the given period."""
    rr_clause = _period_clause(period).format(col="rr.created_at")
    ev_clause = _period_clause(period).format(col="event_time")
    vi_clause = _period_clause(period).format(col="created_at")

    async with aiosqlite.connect(get_db_path()) as db:
        # Recommendations: how many times venue appeared in recommendation candidates
        async with db.execute(
            f"SELECT COUNT(*) FROM recommendation_candidates rc "
            f"JOIN recommendation_requests rr ON rr.id = rc.request_id "
            f"WHERE rc.venue_id = ? {rr_clause}",
            (venue_id,),
        ) as cur:
            recommendations = (await cur.fetchone())[0]

        # Views: venue_detail_view events
        async with db.execute(
            f"SELECT COUNT(*) FROM events "
            f"WHERE venue_id = ? AND event_name = 'venue_detail_view' {ev_clause}",
            (venue_id,),
        ) as cur:
            views = (await cur.fetchone())[0]

        # Clicks: link_click events
        async with db.execute(
            f"SELECT COUNT(*) FROM events "
            f"WHERE venue_id = ? AND event_name = 'link_click' {ev_clause}",
            (venue_id,),
        ) as cur:
            clicks = (await cur.fetchone())[0]

        # Visits: confirmed visits from venue_intents
        async with db.execute(
            f"SELECT COUNT(*) FROM venue_intents "
            f"WHERE venue_id = ? AND survey_result = 'visited' {vi_clause}",
            (venue_id,),
        ) as cur:
            visits = (await cur.fetchone())[0]

        # Avg rank among recommendation candidates
        async with db.execute(
            f"SELECT AVG(rc.rank) FROM recommendation_candidates rc "
            f"JOIN recommendation_requests rr ON rr.id = rc.request_id "
            f"WHERE rc.venue_id = ? {rr_clause}",
            (venue_id,),
        ) as cur:
            avg_rank = (await cur.fetchone())[0]

    return {
        "recommendations": recommendations,
        "views": views,
        "clicks": clicks,
        "visits": visits,
        "avg_rank": round(avg_rank, 1) if avg_rank else None,
    }


async def get_venue_stats_daily(venue_id: int, period: str = "week") -> dict:
    """Return day-by-day counts for recommendations and views."""
    rr_clause = _period_clause(period).format(col="rr.created_at")
    ev_clause = _period_clause(period).format(col="event_time")

    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            f"SELECT date(rr.created_at) as day, COUNT(*) as cnt "
            f"FROM recommendation_candidates rc "
            f"JOIN recommendation_requests rr ON rr.id = rc.request_id "
            f"WHERE rc.venue_id = ? {rr_clause} "
            f"GROUP BY day ORDER BY day",
            (venue_id,),
        ) as cur:
            recs = [{"day": r[0], "count": r[1]} for r in await cur.fetchall()]

        async with db.execute(
            f"SELECT date(event_time) as day, COUNT(*) as cnt "
            f"FROM events "
            f"WHERE venue_id = ? AND event_name = 'venue_detail_view' {ev_clause} "
            f"GROUP BY day ORDER BY day",
            (venue_id,),
        ) as cur:
            views = [{"day": r[0], "count": r[1]} for r in await cur.fetchall()]

    return {"recommendations": recs, "views": views}


async def get_venue_reviews(venue_id: int, limit: int = 20) -> list[dict]:
    """Return recent guest feedback for a venue."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM venue_intents "
            "WHERE venue_id = ? AND (comment IS NOT NULL OR rating IS NOT NULL) "
            "ORDER BY created_at DESC LIMIT ?",
            (venue_id, limit),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_venue_top_queries(venue_id: int, limit: int = 10) -> list[dict]:
    """Return the most frequent search queries that surfaced this venue."""
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute(
            "SELECT rr.query_text, COUNT(*) as cnt "
            "FROM recommendation_candidates rc "
            "JOIN recommendation_requests rr ON rr.id = rc.request_id "
            "WHERE rc.venue_id = ? "
            "GROUP BY rr.query_text ORDER BY cnt DESC LIMIT ?",
            (venue_id, limit),
        ) as cur:
            return [{"query": r[0], "count": r[1]} for r in await cur.fetchall()]
