"""
Enrich FC venues with ratings and review snippets from SuperPos DBs.

Usage:
  python scripts/enrich_venues_reviews.py

Reads reviews from SuperPos (main server via SSH tunnel or direct) and beget,
generates AI summary of what people praise, saves to FC SQLite.

Env vars needed:
  SUPERPOS_DB_URL        — postgresql://... for main server (KUB org_id=3, WAVE org_id=8)
  SUPERPOS_BEGET_DB_URL  — postgresql://... for beget (Nobel org_id=11)
  CLAUDE_PROXY_BASE_URL  — Claude proxy endpoint
  CLAUDE_PROXY_API_KEY   — Claude proxy key
  DB_PATH                — FC SQLite path
"""
import asyncio
import os
import sys

import asyncpg
import aiosqlite
import anthropic

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Venue config: FC venue name → (superpos_db_url_env, org_id, 2gis_url, yandex_url)
VENUE_CONFIG = {
    "KUB": (
        "SUPERPOS_DB_URL", 3,
        "https://2gis.ru/kirov/firm/70000001081966539/tab/reviews",
        "https://yandex.ru/maps/org/kub/150757121555/reviews/",
    ),
    "Wave": (
        "SUPERPOS_DB_URL", 8,
        "https://2gis.ru/kirov/firm/70000001104880596/tab/reviews",
        "https://yandex.ru/maps/org/wave/227993761880/reviews/",
    ),
    "Nobel": (
        "SUPERPOS_BEGET_DB_URL", 11,
        "https://2gis.ru/kirov/firm/70000001036037552",
        "https://yandex.com/maps/org/gastrobar_nobel/44029181914/reviews/",
    ),
}

CLAUDE_URL = os.environ.get("CLAUDE_PROXY_BASE_URL", "https://console.kubn8n.store/api/v1/claude")
CLAUDE_KEY = os.environ.get("CLAUDE_PROXY_API_KEY", "")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-4-5-20251001")
DB_PATH = os.environ.get("DB_PATH", "food_concierge.db")


async def get_ratings_and_reviews(db_url: str, org_id: int) -> dict:
    """Fetch avg ratings per platform and top positive review texts."""
    conn = await asyncpg.connect(db_url)
    try:
        rating_rows = await conn.fetch(
            "SELECT platform, AVG(rating) as avg FROM reviews "
            "WHERE org_id = $1 AND rating IS NOT NULL GROUP BY platform",
            org_id,
        )
        ratings = {r["platform"]: round(float(r["avg"]), 1) for r in rating_rows}

        review_rows = await conn.fetch(
            "SELECT review_text FROM reviews "
            "WHERE org_id = $1 AND rating >= 4 AND review_text IS NOT NULL "
            "AND length(review_text) > 60 ORDER BY rating DESC, review_date DESC LIMIT 20",
            org_id,
        )
        texts = [r["review_text"] for r in review_rows]
        return {"ratings": ratings, "reviews": texts}
    finally:
        await conn.close()


async def generate_snippet(venue_name: str, reviews: list[str]) -> str:
    """Ask Claude to summarize what people praise in 1 short line."""
    if not reviews:
        return ""

    sample = "\n".join(f"- {t[:300]}" for t in reviews[:20])
    prompt = (
        f"Вот отзывы о заведении «{venue_name}»:\n{sample}\n\n"
        "Выдели конкретные блюда, напитки или особенности которые чаще всего хвалят гости. "
        "Напиши до 3 конкретных пунктов через запятую (до 80 символов). "
        "НЕ ПИШИ общее типа 'уютная атмосфера' или 'хорошее обслуживание' — только конкретные позиции/фишки. "
        "Примеры хорошего ответа: «стейки из шкафа выдержки, авторские коктейли, кальян» или «бургеры, приставки PS5, кресла-мешки». "
        "Ответь ТОЛЬКО списком через запятую, без пояснений."
    )

    client = anthropic.AsyncAnthropic(
        api_key=CLAUDE_KEY,
        base_url=CLAUDE_URL,
        default_headers={"X-Claude-Key": CLAUDE_KEY},
    )
    message = await client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=100,
        messages=[{"role": "user", "content": prompt}],
    )
    return message.content[0].text.strip().strip('"').strip("«»")


async def update_venue_in_fc(
    name: str,
    rating_2gis: float | None,
    rating_yandex: float | None,
    url_2gis: str,
    url_yandex: str,
    review_snippet: str,
) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        # Add new columns if they don't exist yet (migration)
        for col, coltype in [
            ("rating_2gis", "REAL"),
            ("rating_yandex", "REAL"),
            ("url_2gis", "TEXT"),
            ("url_yandex", "TEXT"),
            ("review_snippet", "TEXT"),
        ]:
            try:
                await db.execute(f"ALTER TABLE venues ADD COLUMN {col} {coltype}")
            except Exception:
                pass  # already exists

        await db.execute(
            """UPDATE venues SET
                rating_2gis = ?, rating_yandex = ?,
                url_2gis = ?, url_yandex = ?,
                review_snippet = ?
               WHERE name = ?""",
            (rating_2gis, rating_yandex, url_2gis, url_yandex, review_snippet, name),
        )
        await db.commit()
        print(f"  Updated FC DB: {name} | 2ГИС={rating_2gis} Яндекс={rating_yandex} | «{review_snippet}»")


async def main():
    db_cache: dict[str, str] = {}  # env_var → resolved URL

    for venue_name, (db_env, org_id, url_2gis, url_yandex) in VENUE_CONFIG.items():
        print(f"\nProcessing {venue_name} (org_id={org_id})...")

        db_url = os.environ.get(db_env)
        if not db_url:
            print(f"  SKIP: {db_env} not set")
            continue

        try:
            data = await get_ratings_and_reviews(db_url, org_id)
        except Exception as e:
            print(f"  DB error: {e}")
            continue

        ratings = data["ratings"]
        rating_2gis = ratings.get("2gis")
        rating_yandex = ratings.get("yandex")
        print(f"  Ratings: 2ГИС={rating_2gis}, Яндекс={rating_yandex}, reviews={len(data['reviews'])}")

        snippet = ""
        if CLAUDE_KEY and data["reviews"]:
            try:
                snippet = await generate_snippet(venue_name, data["reviews"])
                print(f"  Snippet: «{snippet}»")
            except Exception as e:
                print(f"  Claude error: {e}")

        await update_venue_in_fc(
            name=venue_name,
            rating_2gis=rating_2gis,
            rating_yandex=rating_yandex,
            url_2gis=url_2gis,
            url_yandex=url_yandex,
            review_snippet=snippet,
        )

    print("\nDone.")


if __name__ == "__main__":
    asyncio.run(main())
