from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "golden_cases.tsv"


@dataclass(frozen=True)
class GoldenCase:
    test_id: str
    type_id: str
    query: str
    parse_target: str
    target_map: dict[str, str]


def _parse_target_map(parse_target: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for raw_part in parse_target.split(";"):
        part = raw_part.strip()
        if not part or "=" not in part:
            continue
        key, value = part.split("=", 1)
        result[key.strip()] = value.strip()
    return result


@lru_cache(maxsize=1)
def load_golden_cases() -> list[GoldenCase]:
    cases: list[GoldenCase] = []
    with FIXTURE_PATH.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        for row in reader:
            parse_target = row["parse_target"].strip()
            cases.append(
                GoldenCase(
                    test_id=row["test_id"].strip(),
                    type_id=row["type_id"].strip(),
                    query=row["query"].strip(),
                    parse_target=parse_target,
                    target_map=_parse_target_map(parse_target),
                )
            )
    return cases


def _normalize_mode(raw: str | None) -> str | None:
    if not raw or raw == "any":
        return None
    if "delivery" in raw:
        return "delivery"
    if "takeaway" in raw or "grab-and-go" in raw or "self_pickup" in raw:
        return "takeaway"
    if "dine-in" in raw or "dine_in" in raw or "dine" in raw:
        return "dine_in"
    if "mixed" in raw:
        return "mixed"
    return None


def expected_service_mode(case: GoldenCase) -> str | None:
    return _normalize_mode(case.target_map.get("mode"))


def expected_anchor(case: GoldenCase) -> str | None:
    raw = case.target_map.get("loc")
    if not raw:
        return None
    anchor_map = {
        "current": "current",
        "office": "office",
        "office_anchor": "office",
        "office_area_exclude_building": "office",
        "route": "route",
        "route_home": "route",
        "route_office_home": "route",
        "route_to_work": "route",
        "route_to_office": "route",
        "route_to_airport": "route",
        "route_sadovoe": "route",
        "home": "home",
        "home_anchor": "home",
        "metro_anchor": "metro",
        "metro_belorusskaya": "metro",
        "coworking": "coworking",
        "coworking_anchor": "coworking",
        "gym_anchor": "gym",
        "station_anchor": "station",
        "station_or_route": "route",
        "hotel_anchor": "hotel",
        "clinic_anchor": "clinic",
        "school_anchor": "school",
        "parking_anchor": "parking",
        "park_anchor": "park",
        "patriki": "patriki",
        "tverskaya": "tverskaya",
        "area_krasnopresnenskaya": "krasnopresnenskaya",
        "center": "center",
    }
    return anchor_map.get(raw, raw)


def expected_budget_limit(case: GoldenCase) -> int | None:
    raw = case.target_map.get("b")
    if not raw or raw == "null":
        return None
    values = [int(match) for match in re.findall(r"\d{3,5}", raw)]
    return values[0] if values else None


def expected_budget_scope(case: GoldenCase) -> str | None:
    raw = case.target_map.get("b")
    if not raw:
        return None
    lowered = raw.lower()
    if "per_person" in lowered or "pp" in lowered or "на человека" in lowered:
        return "per_person"
    if "both_options" in lowered or "by_option" in lowered:
        return "per_option"
    if "total" in lowered or "на двоих" in lowered or "на всех" in lowered:
        return "total"
    return None


def _extract_tokens(raw: str | None) -> set[str]:
    if not raw:
        return set()
    tokens = re.split(r"[+,/]", raw)
    return {token.strip() for token in tokens if token.strip() and token.strip() != "null"}


def _normalize_token(token: str) -> str:
    cleaned = token.strip().lower()
    cleaned = re.sub(r"\s+(?:one|both|child|kids?|adult|adults?)\b", "", cleaned).strip()
    return cleaned


def expected_soft_restrictions(case: GoldenCase) -> set[str]:
    aliases = {
        "no_spicy": "low_spice",
        "child_no_spicy": "low_spice",
        "no_coriander": "no_cilantro",
        "no_cheese": "no_creamy",
        "no_cream": "no_creamy",
        "lean": "lean_meat_pref",
        "no_sweet_marinade": "no_sweet_marinade",
        "veg": "vegetarian",
    }
    raw_tokens = _extract_tokens(case.target_map.get("soft")) | _extract_tokens(case.target_map.get("soft/no"))
    raw_tokens |= {token for token in _extract_tokens(case.target_map.get("hard/soft")) if token == "veg"}
    return {aliases.get(_normalize_token(token), _normalize_token(token)) for token in raw_tokens if _normalize_token(token) not in {"mixed", "none"}}


def expected_hard_restrictions(case: GoldenCase) -> set[str]:
    raw = case.target_map.get("hard") or case.target_map.get("hard/soft")
    if not raw:
        return set()
    mapping = {
        "milk_allergy": "no_dairy",
        "milk": "no_dairy",
        "milk+egg": "no_dairy",
        "milk+nuts": "no_dairy",
        "fish+seafood": "no_fish",
        "nut+sesame": "no_nuts",
        "egg+soy": "no_eggs",
        "egg": "no_eggs",
        "egg_allergy": "no_eggs",
        "gluten": "no_gluten",
        "nut_allergy": "no_nuts",
        "tree_nuts": "no_nuts",
        "peanut": "no_nuts",
        "tree_nuts+peanut": "no_nuts",
        "cashew+pistachio": "no_nuts",
        "cashew": "no_nuts",
        "pistachio": "no_nuts",
        "nut": "no_nuts",
        "nuts": "no_nuts",
        "fish": "no_fish",
        "fish_allergy": "no_fish",
        "seafood": "no_seafood",
        "seafood_allergy": "no_seafood",
        "shellfish": "no_seafood",
        "soy": "no_soy",
        "sesame": "no_sesame",
        "celery": "no_celery",
    }
    expected: set[str] = set()
    for token in _extract_tokens(raw):
        token = _normalize_token(token)
        if token in {"unspecified", "unspecified_allergy"}:
            continue
        if token in {"mixed", "none", "veg"}:
            continue
        mapped = mapping.get(token, token)
        expected.add(mapped)
        if token in {"milk+egg", "egg+soy"}:
            expected.add("no_eggs" if token == "milk+egg" else "no_soy")
        if token == "milk+nuts":
            expected.add("no_nuts")
        if token == "fish+seafood":
            expected.add("no_seafood")
        if token == "nut+sesame":
            expected.add("no_sesame")
    return expected


def expected_goal_tags(case: GoldenCase) -> set[str]:
    raw = case.target_map.get("goal") or ""
    raw = raw.lower()
    goals: set[str] = set()
    if "fast" in raw or case.type_id == "T01":
        goals.add("fast")
    if "protein" in raw or case.type_id == "T05":
        goals.add("high_protein")
    if "light" in raw or "щад" in case.query.lower() or case.type_id == "T06":
        goals.add("light")
    if "low_sugar" in raw or case.type_id == "T07":
        goals.add("low_sugar")
    if "low_carb" in raw:
        goals.add("low_carb")
    if "safe" in raw or "compound_safe" in raw or case.type_id == "T04":
        goals.add("safe")
    if "quiet" in raw or case.type_id == "T10":
        goals.add("quiet")
    if "atmosphere" in raw or case.type_id == "T11":
        goals.add("atmosphere")
    if "comfort" in raw or "recovery" in raw or case.type_id == "T18":
        goals.add("comfort")
    return goals


def expected_familiarity(case: GoldenCase) -> str | None:
    raw = case.target_map.get("fam")
    if not raw:
        return None
    if "new" in raw or raw.startswith("prefer_new"):
        return "prefer_new"
    if "familiar" in raw or "trust" in raw:
        return "prefer_familiar"
    return None


def expected_party_size(case: GoldenCase) -> int | None:
    raw = case.target_map.get("party")
    if not raw:
        return None
    match = re.search(r"(\d+)", raw)
    if match:
        value = int(match.group(1))
        return value if value > 1 else None
    if "child" in raw:
        return 3
    return None


def expected_clarify_flags(case: GoldenCase) -> set[str]:
    raw = case.target_map.get("clarify")
    return _extract_tokens(raw)
