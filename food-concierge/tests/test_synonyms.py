"""Tests for bot.services.synonyms module."""
import pytest
from bot.services.synonyms import get_synonyms, keyword_covered_by_dish


def test_get_synonyms_known_word():
    syns = get_synonyms("паста")
    assert "спагетти" in syns
    assert "тальятелле" in syns

def test_get_synonyms_unknown_word():
    syns = get_synonyms("хинкали")
    assert syns == ["хинкали"]  # само слово как единственный вариант

def test_get_synonyms_sushi():
    syns = get_synonyms("суши")
    assert "ролл" in syns
    assert "роллы" in syns

def test_keyword_covered_substring_in_name():
    # "болоньез" is a substring of "Болоньезе" in the dish name
    dish = {"name": "Болоньезе с фаршем", "description": "", "category": "Паста"}
    assert keyword_covered_by_dish("болоньез", dish) is True

def test_keyword_covered_by_synonym():
    # "паста" → синоним. Категория блюда "Паста" содержит слово "паста"
    dish = {"name": "Болоньезе с фаршем", "description": "", "category": "Паста"}
    assert keyword_covered_by_dish("паста", dish) is True

def test_keyword_covered_synonym_in_name():
    dish = {"name": "Роллы с лососем", "description": "", "category": "Японская кухня"}
    assert keyword_covered_by_dish("суши", dish) is True

def test_keyword_not_covered():
    dish = {"name": "Борщ украинский", "description": "", "category": "Супы"}
    assert keyword_covered_by_dish("пицца", dish) is False
