"""Tests for bot/services/affinity.py — pure scoring formula."""

import pytest

from bot.services.affinity import calculate_affinity_score


def test_new_user_score():
    score = calculate_affinity_score(visit_count=0, positive=0, negative=0, days_since_visit=None)
    assert score == 0.0


def test_frequent_visitor_high_score():
    score = calculate_affinity_score(visit_count=5, positive=3, negative=0, days_since_visit=2)
    assert score > 0.7


def test_negative_feedback_lowers_score():
    pos = calculate_affinity_score(visit_count=2, positive=2, negative=0, days_since_visit=5)
    neg = calculate_affinity_score(visit_count=2, positive=0, negative=2, days_since_visit=5)
    assert pos > neg


def test_recency_decay():
    recent = calculate_affinity_score(visit_count=3, positive=2, negative=0, days_since_visit=1)
    old = calculate_affinity_score(visit_count=3, positive=2, negative=0, days_since_visit=50)
    assert recent > old


def test_score_clamped():
    score = calculate_affinity_score(visit_count=100, positive=100, negative=0, days_since_visit=0)
    assert 0.0 <= score <= 1.0


# ── Additional edge-case tests ───────────────────────────────────


def test_score_minimum_clamped():
    """Pure negatives should never go below 0.0."""
    score = calculate_affinity_score(visit_count=0, positive=0, negative=100, days_since_visit=None)
    assert score >= 0.0


def test_zero_days_full_recency():
    """Visiting today gives recency_factor = 1.0."""
    score = calculate_affinity_score(visit_count=5, positive=5, negative=0, days_since_visit=0)
    # visit_factor=1.0, feedback_factor=1.0, recency_factor=1.0 → score=1.0
    assert score == 1.0


def test_60_days_zero_recency():
    """At 60 days recency_factor hits exactly 0.0."""
    score_60 = calculate_affinity_score(visit_count=5, positive=5, negative=0, days_since_visit=60)
    score_0 = calculate_affinity_score(visit_count=5, positive=5, negative=0, days_since_visit=0)
    assert score_60 < score_0


def test_output_rounded_to_4_decimals():
    score = calculate_affinity_score(visit_count=3, positive=1, negative=1, days_since_visit=10)
    assert score == round(score, 4)


def test_equal_positive_negative_neutral_feedback():
    """Equal positive/negative feedback → feedback_factor = 0."""
    score = calculate_affinity_score(visit_count=2, positive=2, negative=2, days_since_visit=10)
    score_no_feedback = calculate_affinity_score(visit_count=2, positive=0, negative=0, days_since_visit=10)
    # feedback_factor is 0 in both cases → scores should be equal
    assert score == score_no_feedback
