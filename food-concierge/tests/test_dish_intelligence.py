import json

from bot.services.dish_intelligence import (
    classify_dish_signals,
    collect_exact_match_candidates,
    match_dishes_for_intent,
    parse_query_intent,
)


def _make_venue(venue_id: int, name: str, lat: float, lon: float, dishes: list[dict]) -> dict:
    return {
        "id": venue_id,
        "name": name,
        "lat": lat,
        "lon": lon,
        "cuisine": "european",
        "avg_check": 700,
        "phone": "+79990001122",
        "maps_url": "https://maps.test",
        "dishes_json": json.dumps(dishes, ensure_ascii=False),
        "tags": "[]",
        "rating_2gis": 4.7,
        "rating_yandex": 4.7,
        "review_snippet": "good",
        "is_active": 1,
    }


def _make_user() -> dict:
    return {
        "id": 1,
        "preferred_cuisines": "[]",
        "restrictions": "[]",
        "budget_min": 0,
        "budget_max": 1200,
    }


def test_classify_dish_drink():
    signals = classify_dish_signals({"name": "Эспрессо", "category": "Напитки", "allergens": []})
    assert signals["item_type"] == "drink"


def test_classify_dish_dessert():
    signals = classify_dish_signals({"name": "Чизкейк", "category": "Десерты", "allergens": ["молоко"]})
    assert signals["item_type"] == "dessert"


def test_classify_dish_soup_lunch():
    signals = classify_dish_signals({"name": "Крем-суп из белых грибов", "category": "Супы", "allergens": []})
    assert signals["item_type"] == "food"
    assert "soup" in signals["course_tags"]
    assert "lunch" in signals["meal_slots"]


def test_classify_dish_vegan_bowl():
    signals = classify_dish_signals({"name": "Веган боул", "category": "Боулы", "allergens": []})
    assert signals["item_type"] == "food"
    assert "vegan" in signals["dietary_flags"]


def test_parse_query_intent_vegan_lunch():
    intent = parse_query_intent("веганский обед")
    assert intent.dietary_flags == ["vegan"]
    assert intent.meal_slots == ["lunch"]
    assert intent.allowed_item_types == ["food"]


def test_parse_query_intent_coffee():
    intent = parse_query_intent("кофе рядом")
    assert intent.allowed_item_types == ["drink"]
    assert "coffee" in intent.course_tags


def test_match_dishes_for_intent_skips_drinks_for_vegan_lunch():
    intent = parse_query_intent("веганский обед")
    dishes = [
        {"name": "Эспрессо", "category": "Напитки", "price": 170, "allergens": []},
        {"name": "Веган боул с тофу", "category": "Боулы", "price": 490, "allergens": []},
    ]
    matched = match_dishes_for_intent(dishes, intent, budget_max=1200)
    assert [dish["name"] for dish in matched] == ["Веган боул с тофу"]


def test_collect_exact_match_candidates_expands_to_extended_stage():
    user = _make_user()
    venues = [
        _make_venue(
            1,
            "Напитки рядом",
            58.5960,
            49.6600,
            [{"name": "Эспрессо", "category": "Напитки", "price": 170, "allergens": []}],
        ),
        _make_venue(
            2,
            "Веган далеко",
            58.6200,
            49.6600,
            [{"name": "Веган боул", "category": "Боулы", "price": 520, "allergens": []}],
        ),
    ]
    result = collect_exact_match_candidates(
        venues=venues,
        user_lat=58.5960,
        user_lon=49.6600,
        user=user,
        query="веганский обед",
        near_km=1.0,
        extended_km=5.0,
    )
    assert result.search_stage == "extended"
    assert result.exact_match_count == 1
    assert result.scored_venues[0].venue["name"] == "Веган далеко"
