"""
Synonym dictionary for dish keyword matching.
Used to expand keyword coverage — e.g. "паста" covers "спагетти", "болоньезе" etc.
"""
from __future__ import annotations

# Main keyword → list of synonyms (all lowercase, includes the keyword itself)
_SYNONYMS: dict[str, list[str]] = {
    "паста": ["паста", "спагетти", "тальятелле", "феттучини", "пенне", "ригатони", "лингвини"],
    "суши": ["суши", "ролл", "роллы", "нигири", "маки", "сашими"],
    "бургер": ["бургер", "чизбургер", "гамбургер"],
    "пицца": ["пицца", "пиццы"],
    "салат": ["салат", "салаты"],
    "суп": ["суп", "супы", "бульон", "борщ", "солянка", "уха"],
    "лапша": ["лапша", "удон", "рамен", "фо", "соба"],
    "стейк": ["стейк", "стейки", "антрекот", "рибай"],
    "шаурма": ["шаурма", "шаверма", "дёнер"],
    "блин": ["блин", "блины", "блинчик", "блинчики"],
    "сэндвич": ["сэндвич", "сэндвичи", "тост", "тосты", "панини"],
    "омлет": ["омлет", "яичница"],
    "котлета": ["котлета", "котлеты", "шницель"],
    "шашлык": ["шашлык", "шашлыки", "кебаб"],
    "десерт": ["десерт", "десерты", "торт", "пирожное", "тирамису", "чизкейк"],
    "кофе": ["кофе", "капучино", "латте", "американо", "эспрессо"],
    "чай": ["чай", "чаи", "матча"],
    "сок": ["сок", "соки", "фреш", "смузи"],
    "роллы": ["роллы", "ролл", "суши", "нигири"],
    "ролл": ["ролл", "роллы", "суши", "нигири"],
    "рамен": ["рамен", "лапша", "удон"],
    "удон": ["удон", "рамен", "лапша"],
    "болоньезе": ["болоньезе", "паста", "спагетти"],
    "карбонара": ["карбонара", "паста", "спагетти"],
    "поке": ["поке", "боул"],
    "боул": ["боул", "поке"],
}


def get_synonyms(keyword: str) -> list[str]:
    """Return list of synonyms for a keyword (including keyword itself).

    If the keyword is unknown, returns [keyword].
    """
    kw = keyword.lower()
    return _SYNONYMS.get(kw, [kw])


def keyword_covered_by_dish(keyword: str, dish: dict) -> bool:
    """Check if keyword OR any of its synonyms appears in the dish text fields."""
    name = (dish.get("name") or "").lower()
    desc = (dish.get("description") or "").lower()
    cat = (dish.get("category") or "").lower()
    full_text = f"{name} {desc} {cat}"

    for syn in get_synonyms(keyword):
        if syn in full_text:
            return True
    return False
