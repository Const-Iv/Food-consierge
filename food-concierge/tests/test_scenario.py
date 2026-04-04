from bot.services.scenario import detect_scenario, get_scenario_weights, SCENARIOS


def test_detect_quick_lunch_by_keyword():
    name, config = detect_scenario("хочу быстрый обед")
    assert name == "quick_lunch"


def test_detect_dinner_by_keyword():
    name, config = detect_scenario("куда пойти на ужин")
    assert name == "dinner"


def test_detect_meeting_by_keyword():
    name, config = detect_scenario("ресторан для деловой встречи", current_hour=10)
    assert name == "meeting"


def test_detect_family_by_keyword():
    name, config = detect_scenario("куда сходить с детьми")
    assert name == "family"


def test_detect_budget_by_keyword():
    name, config = detect_scenario("что-нибудь недорогое")
    assert name == "budget"


def test_detect_lunch_by_time():
    name, config = detect_scenario("хочу поесть", current_hour=13)
    assert name == "quick_lunch"


def test_detect_dinner_by_time():
    name, config = detect_scenario("хочу поесть", current_hour=19)
    assert name == "dinner"


def test_detect_none_generic_morning():
    name, config = detect_scenario("хочу поесть", current_hour=8)
    assert name is None


def test_keyword_priority_over_time():
    # Query says "ужин" but it's lunch time — keyword wins
    name, config = detect_scenario("хочу ужин", current_hour=13)
    assert name == "dinner"


def test_get_scenario_weights_returns_weights():
    weights, label = get_scenario_weights("быстрый обед")
    assert weights is not None
    assert label == "Быстрый обед"
    assert abs(sum(weights.values()) - 1.0) < 0.01


def test_get_scenario_weights_default():
    weights, label = get_scenario_weights("хочу поесть", current_hour=8)
    assert weights is None
    assert label is None


def test_all_scenarios_weights_sum_to_one():
    from bot.services.scenario import SPECIFIC_DISH_CONFIG
    for name, config in SCENARIOS.items():
        total = sum(config["weights"].values())
        assert abs(total - 1.0) < 0.01, f"{name} weights sum to {total}"
    # Also check specific_dish config
    total = sum(SPECIFIC_DISH_CONFIG["weights"].values())
    assert abs(total - 1.0) < 0.01, f"specific_dish weights sum to {total}"


def test_specific_dish_detection():
    """Short concrete queries like dish names should trigger specific_dish scenario."""
    name, config = detect_scenario("манго шейк", current_hour=14)
    assert name == "specific_dish"
    assert config["weights"]["menu_coverage"] >= 0.30


def test_specific_dish_not_triggered_for_intent():
    """Intent queries like 'хочу поесть' should NOT trigger specific_dish."""
    name, _ = detect_scenario("хочу поесть", current_hour=8)
    assert name != "specific_dish"


def test_budget_scenario_emphasizes_budget():
    weights, _ = get_scenario_weights("что-нибудь подешевле")
    assert weights["budget_fit"] >= 0.25


def test_meeting_scenario_emphasizes_reliability():
    weights, _ = get_scenario_weights("ресторан для переговоров")
    assert weights["reliability"] >= 0.15
