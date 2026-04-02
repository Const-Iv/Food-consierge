"""Tests for bot.services.menu_options module."""
import pytest
from bot.services.dish_intelligence import parse_query_intent
from bot.services.menu_options import (
    generate_menu_options, format_menu_options_text,
    _filter_safe_dishes, _categorize_dishes, _select_dishes_for_role,
    MenuOption, MenuItem,
)


def _dishes():
    return [
        {"name": "Салат Цезарь", "price": 350, "category": "Салаты", "kcal": 250, "allergens": []},
        {"name": "Мисо суп", "price": 200, "category": "Супы", "kcal": 150, "allergens": []},
        {"name": "Стейк рибай", "price": 890, "category": "Основные блюда", "kcal": 800, "allergens": []},
        {"name": "Паста карбонара", "price": 450, "category": "Основные блюда", "kcal": 600, "allergens": ["молоко", "яйца"]},
        {"name": "Чизкейк", "price": 300, "category": "Десерты", "kcal": 400, "allergens": ["молоко"]},
        {"name": "Зелёный чай", "price": 150, "category": "Напитки", "kcal": 5, "allergens": []},
        {"name": "Морс клюквенный", "price": 180, "category": "Напитки", "kcal": 80, "allergens": []},
    ]


# ---------------------------------------------------------------------------
# generate_menu_options
# ---------------------------------------------------------------------------

def test_generates_2_options():
    options = generate_menu_options(_dishes(), [], 2000)
    assert len(options) == 2
    assert isinstance(options[0], MenuOption)
    assert isinstance(options[1], MenuOption)


def test_generates_with_restrictions():
    options = generate_menu_options(_dishes(), ["no_dairy"], 2000)
    assert len(options) >= 1
    # No dairy dishes should appear
    for opt in options:
        for item in opt.items:
            assert "молоко" not in item.dish_name.lower()


def test_generates_empty_dishes():
    options = generate_menu_options([], [], 2000)
    assert options == []


def test_roles_are_different():
    options = generate_menu_options(_dishes(), [], 2000)
    if len(options) == 2:
        # Roles should differ (unless one is safest due to restrictions)
        assert options[0].role != options[1].role or options[0].role == "safest"


def test_lighter_option_cheaper():
    options = generate_menu_options(_dishes(), [], 2000)
    if len(options) == 2:
        lighter = [o for o in options if o.role in ("lighter", "safest", "budget")]
        filling = [o for o in options if o.role in ("filling", "premium")]
        if lighter and filling:
            assert lighter[0].total_price <= filling[0].total_price


def test_respects_budget():
    options = generate_menu_options(_dishes(), [], 500)
    for opt in options:
        assert opt.total_price <= 500 or len(opt.items) <= 1


def test_with_matched_dishes():
    matched = [{"name": "Стейк рибай", "price": 890, "category": "Основные блюда", "kcal": 800, "allergens": []}]
    options = generate_menu_options(_dishes(), [], 2000, matched_dishes=matched)
    assert len(options) >= 1


def test_query_match_does_not_inject_drinks_for_food_first_intent():
    matched = [{"name": "Веган боул", "price": 520, "category": "Боулы", "allergens": []}]
    options = generate_menu_options(
        _dishes() + [{"name": "Веган боул", "price": 520, "category": "Боулы", "allergens": []}],
        [],
        2000,
        matched_dishes=matched,
        query_intent=parse_query_intent("веганский обед"),
    )
    assert options[0].items[0].dish_name == "Веган боул"
    assert all(item.category != "напитки" for item in options[0].items)


# ---------------------------------------------------------------------------
# _filter_safe_dishes
# ---------------------------------------------------------------------------

def test_filter_no_restrictions():
    result = _filter_safe_dishes(_dishes(), [])
    assert len(result) == len(_dishes())


def test_filter_dairy():
    result = _filter_safe_dishes(_dishes(), ["no_dairy"])
    names = [d["name"] for d in result]
    assert "Паста карбонара" not in names
    assert "Чизкейк" not in names
    assert "Салат Цезарь" in names


# ---------------------------------------------------------------------------
# _categorize_dishes
# ---------------------------------------------------------------------------

def test_categorize():
    groups = _categorize_dishes(_dishes())
    assert "салаты" in groups
    assert "супы" in groups
    assert "основные блюда" in groups


# ---------------------------------------------------------------------------
# _select_dishes_for_role
# ---------------------------------------------------------------------------

def test_select_lighter():
    result = _select_dishes_for_role(_dishes(), "lighter", 2000, count=2)
    assert len(result) <= 2
    assert all(d.get("price", 0) > 0 for d in result)


def test_select_filling():
    result = _select_dishes_for_role(_dishes(), "filling", 2000, count=2)
    assert len(result) <= 2


# ---------------------------------------------------------------------------
# format_menu_options_text
# ---------------------------------------------------------------------------

def test_format_empty():
    assert format_menu_options_text([]) == ""


def test_format_options():
    options = generate_menu_options(_dishes(), [], 2000)
    text = format_menu_options_text(options)
    assert "Вариант 1" in text
    if len(options) > 1:
        assert "Вариант 2" in text


def test_format_prices():
    opt = MenuOption(
        role="lighter", role_label="Полегче",
        items=[MenuItem("Салат", 350, "Салаты"), MenuItem("Чай", 150, "Напитки")],
        total_price=500,
    )
    text = format_menu_options_text([opt])
    assert "500" in text
    assert "Салат" in text
    assert "Чай" in text
