"""
3-level deterministic request parser.
Level A: structured input (chips, clarifier, saved profile)
Level B: rule-based dictionaries
Level C: AI fallback (only when A+B signals < 2) — added in Task 2
"""
from __future__ import annotations

import json
import json as _json
import re
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class RecommendationRequest:
    location: Optional[tuple[float, float]] = None
    time_budget_min: Optional[int] = None
    budget_limit_rub: Optional[int] = None
    occasion_type: Optional[str] = None       # meeting/family/quick/date/solo/friends
    service_mode: Optional[str] = None        # dine_in/delivery/takeaway
    goal_type: Optional[str] = None           # light/filling/high_protein/low_sugar/healthy
    party_size: Optional[int] = None
    today_constraints: list[str] = field(default_factory=list)
    query_text: Optional[str] = None
    parser_level_used: str = "structured"
    parser_confidence: float = 1.0
    soft_exclusions: list[str] = field(default_factory=list)
    hard_allergens: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Rule dictionaries
# ---------------------------------------------------------------------------

# (phrase, severity, allergen_key)
RESTRICTION_RULES: list[tuple[str, str, str]] = [
    ("аллергия на молоко", "hard", "dairy"),
    ("аллергия на лактозу", "hard", "dairy"),
    ("непереносимость лактозы", "hard", "dairy"),
    ("аллергия на орехи", "hard", "nuts"),
    ("аллергия на арахис", "hard", "nuts"),
    ("аллергия на рыбу", "hard", "fish"),
    ("аллергия на морепродукты", "hard", "seafood"),
    ("аллергия на яйца", "hard", "eggs"),
    ("аллергия на глютен", "hard", "gluten"),
    ("целиакия", "hard", "gluten"),
    ("веган", "hard", "vegan"),
    ("без мяса", "soft", "meat"),
    ("вегетариан", "soft", "vegetarian"),
    ("халяль", "hard", "halal"),
    ("кошерное", "hard", "kosher"),
    ("без свинины", "hard", "pork"),
    ("без молочки", "soft", "dairy"),
    ("без лактозы", "soft", "dairy"),
    ("без глютена", "soft", "gluten"),
    ("без рыбы", "soft", "fish"),
    ("без морепродуктов", "soft", "seafood"),
    ("не люблю молочку", "soft", "dairy"),
    ("не ем мясо", "soft", "meat"),
    ("не ем свинину", "soft", "pork"),
    ("не ем рыбу", "soft", "fish"),
]

BUDGET_PATTERNS: list[tuple[str, object]] = [
    (r"до\s*(\d{3,5})\s*₽?", lambda m: int(m.group(1))),
    (r"не дороже\s*(\d{3,5})", lambda m: int(m.group(1))),
    (r"в пределах\s*(\d{3,5})", lambda m: int(m.group(1))),
    (r"(\d{3,5})\s*₽", lambda m: int(m.group(1))),
    (r"бюджет\s*(\d{3,5})", lambda m: int(m.group(1))),
    (r"дёшево|недорого|бюджетно", lambda m: 500),
    (r"средн", lambda m: 1200),
]

TIME_PATTERNS: list[tuple[str, object]] = [
    (r"(\d+)\s*мин", lambda m: int(m.group(1))),
    (r"перекус|быстро|срочно|скоро", lambda m: 25),
    (r"не спешу|неспешно|спокойно|никуда не тороплюсь", lambda m: 90),
    (r"обед за (\d+)", lambda m: int(m.group(1))),
]

SERVICE_MODE_RULES: list[tuple[str, str]] = [
    (r"доставк|привезти|привезите|на дом", "delivery"),
    (r"с собой|навынос|на вынос", "takeaway"),
    (r"посидеть|сесть|зайти|в ресторан|в кафе|поесть там", "dine_in"),
]

OCCASION_RULES: list[tuple[str, str]] = [
    (r"деловая встреча|деловой|переговоры|с клиент|бизнес", "meeting"),
    (r"с детьми|с ребёнком|с ребенком|детское меню|семь[яёе]|семейн", "family"),
    (r"свидани|романтич|при свечах|с женой|с мужем|с девушкой|с парнем|вдвоём|вдвоем|интимн", "date"),
    (r"день рождени|юбилей|праздник|отмечать|отметить|банкет|корпоратив", "celebration"),
    (r"\bодин\b|\bодна\b|\bсам\b|\bсама\b|в одиночестве", "solo"),
    (r"с друзьями|компани[яией]|коллег|посидеть с|собраться", "friends"),
    (r"после работы|отдохнуть|расслабиться|отдых", "after_work"),
]

