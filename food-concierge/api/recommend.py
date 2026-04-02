"""
Recommendation pipeline for the web API.
Reuses the same services as the Telegram bot handler.
"""

from __future__ import annotations
import json
import logging
import time

from bot.db.queries import (
    get_venues_all,
    get_user_affinities,
    save_recommendation_request,
    save_recommendation_response,
    save_recommendation_candidate,
)
from bot.services.confidence import calculate_confidence
from bot.services.composer import compose_recommendations, RecommendationCard
from bot.services.menu_options import generate_menu_options
from bot.services.scenario import get_scenario_weights
from bot.services.venue_filter import detect_dog_request
from bot.services.dish_intelligence import collect_exact_match_candidates, merge_restrictions
from api.schemas import (
    VenueCardOut, MenuOptionOut, MenuOptionItemOut, MatchedDishOut, RecommendResponse,
)
import config

logger = logging.getLogger(__name__)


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


def _card_to_schema(card: RecommendationCard) -> VenueCardOut:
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
            match_reasons=dish.get("match_reasons") or [],
            match_strength=float(dish.get("match_strength") or 0.0),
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
        search_stage=card.search_stage or "nearby",
        matched_dishes=matched_dishes,
        avg_price_by_category=avg_price_by_category,
        menu_options=menu_options,
        risk_note=card.risk_note,
        confidence_level=card.confidence_level,
        phone=card.phone,
        url_2gis=card.url_2gis or venue.get("url_2gis"),
        url_yandex=card.url_yandex or venue.get("url_yandex"),
        maps_url=card.maps_url or venue.get("maps_url"),
        photo=_first_photo(venue.get("menu_photos_json")),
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
        context_flags["occasion_type"] = parsed_req.occasion_type
    if parsed_req.service_mode:
        context_flags["service_mode"] = parsed_req.service_mode
    if parsed_req.goal_type:
        context_flags["goal_type"] = parsed_req.goal_type

    # 1. Get venues
    all_venues = await get_venues_all()

    # 2. Get user affinities (skip for guest)
    affinities = {}
    if user["id"] > 0:
        affinities_list = await get_user_affinities(user["id"])
        affinities = {a["venue_id"]: a for a in affinities_list}

    # 3. Detect scenario weights
    scenario_weights, scenario_label = get_scenario_weights(query)

    import asyncio as _asyncio
    from dataclasses import asdict as _asdict

    # 4. Strict exact-match search across distance stages
    exact_result = collect_exact_match_candidates(
        venues=all_venues,
        user_lat=lat,
        user_lon=lon,
        user=user,
        query=query,
        context_flags=context_flags,
        affinities=affinities,
        weights=scenario_weights,
        budget_max_override=budget_max,
    )
    scored = exact_result.scored_venues
    all_scored = scored
    rejected_by_ranking = []
    effective_restrictions = merge_restrictions(existing_restrictions, exact_result.intent)

    if not scored:
        return RecommendResponse(
            cards=[],
            response_text="Точного совпадения по запросу не нашлось. Попробуйте уточнить блюдо или диету.",
            venues_count=0,
            search_stage="empty_exact",
        )

    # 5. Confidence
    confidences = {}
    for sv in scored[:10]:
        conf = calculate_confidence(sv.venue, effective_restrictions, sv.matched_dishes)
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
            dishes,
            effective_restrictions,
            user.get("budget_max", 2000),
            card.matched_dishes,
            exact_result.intent,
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

    # 8. Save to DB (fire and forget for API)
    try:
        context_flags["parser_level"] = parsed_req.parser_level_used
        context_flags["query_intent"] = exact_result.intent.as_dict()
        context_flags["search_stage"] = exact_result.search_stage
        context_flags["exact_match_count"] = exact_result.exact_match_count
        request_id = await save_recommendation_request(
            user["id"], query, lat, lon, json.dumps(context_flags, ensure_ascii=False),
        )
        latency_ms = int((time.time() - start) * 1000)
        cards_json = json.dumps(
            [
                {
                    "venue_name": c.venue["name"],
                    "score": c.total_score,
                    "search_stage": c.search_stage,
                    "matched_dishes": c.matched_dishes[:3],
                    "menu_options": c.menu_options,
                }
                for c in cards
            ],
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
                        "search_stage": exact_result.search_stage,
                        "exact_match_count": exact_result.exact_match_count,
                    },
                )
            except Exception as _e:
                logger.error(f"Event logging failed: {_e}")

        _asyncio.ensure_future(_log_events())
    except Exception as e:
        logger.error(f"Failed to save recommendation: {e}")

    # 9. Convert to schema
    venue_cards = [_card_to_schema(c) for c in cards]

    return RecommendResponse(
        cards=venue_cards,
        response_text=_build_response_text(cards),
        venues_count=len(venue_cards),
        search_stage=exact_result.search_stage,
    )
