"""
Recommendation pipeline for the web API.
Reuses the same services as the Telegram bot handler.
"""

import json
import logging
import math
import time

from bot.db.queries import (
    get_venues_all,
    get_user_affinities,
    save_recommendation_request,
    save_recommendation_response,
    save_recommendation_candidate,
)
from bot.services.ranking import rank_venues
from bot.services.confidence import calculate_confidence
from bot.services.composer import compose_recommendations, RecommendationCard
from bot.services.menu_options import generate_menu_options
from bot.services.scenario import get_scenario_weights
from bot.services.venue_filter import detect_dog_request
from api.schemas import (
    VenueCardOut, DeliverySourceOut, MenuOptionOut, MenuOptionItemOut,
    MatchedDishOut, RecommendResponse, venue_type_label,
)
import config

logger = logging.getLogger(__name__)

MAX_RADIUS_KM = 15


def _haversine_km(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def _parse_venue_tags(venue: dict) -> dict:
    """Parse tags_json from venue dict into a dict. Returns {} on failure."""
    raw = venue.get("tags_json") or venue.get("tags") or "{}"
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def _build_service_formats(tags: dict, venue: dict) -> list[str]:
    """Build list of supported service formats from tags_json."""
    formats = []
    if tags.get("dine_in") is not False and venue.get("venue_type") != "delivery":
        formats.append("dine_in")
    if tags.get("takeaway") is True:
        formats.append("takeaway")
    has_delivery = (
        tags.get("delivery") is True
        or bool(tags.get("chibbis_url"))
        or bool(tags.get("yandex_eda_url"))
        or bool(tags.get("delivery_sources"))
    )
    if has_delivery:
        formats.append("delivery")
    return formats


def _build_delivery_sources(tags: dict) -> list[DeliverySourceOut]:
    """Build delivery source list from tags_json."""
    sources: list[DeliverySourceOut] = []

    # Explicit delivery_sources array in tags
    raw_sources = tags.get("delivery_sources")
    if isinstance(raw_sources, list):
        for src in raw_sources:
            if isinstance(src, dict):
                sources.append(DeliverySourceOut(
                    type=src.get("type", "unknown"),
                    url=src.get("url"),
                    note=src.get("note"),
                ))
        return sources

    # Fallback: build from individual URL fields
    chibbis_url = tags.get("chibbis_url")
    if chibbis_url:
        sources.append(DeliverySourceOut(
            type="chibbis",
            url=chibbis_url,
            note="~+20% к ценам ресторана",
        ))

    yandex_eda_url = tags.get("yandex_eda_url")
    if yandex_eda_url:
        sources.append(DeliverySourceOut(
            type="yandex_eda",
            url=yandex_eda_url,
            note="~+20% к ценам ресторана",
        ))

    # Own delivery (no aggregator)
    if tags.get("delivery") is True and not sources:
        sources.append(DeliverySourceOut(
            type="own",
            url=None,
            note="Собственная доставка",
        ))

    return sources


def _first_photo(menu_photos_json: str | None) -> str | None:
    """Extract the first photo URL from a JSON array string."""
    if not menu_photos_json:
        return None
    try:
        photos = json.loads(menu_photos_json)
        if isinstance(photos, list) and photos:
            first = photos[0]
            if isinstance(first, dict):
                return first.get('url') or first.get('link')
            return first
    except (json.JSONDecodeError, TypeError):
        pass
    return None


def _parse_cuisine(venue: dict) -> str | None:
    """Parse cuisine field from venue dict into a display string."""
    cuisine_raw = venue.get("cuisine", "[]")
    if isinstance(cuisine_raw, str):
        try:
            cuisines = json.loads(cuisine_raw)
        except Exception:
            cuisines = [cuisine_raw]
    else:
        cuisines = cuisine_raw
    return ", ".join(cuisines[:2]) if cuisines else None


def _avg_price_from_dishes(dishes: list[dict]) -> int | None:
    """Compute median price from a list of dish dicts. Returns None if no prices."""
    prices = [d["price"] for d in dishes if d.get("price") and d["price"] > 0]
    if not prices:
        return None
    prices.sort()
    mid = len(prices) // 2
    if len(prices) % 2 == 0:
        return round((prices[mid - 1] + prices[mid]) / 2)
    return prices[mid]


def _card_to_schema(card: RecommendationCard, is_open_now: bool | None = None) -> VenueCardOut:
    """Convert internal RecommendationCard to API response schema."""
    venue = card.venue

    # Menu options — pass None for price=0 (unknown)
    menu_options = []
    for opt in card.menu_options:
        raw_items = opt.get("items", [])
        items = []
        all_prices_known = True
        total = 0.0
        for item in raw_items:
            raw_price = item.get("price") or 0
            price = float(raw_price) if raw_price > 0 else None
            if price is None:
                all_prices_known = False
            else:
                total += price
            items.append(MenuOptionItemOut(name=item["name"], price=price))
        menu_options.append(MenuOptionOut(
            role=opt.get("role", ""),
            role_label=opt.get("role_label", opt.get("role", "")),
            items=items,
            total_price=round(total, 2) if all_prices_known and items else None,
        ))

    # Matched dishes — top 3 from card.matched_dishes
    matched_dishes = []
    for dish in (card.matched_dishes or [])[:3]:
        raw_price = dish.get("price") or 0
        matched_dishes.append(MatchedDishOut(
            name=dish.get("name", ""),
            price=int(raw_price) if raw_price > 0 else None,
            category=dish.get("category"),
        ))

    # Fallback: avg_price_by_category when no matched dishes
    avg_price_by_category = None
    if not matched_dishes:
        try:
            all_dishes = json.loads(venue.get("dishes_json") or venue.get("delivery_dishes_json") or "[]")
        except Exception:
            all_dishes = []
        if all_dishes:
            avg_price_by_category = _avg_price_from_dishes(all_dishes)

    return VenueCardOut(
        venue_id=venue.get("id"),
        name=venue.get("name", ""),
        address=venue.get("address"),
        description=venue.get("description"),
        venue_type=venue.get("venue_type"),
        venue_type_label=venue_type_label(venue.get("venue_type")),
        cuisine=_parse_cuisine(venue),
        avg_check=card.avg_check if card.avg_check else venue.get("avg_check"),
        distance_km=round(card.distance_km, 2) if card.distance_km else None,
        eta_minutes=card.eta_minutes,
        rating_2gis=venue.get("rating_2gis"),
        rating_yandex=venue.get("rating_yandex"),
        relationship_type=card.relationship_type,
        relationship_label=card.relationship_label,
        total_score=round(card.total_score, 4),
        fit_explanation=card.fit_explanation or "",
        fit_bullets=card.fit_bullets or [],
        matched_dishes=matched_dishes,
        avg_price_by_category=avg_price_by_category,
        menu_options=menu_options,
        risk_note=card.risk_note,
        confidence_level=card.confidence_level,
        phone=card.phone,
        url_2gis=card.url_2gis or venue.get("url_2gis"),
        url_yandex=card.url_yandex or venue.get("url_yandex"),
        maps_url=card.maps_url or venue.get("maps_url"),
        is_open_now=is_open_now,
        photo=venue.get("cover_photo_url") or _first_photo(venue.get("menu_photos_json")),
        service_formats=_build_service_formats(_parse_venue_tags(venue), venue),
        delivery_sources=_build_delivery_sources(_parse_venue_tags(venue)),
    )


def _build_response_text(cards: list[RecommendationCard]) -> str:
    """Build backward-compatible plain-text response from cards."""
    if not cards:
        return "К сожалению, подходящих мест не найдено."

    lines = []
    for i, card in enumerate(cards, 1):
        v = card.venue
        name = v.get("name", "")
        line = f"{i}. {card.relationship_label}: {name}"
        if card.eta_minutes:
            line += f" ({card.eta_minutes} мин)"
        if card.fit_explanation:
            line += f"\n   {card.fit_explanation}"
        lines.append(line)
    return "\n\n".join(lines)


async def run_recommendation(
    query: str,
    lat: float,
    lon: float,
    user: dict | None = None,
    budget_max: int | None = None,
    service_format: str | None = None,
) -> RecommendResponse:
    """Execute the full recommendation pipeline and return structured response."""
    start = time.time()

    # Default guest user
    if not user:
        user = {
            "id": 0,
            "preferred_cuisines": "[]",
            "restrictions": "[]",
            "budget_min": 0,
            "budget_max": budget_max or 2000,
        }

    if budget_max:
        user["budget_max"] = budget_max

    # Initialize context_flags early (needed by parser integration)
    context_flags = {"dog_friendly": detect_dog_request(query)}

    # Parse request with 3-level cascade
    from bot.services.request_parser import parse_request as _parse_request
    parsed_req = await _parse_request(
        query_text=query,
        lat=lat,
        lon=lon,
        budget_max=budget_max,
        user_profile=user,
    )

    # Enrich user restrictions with parsed hard allergens
    existing_restrictions = json.loads(user.get("restrictions") or "[]")
    for allergen in parsed_req.hard_allergens:
        if allergen not in existing_restrictions:
            existing_restrictions.append(allergen)
    user["restrictions"] = json.dumps(existing_restrictions)

    # Use parsed budget if not explicitly overridden
    if parsed_req.budget_limit_rub and not budget_max:
        user["budget_max"] = parsed_req.budget_limit_rub

    # Pass parsed context through context_flags
    if parsed_req.time_budget_min:
        context_flags["time_budget_minutes"] = parsed_req.time_budget_min
    if parsed_req.occasion_type:
        context_flags["occasion"] = parsed_req.occasion_type
    # Resolve service_mode: explicit format > user service_pref > parsed from text
    resolved_service_mode = (
        service_format
        or user.get("service_pref")
        or parsed_req.service_mode
    )
    if resolved_service_mode:
        context_flags["service_mode"] = resolved_service_mode
    if parsed_req.goal_type:
        context_flags["goal_type"] = parsed_req.goal_type
    if parsed_req.party_size:
        context_flags["party_size"] = parsed_req.party_size

    # 1. Get venues
    all_venues = await get_venues_all()

    # Hard radius filter — drop venues beyond MAX_RADIUS_KM
    all_venues = [
        v for v in all_venues
        if v.get("lat") and v.get("lon")
        and _haversine_km(lat, lon, v["lat"], v["lon"]) <= MAX_RADIUS_KM
    ]

    # 2. Get user affinities (skip for guest)
    affinities = {}
    if user["id"] > 0:
        affinities_list = await get_user_affinities(user["id"])
        affinities = {a["venue_id"]: a for a in affinities_list}

    # 3. Detect scenario weights
    scenario_weights, scenario_label = get_scenario_weights(query)

    import asyncio as _asyncio
    from dataclasses import asdict as _asdict

    # Pre-load wiki trends for ranking signals
    try:
        from bot.services.venue_enricher import get_wiki_meta_batch
        venue_ids_all = [v.get("id") for v in all_venues if v.get("id")]
        wiki_meta_map = await get_wiki_meta_batch(venue_ids_all)
        for v in all_venues:
            vid = v.get("id")
            if vid and vid in wiki_meta_map:
                m = wiki_meta_map[vid]
                v["_wiki_trend"] = m.get("trend", "")
                v["_review_count"] = m.get("review_count", 0)
    except Exception as _e:
        logger.warning(f"Wiki meta preload failed: {_e}")

    # 4. Rank (first pass — keyword matching)
    scored = rank_venues(
        venues=all_venues,
        user_lat=lat, user_lon=lon,
        user=user,
        query=query,
        context_flags=context_flags,
        affinities=affinities,
        weights=scenario_weights,
    )

    # 4b. AI query expansion — if keyword matching is weak, ask Claude for synonyms
    # Trigger: top-3 passed venues have 0 matched dishes (keywords missed entirely)
    passed_top3 = [sv for sv in scored if sv.rejection_reason is None][:3]
    weak_matches = sum(1 for sv in passed_top3 if not sv.matched_dishes)
    if weak_matches >= 2 and query.strip():
        try:
            from bot.services.query_expander import expand_query
            expansions = await expand_query(query)
            if expansions:
                # Build expanded query: original + AI synonyms
                expanded = query + " " + " ".join(expansions)
                logger.info(f"AI expansion: '{query}' -> '{expanded}'")
                context_flags["ai_expanded"] = True
                scored = rank_venues(
                    venues=all_venues,
                    user_lat=lat, user_lon=lon,
                    user=user,
                    query=expanded,
                    context_flags=context_flags,
                    affinities=affinities,
                    weights=scenario_weights,
                )
        except Exception as _e:
            logger.warning(f"AI query expansion skipped: {_e}")

    # Hard filter by service format (delivery/takeaway/dine_in)
    if resolved_service_mode:
        for sv in scored:
            if sv.rejection_reason is not None:
                continue
            tags = _parse_venue_tags(sv.venue)
            if resolved_service_mode == "delivery":
                has_delivery = (
                    tags.get("delivery") is True
                    or bool(tags.get("chibbis_url"))
                    or bool(tags.get("yandex_eda_url"))
                    or bool(tags.get("delivery_sources"))
                )
                if not has_delivery:
                    sv.rejection_reason = "no_delivery"
            elif resolved_service_mode == "takeaway":
                if tags.get("takeaway") is False:
                    sv.rejection_reason = "no_takeaway"
            elif resolved_service_mode == "dine_in":
                if tags.get("dine_in") is False or sv.venue.get("venue_type") == "delivery":
                    sv.rejection_reason = "no_dine_in"

    # Split: passed venues vs rejected (with reasons from ranking)
    all_scored = scored  # rank_venues returns all, rejected have rejection_reason set
    passed = [sv for sv in all_scored if sv.rejection_reason is None]
    rejected_by_ranking = [sv for sv in all_scored if sv.rejection_reason is not None]
    scored = passed  # use only passed venues going forward

    # 5. Confidence
    confidences = {}
    for sv in scored[:10]:
        conf = calculate_confidence(sv.venue, existing_restrictions, sv.matched_dishes)
        confidences[sv.venue["id"]] = conf

    # 6. Compose cards
    cards = compose_recommendations(scored[:10], confidences, query)

    # 7. Generate menu options
    for card in cards:
        dishes_raw = card.venue.get("dishes_json") or "[]"
        try:
            dishes = json.loads(dishes_raw)
        except Exception:
            dishes = []
        options = generate_menu_options(
            dishes, existing_restrictions, user.get("budget_max", 2000), card.matched_dishes,
        )
        card.menu_options = [
            {
                "role": o.role,
                "role_label": o.role_label,
                "items": [{"name": i.dish_name, "price": i.price} for i in o.items],
                "total_price": o.total_price,
            }
            for o in options
        ]

    # 7b. Claude enrichment (personal insights)
    try:
        from bot.services.prompt_builder import build_structured_system_prompt, build_structured_user_context
        from bot.services.claude_client import get_recommendation
        cards_for_claude = [
            {
                "venue_name": c.venue["name"],
                "description": c.venue.get("description") or "",
                "score": c.total_score,
                "fit_bullets": c.fit_bullets,
                "matched_dishes": [d.get("name", "") for d in (c.matched_dishes or [])[:3]],
                "menu_options": c.menu_options,
            }
            for c in cards
        ]
        enrichment = await get_recommendation(
            system_prompt=build_structured_system_prompt(),
            user_context=build_structured_user_context(cards_for_claude, user, query),
        )
        insights = json.loads(enrichment)
        if isinstance(insights, list):
            for card, insight in zip(cards, insights):
                if isinstance(insight, dict):
                    if insight.get("why_bullets"):
                        card.fit_bullets = insight["why_bullets"]
                    if insight.get("personal_note"):
                        card.fit_explanation = insight["personal_note"]
    except Exception as _e:
        logger.warning(f"Claude enrichment skipped: {_e}")

    # 8. Save to DB (fire and forget for API)
    try:
        context_flags["parser_level"] = parsed_req.parser_level_used
        request_id = await save_recommendation_request(
            user["id"], query, lat, lon, json.dumps(context_flags),
        )
        latency_ms = int((time.time() - start) * 1000)
        cards_json = json.dumps(
            [{"venue_name": c.venue["name"], "score": c.total_score} for c in cards],
            ensure_ascii=False,
        )
        await save_recommendation_response(request_id, cards_json, "api", latency_ms)

        # Log pipeline events (fire and forget)
        async def _log_events():
            try:
                from bot.db.events import log_event
                # candidate_filtered_out — for each rejected venue
                for sv in rejected_by_ranking:
                    await log_event(
                        "candidate_filtered_out",
                        request_id=request_id,
                        venue_id=sv.venue.get("id"),
                        platform="api",
                        payload={"reason": sv.rejection_reason},
                    )
                # candidate_scored — for top-10 passed venues
                for sv in all_scored[:10]:
                    if sv.rejection_reason is None:
                        await log_event(
                            "candidate_scored",
                            request_id=request_id,
                            venue_id=sv.venue.get("id"),
                            platform="api",
                            payload={
                                "total_score": sv.total_score,
                                "breakdown": _asdict(sv.scores),
                            },
                        )
                # response_composed — summary of final cards
                await log_event(
                    "response_composed",
                    request_id=request_id,
                    platform="api",
                    payload={
                        "venue_ids": [c.venue.get("id") for c in cards],
                        "familiar_count": sum(1 for c in cards if c.relationship_type == "familiar"),
                        "new_count": sum(1 for c in cards if c.relationship_type == "new"),
                    },
                )
            except Exception as _e:
                logger.error(f"Event logging failed: {_e}")

        _asyncio.ensure_future(_log_events())
    except Exception as e:
        logger.error(f"Failed to save recommendation: {e}")

    # 9. Fetch working hours for is_open_now badges
    open_now_map: dict[int, bool | None] = {}
    try:
        from api.hours import fetch_venue_hours, compute_is_open_now
        for card in cards:
            vid = card.venue.get("id")
            if vid:
                hours_rows = await fetch_venue_hours(vid)
                open_now_map[vid] = compute_is_open_now(hours_rows)
    except Exception as _e:
        logger.warning(f"Working hours fetch failed: {_e}")

    # 10. Convert to schema
    venue_cards = [
        _card_to_schema(c, is_open_now=open_now_map.get(c.venue.get("id")))
        for c in cards
    ]

    return RecommendResponse(
        cards=venue_cards,
        response_text=_build_response_text(cards),
        venues_count=len(venue_cards),
        primary_count=min(3, len(venue_cards)),
    )
