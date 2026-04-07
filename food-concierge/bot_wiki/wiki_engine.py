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

from bot_wiki.config import MAX_RADIUS_KM, MAX_CANDIDATES, RECENT_VISIT_DAYS, CLAUDE_PROXY_API_KEY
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

    return {
        "budget_max": budget_max,
        "hard_blocks": hard_blocks,
        "service_format": service_format,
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
            timeout=30,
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

    # Step 3: load wiki
    wiki_map = load_wiki(db_path, [v["id"] for v in candidates])

    # Step 4: user context
    recent_venue_ids: list[int] = []
    saved_venue_ids: list[int] = []
    if user_id is not None:
        recent_venue_ids, saved_venue_ids = get_user_context(
            db_path, user_id, RECENT_VISIT_DAYS
        )

    # Step 5: build venue blocks for prompt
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
            "prompt_text": wiki_map.get(v["id"], ""),
        }
        for v in candidates
    ]

    # Step 6: build prompt and call Claude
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
