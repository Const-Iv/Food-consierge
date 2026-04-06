"""
Confidence scoring and risk flag detection for venue recommendations.
Assesses data quality and identifies potential risks before showing to user.
"""

import json
from dataclasses import dataclass, field
from enum import Enum

from bot.services.dietary import canonicalize_restrictions, dish_conflicts_with_restriction


class ConfidenceLevel(Enum):
    HIGH = "high"              # All data present and fresh
    MEDIUM = "medium"          # Some data missing but usable
    LOW = "low"                # Significant gaps, use with warning
    INSUFFICIENT = "insufficient"  # Too risky to recommend


class RiskType(Enum):
    ALLERGEN_UNCERTAIN = "allergen_uncertain"
    MENU_OUTDATED = "menu_outdated"
    PRICE_MISSING = "price_missing"
    NO_MENU_DATA = "no_menu_data"
    RESTRICTION_CONFLICT = "restriction_conflict"
    LOW_RATING = "low_rating"
    NO_CONTACT = "no_contact"


@dataclass
class RiskFlag:
    risk_type: RiskType
    severity: str          # "critical", "warning", "info"
    message: str           # Human-readable description for user
    details: dict = field(default_factory=dict)


@dataclass
class VenueConfidence:
    venue_id: int
    venue_name: str
    level: ConfidenceLevel
    score: float                    # 0.0 to 1.0
    risks: list[RiskFlag] = field(default_factory=list)
    data_completeness: dict = field(default_factory=dict)


def _parse_dishes(venue: dict) -> list[dict]:
    """Safely parse dishes_json from venue dict."""
    raw = venue.get("dishes_json")
    if not raw:
        return []
    if isinstance(raw, list):
        return raw
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []


def _parse_tags(venue: dict) -> list[str]:
    """Safely parse tags JSON from venue dict."""
    raw = venue.get("tags")
    if not raw:
        return []
    if isinstance(raw, list):
        return raw
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []


def assess_data_completeness(venue: dict) -> dict:
    """Check which data fields are present and populated."""
    dishes = _parse_dishes(venue)
    total_dishes = len(dishes)

    has_prices = False
    has_nutrition = False
    has_allergen_info = False

    if total_dishes > 0:
        priced = sum(1 for d in dishes if (d.get("price") or 0) > 0)
        has_prices = priced / total_dishes > 0.5

        with_kcal = sum(1 for d in dishes if d.get("kcal"))
        has_nutrition = with_kcal / total_dishes > 0.3

        with_allergens = sum(
            1 for d in dishes
            if isinstance(d.get("allergens"), list) and len(d["allergens"]) > 0
        )
        has_allergen_info = with_allergens / total_dishes > 0.3

    return {
        "has_dishes": total_dishes > 0,
        "has_prices": has_prices,
        "has_ratings": bool(venue.get("rating_2gis") or venue.get("rating_yandex")),
        "has_phone": bool(venue.get("phone")),
        "has_address": bool(venue.get("address")),
        "has_coordinates": venue.get("lat") is not None and venue.get("lon") is not None,
        "has_maps_url": bool(venue.get("maps_url")),
        "has_nutrition": has_nutrition,
        "has_allergen_info": has_allergen_info,
        "has_review_snippet": bool(venue.get("review_snippet")),
        "has_tags": len(_parse_tags(venue)) > 0,
    }


