import json
import pytest
from bot.services.venue_filter import is_venue_valid, two_stage_filter


def _make_venue(name: str, lat: float, lon: float, dishes_count: int = 2, has_cta: bool = True, has_address: bool = True) -> dict:
    dishes = [{"name": f"Блюдо {i}", "price": 400} for i in range(dishes_count)]
    return {
        "name": name,
        "lat": lat,
        "lon": lon,
        "dishes_json": json.dumps(dishes),
        "url_2gis": "https://2gis.ru/test" if has_cta else None,
        "maps_url": None,
        "url_yandex": None,
        "address": "ул. Тестовая, 1" if has_address else None,
    }


# --- is_venue_valid tests ---

def test_valid_venue():
    venue = _make_venue("Хорошее кафе", 55.73, 37.62, dishes_count=2, has_cta=True, has_address=True)
    assert is_venue_valid(venue) is True


def test_valid_venue_many_dishes():
    venue = _make_venue("Ресторан", 55.73, 37.62, dishes_count=5, has_cta=True, has_address=True)
    assert is_venue_valid(venue) is True


def test_no_dishes_invalid():
    venue = _make_venue("Пустое кафе", 55.73, 37.62, dishes_count=0, has_cta=True, has_address=True)
    assert is_venue_valid(venue) is False


def test_one_dish_invalid():
    venue = _make_venue("Кафе с одним блюдом", 55.73, 37.62, dishes_count=1, has_cta=True, has_address=True)
    assert is_venue_valid(venue) is False


def test_no_cta_invalid():
    venue = _make_venue("Кафе без ссылок", 55.73, 37.62, dishes_count=3, has_cta=False, has_address=True)
    assert is_venue_valid(venue) is False


def test_no_address_invalid():
    venue = _make_venue("Кафе без адреса", 55.73, 37.62, dishes_count=3, has_cta=True, has_address=False)
    assert is_venue_valid(venue) is False


def test_maps_url_counts_as_cta():
    """maps_url alone is sufficient as CTA."""
    venue = _make_venue("Кафе", 55.73, 37.62, dishes_count=2, has_cta=False, has_address=True)
    venue["maps_url"] = "https://maps.example.com/cafe"
    assert is_venue_valid(venue) is True


def test_yandex_url_counts_as_cta():
    """url_yandex alone is sufficient as CTA."""
    venue = _make_venue("Кафе", 55.73, 37.62, dishes_count=2, has_cta=False, has_address=True)
    venue["url_yandex"] = "https://yandex.ru/maps/-/test"
    assert is_venue_valid(venue) is True


def test_malformed_dishes_json_invalid():
    venue = _make_venue("Кафе", 55.73, 37.62, has_cta=True, has_address=True)
    venue["dishes_json"] = "not_valid_json{{{"
    assert is_venue_valid(venue) is False


# --- two_stage_filter tests ---

# User at (55.73, 37.62) — Moscow centre
USER_LAT = 55.73
USER_LON = 37.62

# ~0.5 km away
VENUE_NEAR = _make_venue("Близкий", 55.734, 37.62, dishes_count=2, has_cta=True, has_address=True)
# ~2.5 km away (outside primary 2 km, inside extended 5 km)
VENUE_MID = _make_venue("Средний", 55.752, 37.62, dishes_count=2, has_cta=True, has_address=True)
# ~600 km away (outside both radii)
VENUE_FAR = _make_venue("Далёкий", 59.93, 30.33, dishes_count=2, has_cta=True, has_address=True)


def test_two_stage_primary_zone_sufficient():
    """3 valid venues within primary radius — should stay within primary."""
    v1 = _make_venue("Ближний-1", 55.732, 37.62, 2, True, True)
    v2 = _make_venue("Ближний-2", 55.733, 37.62, 2, True, True)
    v3 = _make_venue("Ближний-3", 55.734, 37.62, 2, True, True)
    # Средний is outside primary (2 km) but inside extended (5 km)
    venues = [v1, v2, v3, VENUE_MID, VENUE_FAR]
    result = two_stage_filter(venues, USER_LAT, USER_LON, primary_km=2.0, extended_km=5.0, min_valid=3)
    names = [v["name"] for v in result]
    # Средний should NOT be included — primary was sufficient
    assert "Средний" not in names
    assert "Далёкий" not in names
    assert "Ближний-1" in names


def test_two_stage_radius_extends_when_few_valid():
    """Fewer than min_valid in primary zone — should extend to 5 km."""
    # Only 1 valid venue within 2 km
    v_near_valid = _make_venue("Ближний-Валид", 55.732, 37.62, 2, True, True)
    # Mid-range valid venue (2.5 km, outside primary)
    v_mid_valid = _make_venue("Средний-Валид", 55.752, 37.62, 2, True, True)
    venues = [v_near_valid, v_mid_valid, VENUE_FAR]
    result = two_stage_filter(venues, USER_LAT, USER_LON, primary_km=2.0, extended_km=5.0, min_valid=3)
    names = [v["name"] for v in result]
    # Extended radius should include both near and mid venues
    assert "Ближний-Валид" in names
    assert "Средний-Валид" in names
    assert "Далёкий" not in names


def test_two_stage_invalid_venues_do_not_count_for_primary():
    """Invalid venues in primary zone don't count toward min_valid threshold."""
    # 3 venues in primary but only 1 is valid (no CTA)
    v_invalid_1 = _make_venue("Невалидный-1", 55.732, 37.62, 0, False, True)  # no dishes, no cta
    v_invalid_2 = _make_venue("Невалидный-2", 55.733, 37.62, 2, False, True)  # no cta
    v_valid_near = _make_venue("Валидный-Близкий", 55.734, 37.62, 2, True, True)
    v_valid_mid = _make_venue("Валидный-Средний", 55.752, 37.62, 2, True, True)
    venues = [v_invalid_1, v_invalid_2, v_valid_near, v_valid_mid, VENUE_FAR]
    result = two_stage_filter(venues, USER_LAT, USER_LON, primary_km=2.0, extended_km=5.0, min_valid=3)
    names = [v["name"] for v in result]
    # Should extend and include mid-range venue
    assert "Валидный-Средний" in names


def test_two_stage_excludes_venues_outside_extended_radius():
    """Venues beyond 5 km are never included."""
    venues = [VENUE_NEAR, VENUE_FAR]
    result = two_stage_filter(venues, USER_LAT, USER_LON, primary_km=2.0, extended_km=5.0, min_valid=3)
    names = [v["name"] for v in result]
    assert "Далёкий" not in names


def test_two_stage_empty_venues():
    """Empty venue list returns empty list."""
    result = two_stage_filter([], USER_LAT, USER_LON)
    assert result == []
