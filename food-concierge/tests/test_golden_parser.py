from __future__ import annotations

import pytest

import config
from bot.services.request_parser import parse_request
from tests.golden_loader import (
    expected_anchor,
    expected_budget_limit,
    expected_budget_scope,
    expected_clarify_flags,
    expected_hard_restrictions,
    expected_service_mode,
    expected_soft_restrictions,
    load_golden_cases,
)


STRICT_ANCHORS = {"office", "home", "metro", "route", "coworking"}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", load_golden_cases(), ids=lambda case: case.test_id)
async def test_golden_parser_cases(case, monkeypatch):
    monkeypatch.setattr(config, "USE_AI_PARSER", False, raising=False)

    req = await parse_request(query_text=case.query, lat=56.8, lon=60.6)

    budget_limit = expected_budget_limit(case)
    if budget_limit is not None:
        assert req.budget_limit_rub == budget_limit

    budget_scope = expected_budget_scope(case)
    if budget_scope is not None:
        assert req.budget_scope == budget_scope

    expected_mode = expected_service_mode(case)
    if case.type_id == "T08" and expected_mode and expected_mode != "mixed":
        assert (req.service_mode_required or req.service_mode_preferred or req.service_mode) == expected_mode

    anchor = expected_anchor(case)
    if case.type_id == "T09" and anchor in STRICT_ANCHORS:
        assert req.anchor_type == anchor

    expected_soft = expected_soft_restrictions(case)
    if expected_soft:
        assert expected_soft & set(req.soft_exclusions)

    expected_hard = expected_hard_restrictions(case)
    if expected_hard:
        assert expected_hard <= set(req.hard_allergens)

    clarify_flags = expected_clarify_flags(case)
    if clarify_flags and case.type_id == "T20":
        assert req.request_family == "T20" or req.clarify_flags
    elif clarify_flags:
        assert req.clarify_flags

    if case.type_id == "T20":
        assert req.request_family == "T20" or req.clarify_flags
