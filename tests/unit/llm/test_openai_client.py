"""OpenAIResponsesClient against httpx.MockTransport: request body, parsing, error mapping."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from risk_radar.core.config import OpenAISettings
from risk_radar.core.errors import ConfigurationError, LLMUnavailableError, OperationTimeoutError
from risk_radar.llm.base import JsonSchemaFormat, LLMMessage
from risk_radar.llm.openai_client import OpenAIResponsesClient

FMT = JsonSchemaFormat(
    name="Answer",
    schema={
        "type": "object",
        "properties": {"label": {"type": "string"}},
        "required": ["label"],
        "additionalProperties": False,
    },
)
MSGS = [LLMMessage("user", "hi")]


def _settings(**kw: Any) -> OpenAISettings:
    """Return OpenAI settings with a fake key and no env file."""
    return OpenAISettings(_env_file=None, api_key="sk-test", **kw)


def _response(**over: Any) -> dict[str, Any]:
    """Return a realistic completed Responses-API body."""
    body: dict[str, Any] = {
        "id": "resp_123",
        "object": "response",
        "created_at": 1764590000,
        "status": "completed",
        "model": "gpt-6.2-sol",
        "output": [
            {"id": "rs_1", "type": "reasoning", "summary": []},
            {
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": '{"label":"x"}', "annotations": []}],
            },
        ],
        "incomplete_details": None,
        "error": None,
        "parallel_tool_calls": True,
        "tool_choice": "auto",
        "tools": [],
        "usage": {
            "input_tokens": 42,
            "input_tokens_details": {"cached_tokens": 7},
            "output_tokens": 9,
            "output_tokens_details": {"reasoning_tokens": 3},
            "total_tokens": 51,
        },
    }
    body.update(over)
    return body


def _client(handler, **kw: Any) -> OpenAIResponsesClient:
    """Build a client whose HTTP layer is a MockTransport."""
    return OpenAIResponsesClient(
        _settings(**kw), http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )


def _complete(client: OpenAIResponsesClient):
    """Call complete with the default inputs."""
    return client.complete(MSGS, response_format=FMT, max_output_tokens=300)


def test_completed_response_and_request_body() -> None:
    """A completed response is parsed and the request carries the strict format."""
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Capture the body and return a completed response."""
        seen.append(json.loads(request.content))
        return httpx.Response(200, json=_response())

    raw = _complete(_client(handler))
    assert raw.output_text == '{"label":"x"}'
    assert raw.status == "completed"
    assert raw.refusal is None
    assert raw.incomplete_reason is None
    assert (raw.usage.input_tokens, raw.usage.output_tokens, raw.usage.cached_tokens) == (42, 9, 7)
    assert raw.response_id == "resp_123"
    body = seen[0]
    assert body["model"] == "gpt-6.2-sol"
    assert body["store"] is False
    assert body["reasoning"] == {"effort": "low"}
    assert body["max_output_tokens"] == 300
    assert body["text"]["format"] == {
        "type": "json_schema",
        "name": "Answer",
        "schema": dict(FMT.schema),
        "strict": True,
    }
    assert body["input"] == [{"role": "user", "content": "hi"}]


def test_refusal_detected() -> None:
    """A refusal content item is surfaced as `refusal`."""
    output = [
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "refusal", "refusal": "I can't help with that."}],
        }
    ]
    raw = _complete(_client(lambda r: httpx.Response(200, json=_response(output=output))))
    assert raw.refusal == "I can't help with that."
    assert raw.output_text is None


def test_incomplete_detected() -> None:
    """An incomplete response reports its reason."""
    body = _response(status="incomplete", incomplete_details={"reason": "max_output_tokens"})
    raw = _complete(_client(lambda r: httpx.Response(200, json=body)))
    assert raw.status == "incomplete"
    assert raw.incomplete_reason == "max_output_tokens"


@pytest.mark.parametrize(
    ("status", "retryable"), [(429, True), (500, True), (401, False), (400, False), (404, False)]
)
def test_status_errors_mapped(status: int, retryable: bool) -> None:
    """HTTP errors map to LLMUnavailableError with the right retryability and status code."""
    body = {"error": {"message": "boom", "type": "x", "code": None, "param": None}}
    with pytest.raises(LLMUnavailableError) as info:
        _complete(_client(lambda r: httpx.Response(status, json=body)))
    assert info.value.retryable is retryable
    assert info.value.details["status_code"] == status
    assert "sk-test" not in str(info.value.to_dict())


def test_timeout_mapped() -> None:
    """A transport timeout maps to a retryable OperationTimeoutError."""

    def handler(request: httpx.Request) -> httpx.Response:
        """Simulate a read timeout."""
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(OperationTimeoutError) as info:
        _complete(_client(handler))
    assert info.value.retryable is True


def test_connection_error_mapped() -> None:
    """A connection failure maps to a retryable LLMUnavailableError."""

    def handler(request: httpx.Request) -> httpx.Response:
        """Simulate a refused connection."""
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(LLMUnavailableError) as info:
        _complete(_client(handler))
    assert info.value.retryable is True


def test_missing_key_raises() -> None:
    """No API key is a configuration error."""
    with pytest.raises(ConfigurationError):
        OpenAIResponsesClient(OpenAISettings(_env_file=None, api_key=None))


def test_model_property() -> None:
    """The model comes from settings."""
    assert _client(lambda r: httpx.Response(200, json=_response())).model == "gpt-6.2-sol"
