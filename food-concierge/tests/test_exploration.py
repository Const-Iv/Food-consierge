import pytest
from bot.services.ranking import (
    exploration_score,
    _cuisine_similarity,
    _price_similarity,
    _data_confidence,
    _menu_coverage_ratio,
    _novelty_value,
    EXPLORATION_WEIGHTS,
)


class TestCuisineSimilarity:
    def test_direct_match(self):
        score = _cuisine_similarity("italian", [], ["italian"])
        assert score == 1.0

    def test_no_user_prefs(self):
        score = _cuisine_similarity("italian", [], [])
        assert score == 0.7  # neutral-positive

    def test_no_match(self):
        score = _cuisine_similarity("indian", [], ["italian"])
        assert score == 0.3


class TestPriceSimilarity:
    def test_exact_match(self):
        assert _price_similarity(500, 500) == 1.0

    def test_double_price(self):
        score = _price_similarity(1000, 500)
        assert score == 0.5

    def test_half_price(self):
        score = _price_similarity(250, 500)
        assert score == 0.5

    def test_no_venue_price(self):
        assert _price_similarity(None, 500) == 0.5

    def test_no_user_price(self):
        assert _price_similarity(500, None) == 0.5


class TestDataConfidence:
    def test_full_data(self):
        venue = {
            "dishes_json": '[{"name":"Soup"}]',
            "avg_check": 500,
            "rating_2gis": 4.5,
            "phone": "+7-900-000-0000",
        }
        assert _data_confidence(venue) == 1.0

    def test_empty_venue(self):
        venue = {}
        assert _data_confidence(venue) == 0.0

    def test_partial_data(self):
        venue = {"phone": "+7-900-000-0000", "avg_check": 500}
        assert _data_confidence(venue) == 0.5


class TestMenuCoverageRatio:
    def test_no_dishes(self):
        assert _menu_coverage_ratio(0, 0) == 0.2

    def test_full_coverage(self):
        assert _menu_coverage_ratio(5, 20) == 1.0

    def test_partial_coverage(self):
        assert _menu_coverage_ratio(2, 20) == pytest.approx(0.4)

    def test_over_threshold(self):
        assert _menu_coverage_ratio(10, 20) == 1.0


class TestNoveltyValue:
    def test_never_visited(self):
        assert _novelty_value(0) == 1.0

    def test_visited_once(self):
        score = _novelty_value(1)
        assert 0.5 < score < 1.0

    def test_visited_many(self):
        score = _novelty_value(10)
        assert score < 0.2


class TestExplorationScore:
    def test_perfect_new_venue(self):
        """A venue matching user prefs, good data, matching dishes, never visited."""
        venue = {
            "cuisine": "italian",
            "avg_check": 500,
            "dishes_json": '[{"name":"Pasta"}]',
            "rating_2gis": 4.5,
            "phone": "+7-900-000-0000",
        }
        score = exploration_score(
            venue=venue,
            user_cuisines=["italian"],
            user_avg_check=500,
            venue_tags=[],
            matched_dishes_count=5,
            total_dishes=20,
            visit_count=0,
        )
        # Should be high: cuisine=1.0, price=1.0, confidence=1.0, coverage=1.0, novelty=1.0
        assert score == 1.0

    def test_unknown_venue(self):
        """Minimal data venue, no match."""
        venue = {}
        score = exploration_score(
            venue=venue,
            user_cuisines=["italian"],
            user_avg_check=500,
            venue_tags=[],
            matched_dishes_count=0,
            total_dishes=0,
            visit_count=0,
        )
        # Low: no cuisine match, no data, no dishes, but novelty=1.0
        assert 0.1 < score < 0.5

    def test_weights_sum_to_one(self):
        total = sum(EXPLORATION_WEIGHTS.values())
        assert total == pytest.approx(1.0)

    def test_score_bounded(self):
        """Score should always be between 0 and 1."""
        venue = {
            "cuisine": "italian",
            "avg_check": 500,
            "dishes_json": '[{"name":"Pasta"}]',
            "rating_2gis": 4.5,
            "phone": "+7-900-000-0000",
        }
        for visit_count in [0, 1, 5, 100]:
            score = exploration_score(
                venue=venue,
                user_cuisines=["japanese"],
                user_avg_check=100,
                venue_tags=[],
                matched_dishes_count=0,
                total_dishes=10,
                visit_count=visit_count,
            )
            assert 0.0 <= score <= 1.0

    def test_visited_venue_lower_score(self):
        """Visited venue should have lower exploration score than new one."""
        venue = {
            "cuisine": "italian",
            "avg_check": 500,
            "dishes_json": '[{"name":"Pasta"}]',
            "rating_2gis": 4.5,
            "phone": "+7-900-000-0000",
        }
        kwargs = dict(
            venue=venue,
            user_cuisines=["italian"],
            user_avg_check=500,
            venue_tags=[],
            matched_dishes_count=3,
            total_dishes=20,
        )
        new_score = exploration_score(**kwargs, visit_count=0)
        visited_score = exploration_score(**kwargs, visit_count=5)
        assert new_score > visited_score
