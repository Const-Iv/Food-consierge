import json
from bot.services.venue_filter import (
    haversine_km, filter_venues_by_radius, format_venues_for_prompt,
    search_dishes, extract_keywords,
)


def test_haversine_same_point():
    assert haversine_km(55.73, 37.62, 55.73, 37.62) == 0.0


def test_haversine_known_distance():
    dist = haversine_km(55.7558, 37.6173, 59.9343, 30.3351)
    assert 620 < dist < 650


def test_filter_venues_returns_nearby_only():
    venues = [
        {"name": "Близкий", "lat": 55.73, "lon": 37.62, "avg_check": 800},
        {"name": "Далёкий", "lat": 59.93, "lon": 30.33, "avg_check": 800},
    ]
    result = filter_venues_by_radius(venues, user_lat=55.73, user_lon=37.62, radius_km=2.0)
    assert len(result) == 1
    assert result[0]["name"] == "Близкий"
    assert "distance_km" in result[0]


def test_filter_venues_sorted_by_distance():
    venues = [
        {"name": "Дальний", "lat": 55.745, "lon": 37.62, "avg_check": 800},
        {"name": "Ближний", "lat": 55.731, "lon": 37.62, "avg_check": 800},
    ]
    result = filter_venues_by_radius(venues, user_lat=55.73, user_lon=37.62, radius_km=5.0)
    assert result[0]["name"] == "Ближний"
    assert result[1]["name"] == "Дальний"


def test_filter_venues_skips_missing_coords():
    venues = [
        {"name": "Без координат", "lat": None, "lon": None},
        {"name": "С координатами", "lat": 55.73, "lon": 37.62},
    ]
    result = filter_venues_by_radius(venues, 55.73, 37.62, radius_km=5.0)
    assert len(result) == 1
    assert result[0]["name"] == "С координатами"


def test_extract_keywords():
    kws = extract_keywords("хочу бургер с картошкой")
    assert "бургер" in kws
    assert "картошкой" in kws
    assert "хочу" not in kws


def test_search_dishes_finds_matching():
    venues = [
        {
            "name": "Кафе",
            "distance_km": 0.5,
            "dishes_json": json.dumps([
                {"name": "Биф-Бургер", "price": 650, "category": "Бургеры"},
                {"name": "Зелёный чай", "price": 200, "category": "Напитки"},
            ]),
        }
    ]
    result = search_dishes(venues, "хочу бургер")
    assert result[0]["matched_dishes"][0]["name"] == "Биф-Бургер"
    assert result[0]["relevance_score"] > 0


def test_search_dishes_ranks_by_relevance():
    venues = [
        {
            "name": "Без бургеров",
            "distance_km": 0.1,
            "dishes_json": json.dumps([{"name": "Суши", "price": 500, "category": "Японская"}]),
        },
        {
            "name": "С бургерами",
            "distance_km": 1.0,
            "dishes_json": json.dumps([{"name": "Чиз-Бургер", "price": 600, "category": "Бургеры"}]),
        },
    ]
    result = search_dishes(venues, "бургер")
    assert result[0]["name"] == "С бургерами"


def test_format_venues_for_prompt():
    venues = [
        {
            "name": "Тест Кафе",
            "address": "ул. Тестовая, 1",
            "avg_check": 700,
            "maps_url": "https://maps.example.com",
            "distance_km": 0.5,
            "matched_dishes": [
                {"name": "Блюдо 1", "price": 400, "tags": [], "allergens": []}
            ],
        }
    ]
    text = format_venues_for_prompt(venues)
    assert "Тест Кафе" in text
    assert "0.5 км" in text
    assert "Блюдо 1" in text
    assert "700р" in text
