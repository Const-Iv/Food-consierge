"""Tests for bot.services.confidence module."""
import json
import pytest
from bot.services.confidence import (
    assess_data_completeness, detect_risk_flags, calculate_confidence,
    format_risk_note, filter_by_confidence,
    ConfidenceLevel, RiskType, VenueConfidence,
)


def _make_venue(
    dishes=None, avg_check=500, phone="+7999", rating_2gis=4.5,
    rating_yandex=None, maps_url="http://maps.test", tags=None,
    address="ул. Тестовая, 1",
):
    return {
        "id": 1, "name": "Тест",
        "lat": 58.596, "lon": 49.660,
        "cuisine": "italian", "avg_check": avg_check,
        "phone": phone, "maps_url": maps_url,
        "dishes_json": json.dumps(dishes) if dishes is not None else None,
        "tags": json.dumps(tags or []),
        "rating_2gis": rating_2gis, "rating_yandex": rating_yandex,
        "review_snippet": "good", "is_active": 1,
        "address": address,
    }


# ---------------------------------------------------------------------------
# assess_data_completeness
# ---------------------------------------------------------------------------

def test_completeness_full():
    dishes = [
        {"name": "A", "price": 300, "kcal": 400, "allergens": ["gluten"]},
        {"name": "B", "price": 500, "kcal": 600, "allergens": ["dairy"]},
    ]
    venue = _make_venue(dishes=dishes)
    result = assess_data_completeness(venue)
    assert result["has_dishes"] is True
    assert result["has_prices"] is True
    assert result["has_ratings"] is True
    assert result["has_phone"] is True
    assert result["has_nutrition"] is True
    assert result["has_allergen_info"] is True


def test_completeness_empty():
    venue = _make_venue(dishes=[], phone=None, rating_2gis=None, maps_url=None, address=None)
    result = assess_data_completeness(venue)
    assert result["has_dishes"] is False
    assert result["has_phone"] is False
    assert result["has_ratings"] is False


# ---------------------------------------------------------------------------
# detect_risk_flags
# ---------------------------------------------------------------------------

def test_risk_allergen_uncertain():
    venue = _make_venue(dishes=[{"name": "X", "price": 300}])
    risks = detect_risk_flags(venue, ["no_dairy"], [])
    types = [r.risk_type for r in risks]
    assert RiskType.ALLERGEN_UNCERTAIN in types


def test_risk_restriction_conflict():
    dishes = [{"name": "X", "price": 300, "allergens": ["молоко"]}]
    venue = _make_venue(dishes=dishes)
    risks = detect_risk_flags(venue, ["no_dairy"], dishes)
    types = [r.risk_type for r in risks]
    assert RiskType.RESTRICTION_CONFLICT in types


def test_risk_no_menu():
    venue = _make_venue(dishes=None)
    risks = detect_risk_flags(venue, [], [])
    types = [r.risk_type for r in risks]
    assert RiskType.NO_MENU_DATA in types


def test_risk_low_rating():
    venue = _make_venue(rating_2gis=2.5)
    risks = detect_risk_flags(venue, [], [])
    types = [r.risk_type for r in risks]
    assert RiskType.LOW_RATING in types


def test_risk_no_contact():
    venue = _make_venue(phone=None, maps_url=None)
    risks = detect_risk_flags(venue, [], [])
    types = [r.risk_type for r in risks]
    assert RiskType.NO_CONTACT in types


def test_no_risks_clean_venue():
    dishes = [
        {"name": "A", "price": 300, "allergens": []},
    ]
    venue = _make_venue(dishes=dishes)
    risks = detect_risk_flags(venue, [], [])
    # Should have no critical or warning risks (maybe ALLERGEN_UNCERTAIN if no restrictions)
    critical = [r for r in risks if r.severity == "critical"]
    assert len(critical) == 0


# ---------------------------------------------------------------------------
# calculate_confidence
# ---------------------------------------------------------------------------

def test_confidence_high():
    dishes = [
        {"name": "A", "price": 300, "kcal": 400, "allergens": ["gluten"]},
        {"name": "B", "price": 500, "kcal": 600, "allergens": ["dairy"]},
    ]
    venue = _make_venue(dishes=dishes)
    conf = calculate_confidence(venue, [], [])
    assert conf.level == ConfidenceLevel.HIGH
    assert conf.score >= 0.8


def test_confidence_insufficient():
    venue = _make_venue(dishes=None, phone=None, rating_2gis=None, maps_url=None, address=None)
    conf = calculate_confidence(venue, ["no_dairy"], [])
    assert conf.level in (ConfidenceLevel.LOW, ConfidenceLevel.INSUFFICIENT)


def test_confidence_with_critical_risk():
    # Has dishes but no allergen info + user has restrictions
    dishes = [{"name": "A", "price": 300}]
    venue = _make_venue(dishes=dishes)
    conf = calculate_confidence(venue, ["no_dairy"], [])
    # Should be LOW because of critical allergen_uncertain risk
    assert conf.level in (ConfidenceLevel.LOW, ConfidenceLevel.INSUFFICIENT)


# ---------------------------------------------------------------------------
# format_risk_note
# ---------------------------------------------------------------------------

def test_risk_note_high():
    conf = VenueConfidence(1, "X", ConfidenceLevel.HIGH, 0.9)
    assert format_risk_note(conf) is None


def test_risk_note_medium():
    conf = VenueConfidence(1, "X", ConfidenceLevel.MEDIUM, 0.6,
                          data_completeness={"has_prices": False, "has_allergen_info": False, "has_nutrition": False})
    note = format_risk_note(conf)
    assert note is not None
    assert isinstance(note, str)


def test_risk_note_insufficient():
    from bot.services.confidence import RiskFlag
    conf = VenueConfidence(1, "X", ConfidenceLevel.INSUFFICIENT, 0.1,
                          risks=[RiskFlag(RiskType.NO_MENU_DATA, "critical", "Нет меню")])
    note = format_risk_note(conf)
    assert note is not None


# ---------------------------------------------------------------------------
# filter_by_confidence
# ---------------------------------------------------------------------------

def test_filter_removes_insufficient():
    items = [
        ({}, VenueConfidence(1, "A", ConfidenceLevel.HIGH, 0.9)),
        ({}, VenueConfidence(2, "B", ConfidenceLevel.INSUFFICIENT, 0.1)),
    ]
    result = filter_by_confidence(items)
    assert len(result) == 1
    assert result[0][1].venue_name == "A"
