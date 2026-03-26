import anthropic
import config


async def get_recommendation(system_prompt: str, user_context: str) -> str:
    """
    Send request to Claude via management console proxy.
    Returns response text.
    """
    client = anthropic.AsyncAnthropic(
        api_key=config.CLAUDE_PROXY_API_KEY,
        base_url=config.CLAUDE_PROXY_BASE_URL,
        default_headers={"X-Claude-Key": config.CLAUDE_PROXY_API_KEY},
    )

    message = await client.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=2000,
        system=system_prompt,
        messages=[{"role": "user", "content": user_context}],
    )

    return message.content[0].text
