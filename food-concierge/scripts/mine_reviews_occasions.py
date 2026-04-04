#!/usr/bin/env python3
"""
Mine occasion signals from venue reviews stored in venue_reviews table.

For each venue, scans review texts for keyword patterns indicating
different dining occasions (romantic, business, family, celebration, friends).
Outputs per-venue occasion scores as JSON.

Usage:
    python scripts/mine_reviews_occasions.py
    python scripts/mine_reviews_occasions.py --output occasions.json

Env:
    DB_PATH  path to food_concierge.db (default: ../food_concierge.db)
"""
import argparse
import asyncio
import json
import os
import sys
from collections import defaultdict

import aiosqlite

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB_PATH = os.environ.get("DB_PATH", os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "food_concierge.db",
))

# ---------------------------------------------------------------------------
# Occasion keyword dictionaries (Russian)
# ---------------------------------------------------------------------------

OCCASION_KEYWORDS = {
    "romantic": {
        "strong": ["романтик", "романтическ", "свидани", "при свечах", "годовщин", "вдвоём", "интимн"],
        "medium": ["уютн", "атмосфер", "красив", "тихо", "спокойн"],
        "weak": ["приятн", "мило", "нежн"],
    },
    "business": {
        "strong": ["бизнес-ланч", "бизнес ланч", "деловой", "деловая", "переговор", "с клиент", "партнёр"],
        "medium": ["обед", "рабочий", "встреча"],
        "weak": ["быстро", "удобно"],
    },
    "family": {
        "strong": ["детская комната", "детское меню", "с детьми", "с ребёнк", "с ребенк", "детям"],
        "medium": ["семь", "всей семь", "игров", "раскраск", "аниматор"],
        "weak": ["уютн", "просторн"],
    },
    "celebration": {
        "strong": ["день рождени", "юбилей", "банкет", "корпоратив", "свадьб", "праздник", "отмечали"],
        "medium": ["торт", "поздравл", "подарок", "сюрприз"],
        "weak": ["весел", "шумн"],
    },
    "friends": {
        "strong": ["с друзьями", "компани", "весёлая", "тусовк", "караоке"],
        "medium": ["посидели", "кальян", "пиво", "коктейл"],
        "weak": ["шумн", "громк", "музык"],
    },
}

WEIGHT = {"strong": 3, "medium": 2, "weak": 1}

# Minimum number of reviews mentioning an occasion to count it
MIN_MENTION_REVIEWS = 3


# ---------------------------------------------------------------------------
# Mining logic
# ---------------------------------------------------------------------------

def score_review(text_lower: str) -> dict[str, tuple[int, bool]]:
    """Return per-occasion (points, matched) for a single review text."""
    results: dict[str, tuple[int, bool]] = {}
    for occasion, tiers in OCCASION_KEYWORDS.items():
        points = 0
        matched = False
        for tier, keywords in tiers.items():
            w = WEIGHT[tier]
            for kw in keywords:
                if kw in text_lower:
                    points += w
                    matched = True
        results[occasion] = (points, matched)
    return results


def compute_occasion_scores(
    reviews: list[dict],
) -> dict[str, float]:
    """Compute occasion scores for a venue given its reviews.

    Returns dict like {"romantic": 0.7, "business": 0.3, ...}.
    Only includes occasions where >= MIN_MENTION_REVIEWS reviews matched.
    """
    if not reviews:
        return {}

    review_count = len(reviews)
    # Per-occasion accumulators
    total_points: dict[str, int] = defaultdict(int)
    mention_count: dict[str, int] = defaultdict(int)

    for review in reviews:
        text = (review.get("text") or "").lower()
        if not text:
            continue
        per_occasion = score_review(text)
        for occasion, (points, matched) in per_occasion.items():
            if matched:
                total_points[occasion] += points
                mention_count[occasion] += 1

    scores: dict[str, float] = {}
    for occasion in OCCASION_KEYWORDS:
        if mention_count[occasion] >= MIN_MENTION_REVIEWS:
            raw = total_points[occasion] / (review_count * 2)
            scores[occasion] = round(min(1.0, raw), 3)

    return scores


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

async def check_table_exists(db: aiosqlite.Connection, table: str) -> bool:
    async with db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ) as cur:
        return await cur.fetchone() is not None


