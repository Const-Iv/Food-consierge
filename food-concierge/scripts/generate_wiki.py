"""
Generate venue wiki profiles with time-weighted review analysis.
3 layers: now (30d), recent (90d), historical (all).
Detects trends and new issues.

Runs weekly via cron. Uses Haiku for summary generation.
"""
import sqlite3
import json
import os
import sys
import time
import re
import requests
from datetime import datetime, timedelta
from collections import Counter

DB_PATH = os.environ.get("DB_PATH", "/root/food-concierge/data/food_concierge.db")
CLAUDE_URL = os.environ.get("CLAUDE_PROXY_BASE_URL", "http://127.0.0.1:8001/api/v1/claude")
CLAUDE_KEY = os.environ.get("CLAUDE_PROXY_API_KEY", "")
MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-4-5-20251001")

NOW = datetime.utcnow()
MONTH_AGO = (NOW - timedelta(days=30)).strftime("%Y-%m-%d")
QUARTER_AGO = (NOW - timedelta(days=90)).strftime("%Y-%m-%d")
YEAR_AGO = (NOW - timedelta(days=365)).strftime("%Y-%m-%d")

# Topic keywords for automatic tagging
TOPICS = {
    "еда": ["вкусн", "блюд", "порци", "свеж", "невкусн", "остыл", "пересол", "недосол"],
    "обслуживание": ["официант", "обслуж", "персонал", "вежлив", "хам", "грубо", "внимательн"],
    "скорость": ["долго", "быстр", "ждать", "ожидан", "минут ждал", "час ждал", "оперативн"],
    "интерьер": ["интерьер", "атмосфер", "уют", "красив", "обстановк", "дизайн", "ремонт"],
    "цены": ["цен", "дорог", "дёшев", "дешев", "переплат", "адекватн", "стоимост"],
    "детская": ["дет", "ребен", "ребён", "малыш", "детск", "аниматор", "игр"],
    "кальян": ["кальян", "дымн"],
    "музыка": ["музык", "громк", "тих", "шумн"],
    "парковка": ["парков", "машин", "место для авто"],
    "доставка": ["доставк", "привез", "курьер", "упаков"],
}


def extract_topics(text):
    """Extract mentioned topics from review text."""
    t = text.lower()
    found = []
    for topic, keywords in TOPICS.items():
        if any(kw in t for kw in keywords):
            found.append(topic)
    return found


def analyze_reviews(c, venue_id):
    """Analyze reviews with time weighting. Returns structured analysis."""
    # Get all reviews
    rows = c.execute(
        "SELECT text, rating, date FROM venue_reviews WHERE venue_id=? AND text IS NOT NULL ORDER BY date DESC",
        (venue_id,)
    ).fetchall()

    if not rows:
        return None

    now_reviews = []  # last 30 days
    recent_reviews = []  # last 90 days
    old_reviews = []  # older

    now_topics_pos = Counter()
    now_topics_neg = Counter()
    old_topics_pos = Counter()
    old_topics_neg = Counter()

    for text, rating, date in rows:
        date = date or ""
        topics = extract_topics(text)
        is_positive = (rating or 0) >= 4
        is_negative = (rating or 0) <= 2

        if date >= MONTH_AGO:
            now_reviews.append((text, rating))
            for t in topics:
                if is_positive:
                    now_topics_pos[t] += 1
                elif is_negative:
                    now_topics_neg[t] += 1
        elif date >= QUARTER_AGO:
            recent_reviews.append((text, rating))
            for t in topics:
                if is_positive:
                    now_topics_pos[t] += 1
                elif is_negative:
                    now_topics_neg[t] += 1
        else:
            old_reviews.append((text, rating))
            for t in topics:
                if is_positive:
                    old_topics_pos[t] += 1
                elif is_negative:
                    old_topics_neg[t] += 1

    # Calculate averages
    def avg_rating(reviews):
        rated = [r[1] for r in reviews if r[1]]
        return round(sum(rated) / len(rated), 1) if rated else None

    now_avg = avg_rating(now_reviews)
    recent_avg = avg_rating(recent_reviews)
    old_avg = avg_rating(old_reviews)
    total_avg = avg_rating(rows)

    # Detect trend — require min 3 reviews in current period to avoid outlier spikes
    MIN_REVIEWS_FOR_TREND = 3
    current = None
    if len(now_reviews) >= MIN_REVIEWS_FOR_TREND:
        current = now_avg
    elif len(now_reviews) + len(recent_reviews) >= MIN_REVIEWS_FOR_TREND:
        current = recent_avg or now_avg
    historical = old_avg or total_avg
    if current and historical:
        diff = current - historical
        if diff >= 0.3:
            trend = "improving"
            trend_text = "улучшается (%.1f → %.1f)" % (historical, current)
        elif diff <= -0.3:
            trend = "declining"
            trend_text = "ухудшается (%.1f → %.1f)" % (historical, current)
        else:
            trend = "stable"
            trend_text = "стабильно %.1f" % current
    else:
        trend = "unknown"
        trend_text = ""

    # Detect NEW issues (in recent but not in old)
    new_issues = []
    for topic, count in now_topics_neg.most_common():
        if count >= 2 and old_topics_neg.get(topic, 0) == 0:
            new_issues.append(topic)

    # Detect RESOLVED issues (in old but not in recent)
    resolved = []
    for topic, count in old_topics_neg.most_common():
        if count >= 2 and now_topics_neg.get(topic, 0) == 0:
            resolved.append(topic)

    # Top praised NOW
    praised_now = [t for t, _ in now_topics_pos.most_common(5)]
    # Top criticized NOW
    criticized_now = [t for t, _ in now_topics_neg.most_common(5)]

    # Best recent quotes (positive, last 90 days, with rating >= 4)
    best_quotes = []
    for text, rating in now_reviews + recent_reviews:
        if (rating or 0) >= 4 and len(text) > 30:
            best_quotes.append(text[:100])
            if len(best_quotes) >= 3:
                break

    # Worst recent quotes
    worst_quotes = []
    for text, rating in now_reviews + recent_reviews:
        if (rating or 0) <= 2 and len(text) > 30:
            worst_quotes.append(text[:100])
            if len(worst_quotes) >= 2:
                break

    return {
        "total": len(rows),
        "now_count": len(now_reviews),
        "recent_count": len(recent_reviews),
        "now_avg": now_avg,
        "recent_avg": recent_avg,
        "old_avg": old_avg,
        "total_avg": total_avg,
        "trend": trend,
        "trend_text": trend_text,
        "praised_now": praised_now,
        "criticized_now": criticized_now,
        "new_issues": new_issues,
        "resolved": resolved,
        "best_quotes": best_quotes,
        "worst_quotes": worst_quotes,
    }


