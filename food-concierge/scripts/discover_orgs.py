"""
List all organizations in SuperPos/WellCa PostgreSQL.
Use this to find Nobel's org_id and org_code.

Usage:
  SUPERPOS_DB_URL=postgresql://user:pass@5.35.89.94/wavebot \
  python scripts/discover_orgs.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncpg

SUPERPOS_DB_URL = os.environ["SUPERPOS_DB_URL"]


async def main():
    conn = await asyncpg.connect(SUPERPOS_DB_URL)

    print("=== organizations (INTEGER org_id, used in guests table) ===")
    rows = await conn.fetch("SELECT id, code, name, type, is_active FROM organizations ORDER BY id")
    for r in rows:
        print(f"  id={r['id']:3d}  code={r['code']!r:15s}  name={r['name']!r:30s}  type={r['type']}  active={r['is_active']}")

    print("\n=== qrmenu_restaurants (TEXT org_id, used in menu/products) ===")
    rows = await conn.fetch(
        "SELECT id, org_id, name, is_active FROM qrmenu_restaurants ORDER BY org_id, id"
    )
    for r in rows:
        print(f"  id={r['id']:3d}  org_id={r['org_id']!r:15s}  name={r['name']!r:30s}  active={r['is_active']}")

    print("\n=== guests count per org_id ===")
    rows = await conn.fetch(
        "SELECT org_id, COUNT(*) AS cnt, COUNT(tg_id) AS with_tg "
        "FROM guests GROUP BY org_id ORDER BY org_id"
    )
    for r in rows:
        print(f"  org_id={r['org_id']:3d}  total={r['cnt']:5d}  with_tg_id={r['with_tg']:5d}")

    await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
