"""Tests for bot.services.ranking module."""
import pytest
from bot.services.ranking import (
    distance_score, budget_fit_score, context_fit_score,
    menu_coverage_score, restriction_safety_score,
    preference_match_score, reliability_score,
    service_fit_score, personal_affinity_score, popularity_score,
    estimate_eta_minutes, rank_venues, ScoredVenue, ScoreBreakdown,
    _clamp,
)


# ---------------------------------------------------------------------------
# _clamp
# ---------------------------------------------------------------------------

def test_clamp_within():
    assert _clamp(0.5) == 0.5

def test_clamp_below():
    assert _clamp(-0.3) == 0.0

def test_clamp_above():
    assert _clamp(1.5) == 1.0


# ---------------------------------------------------------------------------
# estimate_eta_minutes
# ---------------------------------------------------------------------------

def test_eta_zero():
    assert estimate_eta_minutes(0.0) == 15  # just wait time

def test_eta_walking():
    # 0.5 km at 5 km/h = 6 min + 15 wait = 21
    assert estimate_eta_minutes(0.5) == 21

def test_eta_driving():
    # 3 km at 30 km/h = 6 min + 15 wait = 21
    assert estimate_eta_minutes(3.0) == 21


# ---------------------------------------------------------------------------
# distance_score (bi-zone)
# ---------------------------------------------------------------------------

def test_distance_zero():
    assert distance_score(0.0) == 1.0

def test_distance_at_walk_boundary():
    # 1.5 km — граница пешей зоны → 0.6
    assert distance_score(1.5) == pytest.approx(0.6)

def test_distance_mid_walk():
    # 0.75 km → 1.0 - 0.75/1.5 * 0.4 = 1.0 - 0.2 = 0.8
    assert distance_score(0.75) == pytest.approx(0.8)

def test_distance_mid_drive():
    # 3.25 km → 0.6 - (3.25-1.5)/3.5 * 0.6 = 0.6 - 0.3 = 0.3
    assert distance_score(3.25) == pytest.approx(0.3)

def test_distance_max():
    # 5.0 km → 0.0
    assert distance_score(5.0) == pytest.approx(0.0, abs=1e-6)

def test_distance_over_max():
    assert distance_score(10.0) == 0.0

def test_distance_half_is_in_drive_zone():
    # 2.5 km — drive zone: 0.6 - ((2.5-1.5)/3.5)*0.6 = 0.4286
    assert distance_score(2.5) == pytest.approx(0.4286, abs=1e-3)


# ---------------------------------------------------------------------------
# budget_fit_score
# ---------------------------------------------------------------------------

def test_budget_within():
    assert budget_fit_score(500, 200, 1000) == 1.0

def test_budget_no_data():
    assert budget_fit_score(None, 200, 1000) == 0.6

def test_budget_over():
    s = budget_fit_score(2000, 0, 1000)
    assert 0 < s < 1.0

def test_budget_under():
    s = budget_fit_score(50, 200, 1000)
    assert 0 < s < 1.0


# ---------------------------------------------------------------------------
# context_fit_score
# ---------------------------------------------------------------------------

def test_context_no_flags():
    assert context_fit_score({"tags": "[]"}, None) == 1.0
    assert context_fit_score({"tags": "[]"}, {}) == 1.0

def test_context_dog_match():
    v = {"tags": '["dog_friendly", "outdoor"]'}
    assert context_fit_score(v, {"dog_friendly": True}) == 1.0

def test_context_dog_no_match():
    v = {"tags": '["quiet"]'}
    assert context_fit_score(v, {"dog_friendly": True}) == 0.0


# ---------------------------------------------------------------------------
# menu_coverage_score
# ---------------------------------------------------------------------------

def test_menu_no_dishes():
    assert menu_coverage_score([], 0) == 0.3

def test_menu_no_matches():
    assert menu_coverage_score([], 10) == 0.0

def test_menu_3_matches():
    assert menu_coverage_score([1, 2, 3], 20) == 1.0

def test_menu_1_match():
    assert menu_coverage_score([1], 20) == pytest.approx(1/3, rel=0.01)


# ---------------------------------------------------------------------------
# restriction_safety_score
# ---------------------------------------------------------------------------

def test_restriction_no_restrictions():
    assert restriction_safety_score([], []) == 1.0

