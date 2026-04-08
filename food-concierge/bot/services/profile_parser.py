import json
import logging
from dataclasses import dataclass, field

import anthropic
import config

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """Ты помощник, который извлекает структурированный профиль пользователя из свободного текста.

Верни JSON строго в этом формате:
{
  "restrictions": [],        // список строк из допустимых значений: "Без глютена", "Без лактозы", "Вегетарианское", "Веганское", "Без орехов", "Халяль", "Кошерное", "Без сахара"
  "cuisines": [],            // список строк из допустимых значений: "Русская", "Итальянская", "Японская", "Грузинская", "Узбекская", "Китайская", "Корейская", "Мексиканская", "Индийская", "Тайская", "Французская", "Американская", "Вьетнамская"
  "work_address": null,      // строка или null — адрес работы
  "home_address": null,      // строка или null — адрес дома
  "trusted_venues": [],      // список названий заведений которым доверяет пользователь
  "notes": null              // строка или null — всё остальное важное
}

Правила:
- Только JSON, без пояснений
- Используй ТОЛЬКО значения из допустимых списков выше, точно как написано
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
        lines.append(f"• Ограничения: {', '.join(profile.restrictions)}")

    if profile.cuisines:
        lines.append(f"• Предпочтения: {', '.join(profile.cuisines)}")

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
