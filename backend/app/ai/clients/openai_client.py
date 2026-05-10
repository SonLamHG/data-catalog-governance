"""OpenAI client wrapper for structured output calls."""

import json
import logging

from openai import OpenAI, APITimeoutError, APIConnectionError
from typing import Optional
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.core.config import settings

log = logging.getLogger(__name__)

_client: Optional[OpenAI] = None

# Timeout in seconds for a single OpenAI API call
OPENAI_TIMEOUT = 30.0


def get_client() -> OpenAI:
    global _client
    if _client is None:
        if not settings.OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY not configured")
        # If a custom API base URL is configured, pass it to the client so
        # calls go to the configured base (useful for proxies, vendor APIs,
        # or local OpenAI-compatible endpoints). Do not pass an empty string.
        if settings.OPENAI_API_BASE_URL:
            _client = OpenAI(api_key=settings.OPENAI_API_KEY, base_url=settings.OPENAI_API_BASE_URL, timeout=OPENAI_TIMEOUT)
        else:
            _client = OpenAI(api_key=settings.OPENAI_API_KEY, timeout=OPENAI_TIMEOUT)
    return _client


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type((APITimeoutError, APIConnectionError)),
    reraise=True,
)
def call_structured(
    *,
    system_prompt: str,
    user_prompt: str,
    json_schema: dict,
    model: str = "gpt-4o",
    temperature: float = 0.3,
) -> dict:
    """Call OpenAI with structured output (JSON schema enforcement).

    Retries up to 3 times on timeout/connection errors with exponential backoff.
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
        log.error("Failed to parse OpenAI response: %s", content[:200])
        raise ValueError(f"Invalid JSON from OpenAI: {e}") from e

    return result
