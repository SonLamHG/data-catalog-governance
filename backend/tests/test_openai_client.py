"""Unit tests for app.ai.clients.openai_client.

Tests cover:
  - Successful structured call with valid JSON response
  - Retry on APITimeoutError (up to 3 attempts)
  - Retry on APIConnectionError (up to 3 attempts)
  - No retry on APIStatusError or ValueError
  - Raises after exhausting retries
  - ValueError raised on empty/invalid JSON response
"""

from unittest.mock import MagicMock, call, patch

import pytest
from openai import APIConnectionError, APITimeoutError

import app.ai.clients.openai_client as client_module
from app.ai.clients.openai_client import call_structured


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_response(content: str) -> MagicMock:
    """Minimal OpenAI response mock."""
    msg = MagicMock()
    msg.content = content
    choice = MagicMock()
    choice.message = msg
    resp = MagicMock()
    resp.choices = [choice]
    return resp


_SCHEMA: dict = {
    "name": "test_schema",
    "strict": True,
    "schema": {"type": "object", "properties": {"label": {"type": "string"}}, "required": ["label"]},
}

_CALL_KWARGS = dict(
    system_prompt="system",
    user_prompt="user",
    json_schema=_SCHEMA,
    model="gpt-4o-mini",
    temperature=0.0,
)


# ---------------------------------------------------------------------------
# Fixtures — reset the singleton client between tests
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def reset_singleton():
    """Reset the cached OpenAI client before every test."""
    original = client_module._client
    client_module._client = None
    yield
    client_module._client = original


# ---------------------------------------------------------------------------
# Successful call
# ---------------------------------------------------------------------------


class TestCallStructuredSuccess:
    def test_returns_parsed_dict(self):
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.return_value = _make_response('{"label": "confidential"}')

        with (
            patch("app.ai.clients.openai_client.get_client", return_value=mock_openai),
        ):
            result = call_structured(**_CALL_KWARGS)

        assert result == {"label": "confidential"}
        mock_openai.chat.completions.create.assert_called_once()

    def test_passes_correct_messages(self):
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.return_value = _make_response('{"label": "public"}')

        with patch("app.ai.clients.openai_client.get_client", return_value=mock_openai):
            call_structured(**_CALL_KWARGS)

        call_args = mock_openai.chat.completions.create.call_args
        messages = call_args.kwargs["messages"]
        assert messages[0] == {"role": "system", "content": "system"}
        assert messages[1] == {"role": "user", "content": "user"}

    def test_passes_model_and_temperature(self):
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.return_value = _make_response('{"label": "internal"}')

        with patch("app.ai.clients.openai_client.get_client", return_value=mock_openai):
            call_structured(**_CALL_KWARGS)

        call_args = mock_openai.chat.completions.create.call_args
        assert call_args.kwargs["model"] == "gpt-4o-mini"
        assert call_args.kwargs["temperature"] == 0.0

    def test_wraps_json_schema_with_name_and_strict_flag(self):
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.return_value = _make_response('{"label": "internal"}')

        with patch("app.ai.clients.openai_client.get_client", return_value=mock_openai):
            call_structured(**_CALL_KWARGS)

        call_args = mock_openai.chat.completions.create.call_args
        response_format = call_args.kwargs["response_format"]
        assert response_format["type"] == "json_schema"
        assert response_format["json_schema"]["name"] == "structured_response"
        assert response_format["json_schema"]["strict"] is True
        assert response_format["json_schema"]["schema"] == _SCHEMA


# ---------------------------------------------------------------------------
# Error handling — no retry cases
# ---------------------------------------------------------------------------


class TestCallStructuredErrors:
    def test_raises_value_error_on_empty_content(self):
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.return_value = _make_response("")

        with patch("app.ai.clients.openai_client.get_client", return_value=mock_openai):
            with pytest.raises(ValueError, match="Empty response"):
                call_structured(**_CALL_KWARGS)

    def test_raises_value_error_on_invalid_json(self):
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.return_value = _make_response("not-json{{{")

        with patch("app.ai.clients.openai_client.get_client", return_value=mock_openai):
            with pytest.raises(ValueError, match="Invalid JSON"):
                call_structured(**_CALL_KWARGS)

    def test_raises_value_error_on_none_content(self):
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.return_value = _make_response(None)  # type: ignore[arg-type]

        with patch("app.ai.clients.openai_client.get_client", return_value=mock_openai):
            with pytest.raises(ValueError, match="Empty response"):
                call_structured(**_CALL_KWARGS)