PARTY_SIZE_PATTERNS: list[tuple[str, object]] = [
    (r"на двоих|вдвоём|вдвоем|на 2\b", lambda m: 2),
    (r"на троих|втроём|втроем|на 3\b", lambda m: 3),
    (r"на четверых|на 4\b", lambda m: 4),
    (r"на (\d+)\s*(?:человек|персон|гостей|чел)", lambda m: int(m.group(1))),
    (r"большая компания|много людей", lambda m: 10),
]

NUTRITION_RULES: list[tuple[str, str]] = [
    (r"полегче|лёгкое|лёгкий|лёгкая|диет|лайт", "light"),
    (r"сытно|сытный|наесться|плотно|плотный", "filling"),
    (r"белок|протеин|спорт|после трен", "high_protein"),
    (r"без сахара|диабет", "low_sugar"),
    (r"пп\b|правильное питание|здоровое", "healthy"),
]


# ---------------------------------------------------------------------------
# Level C: AI fallback helpers
# ---------------------------------------------------------------------------

_AI_PARSE_PROMPT = """Analyze this food request and extract structured fields.
Return ONLY valid JSON matching this schema (use null for unknown fields):
{
  "time_budget_min": <int or null>,
  "budget_limit_rub": <int or null>,
  "occasion_type": <"meeting"|"family"|"quick"|"date"|"solo"|"friends"|"after_work"|null>,
  "service_mode": <"dine_in"|"delivery"|"takeaway"|null>,
  "goal_type": <"light"|"filling"|"high_protein"|"low_sugar"|"healthy"|null>,
  "party_size": <int or null>,
  "soft_exclusions": [<list of allergen keys: "dairy","gluten","nuts","fish","meat","pork">]
}

RULES:
- Do NOT set hard allergens — only the user can declare those explicitly
- Do NOT guess budget or location
- Do NOT invent fields not in the schema
- Return only the JSON object, no commentary

Request: """


async def _ai_parse(query_text: str, req: RecommendationRequest) -> dict:
    """Call Claude as last resort. Returns partial dict to merge into req."""
    try:
        from bot.services.claude_client import get_recommendation
        response = await get_recommendation(
            system_prompt="You are a food request parser. Return only valid JSON.",
            user_context=_AI_PARSE_PROMPT + query_text,
        )
        text = (response or "").strip()
        # Strip markdown code fences if present
        if "```" in text:
            parts = text.split("```")
            for part in parts:
                part = part.strip()
                if part.startswith("json"):
                    part = part[4:].strip()
                try:
                    return _json.loads(part)
                except Exception:
                    continue
        return _json.loads(text)
    except Exception as e:
        logger.warning(f"AI parse failed: {e}")
        return {}


def _count_signals(req: RecommendationRequest) -> int:
    """Count meaningful signals extracted so far (excludes location)."""
    count = 0
    if req.time_budget_min is not None:
        count += 1
    if req.occasion_type is not None:
        count += 1
    if req.service_mode is not None:
        count += 1
    if req.goal_type is not None:
        count += 1
    if req.party_size is not None:
        count += 1
    if req.soft_exclusions:
        count += 1
    return count


# ---------------------------------------------------------------------------
# Level B: rule-based text parser
# ---------------------------------------------------------------------------

def _parse_text(text: str, req: RecommendationRequest) -> int:
    """Parse free-form text with rule dictionaries. Returns number of signals found."""
    signals = 0
    t = text.lower()

    # Check hard patterns FIRST to avoid soft overriding hard for same allergen
    hard_phrases = [(p, s, a) for p, s, a in RESTRICTION_RULES if s == "hard"]
    soft_phrases = [(p, s, a) for p, s, a in RESTRICTION_RULES if s == "soft"]

    for phrase, severity, allergen in hard_phrases + soft_phrases:
        if phrase in t:
            if severity == "hard":
                if allergen not in req.hard_allergens:
                    req.hard_allergens.append(allergen)
                    signals += 1
            else:
                # Never upgrade to hard — always stays soft
                if allergen not in req.soft_exclusions and allergen not in req.hard_allergens:
                    req.soft_exclusions.append(allergen)
                    signals += 1

    # Budget
    if req.budget_limit_rub is None:
        for pattern, extractor in BUDGET_PATTERNS:
            m = re.search(pattern, t)
            if m:
                req.budget_limit_rub = extractor(m)
                signals += 1
                break

    # Time
    if req.time_budget_min is None:
        for pattern, extractor in TIME_PATTERNS:
            m = re.search(pattern, t)
            if m:
                req.time_budget_min = extractor(m)
                signals += 1
                break

    # Service mode
    if req.service_mode is None:
        for pattern, mode in SERVICE_MODE_RULES:
            if re.search(pattern, t):
                req.service_mode = mode
                signals += 1
                break

    # Occasion
    if req.occasion_type is None:
        for pattern, occasion in OCCASION_RULES:
            if re.search(pattern, t):
                req.occasion_type = occasion
                signals += 1
                break

    # Party size
    if req.party_size is None:
        for pattern, extractor in PARTY_SIZE_PATTERNS:
            m = re.search(pattern, t)
            if m:
                req.party_size = extractor(m)
                signals += 1
                break

    # Nutrition goal
    if req.goal_type is None:
        for pattern, goal in NUTRITION_RULES:
            if re.search(pattern, t):
                req.goal_type = goal
                signals += 1
                break

    return signals