def get_venue_data(c, venue_id):
    """Get venue info + features + dishes."""
    v = dict(zip(
        [d[0] for d in c.execute("SELECT * FROM venues WHERE id=?", (venue_id,)).description],
        c.execute("SELECT * FROM venues WHERE id=?", (venue_id,)).fetchone()
    ))

    features = []
    if v.get("tags_json"):
        try:
            tags = json.loads(v["tags_json"])
            feat = tags.get("features", {})
            labels = {
                "wifi": "Wi-Fi", "terrace": "терраса", "kids_room": "детская",
                "kids_menu": "дет.меню", "parking": "парковка", "reservation": "бронь",
                "business_lunch": "бизнес-ланч", "live_music": "живая музыка",
                "hookah": "кальян", "banquet_hall": "банкет", "breakfast": "завтраки",
            }
            features = [labels[k] for k, val in feat.items() if val and k in labels]
        except Exception:
            pass

    dishes = []
    if v.get("dishes_json"):
        try:
            d = json.loads(v["dishes_json"])
            if isinstance(d, list):
                dishes = ["%s (%sр)" % (x.get("name", ""), x.get("price", "")) for x in d[:6] if x.get("name")]
        except Exception:
            pass

    return v, features, dishes


def build_prompt_text(name, v, features, dishes, analysis):
    """Build the ~100 token prompt text from analyzed data."""
    parts = []

    # Line 1: name + cuisine + rating + trend
    rating = analysis["now_avg"] or analysis["total_avg"] or v.get("rating_2gis", "?")
    trend_marker = {"improving": "↑", "declining": "↓", "stable": "→"}.get(analysis["trend"], "")
    parts.append("%s | %s | ⭐%.1f%s (%d отзывов, %d за месяц)" % (
        name, v.get("cuisine", ""), float(rating), trend_marker,
        analysis["total"], analysis["now_count"]
    ))

    # Line 2: what people praise NOW
    if analysis["praised_now"]:
        parts.append("Хвалят сейчас: %s" % ", ".join(analysis["praised_now"]))

    # Line 3: what people criticize NOW
    if analysis["criticized_now"]:
        parts.append("Ругают сейчас: %s" % ", ".join(analysis["criticized_now"]))
    else:
        parts.append("Ругают: —")

    # Line 4: new issues / resolved (if any)
    if analysis["new_issues"]:
        parts.append("⚠ Новое: жалобы на %s" % ", ".join(analysis["new_issues"]))
    if analysis["resolved"]:
        parts.append("✓ Исправлено: %s больше не ругают" % ", ".join(analysis["resolved"]))

    # Line 5: features
    if features:
        parts.append("Фичи: %s" % ", ".join(features))

    # Line 6: top dishes
    if dishes:
        parts.append("Блюда: %s" % ", ".join(dishes[:4]))

    return "\n".join(parts)


