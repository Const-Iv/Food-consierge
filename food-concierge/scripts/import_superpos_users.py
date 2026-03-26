"""
One-time import of SuperPos guests into Food Concierge.
Reads SuperPos PostgreSQL (read-only), writes to FC SQLite.

Usage:
  cd food-concierge
  SUPERPOS_DB_URL=postgresql://user:pass@5.35.89.94/wavebot \
  CLAUDE_PROXY_API_KEY=xxx \
  DB_PATH=food_concierge.db \
  python scripts/import_superpos_users.py

Imports guests from KUB (org_id=3) and WAVE (org_id=8) who have tg_id.
Sets onboarding_done=0 so they see confirmation screen on first bot interaction.
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncpg

import config  # noqa: F401 — loads env
from bot.db.database import init_db
from bot.db.queries import (
    get_or_create_user_by_platform,
    update_user_phone,
    update_user_profile,
)

SUPERPOS_DB_URL = os.environ["SUPERPOS_DB_URL"]

# Production org_ids on beget PostgreSQL
# Run scripts/discover_orgs.py to list all orgs and find Nobel's id
KUB_ORG_ID = 3
WAVE_ORG_ID = 8
NOBEL_ORG_ID = None  # TODO: find via discover_orgs.py, then set e.g. = 12

SUPERPOS_QUERY = """
SELECT
    g.tg_id,
    g.phone_e164,
    g.name,
    g.surname,
    ugp.allergies,
    ugp.dietary_flags,
    gs.avg_check,
    (SELECT delivery_lat FROM qrmenu_orders
     WHERE guest_id = g.id
       AND delivery_type = 'delivery'
       AND delivery_lat IS NOT NULL
     ORDER BY created_at DESC LIMIT 1) AS home_lat,
    (SELECT delivery_lng FROM qrmenu_orders
     WHERE guest_id = g.id
       AND delivery_type = 'delivery'
       AND delivery_lng IS NOT NULL
     ORDER BY created_at DESC LIMIT 1) AS home_lon,
    (SELECT COALESCE(delivery_city, '') || ', ' ||
            COALESCE(delivery_street, '') || ', ' ||
            COALESCE(delivery_building, '')
     FROM qrmenu_orders
     WHERE guest_id = g.id
       AND delivery_type = 'delivery'
       AND delivery_lat IS NOT NULL
     ORDER BY created_at DESC LIMIT 1) AS home_address,
    (SELECT json_agg(sub.product_name ORDER BY sub.cnt DESC)
     FROM (
         SELECT oi.product_name, COUNT(*) AS cnt
         FROM qrmenu_order_items oi
         JOIN qrmenu_orders o ON o.id = oi.order_id
         WHERE o.guest_id = g.id
         GROUP BY oi.product_name
         ORDER BY cnt DESC
         LIMIT 10
     ) sub) AS top_dishes
FROM guests g
LEFT JOIN unified_guest_profiles ugp ON ugp.phone10 = g.phone10
LEFT JOIN guest_scores gs ON gs.guest_id = g.id
WHERE g.tg_id IS NOT NULL
  AND g.org_id IN ($1, $2)
  -- Nobel: add $3 = NOBEL_ORG_ID once known
"""


def map_budget(avg_check) -> tuple[int, int]:
    if not avg_check:
        return 0, 2000
    avg = float(avg_check)
    if avg < 700:
        return 0, 700
    if avg < 1500:
        return 700, 1500
    return 1500, 9999


def map_restrictions(allergies, dietary_flags) -> list[str]:
    restrictions = set()
    allergen_map = {
        "dairy": "no_dairy",
        "gluten": "no_gluten",
        "nuts": "no_nuts",
        "eggs": "no_eggs",
        "fish": "no_fish",
    }
    for a in (allergies or []):
        if a in allergen_map:
            restrictions.add(allergen_map[a])

    flags = dietary_flags or {}
    if flags.get("vegan"):
        restrictions.add("vegan")
    if flags.get("vegetarian"):
        restrictions.add("vegetarian")
    if flags.get("lactose_free"):
        restrictions.add("no_dairy")
    if flags.get("gluten_free"):
        restrictions.add("no_gluten")
    if flags.get("no_alcohol"):
        restrictions.add("no_alcohol")

    return sorted(restrictions)


async def classify_cuisines(top_dishes: list) -> list[str]:
    """Ask Claude to classify top dish names into cuisine types."""
    from bot.services.claude_client import get_recommendation

    if not top_dishes:
        return []

    dishes_str = ", ".join(str(d) for d in top_dishes[:10])
    prompt = (
        f"Classify these Russian restaurant dish names into cuisine types. "
        f"Dishes: {dishes_str}. "
        f"Return ONLY a JSON array using values from: "
        f"[\"asian\", \"japanese\", \"italian\", \"russian\", \"european\", \"mexican\", \"any\"]. "
        f"Example response: [\"russian\", \"european\"]. "
        f"Return the JSON array only, no explanation."
    )
    try:
        result = await get_recommendation(
            system_prompt="You are a food classifier. Respond with only a valid JSON array.",
            user_context=prompt,
        )
        # Extract JSON array from response
        import re
        match = re.search(r"\[.*?\]", result, re.DOTALL)
        if match:
            cuisines = json.loads(match.group())
            valid = {"asian", "japanese", "italian", "russian", "european", "mexican", "any"}
            return [c for c in cuisines if c in valid]
    except Exception as e:
        print(f"    [warn] cuisine classify failed: {e}")
    return []


async def main():
    await init_db()

    conn = await asyncpg.connect(SUPERPOS_DB_URL)
    try:
        rows = await conn.fetch(SUPERPOS_QUERY, KUB_ORG_ID, WAVE_ORG_ID)
    finally:
        await conn.close()

    print(f"Found {len(rows)} SuperPos guests with tg_id (KUB + WAVE)")

    imported = 0
    skipped = 0

    for row in rows:
        tg_id = str(row["tg_id"])
        phone = row["phone_e164"]
        name = " ".join(filter(None, [row["name"], row["surname"]])) or None

        # Create/find user in FC
        user = await get_or_create_user_by_platform("telegram", tg_id, name)

        if phone:
            await update_user_phone(user["id"], phone)

        restrictions = map_restrictions(row["allergies"], row["dietary_flags"])
        budget_min, budget_max = map_budget(row["avg_check"])

        top_dishes = list(row["top_dishes"] or [])
        cuisines = await classify_cuisines(top_dishes)
        if not cuisines:
            cuisines = ["any"]

        profile = dict(
            preferred_cuisines=json.dumps(cuisines, ensure_ascii=False),
            restrictions=json.dumps(restrictions, ensure_ascii=False),
            budget_min=budget_min,
            budget_max=budget_max,
            onboarding_done=0,  # shows confirmation screen on first bot visit
        )
        if row["home_lat"]:
            profile["home_lat"] = float(row["home_lat"])
            profile["home_lon"] = float(row["home_lon"])
            profile["home_address"] = (row["home_address"] or "").strip(", ")

        await update_user_profile(user["id"], **profile)
        imported += 1

        if imported % 10 == 0:
            print(f"  Imported {imported}/{len(rows)}...")

    print(f"\nDone. Imported: {imported}, skipped: {skipped}")
    print("Users will see confirmation screen on first bot interaction (onboarding_done=0).")


if __name__ == "__main__":
    asyncio.run(main())
