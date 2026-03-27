"""Launch readiness checker — formal go/no-go criteria for the pilot."""

import aiosqlite
from bot.db.database import get_db_path

LAUNCH_CRITERIA = {
    "catalog": {
        "min_venues": 300,
        "menu_coverage_pct": 70,        # % venues with active menu
        "cta_coverage_pct": 85,         # % top venues with valid CTA
        "phone_coverage_pct": 90,       # % top venues with phone
    },
    "recommendations": {
        "three_cards_pct": 80,          # % requests producing 3 cards
        "two_cards_pct": 90,            # % producing at least 2
        "low_confidence_pct": 15,       # max % low confidence exposure
    },
    "ux": {
        "onboarding_completion_pct": 40,
        "first_result_pct": 90,
        "acceptance_pct": 20,
    },
    "risk": {
        "broken_cta_pct": 1,           # max %
        "safety_complaints": 0,        # near-zero tolerance
    },
}


async def check_readiness() -> dict:
    """Returns {category: {criterion: {value, target, passed}}}."""
    result = {}
    async with aiosqlite.connect(get_db_path()) as db:
        result["catalog"] = await _check_catalog(db)
        result["recommendations"] = await _check_recommendations(db)
        result["ux"] = await _check_ux(db)
        result["risk"] = await _check_risk(db)
    return result


async def _check_catalog(db) -> dict:
    criteria = LAUNCH_CRITERIA["catalog"]
    checks = {}

    # min_venues
    async with db.execute("SELECT COUNT(*) FROM venues WHERE is_active = 1") as cur:
        total_venues = (await cur.fetchone())[0]
    checks["min_venues"] = {
        "value": total_venues,
        "target": criteria["min_venues"],
        "passed": total_venues >= criteria["min_venues"],
    }

    # menu_coverage_pct
    if total_venues > 0:
        async with db.execute(
            "SELECT COUNT(*) FROM venues WHERE is_active = 1 "
            "AND dishes_json IS NOT NULL AND dishes_json != '[]'"
        ) as cur:
            with_menu = (await cur.fetchone())[0]
        menu_pct = round(with_menu / total_venues * 100, 1)
    else:
        menu_pct = 0.0
    checks["menu_coverage_pct"] = {
        "value": menu_pct,
        "target": criteria["menu_coverage_pct"],
        "passed": menu_pct >= criteria["menu_coverage_pct"],
    }

    # cta_coverage_pct (phone or maps_url or yandex_maps_url)
    if total_venues > 0:
        async with db.execute(
            "SELECT COUNT(*) FROM venues WHERE is_active = 1 "
            "AND (phone IS NOT NULL AND phone != '' "
            "OR maps_url IS NOT NULL AND maps_url != '' "
            "OR yandex_maps_url IS NOT NULL AND yandex_maps_url != '')"
        ) as cur:
            with_cta = (await cur.fetchone())[0]
        cta_pct = round(with_cta / total_venues * 100, 1)
    else:
        cta_pct = 0.0
    checks["cta_coverage_pct"] = {
        "value": cta_pct,
        "target": criteria["cta_coverage_pct"],
        "passed": cta_pct >= criteria["cta_coverage_pct"],
    }

    # phone_coverage_pct
    if total_venues > 0:
        async with db.execute(
            "SELECT COUNT(*) FROM venues WHERE is_active = 1 AND phone IS NOT NULL AND phone != ''"
        ) as cur:
            with_phone = (await cur.fetchone())[0]
        phone_pct = round(with_phone / total_venues * 100, 1)
    else:
        phone_pct = 0.0
    checks["phone_coverage_pct"] = {
        "value": phone_pct,
        "target": criteria["phone_coverage_pct"],
        "passed": phone_pct >= criteria["phone_coverage_pct"],
    }

    return checks


async def _check_recommendations(db) -> dict:
    criteria = LAUNCH_CRITERIA["recommendations"]
    checks = {}

    # Count requests with 3 cards, 2+ cards
    async with db.execute(
        "SELECT COUNT(*) FROM recommendation_responses"
    ) as cur:
        total_responses = (await cur.fetchone())[0]

    if total_responses > 0:
        # Count responses with 3 cards (cards_json is a JSON array)
        async with db.execute(
            "SELECT cards_json FROM recommendation_responses WHERE cards_json IS NOT NULL"
        ) as cur:
            rows = await cur.fetchall()

        import json
        three_card_count = 0
        two_card_count = 0
        for row in rows:
            try:
                cards = json.loads(row[0])
                if isinstance(cards, list):
                    if len(cards) >= 3:
                        three_card_count += 1
                    if len(cards) >= 2:
                        two_card_count += 1
            except (json.JSONDecodeError, TypeError):
                pass

        three_pct = round(three_card_count / total_responses * 100, 1)
        two_pct = round(two_card_count / total_responses * 100, 1)
    else:
        three_pct = 0.0
        two_pct = 0.0

    checks["three_cards_pct"] = {
        "value": three_pct,
        "target": criteria["three_cards_pct"],
        "passed": three_pct >= criteria["three_cards_pct"],
    }
    checks["two_cards_pct"] = {
        "value": two_pct,
        "target": criteria["two_cards_pct"],
        "passed": two_pct >= criteria["two_cards_pct"],
    }

    # low_confidence_pct
    async with db.execute(
        "SELECT COUNT(*) FROM events WHERE event_name = 'recommendation_shown'"
    ) as cur:
        total_shown = (await cur.fetchone())[0]
    if total_shown > 0:
        async with db.execute(
            "SELECT COUNT(*) FROM events "
            "WHERE event_name = 'recommendation_shown' AND payload LIKE '%low_confidence%'"
        ) as cur:
            low_conf = (await cur.fetchone())[0]
        low_conf_pct = round(low_conf / total_shown * 100, 1)
    else:
        low_conf_pct = 0.0
    checks["low_confidence_pct"] = {
        "value": low_conf_pct,
        "target": criteria["low_confidence_pct"],
        "passed": low_conf_pct <= criteria["low_confidence_pct"],
    }

    return checks


