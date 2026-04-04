from __future__ import annotations

import json

import pytest

import config
from bot.services.decision_engine import _supports_service_mode, run_decision_engine
from bot.services.dietary import dish_conflicts_with_restriction
from tests.golden_loader import (
    expected_budget_limit,
    expected_clarify_flags,
    expected_familiarity,
    expected_service_mode,
    load_golden_cases,
)
from tests.synthetic_catalog import (
    CURRENT,
    build_synthetic_affinities,
    build_synthetic_catalog,
    build_synthetic_user,
)


BLOCKING_ENGINE_CLARIFIERS = {"which_allergy", "which_hard", "format_priority", "which_dish"}


@pytest.fixture(scope="module")
def engine_context():
    return {
        "venues": build_synthetic_catalog(),
        "user": build_synthetic_user(),
        "affinities": build_synthetic_affinities(),
    }


def _should_clarify(case) -> bool:
    if case.type_id == "T20":
        return True
    flags = {token.split(":", 1)[-1] for token in expected_clarify_flags(case)}
    return bool(flags & BLOCKING_ENGINE_CLARIFIERS)


def _venue_dishes(venue: dict) -> dict[str, dict]:
    return {dish["name"]: dish for dish in json.loads(venue.get("dishes_json") or "[]")}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", load_golden_cases(), ids=lambda case: case.test_id)
async def test_golden_engine_cases(case, monkeypatch, engine_context):
    monkeypatch.setattr(config, "USE_AI_PARSER", False, raising=False)

    outcome = await run_decision_engine(
        query=case.query,
        lat=CURRENT[0],
        lon=CURRENT[1],
        user=engine_context["user"],
        venues=engine_context["venues"],
        affinities=engine_context["affinities"],
    )

    assert outcome.status in {"full", "partial", "clarify_required"}
    assert outcome.response_text

    if _should_clarify(case):
        assert outcome.status == "clarify_required"
        assert not outcome.cards
        return

    assert outcome.status in {"full", "partial"}
    assert outcome.cards
    assert len(outcome.cards) == len(outcome.decision_cards)

    if outcome.status == "full":
        assert len(outcome.cards) >= 3
    else:
        assert 1 <= len(outcome.cards) <= 2

    budget_limit = expected_budget_limit(case)
    expected_mode = expected_service_mode(case)
    expected_fam = expected_familiarity(case)

    if expected_fam == "prefer_new":
        assert any(card.relationship_type == "new" for card in outcome.cards)
    if expected_fam == "prefer_familiar":
        assert any(card.relationship_type == "familiar" for card in outcome.cards)

    if case.type_id == "T15" and case.test_id != "T15-025":
        assert any(card.exact_match for card in outcome.decision_cards)

    for card in outcome.cards:
        assert len(card.menu_options) == 2
        signatures: set[tuple[str, ...]] = set()
        venue_dishes = _venue_dishes(card.venue)

        for option in card.menu_options:
            assert option["items"]
            signatures.add(tuple(item["name"] for item in option["items"]))

            if budget_limit is not None:
                assert option["total_price"] <= budget_limit

            if expected_mode and expected_mode != "mixed":
                assert _supports_service_mode(card.venue, expected_mode)

            for item in option["items"]:
                source_dish = venue_dishes.get(item["name"])
                assert source_dish is not None
                for restriction in outcome.normalized_request.hard_restrictions:
                    assert not dish_conflicts_with_restriction(source_dish, restriction)

        assert len(signatures) == 2
