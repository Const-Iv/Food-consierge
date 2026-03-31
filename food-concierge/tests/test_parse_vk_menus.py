"""Tests for pure helper functions in parse_vk_menus."""
import pytest


def test_extract_screen_name_plain():
    from scripts.parse_vk_menus import extract_screen_name
    assert extract_screen_name("https://vk.com/myrestaurant") == "myrestaurant"


def test_extract_screen_name_trailing_slash():
    from scripts.parse_vk_menus import extract_screen_name
    assert extract_screen_name("https://vk.com/myrestaurant/") == "myrestaurant"


def test_extract_screen_name_invalid():
    from scripts.parse_vk_menus import extract_screen_name
    assert extract_screen_name("https://instagram.com/foo") is None


def test_is_menu_album_match():
    from scripts.parse_vk_menus import is_menu_album
    assert is_menu_album("Меню 2024") is True
    assert is_menu_album("Наше меню") is True
    assert is_menu_album("ПРАЙС") is True
    assert is_menu_album("Цены на блюда") is True
    assert is_menu_album("Фотографии заведения") is False
    assert is_menu_album("Команда") is False


def test_pick_photo_url_prefers_z():
    from scripts.parse_vk_menus import pick_photo_url
    sizes = [
        {"type": "s", "url": "http://s.jpg", "width": 75},
        {"type": "z", "url": "http://z.jpg", "width": 2560},
        {"type": "y", "url": "http://y.jpg", "width": 807},
    ]
    assert pick_photo_url(sizes) == "http://z.jpg"


def test_pick_photo_url_falls_back_to_y():
    from scripts.parse_vk_menus import pick_photo_url
    sizes = [
        {"type": "s", "url": "http://s.jpg", "width": 75},
        {"type": "y", "url": "http://y.jpg", "width": 807},
    ]
    assert pick_photo_url(sizes) == "http://y.jpg"


def test_pick_photo_url_fallback_largest():
    from scripts.parse_vk_menus import pick_photo_url
    sizes = [
        {"type": "m", "url": "http://m.jpg", "width": 130},
        {"type": "x", "url": "http://x.jpg", "width": 604},
    ]
    assert pick_photo_url(sizes) == "http://x.jpg"


def test_dedup_dishes_by_name():
    from scripts.parse_vk_menus import dedup_dishes
    dishes = [
        {"name": "Борщ", "price": 250},
        {"name": "Пицца Маргарита", "price": 400},
        {"name": "Борщ", "price": 260},   # duplicate — keep first
    ]
    result = dedup_dishes(dishes)
    assert len(result) == 2
    assert result[0]["name"] == "Борщ"
    assert result[0]["price"] == 250


def test_dedup_dishes_empty():
    from scripts.parse_vk_menus import dedup_dishes
    assert dedup_dishes([]) == []


def test_pick_photo_url_empty():
    from scripts.parse_vk_menus import pick_photo_url
    assert pick_photo_url([]) is None
