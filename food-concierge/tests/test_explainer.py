# food-concierge/tests/test_explainer.py
import pytest
from bot.services.explainer import build_explanation, Explanation, _assert_no_forbidden
from bot.services.confidence import ConfidenceLevel, RiskType, VenueConfidence, RiskFlag
from bot.services.ranking import ScoreBreakdown


def _make_confidence(level=ConfidenceLevel.HIGH, risks=None):
    return VenueConfidence(
        venue_id=1, venue_name="Test",
        level=level, score=0.8, risks=risks or [],
    )


def _make_scores(**kwargs):
    defaults = dict(
        distance=0.9, budget_fit=0.8, context_fit=0.7,
        menu_coverage=0.7, restriction_safety=0.9,
        preference_match=0.8, reliability=0.8,
        service_fit=0.7, personal_affinity=0.3,
    )
    defaults.update(kwargs)
    return ScoreBreakdown(**defaults)


def test_explanation_returns_dataclass():
    venue = {"id": 1, "name": "Test", "avg_check": 800, "rating_2gis": 4.5}
    result = build_explanation(
        venue=venue, scores=_make_scores(),
        confidence=_make_confidence(), eta_minutes=10, relationship_type="new",
    )
    assert isinstance(result, Explanation)
    assert result.short
    assert 2 <= len(result.bullets) <= 4


def test_forbidden_phrases_raise():
    with pytest.raises(ValueError, match="forbidden"):
        _assert_no_forbidden("идеально подходит для вас")


def test_no_forbidden_in_generated_explanations():
    venue = {"id": 1, "name": "Test", "avg_check": 800, "rating_2gis": 4.5}
    result = build_explanation(
        venue=venue, scores=_make_scores(),
        confidence=_make_confidence(), eta_minutes=10, relationship_type="familiar",
    )
    forbidden = ["идеально подходит", "точно безопасно", "лучшее место", "вам точно понравится"]
    full_text = " ".join([result.short] + result.bullets + [result.risk_note or ""])
    for phrase in forbidden:
        assert phrase not in full_text.lower(), f"Found forbidden: {phrase}"


def test_risk_note_allergen_uncertain():
    risks = [RiskFlag(RiskType.ALLERGEN_UNCERTAIN, "warning", "соусы неизвестны")]
    confidence = _make_confidence(level=ConfidenceLevel.MEDIUM, risks=risks)
    venue = {"id": 1, "name": "Test", "avg_check": 800}
    result = build_explanation(
        venue=venue, scores=_make_scores(), confidence=confidence,
        eta_minutes=15, relationship_type="new",
    )
    assert result.risk_note is not None
    assert "уточнить" in result.risk_note.lower() or "соус" in result.risk_note.lower()


def test_confidence_phrase_high():
    result = build_explanation(
        venue={"id": 1, "name": "Test", "avg_check": 800},
        scores=_make_scores(), confidence=_make_confidence(level=ConfidenceLevel.HIGH),
        eta_minutes=5, relationship_type="familiar",
    )
    assert "уверен" in result.confidence_phrase.lower()


def test_bullets_contain_eta_when_close():
    venue = {"id": 1, "name": "Test", "avg_check": 800}
    result = build_explanation(
        venue=venue, scores=_make_scores(distance=0.95),
        confidence=_make_confidence(), eta_minutes=7, relationship_type="new",
    )
    assert "7" in " ".join(result.bullets) or "мин" in " ".join(result.bullets)


def test_familiar_short_explanation():
    venue = {"id": 1, "name": "Test", "avg_check": 800}
    result = build_explanation(
        venue=venue, scores=_make_scores(personal_affinity=0.9),
        confidence=_make_confidence(), eta_minutes=10, relationship_type="familiar",
    )
    assert "бывали" in result.short.lower() or "место" in result.short.lower()
