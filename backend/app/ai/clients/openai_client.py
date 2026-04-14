"""OpenAI client wrapper for structured output calls."""

import json
import logging

from openai import OpenAI

from app.core.config import settings

log = logging.getLogger(__name__)

_client: OpenAI | None = None


def get_client() -> OpenAI:
    global _client
    if _client is None:
        if not settings.OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY not configured")
        _client = OpenAI(api_key=settings.OPENAI_API_KEY)
    return _client


def call_structured(
    *,
    system_prompt: str,
    user_prompt: str,
    json_schema: dict,
    model: str = "gpt-4o",
    temperature: float = 0.3,
) -> dict:
    """Call OpenAI with structured output (JSON schema enforcement).

    Returns parsed dict from model response.
    Raises ValueError if response cannot be parsed.
    """
    client = get_client()

    response = client.chat.completions.create(
        model=model,
        temperature=temperature,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": json_schema,
        },
    )

    content = response.choices[0].message.content
    if not content:
        raise ValueError("Empty response from OpenAI")

    try:
        result = json.loads(content)
    except json.JSONDecodeError as e:
        log.error(f"Failed to parse OpenAI response: {content[:200]}")
        raise ValueError(f"Invalid JSON from OpenAI: {e}") from e

    return result