def test_restriction_no_dishes():
    assert restriction_safety_score([], ["no_dairy"]) == 0.5

def test_restriction_all_safe():
    dishes = [{"allergens": []}, {"allergens": ["wheat"]}]
    assert restriction_safety_score(dishes, ["no_dairy"]) == 1.0

def test_restriction_all_bad():
    dishes = [{"allergens": ["no_dairy"]}, {"allergens": ["no_dairy"]}]
    assert restriction_safety_score(dishes, ["no_dairy"]) == 0.0


# ---------------------------------------------------------------------------
# preference_match_score
# ---------------------------------------------------------------------------

def test_pref_direct_match():
    assert preference_match_score("italian", [], ["italian"]) == 1.0

def test_pref_no_user_prefs():
    assert preference_match_score("italian", [], []) == 0.5

def test_pref_no_match():
    assert preference_match_score("mexican", [], ["italian"]) == 0.3

def test_pref_related():
    assert preference_match_score("japanese", [], ["asian"]) == 0.5


# ---------------------------------------------------------------------------
# reliability_score
# ---------------------------------------------------------------------------

def test_reliability_full():
    v = {
        "dishes_json": '[{"name":"a"}]',
        "avg_check": 500,
        "rating_2gis": 4.5,
        "phone": "+7999",
    }
    assert reliability_score(v) == 1.0

def test_reliability_empty():
    v = {}
    assert reliability_score(v) == 0.0


# ---------------------------------------------------------------------------
# service_fit_score
# ---------------------------------------------------------------------------

def test_service_no_budget():
    assert service_fit_score(5.0, None) == 1.0

def test_service_within():
    # 0.5km -> ~21 min ETA, budget 30 -> 1.0
    assert service_fit_score(0.5, 30) == 1.0

def test_service_over():
    # 10km -> ~35 min ETA, budget 15 -> < 1.0
    s = service_fit_score(10.0, 15)
    assert 0 < s < 1.0


# ---------------------------------------------------------------------------
# personal_affinity_score
# ---------------------------------------------------------------------------

def test_affinity_none():
    assert personal_affinity_score(None) == 0.5

def test_affinity_no_visits():
    assert personal_affinity_score({"visit_count": 0}) == 0.5

def test_affinity_positive():
    a = {"visit_count": 3, "positive_feedback_count": 5, "negative_feedback_count": 0}
    s = personal_affinity_score(a)
    assert s > 0.9

def test_affinity_negative():
    a = {"visit_count": 3, "positive_feedback_count": 0, "negative_feedback_count": 5}
    s = personal_affinity_score(a)
    assert s < 0.2


# ---------------------------------------------------------------------------
# rank_venues (integration)
# ---------------------------------------------------------------------------

def _make_venue(id, name, lat, lon, cuisine="italian", avg_check=500, dishes=None, tags=None):
    import json
    return {
        "id": id, "name": name, "lat": lat, "lon": lon,
        "cuisine": cuisine, "avg_check": avg_check,
        "phone": "+7999", "maps_url": "http://maps.test",
        "dishes_json": json.dumps(dishes or []),
        "tags": json.dumps(tags or []),
        "rating_2gis": 4.5, "rating_yandex": None,
        "review_snippet": "good", "is_active": 1,
    }


def _make_user(cuisines=None, restrictions=None, budget_max=2000):
    import json
    return {
        "id": 1,
        "preferred_cuisines": json.dumps(cuisines or []),
        "restrictions": json.dumps(restrictions or []),
        "budget_min": 0, "budget_max": budget_max,
    }


def test_rank_venues_sorts_by_score():
    venues = [
        _make_venue(1, "Far Place", 58.6, 49.7),    # far
        _make_venue(2, "Close Place", 58.5965, 49.660),  # close
    ]
    user = _make_user(cuisines=["italian"])
    result = rank_venues(venues, 58.5960, 49.660, user, "пицца")
    assert len(result) == 2
    assert isinstance(result[0], ScoredVenue)
    # Closer venue should score higher on distance
    assert result[0].distance_km < result[1].distance_km or result[0].total_score >= result[1].total_score


