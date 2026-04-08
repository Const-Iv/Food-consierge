"""Prompt builder for wiki-search Telegram bot.

Builds LLM prompts for Claude-based venue ranking and formats response cards.
"""

from __future__ import annotations

from typing import Optional


def build_prompt(
    query: str,
    budget_max: Optional[int],
    venue_blocks: list[dict],
    recent_venue_ids: list[int],
    saved_venue_ids: list[int],
) -> str:
    """Build a full prompt for Claude to rank venues.

    Args:
        query: User's search query text.
        budget_max: Maximum budget in rubles, or None if not specified.
        venue_blocks: Candidate venues, each dict with keys:
            venue_id, name, cuisine, rating, distance_km, prompt_text.
        recent_venue_ids: venue_ids the user visited recently.
        saved_venue_ids: venue_ids from the user's saved/favourites list.

    Returns:
        Full prompt string to send to Claude.
    """
    lines: list[str] = []

    # System block
    lines.append("SYSTEM:")
    lines.append("Ты — ресторанный консьерж. Выбери 3 лучших заведения из списка.")
    lines.append(
        "Правила: разнообразие кухонь, не повторять недавние визиты, учесть запрос."
    )
    lines.append(
        "В why ОБЯЗАТЕЛЬНО упоминай конкретные блюда с ценами из раздела Блюда: если они есть."
        " Например: 'Паста Карбонара 450₽, Тирамису 280₽'. Не пиши общие фразы вроде 'хорошая кухня'."
    )
    lines.append(
        "Отвечай ТОЛЬКО JSON-массивом без markdown-блоков и без пояснений."
    )
    lines.append("")

    # User context block
    lines.append("USER CONTEXT:")
    lines.append(f"Запрос: {query}")
    if budget_max is not None:
        lines.append(f"Бюджет: до {budget_max}р")
    if recent_venue_ids:
        lines.append(f"Недавно посещал: {recent_venue_ids}")
    if saved_venue_ids:
        lines.append(f"Избранное: {saved_venue_ids}")
    lines.append("")

    # Venues block — ID= prefix makes venue_id unambiguous vs list index
    lines.append("ЗАВЕДЕНИЯ:")
    for idx, block in enumerate(venue_blocks, start=1):
        venue_id = block["venue_id"]
        name = block["name"]
        cuisine = block["cuisine"]
        rating = block["rating"]
        distance_km = block["distance_km"]
        # 180 chars: enough for dishes section, keeps prompt under ~2k tokens total
        prompt_text = (block["prompt_text"] or "")[:180]

        lines.append(
            f"{idx}. ID={venue_id} | {name} | {cuisine} | ⭐{rating} | {distance_km:.1f}км"
        )
        lines.append(f"   {prompt_text}")
    lines.append("")

    # Response schema — venue_id must be the ID= value, not list index
    lines.append("ОТВЕТ JSON (venue_id = число из ID=, НЕ порядковый номер):")
    lines.append('[{"venue_id":ID,"headline":"до 55 символов","why":["...","...","..."]},...]')

    return "\n".join(lines)


def format_cards(ranked: list[dict], venue_map: dict[int, dict]) -> list[str]:
    """Format ranked venue results into Telegram message cards.

    Args:
        ranked: Claude's response — list of dicts with keys:
            venue_id (int), headline (str), why (list[str]).
        venue_map: Mapping of venue_id -> venue row dict with keys:
            name, cuisine, distance_km, rating, avg_check.

    Returns:
        List of formatted Telegram message strings, one per venue.
    """
    cards: list[str] = []

    for item in ranked:
        venue_id = item["venue_id"]
        headline = item.get("headline", "")
        why_list = item.get("why", [])

        venue = venue_map.get(venue_id, {})
        name = venue.get("name", f"Заведение {venue_id}")
        cuisine = venue.get("cuisine", "")
        distance_km = venue.get("distance_km")
        rating = venue.get("rating")
        avg_check = venue.get("avg_check")

        card_lines: list[str] = []

        # Header line: name, cuisine, distance
        header_parts = [f"🍽 {name}"]
        if cuisine:
            header_parts[0] += f" ({cuisine})"
        if distance_km is not None:
            header_parts.append(f"{distance_km:.1f} км")
        card_lines.append(" — ".join(header_parts))

        # Rating and price line
        meta_parts: list[str] = []
        if rating:
            meta_parts.append(f"⭐ {rating}")
        if avg_check:
            meta_parts.append(f"{avg_check}₽")
        if meta_parts:
            card_lines.append(" · ".join(meta_parts))

        # Headline
        if headline:
            card_lines.append("")
            card_lines.append(headline)

        # Why reasons
        if why_list:
            card_lines.append("")
            for reason in why_list:
                card_lines.append(f"✓ {reason}")

        cards.append("\n".join(card_lines))

    return cards
