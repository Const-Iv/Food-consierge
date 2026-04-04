#!/usr/bin/env python3
"""
Compile venue profiles from multiple data sources into a unified description.

Merges: VK description, 2GIS description, review snippets, cuisine, venue type,
tags, avg_check into one coherent profile per venue.

Usage:
    python scripts/compile_venue_profiles.py              # dry run
    python scripts/compile_venue_profiles.py --apply      # write to DB
    python scripts/compile_venue_profiles.py --force      # overwrite ALL descriptions
"""
import json
import logging
import os
import re
import sqlite3
import sys

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("compile_venue_profiles")

DB = os.environ.get("DB_PATH", "data/food_concierge.db")

TAG_LABELS = {
    "wifi": "Wi-Fi",
    "delivery": "Доставка",
    "takeaway": "Навынос",
    "dine_in": "Зал",
    "reservations": "Бронирование столов",
    "parking": "Парковка",
    "kids_room": "Детская комната",
    "live_music": "Живая музыка",
    "banquet": "Банкетный зал",
    "terrace": "Летняя веранда",
    "hookah": "Кальян",
    "karaoke": "Караоке",
    "business_lunch": "Бизнес-ланч",
}

TYPE_LABELS = {
    "restaurant": "Ресторан",
    "cafe": "Кафе",
    "bar": "Бар",
    "fastfood": "Фастфуд",
    "bakery": "Пекарня",
    "canteen": "Столовая",
    "delivery": "Доставка",
    "coffeeshop": "Кофейня",
}

FILLER_PHRASES = [
    "добро пожаловать",
    "мы рады приветствовать",
    "мы рады вас приветствовать",
    "рады приветствовать вас",
    "мы рады видеть вас",
    "добро пожаловать в наш",
    "приглашаем вас",
    "ждём вас",
    "ждем вас",
]


def strip_filler(text: str) -> str:
    """Remove common filler phrases from descriptions."""
    for phrase in FILLER_PHRASES:
        text = re.sub(
            rf"(?i){re.escape(phrase)}[^.!?\n]*[.!?\n]?\s*",
            "",
            text,
        )
    return text.strip()