def test_rank_venues_allergen_rejection():
    dishes = [{"name": "Салат", "allergens": ["no_dairy", "no_gluten"], "price": 300}]
    venues = [_make_venue(1, "Test", 58.596, 49.660, dishes=dishes)]
    user = _make_user(restrictions=["no_dairy"])
    result = rank_venues(venues, 58.596, 49.660, user, "салат")
    assert result[0].rejection_reason == "allergen_risk"


def test_rank_venues_empty():
    result = rank_venues([], 58.596, 49.660, _make_user(), "пицца")
    assert result == []


# ---------------------------------------------------------------------------
# popularity_score
# ---------------------------------------------------------------------------

def test_popularity_no_ratings():
    venue = {}
    assert popularity_score(venue) == pytest.approx(0.5)


def test_popularity_high_rating():
    venue = {"rating_2gis": 4.8}
    # 0.5 + (4.8 - 3.0) / 2.0 = 0.5 + 0.9 = 1.4 → clamped to 1.0
    assert popularity_score(venue) == pytest.approx(1.0)


def test_popularity_low_rating():
    venue = {"rating_2gis": 2.0}
    # (2.0 - 3.0) / 2.0 = -0.5 → base negative, result clamped to 0.1 minimum
    assert popularity_score(venue) == pytest.approx(0.1)


def test_popularity_average_rating():
    venue = {"rating_yandex": 3.0}
    # (3.0 - 3.0) / 2.0 = 0.0 → 0.5 + 0.0 = 0.5
    assert popularity_score(venue) == pytest.approx(0.5)


def test_popularity_takes_max_of_two():
    venue = {"rating_2gis": 3.5, "rating_yandex": 4.5}
    # takes max=4.5 → 0.5 + (4.5-3.0)/2.0 = 0.5 + 0.75 = 1.0 clamped
    assert popularity_score(venue) == pytest.approx(1.0)


def test_popularity_review_count_bonus():
    venue = {"rating_2gis": 4.0, "_review_count": 50}
    # base = 0.5 + (4.0-3.0)/2.0 = 0.5 + 0.5 = 1.0
    # review_bonus = min(50/100, 0.2) = 0.2
    # result = clamp(1.0 + 0.2) = 1.0
    assert popularity_score(venue) == pytest.approx(1.0)


def test_popularity_mid_rating_with_reviews():
    venue = {"rating_2gis": 3.5, "_review_count": 20}
    # base_rating = (3.5-3.0)/2.0 = 0.25
    # review_bonus = min(20/100, 0.2) = 0.2
    # result = clamp(0.5 + 0.25 + 0.2) = 0.95
    assert popularity_score(venue) == pytest.approx(0.95)


def test_popularity_review_bonus_caps_at_02():
    # 500 reviews → min(500/100, 0.2) = 0.2 (not 5.0)
    venue = {"rating_2gis": 3.5, "_review_count": 500}
    # 0.5 + (3.5-3.0)/2.0 + 0.2 = 0.5 + 0.25 + 0.2 = 0.95
    assert popularity_score(venue) == pytest.approx(0.95)


# ---------------------------------------------------------------------------
# diversify_results
# ---------------------------------------------------------------------------
from bot.services.ranking import diversify_results, _get_cuisine_key


def _make_sv(cuisine: str, score: float, venue_id: int = 1) -> ScoredVenue:
    return ScoredVenue(
        venue={"id": venue_id, "cuisine": cuisine, "name": f"venue_{venue_id}"},
        total_score=score,
    )


def test_diversify_no_change_when_diverse():
    results = [
        _make_sv("italian", 0.9, 1),
        _make_sv("japanese", 0.8, 2),
        _make_sv("georgian", 0.7, 3),
        _make_sv("russian", 0.6, 4),
    ]
    out = diversify_results(results, top_n=6, max_same_cuisine=3)
    assert [sv.venue["id"] for sv in out] == [1, 2, 3, 4]


def test_diversify_breaks_up_4_same_cuisine():
    results = [
        _make_sv("italian", 0.9, 1),
        _make_sv("italian", 0.85, 2),
        _make_sv("italian", 0.80, 3),
        _make_sv("italian", 0.75, 4),  # 4-я итальянская → должна быть заменена в топ-6
        _make_sv("japanese", 0.60, 5),
    ]
    out = diversify_results(results, top_n=6, max_same_cuisine=3)
    # В первых 4 позициях не более 3 итальянских
    top4_cuisines = [sv.venue["cuisine"] for sv in out[:4]]
    assert top4_cuisines.count("italian") <= 3
    assert "japanese" in top4_cuisines


