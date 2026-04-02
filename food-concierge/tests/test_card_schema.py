import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from api.schemas import MatchedDishOut, VenueCardOut, MenuOptionItemOut, MenuOptionOut
from api.recommend import _card_to_schema
from bot.services.composer import RecommendationCard


def test_matched_dish_out_with_price():
    d = MatchedDishOut(
        name="Бургер BBQ",
        price=490,
        category="Бургеры",
        match_reasons=["burger"],
        match_strength=0.91,
    )
    assert d.name == "Бургер BBQ"
    assert d.price == 490
    assert d.category == "Бургеры"
    assert d.match_reasons == ["burger"]
    assert d.match_strength == 0.91


def test_matched_dish_out_no_price():
    d = MatchedDishOut(name="Чизбургер")
    assert d.price is None
    assert d.category is None
    assert d.match_reasons == []
    assert d.match_strength == 0.0


def test_venue_card_out_has_matched_dishes_default():
    card = VenueCardOut(name="Кафе")
    assert card.matched_dishes == []
    assert card.avg_price_by_category is None


def test_menu_option_item_price_optional():
    item = MenuOptionItemOut(name="Кола")
    assert item.price is None


def test_menu_option_total_price_optional():
    opt = MenuOptionOut(role="filling", role_label="Сытный", items=[])
    assert opt.total_price is None


def _make_card(matched_dishes=None, dishes_json="[]"):
    venue = {
        "id": 1,
        "name": "Бургер Хаус",
        "dishes_json": dishes_json,
    }
    return RecommendationCard(
        venue=venue,
        relationship_type="new",
        relationship_label="Новое место",
        total_score=0.8,
        distance_km=0.5,
        eta_minutes=20,
        avg_check=800,
        fit_explanation="Хорошо подходит",
        fit_bullets=["В бюджете"],
        matched_dishes=matched_dishes or [],
    )


def test_card_to_schema_matched_dishes_top3():
    """Takes only top 3 matched dishes."""
    dishes = [
        {"name": f"Бургер {i}", "price": 400 + i * 10, "category": "Бургеры"}
        for i in range(5)
    ]
    card = _make_card(matched_dishes=dishes)
    result = _card_to_schema(card)
    assert len(result.matched_dishes) == 3
    assert result.matched_dishes[0].name == "Бургер 0"
    assert result.matched_dishes[0].price == 400


def test_card_to_schema_match_metadata():
    card = _make_card(matched_dishes=[{
        "name": "Веган боул",
        "price": 550,
        "category": "Боулы",
        "match_reasons": ["vegan", "lunch"],
        "match_strength": 0.88,
    }])
    result = _card_to_schema(card)
    assert result.matched_dishes[0].match_reasons == ["vegan", "lunch"]
    assert result.matched_dishes[0].match_strength == 0.88


def test_card_to_schema_matched_dish_no_price():
    """Dish with missing price → price=None in output."""
    card = _make_card(matched_dishes=[{"name": "Бургер", "category": "Бургеры"}])
    result = _card_to_schema(card)
    assert result.matched_dishes[0].price is None


def test_card_to_schema_avg_price_by_category_fallback():
    """When matched_dishes empty, compute avg from venue dishes."""
    import json
    dishes = [
        {"name": "Бургер Classic", "price": 400, "category": "Бургеры"},
        {"name": "Бургер BBQ", "price": 600, "category": "Бургеры"},
    ]
    card = _make_card(
        matched_dishes=[],
        dishes_json=json.dumps(dishes),
    )
    result = _card_to_schema(card)
    assert result.avg_price_by_category is not None
    assert result.avg_price_by_category > 0


def test_card_to_schema_menu_option_item_price_zero_becomes_none():
    """item.price == 0 → MenuOptionItemOut.price is None."""
    card = _make_card()
    card.menu_options = [{
        "role": "filling",
        "role_label": "Сытный",
        "items": [{"name": "Бургер", "price": 0}],
        "total_price": 0,
    }]
    result = _card_to_schema(card)
    assert result.menu_options[0].items[0].price is None
    assert result.menu_options[0].total_price is None
