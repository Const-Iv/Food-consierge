"""Wiki-based venue search engine.

Full pipeline: parse request → hard filter → load wiki summaries → Claude rank → format cards.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from typing import Optional

import requests

from bot_wiki.config import MAX_RADIUS_KM, MAX_CANDIDATES, MAX_CLAUDE_CANDIDATES, CLAUDE_TIMEOUT, RECENT_VISIT_DAYS, CLAUDE_PROXY_API_KEY
from bot_wiki.prompt_builder import build_prompt, format_cards

# ---------------------------------------------------------------------------
# Meat-related keywords used for no_meat hard block
# ---------------------------------------------------------------------------
_MEAT_KEYWORDS = (
    "мясо", "говядин", "свинин", "куриц", "баранин", "бройлер", "фарш",
)


# ---------------------------------------------------------------------------
# parse_request
# ---------------------------------------------------------------------------

def parse_request(text: str) -> dict:
    """Parse user query text into structured filter params (regex-only, no AI).

    Returns a dict with keys:
        budget_max (int | None): maximum avg check in rubles.
        hard_blocks (list[str]): e.g. ["no_meat", "no_gluten", "vegan"].
        service_format (str | None): "delivery" | "takeaway" | None.
    """
    lower = text.lower()

    # --- budget ---
    budget_max: Optional[int] = None
    match = re.search(r"до\s*(\d+)", lower)
    if match:
        budget_max = int(match.group(1))
    elif "недорого" in lower:
        budget_max = 600

    # --- hard blocks ---
    hard_blocks: list[str] = []
    if "без мяса" in lower or "вегетариан" in lower:
        hard_blocks.append("no_meat")
    if "без глютена" in lower or "глютен" in lower:
        hard_blocks.append("no_gluten")
    if "веган" in lower:
        if "no_meat" not in hard_blocks:
            hard_blocks.append("no_meat")
        hard_blocks.append("vegan")

    # --- service format ---
    service_format: Optional[str] = None
    if "доставк" in lower:
        service_format = "delivery"
    elif "с собой" in lower or "навынос" in lower:
        service_format = "takeaway"

    # --- context type (used for venue_type soft-exclusion) ---
    context_type: Optional[str] = None
    if any(w in lower for w in ("романтик", "свидани", "при свечах", "на двоих", "интимн")):
        context_type = "romantic"
    elif any(w in lower for w in ("день рожден", "корпоратив", "банкет", "компани", "на человек", "на гостей")):
        context_type = "event"
    elif any(w in lower for w in ("бизнес", "деловой", "встреч", "переговор")):
        context_type = "business"

    return {
        "budget_max": budget_max,
        "hard_blocks": hard_blocks,
        "service_format": service_format,
        "context_type": context_type,
    }


# ---------------------------------------------------------------------------
# haversine
# ---------------------------------------------------------------------------

def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great-circle distance in km between two lat/lon points."""
    R = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# ---------------------------------------------------------------------------
# hard_filter
# ---------------------------------------------------------------------------

def _has_non_meat_dish(dishes_json: Optional[str]) -> bool:
    """Return True if dishes_json contains at least one non-meat dish."""
    if not dishes_json:
        return True  # no dish data — do not exclude
    try:
        dishes = json.loads(dishes_json)
    except (json.JSONDecodeError, TypeError):
        return True  # cannot parse — do not exclude
    if not isinstance(dishes, list) or len(dishes) == 0:
        return True  # empty list — do not exclude
    for dish in dishes:
        name_lower = str(dish).lower() if not isinstance(dish, dict) else str(dish.get("name", "")).lower()
        if not any(kw in name_lower for kw in _MEAT_KEYWORDS):
            return True  # found at least one non-meat dish
    return False  # all dishes contain meat keywords


