"""
AI-powered query expansion for dish search.

Called ONLY when keyword matching fails (low coverage).
Deterministic-first, AI-second: we try keywords first, and only invoke
Claude when <50% of venues have any matched dishes.

Returns expanded keywords + synonyms for re-scoring.
"""
import json
import logging
from bot.services.claude_client import get_recommendation

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are a food search assistant for restaurants in Kirov, Russia.
The user searched for a dish but keyword matching found poor results.

Your job: expand the query into synonyms, transliterations, and related dish names
that might appear in a Russian restaurant menu.

Rules:
- Return ONLY a JSON array of strings (alternative search terms)
- Include: original query, transliterations (кириллица↔латиница), common menu spellings, related dishes
- Max 8 alternatives
- Keep terms short (1-3 words each)
- Focus on how the dish would actually be NAMED in a Russian restaurant menu
- Do NOT explain, just return the JSON array"""


async def expand_query(query: str) -> list[str]:
    """Ask Claude for synonym expansions of a dish query.

    Returns list of alternative search terms, or empty list on failure.
    """
    try:
        response = await get_recommendation(
            system_prompt=_SYSTEM_PROMPT,
            user_context=f'Expand dish query: "{query}"',
        )
        # Parse JSON array from response
        text = response.strip()
        # Handle markdown code blocks
        if text.startswith("```"):
            text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        alternatives = json.loads(text)
        if isinstance(alternatives, list):
            return [str(a).lower().strip() for a in alternatives if a][:8]
    except Exception as e:
        logger.warning(f"Query expansion failed for '{query}': {e}")
    return []
