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


def get_client(*, api_key: str | None = None, base_url: str | None = None) -> OpenAI:
    global _client
    if _client is None:
        resolved_api_key = (api_key if api_key is not None else settings.OPENAI_API_KEY).strip()
        resolved_base_url = (base_url if base_url is not None else settings.OPENAI_API_BASE_URL).strip()

        if not resolved_api_key:
            raise RuntimeError("OPENAI_API_KEY not configured")
        # If a custom API base URL is configured, pass it to the client so
        # calls go to the configured base (useful for proxies, vendor APIs,
        # or local OpenAI-compatible endpoints). Do not pass an empty string.
        if resolved_base_url:
            _client = OpenAI(api_key=resolved_api_key, base_url=resolved_base_url, timeout=OPENAI_TIMEOUT)
        else:
            _client = OpenAI(api_key=resolved_api_key, timeout=OPENAI_TIMEOUT)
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
    api_key: str | None = None,
    base_url: str | None = None,
    schema_name: str = "structured_response",
) -> dict:
    """Call OpenAI with structured output (JSON schema enforcement).

    Retries up to 3 times on timeout/connection errors with exponential backoff.
    Returns parsed dict from model response.
    Raises ValueError if response cannot be parsed.
    """
    client = get_client(api_key=api_key, base_url=base_url)

    response = client.chat.completions.create(
        model=model,
        temperature=temperature,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": schema_name,
                "strict": True,
                "schema": json_schema,
            },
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