def test_diversify_preserves_rejected_at_end():
    sv_ok = _make_sv("italian", 0.9, 1)
    sv_rejected = _make_sv("italian", 0.3, 2)
    sv_rejected.rejection_reason = "allergen_risk"
    results = [sv_ok, sv_rejected]
    out = diversify_results(results, top_n=6, max_same_cuisine=3)
    # rejected всегда в конце
    assert out[-1].rejection_reason == "allergen_risk"


def test_diversify_returns_all_venues():
    results = [_make_sv("italian", 1.0 - i * 0.1, i + 1) for i in range(8)]
    out = diversify_results(results, top_n=6, max_same_cuisine=3)
    assert len(out) == 8  # все заведения возвращаются, не обрезаются


def test_diversify_fill_phase_respects_max_same_cuisine():
    # Scenario: 3 italian high-score + 1 japanese + 2 chinese + 2 more italian (lower scores)
    # Phase 1 should fill first 6 slots:
    #   - 3 italian (0.9, 0.85, 0.80) → final
    #   - 1 japanese (0.75) → final
    #   - 2 chinese (0.70, 0.65) → final
    #   Total: 6 venues (full top_n)
    # Deferred: 2 italian (0.60, 0.55) at positions 7, 8
    # Phase 2 fill: Not needed, already have top_n=6
    # Expectation: top 6 should NOT have 4th+ italian; should have other cuisines prioritized
    results = [
        _make_sv("italian", 0.9, 1),
        _make_sv("italian", 0.85, 2),
        _make_sv("italian", 0.80, 3),
        _make_sv("japanese", 0.75, 4),
        _make_sv("chinese", 0.70, 5),
        _make_sv("chinese", 0.65, 6),
        _make_sv("italian", 0.60, 7),    # 4th italian → deferred
        _make_sv("italian", 0.55, 8),    # 5th italian → deferred
    ]
    out = diversify_results(results, top_n=6, max_same_cuisine=3)
    top6_cuisines = [sv.venue["cuisine"] for sv in out[:6]]
    # Should have exactly 3 italian, not 4+
    assert top6_cuisines.count("italian") == 3, f"Expected 3 italian in top 6, got {top6_cuisines} (count={top6_cuisines.count('italian')})"
    # Should have other cuisines in the top 6
    assert "japanese" in top6_cuisines
    assert "chinese" in top6_cuisines


def test_get_cuisine_key_plain_string():
    venue = {"cuisine": "italian"}
    assert _get_cuisine_key(venue) == "italian"


def test_get_cuisine_key_json_array():
    venue = {"cuisine": '["italian", "mediterranean"]'}
    assert _get_cuisine_key(venue) == "italian"  # берёт первый элемент


def test_get_cuisine_key_empty():
    venue = {}
    assert _get_cuisine_key(venue) == "unknown"


# ---------------------------------------------------------------------------
# dish_matcher: alias hyphen exclusion
# ---------------------------------------------------------------------------

def test_score_dish_hyphen_suffix_not_matched():
    """'шаурма по-бургерски' must NOT score as exact burger match."""
    from bot.services.dish_matcher import score_dish_for_request
    dish = {"name": "Шаурма по-бургерски карпаччо", "price": 280}
    # With exact_dish=burger and NO keyword hit in name/text the score must be < 0
    score = score_dish_for_request(dish, [], exact_dish="burger")
    assert score < 0, f"Expected negative score, got {score}"


def test_score_dish_real_burger_matched():
    """'Двойной бургер' must score high as exact burger match."""
    from bot.services.dish_matcher import score_dish_for_request
    dish = {"name": "Двойной бургер", "price": 350}
    score = score_dish_for_request(dish, [], exact_dish="burger")
    assert score >= 5.0, f"Expected score >= 5.0, got {score}"


def test_score_dish_compound_burger_matched():
    """'Чикенбургер' (compound, no hyphen) must still match burger alias."""
    from bot.services.dish_matcher import score_dish_for_request
    dish = {"name": "Острый Чикенбургер", "price": 215}
    score = score_dish_for_request(dish, [], exact_dish="burger")
    assert score >= 5.0, f"Expected score >= 5.0, got {score}"
