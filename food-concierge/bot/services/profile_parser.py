from __future__ import annotations
import json
import logging
from dataclasses import dataclass, field

import anthropic
import config

logger = logging.getLogger(__name__)

RESTRICTION_LABELS = {
    "no_dairy": "без молочки",
    "no_gluten": "без глютена",
    "no_seafood": "без морепродуктов",
    "no_nuts": "без орехов",
    "vegetarian": "вегетарианство",
    "vegan": "веганство",
    "low_sugar": "мало сахара",
    "no_eggs": "без яиц",
    "no_fish": "без рыбы",
    "no_soy": "без сои",
}

CUISINE_LABELS = {
    "asian": "азиатская",
    "italian": "итальянская",
    "russian": "русская",
    "japanese": "японская",
    "mexican": "мексиканская",
    "european": "европейская",
    "georgian": "грузинская",
    "caucasian": "кавказская",
}

SYSTEM_PROMPT = """Ты помощник, который извлекает структурированный профиль пользователя из свободного текста.

Верни JSON строго в этом формате:
{
  "restrictions": [],        // список строк из: no_dairy, no_gluten, no_seafood, no_nuts, vegetarian, vegan, low_sugar, no_eggs, no_fish, no_soy
  "cuisines": [],            // список строк из: asian, italian, russian, japanese, mexican, european, georgian, caucasian
  "work_address": null,      // строка или null — адрес работы
  "home_address": null,      // строка или null — адрес дома
  "trusted_venues": [],      // список названий заведений которым доверяет пользователь
  "notes": null              // строка или null — всё остальное важное
}

Правила:
- Только JSON, без пояснений
- Если что-то не упомянуто — пустой список или null
- Адреса пиши кратко: "Арбат, Москва", "Адмиралтейство, СПБ"
"""


@dataclass
class ParsedProfile:
    restrictions: list[str] = field(default_factory=list)
    cuisines: list[str] = field(default_factory=list)
    work_address: str | None = None
    home_address: str | None = None
    trusted_venues: list[str] = field(default_factory=list)
    notes: str | None = None


async def call_claude(user_text: str) -> str:
    """Call Claude API and return raw response text."""
    client = anthropic.AsyncAnthropic(
        api_key=config.CLAUDE_PROXY_API_KEY,
        base_url=config.CLAUDE_PROXY_BASE_URL,
        default_headers={"X-Claude-Key": config.CLAUDE_PROXY_API_KEY},
    )
    message = await client.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=500,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_text}],
    )
    return message.content[0].text


async def parse_profile_text(text: str) -> ParsedProfile:
    """Parse free-form user profile text into structured ParsedProfile."""
    try:
        raw = await call_claude(text)
        # Strip markdown code fences if present
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw)
        return ParsedProfile(
            restrictions=data.get("restrictions") if isinstance(data.get("restrictions"), list) else [],
            cuisines=data.get("cuisines") if isinstance(data.get("cuisines"), list) else [],
            work_address=data.get("work_address"),
            home_address=data.get("home_address"),
            trusted_venues=data.get("trusted_venues") if isinstance(data.get("trusted_venues"), list) else [],
            notes=data.get("notes"),
        )
    except Exception as e:
        logger.warning(f"profile_parser: failed to parse '{text[:50]}': {e}")
        return ParsedProfile()


def format_profile_for_confirmation(profile: ParsedProfile) -> str:
    """Format ParsedProfile into a human-readable confirmation message."""
    lines = ["Вот что я запомнил о вас:\n"]

    if profile.restrictions:
        labels = [RESTRICTION_LABELS.get(r, r) for r in profile.restrictions]
        lines.append(f"• Ограничения: {', '.join(labels)}")

    if profile.cuisines:
        labels = [CUISINE_LABELS.get(c, c) for c in profile.cuisines]
        lines.append(f"• Предпочтения: {', '.join(labels)}")

    if profile.work_address:
        lines.append(f"• Работа: {profile.work_address}")

    if profile.home_address:
        lines.append(f"• Дом: {profile.home_address}")

    if profile.trusted_venues:
        lines.append(f"• Доверяю: {', '.join(profile.trusted_venues)}")

    if profile.notes:
        lines.append(f"• Заметки: {profile.notes}")

    if len(lines) == 1:
        lines.append("• Ничего конкретного — буду подбирать по запросу")

    return "\n".join(lines)