def detect_risk_flags(
    venue: dict,
    user_restrictions: list[str],
    matched_dishes: list[dict],
) -> list[RiskFlag]:
    """Check for risks related to the venue and user restrictions."""
    risks: list[RiskFlag] = []
    dishes = _parse_dishes(venue)
    user_restrictions = canonicalize_restrictions(user_restrictions)

    # --- Allergen/restriction checks ---
    if user_restrictions:
        # Check if venue has allergen info at all
        has_any_allergen_data = any(
            isinstance(d.get("allergens"), list) and len(d["allergens"]) > 0
            for d in dishes
        ) if dishes else False

        if not has_any_allergen_data:
            labels = ", ".join(user_restrictions)
            risks.append(RiskFlag(
                risk_type=RiskType.ALLERGEN_UNCERTAIN,
                severity="critical",
                message=f"Нет данных об аллергенах — уточните в заведении (ваши ограничения: {labels})",
                details={"restrictions": user_restrictions},
            ))

        # Check matched dishes for restriction conflicts
        for restriction in user_restrictions:
            for dish in matched_dishes:
                if dish_conflicts_with_restriction(dish, restriction):
                    risks.append(RiskFlag(
                        risk_type=RiskType.RESTRICTION_CONFLICT,
                        severity="critical",
                        message=(
                            f"Блюдо «{dish.get('name', '?')}» может конфликтовать "
                            f"с ограничением {restriction}"
                        ),
                        details={
                            "dish": dish.get("name"),
                            "restriction": restriction,
                        },
                    ))
                    break

    # --- No menu data ---
    if not dishes:
        risks.append(RiskFlag(
            risk_type=RiskType.NO_MENU_DATA,
            severity="warning",
            message="Нет данных о меню — рекомендация основана только на общей информации",
        ))

    # --- Price missing ---
    if dishes:
        without_price = sum(1 for d in dishes if not (d.get("price") or 0) > 0)
        if without_price / len(dishes) > 0.5:
            risks.append(RiskFlag(
                risk_type=RiskType.PRICE_MISSING,
                severity="warning",
                message="Данные о ценах неполные — уточните актуальные цены",
            ))

    # --- Low rating ---
    r2gis = venue.get("rating_2gis")
    r_ya = venue.get("rating_yandex")
    low_parts = []
    if r2gis is not None and r2gis < 3.5:
        low_parts.append(f"2ГИС {r2gis}")
    if r_ya is not None and r_ya < 3.5:
        low_parts.append(f"Яндекс {r_ya}")
    if low_parts:
        risks.append(RiskFlag(
            risk_type=RiskType.LOW_RATING,
            severity="info",
            message=f"Невысокий рейтинг: {', '.join(low_parts)}",
            details={"rating_2gis": r2gis, "rating_yandex": r_ya},
        ))

    # --- No contact ---
    if not venue.get("phone") and not venue.get("maps_url"):
        risks.append(RiskFlag(
            risk_type=RiskType.NO_CONTACT,
            severity="info",
            message="Нет контактных данных — телефон и ссылка на карты отсутствуют",
        ))

    return risks


def calculate_confidence(
    venue: dict,
    user_restrictions: list[str],
    matched_dishes: list[dict],
) -> VenueConfidence:
    """
    Main confidence scoring function.
    Combines data completeness and risk flags into overall confidence.
    """
    user_restrictions = canonicalize_restrictions(user_restrictions)
    completeness = assess_data_completeness(venue)
    risks = detect_risk_flags(venue, user_restrictions, matched_dishes)

    # Weighted score from completeness fields
    weights = {
        "has_dishes": 0.3,
        "has_prices": 0.2,
        "has_allergen_info": 0.2,
        "has_ratings": 0.1,
        "has_nutrition": 0.1,
        # contact group: phone, maps_url, address contribute to 0.1
    }
    score = 0.0
    for key, w in weights.items():
        if completeness.get(key):
            score += w

    # Contact sub-score (0.1 total)
    contact_parts = sum([
        completeness.get("has_phone", False),
        completeness.get("has_maps_url", False),
        completeness.get("has_address", False),
    ])
    score += 0.1 * min(contact_parts / 2, 1.0)  # 2 out of 3 is enough for full

    has_critical = any(r.severity == "critical" for r in risks)

    # Determine level
    if has_critical:
        level = ConfidenceLevel.LOW if score >= 0.5 else ConfidenceLevel.INSUFFICIENT
    elif score >= 0.8:
        level = ConfidenceLevel.HIGH
    elif score >= 0.5:
        level = ConfidenceLevel.MEDIUM
    elif score >= 0.3:
        level = ConfidenceLevel.LOW
    else:
        level = ConfidenceLevel.INSUFFICIENT

    confidence = VenueConfidence(
        venue_id=venue.get("id", 0),
        venue_name=venue.get("name", ""),
        level=level,
        score=round(score, 2),
        risks=risks,
        data_completeness=completeness,
    )

    # Use dish-level confidence scores if available
    dish_confidences = []
    for d in (matched_dishes or []):
        dish_conf = d.get("confidence_score")
        if dish_conf is not None:
            dish_confidences.append(float(dish_conf))

    if dish_confidences:
        avg_dish_confidence = sum(dish_confidences) / len(dish_confidences)
        # If dish data is weak — downgrade venue confidence
        if avg_dish_confidence < 0.5:
            # Demote from HIGH to MEDIUM, from MEDIUM to LOW
            if confidence.level == ConfidenceLevel.HIGH:
                confidence = VenueConfidence(level=ConfidenceLevel.MEDIUM, risks=confidence.risks)
            elif confidence.level == ConfidenceLevel.MEDIUM:
                confidence = VenueConfidence(level=ConfidenceLevel.LOW, risks=confidence.risks)

    return confidence


