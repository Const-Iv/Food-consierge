# food-concierge/bot/services/explainer.py
"""
Template-first explanation builder for recommendation cards.
Builds explanations from pre-computed facts (scores, venue data, confidence).
AI assist available only behind USE_AI_EXPLANATIONS flag.

Rules:
- No free-form generation in core path
- Forbidden phrases raise ValueError (hard assert)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from bot.services.ranking import ScoreBreakdown
from bot.services.confidence import VenueConfidence, ConfidenceLevel, RiskType


FORBIDDEN_PHRASES = [
    "идеально подходит",
    "точно безопасно",
    "лучшее место",
    "вам точно понравится",
    "гарантируем",
    "100%",
]


@dataclass
class Explanation:
    short: str
    bullets: list[str]
    risk_note: Optional[str]
    confidence_phrase: str


def _assert_no_forbidden(text: str) -> None:
    """Raise ValueError if any forbidden phrase found."""
    lower = text.lower()
    for phrase in FORBIDDEN_PHRASES:
        if phrase in lower:
            raise ValueError(f"forbidden phrase in explanation: '{phrase}'")


def _build_short(
    venue: dict,
    scores: ScoreBreakdown,
    eta_minutes: int,
    relationship_type: str,
    has_restrictions: bool = False,
) -> str:
    avg_check = venue.get("avg_check")

    # Explicit priority — most informative signal wins, not highest numeric score.
    # budget_fit is almost always 1.0 (no budget set), so it must be last resort.

    if relationship_type == "familiar" and scores.personal_affinity >= 0.6:
        return "Вы здесь уже бывали"

    # restriction_safety is meaningful only when user actually has restrictions
    if has_restrictions and scores.restriction_safety >= 0.9:
        return "Подходит под ваши ограничения"

    if scores.menu_coverage >= 0.6:
        return "Есть блюда по вашему запросу"

    if scores.distance >= 0.95:
        return f"Рядом — {eta_minutes} мин пешком"

    if scores.preference_match >= 0.7:
        return "Кухня совпадает с предпочтениями"

    if scores.context_fit >= 0.8:
        return "Подходит по формату"

    if scores.distance >= 0.6:
        return f"До {eta_minutes} мин от вас"

    if scores.budget_fit >= 0.7 and avg_check:
        return f"Укладывается в бюджет ~{avg_check} ₽"

    if relationship_type == "new":
        return "Новое место со схожей кухней"
    return "Может подойти"


def _build_bullets(
    venue: dict,
    scores: ScoreBreakdown,
    eta_minutes: int,
) -> list[str]:
    bullets: list[str] = []
    avg_check = venue.get("avg_check")
    rating = venue.get("rating_2gis") or venue.get("rating_yandex")

    # Distance — always first context fact
    if scores.distance >= 0.8:
        bullets.append(f"{eta_minutes} мин пешком")
    elif scores.distance >= 0.5:
        bullets.append(f"~{eta_minutes} мин от вас")

    # Check — informative even when budget not set
    if avg_check:
        bullets.append(f"средний чек {avg_check} ₽")

    # Rating — trust signal
    if rating and rating >= 4.0:
        source = "2ГИС" if venue.get("rating_2gis") else "Яндекс"
        bullets.append(f"рейтинг {rating} на {source}")

    # Dish / cuisine match
    if scores.menu_coverage >= 0.6:
        bullets.append("есть блюда по вашему запросу")
    elif scores.preference_match >= 0.7:
        bullets.append("подходит по кухне")

    # Restriction safety — important when user has restrictions
    if scores.restriction_safety >= 0.9:
        bullets.append("безопасно по ограничениям")
    elif scores.restriction_safety >= 0.7:
        bullets.append("большинство блюд без ограничений")

    if scores.personal_affinity >= 0.7:
        bullets.append("вы здесь бывали и оценили")

    if scores.context_fit >= 0.8 and len(bullets) < 3:
        bullets.append("подходит по формату")

    # Ensure minimum 2 bullets
    if len(bullets) < 2 and avg_check:
        bullets.append(f"средний чек {avg_check} ₽")
    if len(bullets) < 2:
        bullets.append(f"{eta_minutes} мин от вас")

    return bullets[:4]


_RISK_NOTE_MAP = {
    RiskType.ALLERGEN_UNCERTAIN: "соусы и состав лучше уточнить",
    RiskType.MENU_OUTDATED: "меню могло измениться",
    RiskType.PRICE_MISSING: "цены не указаны — уточните на месте",
    RiskType.NO_MENU_DATA: "меню недоступно — уточните ассортимент",
    RiskType.RESTRICTION_CONFLICT: "часть блюд может не подойти",
    RiskType.LOW_RATING: "рейтинг ниже среднего",
    RiskType.NO_CONTACT: "контакты не найдены",
}


def _build_risk_note(confidence: VenueConfidence) -> Optional[str]:
    if not confidence or not confidence.risks:
        return None
    critical = [r for r in confidence.risks if r.severity == "critical"]
    warnings = [r for r in confidence.risks if r.severity == "warning"]
    top = (critical or warnings or confidence.risks)[0]
    return _RISK_NOTE_MAP.get(top.risk_type, top.message)


def _build_confidence_phrase(confidence: VenueConfidence) -> str:
    level = confidence.level if confidence else ConfidenceLevel.MEDIUM
    return {
        ConfidenceLevel.HIGH: "уверены в рекомендации",
        ConfidenceLevel.MEDIUM: "в основном подходит",
        ConfidenceLevel.LOW: "стоит уточнить детали",
        ConfidenceLevel.INSUFFICIENT: "данных мало — проверьте перед визитом",
    }[level]


def build_explanation(
    venue: dict,
    scores: ScoreBreakdown,
    confidence: Optional[VenueConfidence],
    eta_minutes: int,
    relationship_type: str,  # "familiar" | "new"
    hard_restrictions: list[str] | None = None,
) -> Explanation:
    """Build template-based explanation from pre-computed facts."""
    has_restrictions = bool(hard_restrictions)
    short = _build_short(venue, scores, eta_minutes, relationship_type, has_restrictions)
    bullets = _build_bullets(venue, scores, eta_minutes)
    risk_note = _build_risk_note(confidence) if confidence else None
    confidence_phrase = _build_confidence_phrase(confidence) if confidence else "в основном подходит"

    # Hard assert: no forbidden phrases
    for text in [short] + bullets + [risk_note or "", confidence_phrase]:
        _assert_no_forbidden(text)

    return Explanation(
        short=short,
        bullets=bullets,
        risk_note=risk_note,
        confidence_phrase=confidence_phrase,
    )
