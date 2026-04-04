"""Tests for bot.services.composer module."""
import json
import pytest
from bot.services.ranking import ScoredVenue, ScoreBreakdown
from bot.services.confidence import VenueConfidence, ConfidenceLevel
from bot.services.composer import (
    compose_recommendations, RecommendationCard,
    _generate_fit_explanation, _build_fit_bullets,
    apply_diversity_filter, TARGET_CARDS, MIN_CARDS,
)


def _make_scored(id, name, score, familiar=False, lat=58.596, lon=49.660, rejection=None):
    venue = {
        "id": id, "name": name, "lat": lat, "lon": lon,
        "cuisine": "italian", "avg_check": 500,
        "phone": "+7999", "maps_url": "http://test",
        "dishes_json": json.dumps([{"name": "A", "price": 300}]),
        "tags": "[]", "rating_2gis": 4.5, "rating_yandex": None,
        "url_2gis": "http://2gis.test", "url_yandex": None,
    }
    scores = ScoreBreakdown(
        distance=0.8, budget_fit=0.9, context_fit=0.7,
        menu_coverage=0.6, restriction_safety=1.0,
        preference_match=0.8, reliability=0.7,
        service_fit=0.9, personal_affinity=0.5 if not familiar else 0.8,
    )
    return ScoredVenue(
        venue=venue, scores=scores, total_score=score,
        distance_km=0.5, eta_minutes=15,
        matched_dishes=[{"name": "A", "price": 300}],
        is_familiar=familiar, rejection_reason=rejection,
    )


def _make_conf(id, level=ConfidenceLevel.HIGH):
    return VenueConfidence(id, f"Venue {id}", level, 0.9)


# ---------------------------------------------------------------------------
# compose_recommendations
# ---------------------------------------------------------------------------

def test_compose_3_cards():
    scored = [
        _make_scored(1, "Fam1", 0.9, familiar=True, lat=58.596, lon=49.660),
        _make_scored(2, "Fam2", 0.85, familiar=True, lat=58.590, lon=49.650),
        _make_scored(3, "New1", 0.8, familiar=False, lat=58.600, lon=49.670),
        _make_scored(4, "New2", 0.7, familiar=False, lat=58.610, lon=49.680),
    ]
    confs = {v.venue["id"]: _make_conf(v.venue["id"]) for v in scored}
    cards = compose_recommendations(scored, confs, "пицца")
    assert len(cards) >= TARGET_CARDS  # returns up to DEFAULT_MAX_CARDS
    assert len(cards) <= len(scored)
    # Should have familiar + new mix
    types = [c.relationship_type for c in cards]
    assert "familiar" in types
    assert "new" in types


def test_compose_filters_rejected():
    scored = [
        _make_scored(1, "Good", 0.9),
        _make_scored(2, "Bad", 0.8, rejection="allergen_risk"),
    ]
    confs = {1: _make_conf(1), 2: _make_conf(2)}
    cards = compose_recommendations(scored, confs, "test")
    venues = [c.venue["name"] for c in cards]
    assert "Bad" not in venues


def test_compose_filters_low_score():
    scored = [
        _make_scored(1, "Good", 0.5),
        _make_scored(2, "Weak", 0.1),  # below MIN_TOTAL_SCORE
    ]
    confs = {1: _make_conf(1), 2: _make_conf(2)}
    cards = compose_recommendations(scored, confs, "test")
    venues = [c.venue["name"] for c in cards]
    assert "Weak" not in venues


def test_compose_filters_insufficient_confidence():
    scored = [
        _make_scored(1, "Good", 0.9),
        _make_scored(2, "NoData", 0.8, lat=58.610, lon=49.680),
    ]
    confs = {1: _make_conf(1), 2: _make_conf(2, ConfidenceLevel.INSUFFICIENT)}
    cards = compose_recommendations(scored, confs, "test")
    venues = [c.venue["name"] for c in cards]
    assert "NoData" not in venues


def test_compose_empty():
    cards = compose_recommendations([], {}, "test")
    assert cards == []


# ---------------------------------------------------------------------------
# _generate_fit_explanation
# ---------------------------------------------------------------------------

def test_fit_explanation_high_scores():
    scores = ScoreBreakdown(
        distance=0.9, budget_fit=0.8, preference_match=0.7,
    )
    text = _generate_fit_explanation(scores)
    assert isinstance(text, str)
    assert len(text) > 0


def test_fit_explanation_low_scores():
    scores = ScoreBreakdown()  # all 0.0
    text = _generate_fit_explanation(scores)
    assert text == "Может подойти"


# ---------------------------------------------------------------------------
# _build_fit_bullets
# ---------------------------------------------------------------------------

def test_fit_bullets_high():
    scores = ScoreBreakdown(
        distance=0.9, budget_fit=0.9, preference_match=0.8,
        menu_coverage=0.8, restriction_safety=1.0,
    )
    bullets = _build_fit_bullets(scores, 15)
    assert len(bullets) >= 2
    assert any("Рядом" in b for b in bullets)
    assert any("бюджет" in b.lower() for b in bullets)


# ---------------------------------------------------------------------------
# apply_diversity_filter
# ---------------------------------------------------------------------------

def test_diversity_keeps_distant():
    s1 = _make_scored(1, "A", 0.9, lat=58.596, lon=49.660)
    s2 = _make_scored(2, "B", 0.8, lat=58.600, lon=49.670)  # ~0.5 km away
    result = apply_diversity_filter([s1, s2], 0.3)
    assert len(result) == 2


def test_diversity_removes_close():
    s1 = _make_scored(1, "A", 0.9, lat=58.596, lon=49.660)
    s2 = _make_scored(2, "B", 0.8, lat=58.5961, lon=49.6601)  # ~10m away
    result = apply_diversity_filter([s1, s2], 0.3)
    assert len(result) == 1
    assert result[0].venue["name"] == "A"


# ---------------------------------------------------------------------------
# RecommendationCard structure
# ---------------------------------------------------------------------------

def test_card_has_all_fields():
    scored = [_make_scored(1, "Test", 0.9)]
    confs = {1: _make_conf(1)}
    cards = compose_recommendations(scored, confs, "test")
    assert len(cards) == 1
    card = cards[0]
    assert isinstance(card, RecommendationCard)
    assert card.venue["name"] == "Test"
    assert isinstance(card.fit_bullets, list)
    assert isinstance(card.score_breakdown, dict)
    assert card.confidence_level in ("high", "medium", "low", "insufficient")