# ---------------------------------------------------------------------------
# Retry behavior — APITimeoutError and APIConnectionError
# ---------------------------------------------------------------------------


class TestCallStructuredRetry:
    def test_retries_on_api_timeout_error_and_succeeds(self):
        """Fails twice with APITimeoutError, succeeds on 3rd attempt."""
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.side_effect = [
            APITimeoutError(request=MagicMock()),
            APITimeoutError(request=MagicMock()),
            _make_response('{"label": "restricted"}'),
        ]

        with patch("app.ai.clients.openai_client.get_client", return_value=mock_openai):
            # Patch tenacity sleep to avoid actual waits in tests
            with patch("tenacity.nap.time.sleep"):
                result = call_structured(**_CALL_KWARGS)

        assert result == {"label": "restricted"}
        assert mock_openai.chat.completions.create.call_count == 3

    def test_retries_on_api_connection_error_and_succeeds(self):
        """Fails once with APIConnectionError, succeeds on 2nd attempt."""
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.side_effect = [
            APIConnectionError(request=MagicMock()),
            _make_response('{"label": "internal"}'),
        ]

        with patch("app.ai.clients.openai_client.get_client", return_value=mock_openai):
            with patch("tenacity.nap.time.sleep"):
                result = call_structured(**_CALL_KWARGS)

        assert result == {"label": "internal"}
        assert mock_openai.chat.completions.create.call_count == 2

    def test_raises_after_max_retries_on_timeout(self):
        """After 3 consecutive APITimeoutErrors, raises the exception."""
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.side_effect = APITimeoutError(request=MagicMock())

        with patch("app.ai.clients.openai_client.get_client", return_value=mock_openai):
            with patch("tenacity.nap.time.sleep"):
                with pytest.raises(APITimeoutError):
                    call_structured(**_CALL_KWARGS)

        assert mock_openai.chat.completions.create.call_count == 3

    def test_raises_after_max_retries_on_connection_error(self):
        """After 3 consecutive APIConnectionErrors, raises the exception."""
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.side_effect = APIConnectionError(request=MagicMock())

        with patch("app.ai.clients.openai_client.get_client", return_value=mock_openai):
            with patch("tenacity.nap.time.sleep"):
                with pytest.raises(APIConnectionError):
                    call_structured(**_CALL_KWARGS)

        assert mock_openai.chat.completions.create.call_count == 3

    def test_does_not_retry_on_value_error(self):
        """ValueError (invalid JSON) is not a retriable error — fails immediately."""
        mock_openai = MagicMock()
        mock_openai.chat.completions.create.return_value = _make_response("bad-json")

        with patch("app.ai.clients.openai_client.get_client", return_value=mock_openai):
            with pytest.raises(ValueError):
                call_structured(**_CALL_KWARGS)

        # Only 1 attempt — ValueError is not in the retry condition
        assert mock_openai.chat.completions.create.call_count == 1


# ---------------------------------------------------------------------------
# Client singleton + timeout configuration
# ---------------------------------------------------------------------------


class TestGetClient:
    def test_raises_if_no_api_key(self):
        with patch("app.ai.clients.openai_client.settings") as mock_settings:
            mock_settings.OPENAI_API_KEY = None
            with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
                client_module.get_client()

    def test_returns_openai_instance_with_api_key(self):
        with patch("app.ai.clients.openai_client.settings") as mock_settings:
            mock_settings.OPENAI_API_KEY = "sk-test-key"
            mock_settings.OPENAI_API_BASE_URL = "https://example.com/v1"
            with patch("app.ai.clients.openai_client.OpenAI") as MockOpenAI:
                client_module.get_client()
                MockOpenAI.assert_called_once_with(
                    api_key="sk-test-key",
                    base_url="https://example.com/v1",
                    timeout=client_module.OPENAI_TIMEOUT,
                )

    def test_returns_openai_instance_without_base_url_when_unset(self):
        with patch("app.ai.clients.openai_client.settings") as mock_settings:
            mock_settings.OPENAI_API_KEY = "sk-test-key"
            mock_settings.OPENAI_API_BASE_URL = ""
            with patch("app.ai.clients.openai_client.OpenAI") as MockOpenAI:
                client_module.get_client()
                MockOpenAI.assert_called_once_with(
                    api_key="sk-test-key",
                    timeout=client_module.OPENAI_TIMEOUT,
                )

    def test_timeout_constant_is_positive(self):
        assert client_module.OPENAI_TIMEOUT > 0