# ---------------------------------------------------------------------------
# Main entry point (Level A + B)
# ---------------------------------------------------------------------------

async def parse_request(
    query_text: Optional[str] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    budget_max: Optional[int] = None,
    user_profile: Optional[dict] = None,
    clarifier_data: Optional[dict] = None,
) -> RecommendationRequest:
    """Parse recommendation request using 3-level cascade (Level C added in Task 2)."""
    req = RecommendationRequest(query_text=query_text)

    # --- Level A: structured input ---
    if lat is not None and lon is not None:
        req.location = (lat, lon)

    if budget_max is not None:
        req.budget_limit_rub = budget_max

    if user_profile:
        profile_restrictions = user_profile.get("restrictions") or []
        if isinstance(profile_restrictions, str):
            try:
                profile_restrictions = json.loads(profile_restrictions)
            except Exception:
                profile_restrictions = []
        for r in profile_restrictions:
            if r not in req.hard_allergens:
                req.hard_allergens.append(r)
        if req.budget_limit_rub is None and user_profile.get("budget_max") is not None:
            req.budget_limit_rub = user_profile["budget_max"]

    if clarifier_data:
        if clarifier_data.get("occasion_type") is not None:
            req.occasion_type = clarifier_data["occasion_type"]
        if clarifier_data.get("service_mode") is not None:
            req.service_mode = clarifier_data["service_mode"]
        if clarifier_data.get("goal_type") is not None:
            req.goal_type = clarifier_data["goal_type"]
        if clarifier_data.get("party_size") is not None:
            req.party_size = clarifier_data["party_size"]

    # --- Level B: rule-based text parsing ---
    signals = 0
    if query_text:
        signals = _parse_text(query_text, req)
        if signals > 0:
            req.parser_level_used = "rule_based"
            req.parser_confidence = min(0.9, 0.5 + signals * 0.1)

    # --- Level C: AI fallback (only if insufficient signals) ---
    if query_text and signals < 2 and _count_signals(req) < 2:
        try:
            import config as _config
            if getattr(_config, "USE_AI_PARSER", True):
                ai_result = await _ai_parse(query_text, req)
                if ai_result:
                    if req.time_budget_min is None and ai_result.get("time_budget_min") is not None:
                        req.time_budget_min = ai_result["time_budget_min"]
                    if req.budget_limit_rub is None and ai_result.get("budget_limit_rub") is not None:
                        req.budget_limit_rub = ai_result["budget_limit_rub"]
                    if req.occasion_type is None and ai_result.get("occasion_type") is not None:
                        req.occasion_type = ai_result["occasion_type"]
                    if req.service_mode is None and ai_result.get("service_mode") is not None:
                        req.service_mode = ai_result["service_mode"]
                    if req.goal_type is None and ai_result.get("goal_type") is not None:
                        req.goal_type = ai_result["goal_type"]
                    if req.party_size is None and ai_result.get("party_size") is not None:
                        req.party_size = ai_result["party_size"]
                    # Soft exclusions from AI are ok (never hard)
                    for exc in (ai_result.get("soft_exclusions") or []):
                        if exc not in req.soft_exclusions and exc not in req.hard_allergens:
                            req.soft_exclusions.append(exc)
                    req.parser_level_used = "ai_fallback"
                    req.parser_confidence = 0.7
        except Exception as e:
            logger.warning(f"AI parser unavailable: {e}")

    return req
