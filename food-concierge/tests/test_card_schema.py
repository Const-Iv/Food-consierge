import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from api.schemas import MatchedDishOut, VenueCardOut, MenuOptionItemOut, MenuOptionOut


def test_matched_dish_out_with_price():
    d = MatchedDishOut(name="Бургер BBQ", price=490, category="Бургеры")
    assert d.name == "Бургер BBQ"
    assert d.price == 490
    assert d.category == "Бургеры"


def test_matched_dish_out_no_price():
    d = MatchedDishOut(name="Чизбургер")
    assert d.price is None
    assert d.category is None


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