def split_sentences(text: str) -> list[str]:
    """Split text into sentences."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [s.strip() for s in parts if s.strip()]


def word_set(text: str) -> set[str]:
    """Extract lowercase word set from text."""
    return set(re.findall(r"[а-яёa-z0-9]+", text.lower()))


def word_overlap_ratio(text_a: str, text_b: str) -> float:
    """Fraction of shared words relative to the smaller set."""
    wa = word_set(text_a)
    wb = word_set(text_b)
    if not wa or not wb:
        return 0.0
    intersection = wa & wb
    return len(intersection) / min(len(wa), len(wb))


def merge_descriptions(desc_vk: str | None, desc_2gis: str | None) -> str:
    """Pick or merge the two description sources."""
    vk = strip_filler(desc_vk or "").strip()
    gis = strip_filler(desc_2gis or "").strip()

    if not vk and not gis:
        return ""
    if not vk:
        return gis
    if not gis:
        return vk

    # If >60% overlap, just use the longer one
    if word_overlap_ratio(vk, gis) > 0.6:
        return vk if len(vk) >= len(gis) else gis

    # Merge unique sentences
    vk_sents = split_sentences(vk)
    gis_sents = split_sentences(gis)

    merged = list(vk_sents)
    existing_words = word_set(vk)

    for sent in gis_sents:
        sent_words = word_set(sent)
        if not sent_words:
            continue
        overlap = len(sent_words & existing_words) / len(sent_words)
        if overlap < 0.6:
            merged.append(sent)
            existing_words |= sent_words

    return " ".join(merged)


def format_tags(tags_json_str: str | None) -> str:
    """Convert tags_json to human-readable feature list."""
    if not tags_json_str:
        return ""
    try:
        tags = json.loads(tags_json_str)
    except (json.JSONDecodeError, TypeError):
        return ""
    if not isinstance(tags, dict):
        return ""

    labels = []
    for key, label in TAG_LABELS.items():
        val = tags.get(key)
        if val and val not in (False, 0, "0", "false", "no"):
            labels.append(label)
    return ", ".join(labels)


def compile_profile(venue: dict) -> str:
    """Build a compiled description for one venue."""
    parts = []

    # Line 1: type + cuisine
    type_label = TYPE_LABELS.get(venue.get("venue_type") or "", "")
    cuisine = (venue.get("cuisine") or "").strip()
    if type_label and cuisine:
        parts.append(f"{type_label}. {cuisine}.")
    elif type_label:
        parts.append(f"{type_label}.")
    elif cuisine:
        parts.append(f"{cuisine}.")

    # Line 2: merged description body
    desc_body = merge_descriptions(
        venue.get("description"),
        venue.get("description_2gis"),
    )
    if desc_body:
        parts.append(desc_body)

    # Line 3: avg check
    avg_check = venue.get("avg_check")
    if avg_check and int(avg_check) > 0:
        parts.append(f"Средний чек: ~{int(avg_check)}\u20bd.")

    # Line 4: review snippet
    snippet = (venue.get("review_snippet") or "").strip()
    if snippet:
        parts.append(f"Гости хвалят: {snippet}")

    # Line 5: features from tags
    features = format_tags(venue.get("tags_json"))
    if features:
        parts.append(f"Особенности: {features}.")

    compiled = "\n".join(parts)

    # Enforce 500-char limit
    if len(compiled) > 500:
        compiled = compiled[:497] + "..."

    return compiled


def info_richness(text: str | None) -> int:
    """Rough measure of information content: word count."""
    if not text:
        return 0
    return len(re.findall(r"\S+", text))


def should_overwrite(current: str | None, compiled: str, force: bool) -> bool:
    """Decide whether compiled description should replace current."""
    if force:
        return True
    if not current or len(current.strip()) < 30:
        return True
    current_richness = info_richness(current)
    compiled_richness = info_richness(compiled)
    # Overwrite if compiled has >50% more info
    if compiled_richness > current_richness * 1.5:
        return True
    return False


def has_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    """Check if a column exists in the table."""
    try:
        conn.execute(f"SELECT {column} FROM {table} LIMIT 1")
        return True
    except sqlite3.OperationalError:
        return False


def main():
    apply = "--apply" in sys.argv
    force = "--force" in sys.argv

    if not os.path.exists(DB):
        logger.error("Database not found: %s", DB)
        sys.exit(1)

    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row

    # Check if description_2gis column exists
    has_2gis = has_column(conn, "venues", "description_2gis")
    if not has_2gis:
        logger.info("Column description_2gis not found — skipping 2GIS descriptions")

    # Build SELECT query
    cols = [
        "id", "name", "description", "review_snippet",
        "cuisine", "venue_type", "tags_json", "avg_check",
    ]
    if has_2gis:
        cols.append("description_2gis")

    rows = conn.execute(f"""
        SELECT {', '.join(cols)}
        FROM venues
        WHERE is_active = 1
    """).fetchall()

    logger.info("Processing %d active venues (apply=%s, force=%s)", len(rows), apply, force)

    updated = 0
    skipped = 0
    empty_compiled = 0

    for row in rows:
        venue = dict(row)
        if not has_2gis:
            venue["description_2gis"] = None

        compiled = compile_profile(venue)
        if not compiled.strip():
            empty_compiled += 1
            continue

        current_desc = venue.get("description")

        if should_overwrite(current_desc, compiled, force):
            if apply:
                conn.execute(
                    "UPDATE venues SET description = ? WHERE id = ?",
                    (compiled, venue["id"]),
                )
            current_preview = (current_desc or "")[:60]
            compiled_preview = compiled[:60]
            logger.info(
                "  [%s] %s -> %s",
                venue["name"],
                repr(current_preview) if current_preview else "<empty>",
                repr(compiled_preview),
            )
            updated += 1
        else:
            skipped += 1

    if apply:
        conn.commit()
        logger.info("Committed %d updates to DB", updated)
    else:
        logger.info("Dry run complete. Would update %d venues. Use --apply to write.", updated)

    logger.info(
        "Stats: updated=%d, skipped=%d, empty_compiled=%d, total=%d",
        updated, skipped, empty_compiled, len(rows),
    )

    conn.close()


if __name__ == "__main__":
    main()