async def _check_ux(db) -> dict:
    criteria = LAUNCH_CRITERIA["ux"]
    checks = {}

    # onboarding_completion_pct
    async with db.execute("SELECT COUNT(*) FROM users") as cur:
        total_users = (await cur.fetchone())[0]
    if total_users > 0:
        async with db.execute("SELECT COUNT(*) FROM users WHERE onboarding_done = 1") as cur:
            onboarded = (await cur.fetchone())[0]
        onboarding_pct = round(onboarded / total_users * 100, 1)
    else:
        onboarding_pct = 0.0
    checks["onboarding_completion_pct"] = {
        "value": onboarding_pct,
        "target": criteria["onboarding_completion_pct"],
        "passed": onboarding_pct >= criteria["onboarding_completion_pct"],
    }

    # first_result_pct: requests that produced at least 1 response / total requests
    async with db.execute("SELECT COUNT(*) FROM recommendation_requests") as cur:
        total_requests = (await cur.fetchone())[0]
    if total_requests > 0:
        async with db.execute(
            "SELECT COUNT(DISTINCT rr.id) FROM recommendation_requests rr "
            "JOIN recommendation_responses resp ON resp.request_id = rr.id"
        ) as cur:
            with_response = (await cur.fetchone())[0]
        first_result_pct = round(with_response / total_requests * 100, 1)
    else:
        first_result_pct = 0.0
    checks["first_result_pct"] = {
        "value": first_result_pct,
        "target": criteria["first_result_pct"],
        "passed": first_result_pct >= criteria["first_result_pct"],
    }

    # acceptance_pct: CTA clicks / total sessions
    async with db.execute(
        "SELECT COUNT(*) FROM events "
        "WHERE event_name IN ('recommendation_shown', 'degraded_response', 'empty_response')"
    ) as cur:
        total_sessions = (await cur.fetchone())[0]
    if total_sessions > 0:
        async with db.execute(
            "SELECT COUNT(*) FROM events WHERE event_name = 'cta_clicked'"
        ) as cur:
            cta_clicks = (await cur.fetchone())[0]
        acceptance_pct = round(cta_clicks / total_sessions * 100, 1)
    else:
        acceptance_pct = 0.0
    checks["acceptance_pct"] = {
        "value": acceptance_pct,
        "target": criteria["acceptance_pct"],
        "passed": acceptance_pct >= criteria["acceptance_pct"],
    }

    return checks


async def _check_risk(db) -> dict:
    criteria = LAUNCH_CRITERIA["risk"]
    checks = {}

    # broken_cta_pct
    async with db.execute("SELECT COUNT(*) FROM venues WHERE is_active = 1") as cur:
        total_venues = (await cur.fetchone())[0]
    if total_venues > 0:
        async with db.execute(
            "SELECT COUNT(*) FROM venues WHERE is_active = 1 "
            "AND (phone IS NULL OR phone = '') "
            "AND (maps_url IS NULL OR maps_url = '') "
            "AND (yandex_maps_url IS NULL OR yandex_maps_url = '')"
        ) as cur:
            broken = (await cur.fetchone())[0]
        broken_pct = round(broken / total_venues * 100, 1)
    else:
        broken_pct = 0.0
    checks["broken_cta_pct"] = {
        "value": broken_pct,
        "target": criteria["broken_cta_pct"],
        "passed": broken_pct <= criteria["broken_cta_pct"],
    }

    # safety_complaints (absolute count, near-zero)
    async with db.execute(
        "SELECT COUNT(*) FROM feedback_events WHERE feedback_type = 'safety'"
    ) as cur:
        safety_count = (await cur.fetchone())[0]
    checks["safety_complaints"] = {
        "value": safety_count,
        "target": criteria["safety_complaints"],
        "passed": safety_count <= criteria["safety_complaints"],
    }

    return checks
