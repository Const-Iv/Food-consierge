"""Backfill deterministic dish signals into venues.dishes_json and dishes.signals."""

from __future__ import annotations

import asyncio
import json

import aiosqlite

from bot.db.database import get_db_path
from bot.services.dish_intelligence import normalize_dishes_for_storage


async def main() -> None:
    db_path = get_db_path()
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute("SELECT id, dishes_json FROM venues WHERE dishes_json IS NOT NULL AND dishes_json != '[]'") as cur:
            venue_rows = await cur.fetchall()

        for venue in venue_rows:
            try:
                dishes = json.loads(venue["dishes_json"] or "[]")
            except Exception:
                continue
            if not isinstance(dishes, list):
                continue
            normalized = normalize_dishes_for_storage(dishes)
            await db.execute(
                "UPDATE venues SET dishes_json = ? WHERE id = ?",
                (json.dumps(normalized, ensure_ascii=False), venue["id"]),
            )

        async with db.execute("SELECT id, name, description, category, allergens, tags FROM dishes") as cur:
            dish_rows = await cur.fetchall()

        for row in dish_rows:
            dish = dict(row)
            normalized = normalize_dishes_for_storage([dish])[0]
            await db.execute(
                "UPDATE dishes SET signals = ? WHERE id = ?",
                (json.dumps(normalized.get("signals", {}), ensure_ascii=False), row["id"]),
            )

        await db.commit()


if __name__ == "__main__":
    asyncio.run(main())