def call_haiku(prompt, data_text):
    """Call Haiku for venues with lots of reviews — generate summary."""
    try:
        r = requests.post(CLAUDE_URL + "/chat", json={
            "prompt": prompt + "\n\nДАННЫЕ:\n" + data_text,
            "model": MODEL,
            "max_tokens": 200,
        }, headers={"X-Claude-Key": CLAUDE_KEY}, timeout=60)
        if r.status_code == 200:
            return r.json().get("content", "")
    except Exception as e:
        print("  Claude error: %s" % e)
    return None


WIKI_PROMPT = """Напиши 1 предложение-фишку этого заведения для AI-рекомендателя.
Что делает его уникальным? Основывайся ТОЛЬКО на отзывах. Максимум 80 символов."""


def main():
    c = sqlite3.connect(DB_PATH)
    venues = c.execute("SELECT id, name FROM venues WHERE is_active=1 ORDER BY id").fetchall()

    print("Generating wiki for %d venues..." % len(venues))
    generated = 0
    skipped = 0

    for vid, name in venues:
        # Skip if fresh (unless --force)
        existing = c.execute(
            "SELECT updated_at FROM venue_wiki WHERE venue_id=? AND updated_at > datetime('now', '-7 days')",
            (vid,)
        ).fetchone()
        if existing and "--force" not in sys.argv:
            skipped += 1
            continue

        v, features, dishes = get_venue_data(c, vid)
        analysis = analyze_reviews(c, vid)

        if not analysis:
            # No reviews — basic profile
            prompt_text = "%s | %s | ~%sр | ⭐%s" % (
                name, v.get("cuisine") or "?", v.get("avg_check") or "?", v.get("rating_2gis") or "?"
            )
            if features:
                prompt_text += "\nФичи: %s" % ", ".join(features)
            if dishes:
                prompt_text += "\nБлюда: %s" % ", ".join(dishes[:4])

            c.execute(
                "INSERT OR REPLACE INTO venue_wiki (venue_id, prompt_text, review_count, updated_at) VALUES (?, ?, 0, datetime('now'))",
                (vid, prompt_text)
            )
            c.commit()
            print("[%d] %s — basic (0 reviews)" % (vid, name))
            generated += 1
            continue

        # Build prompt text from analysis
        prompt_text = build_prompt_text(name, v, features, dishes, analysis)

        # For venues with many reviews, get a unique "hook" from Haiku
        unique_feature = ""
        if analysis["total"] >= 20 and analysis["best_quotes"]:
            quotes_text = "\n".join("+ %s" % q for q in analysis["best_quotes"])
            if analysis["worst_quotes"]:
                quotes_text += "\n" + "\n".join("- %s" % q for q in analysis["worst_quotes"])
            hook = call_haiku(WIKI_PROMPT, "Заведение: %s\nОтзывы:\n%s" % (name, quotes_text))
            if hook:
                unique_feature = hook.strip()
                prompt_text += "\nФишка: %s" % unique_feature
            time.sleep(0.5)

        # Save
        c.execute("""INSERT OR REPLACE INTO venue_wiki
            (venue_id, prompt_text, summary, praised, criticized, best_dishes,
             audience, unique_feature, review_count, avg_sentiment, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))""",
            (vid, prompt_text,
             analysis["trend_text"],
             json.dumps(analysis["praised_now"], ensure_ascii=False),
             json.dumps(analysis["criticized_now"], ensure_ascii=False),
             json.dumps(dishes[:4], ensure_ascii=False),
             json.dumps({"new_issues": analysis["new_issues"], "resolved": analysis["resolved"]}, ensure_ascii=False),
             unique_feature,
             analysis["total"],
             analysis["now_avg"] or analysis["total_avg"] or 0)
        )
        c.commit()
        generated += 1

        trend_icon = {"improving": "📈", "declining": "📉", "stable": "➡"}.get(analysis["trend"], "?")
        print("[%d] %s — %s %s (%d reviews, %d this month)" % (
            vid, name, trend_icon, analysis["trend_text"], analysis["total"], analysis["now_count"]
        ))

    c.close()
    print("\n=== DONE === Generated: %d, Skipped: %d" % (generated, skipped))


if __name__ == "__main__":
    main()