async def check_column_exists(
    db: aiosqlite.Connection, table: str, column: str,
) -> bool:
    async with db.execute(f"PRAGMA table_info({table})") as cur:
        rows = await cur.fetchall()
        return any(row[1] == column for row in rows)


async def load_all_reviews(db: aiosqlite.Connection) -> dict[int, list[dict]]:
    """Load all reviews grouped by venue_id."""
    db.row_factory = aiosqlite.Row
    async with db.execute(
        "SELECT venue_id, text, rating, source FROM venue_reviews "
        "WHERE text IS NOT NULL AND text != ''"
    ) as cur:
        rows = await cur.fetchall()

    by_venue: dict[int, list[dict]] = defaultdict(list)
    for row in rows:
        by_venue[row["venue_id"]].append(dict(row))
    return dict(by_venue)


async def load_venue_names(db: aiosqlite.Connection) -> dict[int, str]:
    async with db.execute("SELECT id, name FROM venues WHERE is_active = 1") as cur:
        return {row[0]: row[1] for row in await cur.fetchall()}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main(output_path: str | None = None) -> None:
    db_path = DB_PATH
    print(f"DB: {db_path}")

    async with aiosqlite.connect(db_path) as db:
        # Verify venue_reviews table exists
        if not await check_table_exists(db, "venue_reviews"):
            print("ERROR: table 'venue_reviews' does not exist in the database.")
            print("Run the review parsers first (parse_2gis_reviews.py, parse_yandex_reviews.py).")
            sys.exit(1)

        venue_names = await load_venue_names(db)
        reviews_by_venue = await load_all_reviews(db)

        total_reviews = sum(len(r) for r in reviews_by_venue.values())
        print(f"Loaded {total_reviews} reviews for {len(reviews_by_venue)} venues")

        # Compute scores
        all_scores: dict[int, dict[str, float]] = {}
        for venue_id, reviews in reviews_by_venue.items():
            scores = compute_occasion_scores(reviews)
            if scores:
                all_scores[venue_id] = scores

        print(f"\nVenues with occasion signals: {len(all_scores)}/{len(reviews_by_venue)}")
        print()

        # Print results
        for venue_id, scores in sorted(all_scores.items()):
            name = venue_names.get(venue_id, f"#{venue_id}")
            scores_str = ", ".join(f"{k}: {v}" for k, v in sorted(scores.items()))
            review_count = len(reviews_by_venue.get(venue_id, []))
            print(f"  {name} ({review_count} reviews): {scores_str}")

        # Try to save to venues.occasion_json column
        has_column = await check_column_exists(db, "venues", "occasion_json")
        if not has_column:
            try:
                await db.execute(
                    "ALTER TABLE venues ADD COLUMN occasion_json TEXT"
                )
                await db.commit()
                has_column = True
                print("\nAdded 'occasion_json' column to venues table.")
            except Exception as e:
                print(f"\nCould not add occasion_json column: {e}")

        if has_column:
            for venue_id, scores in all_scores.items():
                await db.execute(
                    "UPDATE venues SET occasion_json = ? WHERE id = ?",
                    (json.dumps(scores, ensure_ascii=False), venue_id),
                )
            # Clear for venues with no signal
            venue_ids_with_scores = set(all_scores.keys())
            for venue_id in reviews_by_venue:
                if venue_id not in venue_ids_with_scores:
                    await db.execute(
                        "UPDATE venues SET occasion_json = NULL WHERE id = ?",
                        (venue_id,),
                    )
            await db.commit()
            print(f"Saved occasion_json for {len(all_scores)} venues in DB.")

        # Output to JSON file if requested
        if output_path:
            # Use venue names as keys for readability
            output_data = {}
            for venue_id, scores in sorted(all_scores.items()):
                name = venue_names.get(venue_id, str(venue_id))
                output_data[name] = {
                    "venue_id": venue_id,
                    "review_count": len(reviews_by_venue.get(venue_id, [])),
                    "occasions": scores,
                }
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(output_data, f, ensure_ascii=False, indent=2)
            print(f"Written to {output_path}")

    print("\nDone.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Mine occasion signals from venue reviews"
    )
    parser.add_argument(
        "--output", "-o",
        help="Path to write JSON output file",
        default=None,
    )
    args = parser.parse_args()
    asyncio.run(main(output_path=args.output))
