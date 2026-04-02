"""Menu versioning service — tracks changes between menu imports."""

import hashlib
import json
from datetime import datetime, timezone
from typing import Optional

import aiosqlite

from bot.db.database import get_db_path
from bot.services.dish_intelligence import normalize_dishes_for_storage


def _dishes_checksum(dishes: list[dict]) -> str:
    """MD5 hash of sorted JSON for dedup."""
    normalized = sorted(
        [
            {
                "name": d.get("name", ""),
                "price": d.get("price"),
                "description": d.get("description", ""),
            }
            for d in dishes
        ],
        key=lambda x: x["name"].lower(),
    )
    blob = json.dumps(normalized, ensure_ascii=False, sort_keys=True)
    return hashlib.md5(blob.encode("utf-8")).hexdigest()


def get_freshness_score(fetched_at: datetime, max_days: int = 90) -> float:
    """Linear decay from 1.0 (fresh) to 0.0 (max_days old)."""
    if fetched_at.tzinfo is None:
        fetched_at = fetched_at.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    age_days = (now - fetched_at).total_seconds() / 86400
    score = max(0.0, 1.0 - age_days / max_days)
    return round(score, 6)


def _compute_diff(old_dishes: list[dict], new_dishes: list[dict]) -> dict:
    """Compare two dish lists by name, return {added, removed, changed}."""
    old_by_name = {d["name"]: d for d in old_dishes}
    new_by_name = {d["name"]: d for d in new_dishes}

    old_names = set(old_by_name)
    new_names = set(new_by_name)

    added = [new_by_name[n] for n in new_names - old_names]
    removed = [old_by_name[n] for n in old_names - new_names]

    changed = []
    for name in old_names & new_names:
        od = old_by_name[name]
        nd = new_by_name[name]
        if od.get("price") != nd.get("price") or od.get("description") != nd.get("description"):
            changed.append({"name": name, "old": od, "new": nd})

    return {"added": added, "removed": removed, "changed": changed}


async def import_menu_version(
    venue_id: int,
    dishes: list[dict],
    source: str = "parsed",
) -> int:
    """
    Import a new menu version for a venue.

    Returns the menu_id of the new (or existing unchanged) version.
    """
    normalized_dishes = normalize_dishes_for_storage(dishes)
    db_path = get_db_path()
    checksum = _dishes_checksum(normalized_dishes)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    freshness = get_freshness_score(datetime.now(timezone.utc))

    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row

        # 1. Check if current menu has the same checksum (skip duplicate)
        async with db.execute(
            "SELECT id, version, raw_json FROM menus WHERE venue_id=? AND is_current=1 ORDER BY id DESC LIMIT 1",
            (venue_id,),
        ) as cur:
            current_row = await cur.fetchone()

        if current_row and current_row["checksum"] if False else None:
            # checksum column read directly
            pass

        # Re-fetch with checksum column
        async with db.execute(
            "SELECT id, version, raw_json, checksum FROM menus WHERE venue_id=? AND is_current=1 ORDER BY id DESC LIMIT 1",
            (venue_id,),
        ) as cur:
            current_row = await cur.fetchone()

        if current_row and current_row["checksum"] == checksum:
            # Same content — return existing menu_id
            return current_row["id"]

        old_menu_id: Optional[int] = None
        old_dishes: list[dict] = []
        next_version = 1

        if current_row:
            old_menu_id = current_row["id"]
            next_version = (current_row["version"] or 0) + 1
            try:
                old_dishes = json.loads(current_row["raw_json"] or "[]")
            except (json.JSONDecodeError, TypeError):
                old_dishes = []

            # 2. Deactivate old menu
            await db.execute(
                "UPDATE menus SET is_current=0 WHERE id=?",
                (old_menu_id,),
            )

        # 3. Insert new menu version
        raw_json = json.dumps(normalized_dishes, ensure_ascii=False)
        await db.execute(
            """INSERT INTO menus (venue_id, version, source, fetched_at, is_current, raw_json,
                                  freshness_score, dish_count, checksum)
               VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?)""",
            (
                venue_id,
                next_version,
                source,
                now,
                raw_json,
                freshness,
                len(normalized_dishes),
                checksum,
            ),
        )
        async with db.execute("SELECT last_insert_rowid()") as cur:
            new_menu_id: int = (await cur.fetchone())[0]

        # 4. Insert dishes into dishes table
        for dish in normalized_dishes:
            await db.execute(
                """INSERT INTO dishes
                   (venue_id, menu_id, name, description, category, price,
                    kcal, protein_g, fat_g, carbs_g, allergens, tags, signals, is_available, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    venue_id,
                    new_menu_id,
                    dish.get("name", ""),
                    dish.get("description"),
                    dish.get("category"),
                    dish.get("price"),
                    dish.get("kcal"),
                    dish.get("protein_g"),
                    dish.get("fat_g"),
                    dish.get("carbs_g"),
                    json.dumps(dish.get("allergens", []), ensure_ascii=False)
                    if dish.get("allergens") is not None
                    else None,
                    json.dumps(dish.get("tags", []), ensure_ascii=False)
                    if dish.get("tags") is not None
                    else None,
                    json.dumps(dish.get("signals", {}), ensure_ascii=False),
                    dish.get("is_available", 1),
                    now,
                ),
            )

        # 5. Generate diff and save to menu_diffs
        diff = _compute_diff(old_dishes, new_dishes=normalized_dishes)
        await db.execute(
            """INSERT INTO menu_diffs
               (venue_id, old_menu_id, new_menu_id, added_json, removed_json, changed_json)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                venue_id,
                old_menu_id,
                new_menu_id,
                json.dumps(diff["added"], ensure_ascii=False),
                json.dumps(diff["removed"], ensure_ascii=False),
                json.dumps(diff["changed"], ensure_ascii=False),
            ),
        )

        # 6. Update venues.dishes_json
        await db.execute(
            "UPDATE venues SET dishes_json=? WHERE id=?",
            (raw_json, venue_id),
        )

        await db.commit()

    return new_menu_id


async def get_menu_history(venue_id: int) -> list[dict]:
    """Return all menu versions with their diffs for a venue."""
    db_path = get_db_path()
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute(
            """SELECT m.id, m.version, m.source, m.fetched_at, m.is_current,
                      m.freshness_score, m.dish_count, m.checksum,
                      d.added_json, d.removed_json, d.changed_json, d.old_menu_id
               FROM menus m
               LEFT JOIN menu_diffs d ON d.new_menu_id = m.id
               WHERE m.venue_id = ?
               ORDER BY m.version ASC""",
            (venue_id,),
        ) as cur:
            rows = await cur.fetchall()

    result = []
    for row in rows:
        result.append(
            {
                "menu_id": row["id"],
                "version": row["version"],
                "source": row["source"],
                "fetched_at": row["fetched_at"],
                "is_current": bool(row["is_current"]),
                "freshness_score": row["freshness_score"],
                "dish_count": row["dish_count"],
                "checksum": row["checksum"],
                "diff": {
                    "old_menu_id": row["old_menu_id"],
                    "added": json.loads(row["added_json"] or "[]"),
                    "removed": json.loads(row["removed_json"] or "[]"),
                    "changed": json.loads(row["changed_json"] or "[]"),
                },
            }
        )
    return result
