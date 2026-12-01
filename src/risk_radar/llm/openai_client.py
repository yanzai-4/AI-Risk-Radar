"""OpenAI Responses-API transport implementing LLMClient (no retries: those are the runner's)."""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Any

import httpx
import openai

from risk_radar.core.config import OpenAISettings
from risk_radar.core.errors import ConfigurationError, LLMUnavailableError, OperationTimeoutError
from risk_radar.core.logging import get_logger, kv
from risk_radar.llm.base import JsonSchemaFormat, LLMMessage, LLMRawResponse, TokenUsage

_logger = get_logger(__name__)

_RETRYABLE_STATUS_ERRORS = (openai.RateLimitError, openai.InternalServerError)


class OpenAIResponsesClient:
    """Calls `responses.create` with a strict JSON schema and maps SDK errors to domain errors."""

    def __init__(
        self, settings: OpenAISettings, *, http_client: httpx.Client | None = None
    ) -> None:
        """Create the SDK client; raise ConfigurationError when no API key is configured."""
        if settings.api_key is None:
            raise ConfigurationError("OPENAI_API_KEY is not set", details={"setting": "api_key"})
        self._settings = settings
        self._client = openai.OpenAI(
            api_key=settings.api_key.get_secret_value(),
            timeout=settings.timeout_seconds,
            max_retries=0,
            http_client=http_client,
        )

    @property
    def model(self) -> str:
        """Return the fixed model identifier."""
        return self._settings.model

    def complete(
        self,
        messages: Sequence[LLMMessage],
        *,
        response_format: JsonSchemaFormat,
        max_output_tokens: int,
    ) -> LLMRawResponse:
        """Run one strict structured-output completion and return the raw result."""
        start = time.perf_counter()
        try:
            response = self._client.responses.create(
                model=self._settings.model,
                input=[m.to_dict() for m in messages],  # type: ignore[misc]
                text={
                    "format": {
                        "type": "json_schema",
                        "name": response_format.name,
                        "schema": dict(response_format.schema),
                        "strict": response_format.strict,
                    }
                },
                reasoning={"effort": self._settings.reasoning_effort},
                max_output_tokens=max_output_tokens,
                store=False,
            )
        except openai.APITimeoutError as exc:
            raise OperationTimeoutError(
                "OpenAI request timed out",
                details={"timeout_seconds": self._settings.timeout_seconds},
            ) from exc
        except openai.APIConnectionError as exc:
            raise LLMUnavailableError(
                "OpenAI connection failed", details={"error": str(exc)}
            ) from exc
        except _RETRYABLE_STATUS_ERRORS as exc:
            raise LLMUnavailableError(
                "OpenAI temporarily unavailable",
                details={"status_code": exc.status_code, "error": exc.message},
            ) from exc
        except openai.APIStatusError as exc:
            raise LLMUnavailableError(
                "OpenAI rejected the request",
                details={"status_code": exc.status_code, "error": exc.message},
                retryable=False,
            ) from exc
        latency_ms = int((time.perf_counter() - start) * 1000)
        raw = _to_raw(response, latency_ms)
        _logger.debug(
            "openai response received",
            extra=kv(status=raw.status, latency_ms=latency_ms, response_id=raw.response_id),
        )
        return raw


def _to_raw(response: Any, latency_ms: int) -> LLMRawResponse:
    """Convert an SDK Response object into a provider-neutral LLMRawResponse."""
    refusal: str | None = None
    for item in response.output or ():
        for content in getattr(item, "content", None) or ():
            if getattr(content, "type", None) == "refusal":
                refusal = content.refusal
    incomplete = response.incomplete_details
    usage = response.usage
    token_usage = TokenUsage()
    if usage is not None:
        details = usage.input_tokens_details
        token_usage = TokenUsage(
            input_tokens=usage.input_tokens or 0,
            output_tokens=usage.output_tokens or 0,
            cached_tokens=(details.cached_tokens or 0) if details is not None else 0,
        )
    return LLMRawResponse(
        output_text=response.output_text or None,
        status=str(response.status or "completed"),
        model=response.model,
        latency_ms=latency_ms,
        refusal=refusal,
        incomplete_reason=incomplete.reason if incomplete is not None else None,
        usage=token_usage,
        response_id=response.id,
    )