def format_risk_note(confidence: VenueConfidence) -> str | None:
    """
    Generate human-readable risk note for the recommendation card.
    Returns None if confidence is HIGH (no note needed).
    """
    if confidence.level == ConfidenceLevel.HIGH:
        return None

    if confidence.level == ConfidenceLevel.INSUFFICIENT:
        critical = [r for r in confidence.risks if r.severity == "critical"]
        if critical:
            return "❌ " + "; ".join(r.message for r in critical[:2])
        return "❌ Недостаточно данных для надёжной рекомендации"

    if confidence.level == ConfidenceLevel.LOW:
        critical = [r for r in confidence.risks if r.severity == "critical"]
        warnings = [r for r in confidence.risks if r.severity == "warning"]
        parts = [r.message for r in critical[:1]] + [r.message for r in warnings[:1]]
        if parts:
            return "⚠️ " + "; ".join(parts)
        return "⚠️ Данные о заведении неполные — уточните информацию"

    # MEDIUM
    warnings = [r for r in confidence.risks if r.severity in ("warning", "critical")]
    missing = []
    if not confidence.data_completeness.get("has_prices"):
        missing.append("цены")
    if not confidence.data_completeness.get("has_allergen_info"):
        missing.append("аллергены")
    if not confidence.data_completeness.get("has_nutrition"):
        missing.append("КБЖУ")

    if warnings:
        return "ℹ️ " + warnings[0].message
    if missing:
        return "ℹ️ Нет данных: " + ", ".join(missing)
    return None


def dishes_safe_for_restrictions(
    dishes: list[dict],
    hard_restrictions: list[str],
    min_confidence: float = 0.65,
) -> list[dict]:
    """
    For T04 (hard allergens), return only dishes with sufficient confidence
    that do not conflict with any hard restriction.
    AC-4: classified dishes are checked with safe_mode=True to skip text fallback.
    """
    safe = []
    for d in dishes:
        conf = d.get("confidence_score", 0.3)
        if conf < min_confidence:
            continue  # Can't guarantee safety for low-confidence dishes
        if any(
            dish_conflicts_with_restriction(d, r, safe_mode=True)
            for r in hard_restrictions
        ):
            continue  # Dish conflicts with a hard restriction
        safe.append(d)
    return safe


def filter_by_confidence(
    venues_with_confidence: list[tuple],
    min_level: ConfidenceLevel = ConfidenceLevel.LOW,
) -> list[tuple]:
    """
    Filter out venues below minimum confidence level.
    Each element is a tuple of (venue_dict, VenueConfidence).
    Default: exclude INSUFFICIENT.
    """
    level_order = {
        ConfidenceLevel.INSUFFICIENT: 0,
        ConfidenceLevel.LOW: 1,
        ConfidenceLevel.MEDIUM: 2,
        ConfidenceLevel.HIGH: 3,
    }
    min_rank = level_order[min_level]
    return [
        item for item in venues_with_confidence
        if level_order[item[1].level] >= min_rank
    ]