def hard_filter(db_path: str, lat: float, lon: float, parsed: dict) -> list[dict]:
    """Load active venues, apply distance/budget/service/diet filters, return top candidates.

    Each returned dict is a sqlite3.Row converted to dict with an added distance_km key.
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        cursor = conn.execute("SELECT * FROM venues WHERE is_active = 1")
        rows = cursor.fetchall()
    finally:
        conn.close()

    budget_max: Optional[int] = parsed.get("budget_max")
    service_format: Optional[str] = parsed.get("service_format")
    hard_blocks: list[str] = parsed.get("hard_blocks", [])

    candidates: list[dict] = []

    for row in rows:
        venue = dict(row)

        # Distance filter
        v_lat = venue.get("lat")
        v_lon = venue.get("lon")
        if v_lat is None or v_lon is None:
            continue
        dist = haversine(lat, lon, float(v_lat), float(v_lon))
        if dist > MAX_RADIUS_KM:
            continue

        # Budget filter
        if budget_max is not None:
            avg_check = venue.get("avg_check")
            if avg_check and float(avg_check) > budget_max:
                continue

        # Delivery filter
        if service_format == "delivery":
            tags_json = venue.get("tags_json") or ""
            if '"delivery": true' not in tags_json and '"delivery":true' not in tags_json:
                continue

        # Context-based venue_type soft exclusion
        context_type = parsed.get("context_type")
        venue_type = venue.get("venue_type", "")
        if context_type in ("romantic", "event", "business"):
            if venue_type in ("fastfood", "canteen", "delivery", "darkstore", "bakery"):
                continue

        # No-meat filter
        if "no_meat" in hard_blocks:
            if not _has_non_meat_dish(venue.get("dishes_json")):
                continue

        venue["distance_km"] = dist
        candidates.append(venue)

    # Sort by distance, take top MAX_CANDIDATES
    candidates.sort(key=lambda v: v["distance_km"])
    return candidates[:MAX_CANDIDATES]


# ---------------------------------------------------------------------------
# load_wiki
# ---------------------------------------------------------------------------

def load_wiki(db_path: str, venue_ids: list[int]) -> dict[int, str]:
    """Return a mapping of venue_id -> prompt_text for the given venue IDs.

    Falls back to venues.description / description_2gis (truncated to 200 chars)
    or a placeholder string if nothing is available.
    """
    if not venue_ids:
        return {}

    placeholders = ",".join("?" * len(venue_ids))

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        # Load wiki summaries
        wiki_rows = conn.execute(
            f"SELECT venue_id, prompt_text FROM venue_wiki WHERE venue_id IN ({placeholders})",
            venue_ids,
        ).fetchall()
        wiki_map: dict[int, str] = {
            row["venue_id"]: row["prompt_text"]
            for row in wiki_rows
            if row["prompt_text"]
        }

        # Find venues that are missing wiki
        missing_ids = [vid for vid in venue_ids if vid not in wiki_map]
        if missing_ids:
            miss_placeholders = ",".join("?" * len(missing_ids))
            venue_rows = conn.execute(
                f"SELECT id, description, description_2gis FROM venues WHERE id IN ({miss_placeholders})",
                missing_ids,
            ).fetchall()
            for row in venue_rows:
                desc = row["description"] or row["description_2gis"] or ""
                wiki_map[row["id"]] = desc[:200] if desc else "Описание недоступно"
    finally:
        conn.close()

    # Ensure every requested id has an entry
    for vid in venue_ids:
        if vid not in wiki_map:
            wiki_map[vid] = "Описание недоступно"

    return wiki_map


# ---------------------------------------------------------------------------
# claude_rank
# ---------------------------------------------------------------------------

def claude_rank(claude_proxy_url: str, prompt_text: str) -> list[dict]:
    """Send prompt to Claude via proxy and parse ranked venue list.

    Uses the proxy /chat endpoint format (same as generate_wiki.py).
    Returns list of dicts [{venue_id, headline, why}] or [] on any error.
    """
    chat_url = claude_proxy_url.rstrip("/") + "/chat"
    body = {
        "prompt": prompt_text,
        "model": "claude-haiku-4-5-20251001",
        "max_tokens": 800,
    }
    try:
        response = requests.post(
            chat_url,
            json=body,
            headers={"X-Claude-Key": CLAUDE_PROXY_API_KEY},
            timeout=CLAUDE_TIMEOUT,
        )
        response.raise_for_status()
        raw_text: str = response.json().get("content", "")

        # Strip optional markdown code fences
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        cleaned = cleaned.strip()

        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return parsed
        return []
    except Exception:
        return []


# ---------------------------------------------------------------------------
# get_user_context
# ---------------------------------------------------------------------------

def get_user_context(
    db_path: str, user_id: int, recent_days: int
) -> tuple[list[int], list[int]]:
    """Return (recent_venue_ids, saved_venue_ids) for a user.

    recent_venue_ids: venues visited within the last recent_days days.
    saved_venue_ids: venues saved/favourited by the user.
    """
    conn = sqlite3.connect(db_path)
    try:
        recent_rows = conn.execute(
            "SELECT DISTINCT venue_id FROM visits "
            "WHERE user_id = ? AND visited_at >= date('now', ? )",
            (user_id, f"-{recent_days} days"),
        ).fetchall()
        recent_venue_ids = [row[0] for row in recent_rows]

        saved_rows = conn.execute(
            "SELECT venue_id FROM saved_recommendations WHERE user_id = ?",
            (user_id,),
        ).fetchall()
        saved_venue_ids = [row[0] for row in saved_rows]
    finally:
        conn.close()

    return recent_venue_ids, saved_venue_ids


# ---------------------------------------------------------------------------
# Two-stage semantic search ("ёлочка") — Stage 1 is deterministic keyword boost
# ---------------------------------------------------------------------------

def _extract_query_keywords(query_text: str) -> list[str]:
    """Extract meaningful search keywords from query (2+ chars, skip stop-words)."""
    stop_words = {
        "до", "от", "на", "по", "за", "в", "с", "и", "или", "не", "без",
        "хочу", "найди", "покажи", "рядом", "рублей", "руб", "р",
        "что", "где", "как", "дай", "хочется", "ищу",
    }
    words = re.findall(r'[а-яёa-z]+', query_text.lower())
    return [w for w in words if len(w) >= 2 and w not in stop_words]


def keyword_preselect(query_text: str, candidates: list[dict], top_n: int = 8) -> list[dict]:
    """Stage 1: score candidates by keyword relevance, return top_n.

    Scoring (deterministic, no LLM call):
      +3 per keyword found in dishes_json
      +2 per keyword found in cuisine
      +1 per keyword found in venue name
    Ties broken by distance_km ascending.
    """
    keywords = _extract_query_keywords(query_text)
    if not keywords:
        return candidates[:top_n]

    scored: list[tuple[int, float, dict]] = []
    for v in candidates:
        score = 0
        name_lower = (v.get("name") or "").lower()
        cuisine_lower = (v.get("cuisine") or "").lower()
        dishes_lower = (v.get("dishes_json") or "").lower()

        for kw in keywords:
            if kw in dishes_lower:
                score += 3
            if kw in cuisine_lower:
                score += 2
            if kw in name_lower:
                score += 1

        scored.append((score, v["distance_km"], v))

    # Sort: highest score first, then closest distance
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [v for _, _, v in scored[:top_n]]


# ---------------------------------------------------------------------------
# search  (main orchestrator)
# ---------------------------------------------------------------------------

def search(
    db_path: str,
    claude_proxy_url: str,
    query_text: str,
    lat: float,
    lon: float,
    user_id: Optional[int] = None,
) -> tuple[list[str], list[dict]]:
    """Run the full venue-search pipeline.

    Returns:
        (cards, candidates) where cards is a list of up to 3 formatted Telegram
        message strings and candidates is the full list of hard-filtered venues.
    """
    # Step 1: parse request
    parsed = parse_request(query_text)

    # Step 2: hard filter
    candidates = hard_filter(db_path, lat, lon, parsed)
    if not candidates:
        return [], []

    # Step 3: user context
    recent_venue_ids: list[int] = []
    saved_venue_ids: list[int] = []
    if user_id is not None:
        recent_venue_ids, saved_venue_ids = get_user_context(
            db_path, user_id, RECENT_VISIT_DAYS
        )

    # Step 4: Stage 1 — deterministic keyword pre-ranking (no LLM call)
    # Scores candidates by keyword hits in dishes_json / cuisine / name
    # dishes_json is already loaded from hard_filter (full venue row)
    claude_candidates = keyword_preselect(query_text, candidates, top_n=MAX_CLAUDE_CANDIDATES)

    # Step 5: Stage 2 — load wiki only for top keyword-ranked venues
    wiki_full = load_wiki(db_path, [v["id"] for v in claude_candidates])

    venue_blocks = [
        {
            "venue_id": v["id"],
            "name": v["name"],
            "cuisine": v.get("cuisine") or "не указана",
            "rating": max(
                float(v["rating_2gis"] or 0),
                float(v["rating_yandex"] or 0),
            ) or None,
            "distance_km": v["distance_km"],
            "prompt_text": wiki_full.get(v["id"], ""),
        }
        for v in claude_candidates
    ]

    # Step 6: Stage 2 — rank with full wiki context
    prompt = build_prompt(
        query_text,
        parsed["budget_max"],
        venue_blocks,
        recent_venue_ids,
        saved_venue_ids,
    )
    ranked = claude_rank(claude_proxy_url, prompt)

    # Step 7: fallback if Claude returned nothing
    if not ranked:
        ranked = [
            {
                "venue_id": v["id"],
                "headline": v["name"],
                "why": ["Ближайшее к вам"],
            }
            for v in candidates[:3]
        ]

    # Step 8: format cards
    venue_map = {v["id"]: v for v in candidates}
    cards = format_cards(ranked[:3], venue_map)

    return cards, candidates
