"""
Load venues from JSON file (produced by _extract_venues_pg.py) into FC SQLite.
No asyncpg needed — pure aiosqlite.

Usage:
  DB_PATH=food_concierge.db python scripts/load_venues_from_json.py venues.json
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: F401
from bot.db.database import init_db
from bot.db.queries import upsert_venue


async def main(json_path: str) -> None:
    await init_db()

    with open(json_path, encoding="utf-8") as f:
        venues = json.load(f)

    print(f"Loading {len(venues)} venues from {json_path}")

    for v in venues:
        venue_id = await upsert_venue(
            name=v["name"],
            address=v["address"],
            lat=v.get("lat"),
            lon=v.get("lon"),
            cuisine=json.dumps(v.get("cuisine", []), ensure_ascii=False),
            avg_check=v.get("avg_check"),
            phone=v.get("phone"),
            maps_url=v.get("maps_url", ""),
            dishes_json=json.dumps(v.get("dishes", []), ensure_ascii=False),
        )
        dishes_count = len(v.get("dishes", []))
        print(f"  OK {v['name']} - {dishes_count} dishes, avg_check={v.get('avg_check')}, id={venue_id}")

    print("Done.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/load_venues_from_json.py <venues.json> [venues2.json ...]")
        sys.exit(1)
    for path in sys.argv[1:]:
        asyncio.run(main(path))
