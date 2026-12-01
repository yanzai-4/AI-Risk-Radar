"""StructuredOutputRunner: two-level cache, single-flight, breaker, transport and format retries."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Sequence
from datetime import timedelta
from functools import partial
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from risk_radar.cache.service import CacheService
from risk_radar.core.context import new_id
from risk_radar.core.errors import (
    CircuitOpenError,
    DatabaseError,
    InputValidationError,
    LLMFormatError,
    LLMRefusalError,
    OperationTimeoutError,
    RiskRadarError,
)
from risk_radar.core.hashing import fingerprint
from risk_radar.core.logging import get_logger, kv
from risk_radar.core.resilience import CircuitBreaker, KeyedLock, RetryPolicy
from risk_radar.llm.base import (
    AttemptStatus,
    CachedLLMResponse,
    JsonSchemaFormat,
    LLMAttemptRecord,
    LLMCallStore,
    LLMClient,
    LLMMessage,
    LLMRawResponse,
    OutputValidator,
    StructuredResult,
    TModel,
)
from risk_radar.llm.schema import strict_schema_for

_logger = get_logger(__name__)

CACHE_NAMESPACE = "llm"
MAX_ECHOED_OUTPUT_CHARS = 4000


class _OutputRejectedError(Exception):
    """Internal signal: one attempt produced unusable output (status + reason)."""

    def __init__(self, status: AttemptStatus, reason: str) -> None:
        """Store the attempt status and the reason shown to the model."""
        super().__init__(reason)
        self.status = status
        self.reason = reason


class StructuredOutputRunner:
    """Obtains schema- and validator-checked outputs with caching, retries and auditing."""

    def __init__(
        self,
        client: LLMClient,
        cache: CacheService,
        store: LLMCallStore,
        *,
        prompt_version: str,
        reasoning_effort: str,
        breaker: CircuitBreaker,
        transport_retry: RetryPolicy,
        format_retries: int = 3,
        max_concurrency: int = 4,
        cache_ttl: timedelta,
        max_output_tokens: int,
        lock_timeout_seconds: float = 120.0,
    ) -> None:
        """Wire collaborators and limits; nothing is called at construction time."""
        if format_retries < 0:
            raise ValueError("format_retries must be >= 0")
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be >= 1")
        self._client = client
        self._cache = cache
        self._store = store
        self._prompt_version = prompt_version
        self._reasoning_effort = reasoning_effort
        self._breaker = breaker
        self._transport_retry = transport_retry
        self._format_retries = format_retries
        self._max_concurrency = max_concurrency
        self._semaphore = threading.BoundedSemaphore(max_concurrency)
        self._cache_ttl = cache_ttl
        self._max_output_tokens = max_output_tokens
        self._lock_timeout = lock_timeout_seconds
        self._locks = KeyedLock()

    @property
    def available(self) -> bool:
        """Return True: an LLM client is configured."""
        return True

    def cache_key(
        self, *, purpose: str, schema: type[BaseModel], messages: Sequence[LLMMessage]
    ) -> str:
        """Return the deterministic cache key of a request."""
        return self._cache_key(purpose, strict_schema_for(schema), messages)

    def _cache_key(
        self, purpose: str, fmt: JsonSchemaFormat, messages: Sequence[LLMMessage]
    ) -> str:
        """Hash every input that can change the output."""
        return fingerprint(
            {
                "model": self._client.model,
                "purpose": purpose,
                "schema_name": fmt.name,
                "schema": fmt.schema,
                "messages": [m.to_dict() for m in messages],
                "prompt_version": self._prompt_version,
                "reasoning_effort": self._reasoning_effort,
                "max_output_tokens": self._max_output_tokens,
            }
        )

    def run(
        self,
        *,
        purpose: str,
        schema: type[TModel],
        messages: Sequence[LLMMessage],
        validators: Sequence[OutputValidator[TModel]] = (),
        use_cache: bool = True,
    ) -> StructuredResult[TModel]:
        """Return a validated output from L1, L2 or the LLM (with format retries)."""
        if not purpose or not purpose.strip():
            raise InputValidationError("purpose must be non-empty")
        if not messages:
            raise InputValidationError("messages must be non-empty", details={"purpose": purpose})
        fmt = strict_schema_for(schema)
        key = self._cache_key(purpose, fmt, messages)
        if use_cache:
            hit = self._lookup(key, purpose, schema, validators)
            if hit is not None:
                return hit
        with self._locks.hold(key, timeout_seconds=self._lock_timeout):
            if use_cache:
                hit = self._lookup(key, purpose, schema, validators)
                if hit is not None:
                    return hit
            return self._generate(key, purpose, schema, fmt, messages, validators)

    # ------------------------------------------------------------------ caches

    def _lookup(
        self,
        key: str,
        purpose: str,
        schema: type[TModel],
        validators: Sequence[OutputValidator[TModel]],
    ) -> StructuredResult[TModel] | None:
        """Return a validated L1 or L2 hit, or None on a miss or stale entry."""
        cached, found = self._cache.get(CACHE_NAMESPACE, key)
        if found:
            value = self._revalidate(cached, key, purpose, schema, validators, "l1")
            if value is not None:
                _logger.debug("llm cache hit", extra=kv(purpose=purpose, cache="l1"))
                return StructuredResult(value, self._client.model, 0, "l1")
        text = self._safe_store(lambda: self._store.get_cached(key), "get_cached", purpose)
        if text is None:
            return None
        value = self._revalidate(text, key, purpose, schema, validators, "l2")
        if value is None:
            return None
        self._safe_store(lambda: self._store.touch_hit(key), "touch_hit", purpose)
        self._cache.set(CACHE_NAMESPACE, key, text, ttl=self._cache_ttl)
        _logger.debug("llm cache hit", extra=kv(purpose=purpose, cache="l2"))
        return StructuredResult(value, self._client.model, 0, "l2")

    def _revalidate(
        self,
        text: Any,
        key: str,
        purpose: str,
        schema: type[TModel],
        validators: Sequence[OutputValidator[TModel]],
        level: Literal["l1", "l2"],
    ) -> TModel | None:
        """Parse and validate cached JSON; log WARNING and return None when stale."""
        try:
            return _parse(text, schema, validators)
        except _OutputRejectedError as exc:
            _logger.warning(
                "stale llm cache entry ignored: %s",
                exc.reason,
                extra=kv(purpose=purpose, cache=level, cache_key=key),
            )
            return None

    def _safe_store(self, fn: Callable[[], Any], operation: str, purpose: str) -> Any:
        """Run a store operation; a DatabaseError is logged and turned into None."""
        try:
            return fn()
        except DatabaseError as exc:
            _logger.warning(
                "llm store %s failed, continuing: %s",
                operation,
                exc,
                extra=kv(purpose=purpose, operation=operation),
            )
            return None

    # ------------------------------------------------------------------ generation

    def _generate(
        self,
        key: str,
        purpose: str,
        schema: type[TModel],
        fmt: JsonSchemaFormat,
        messages: Sequence[LLMMessage],
        validators: Sequence[OutputValidator[TModel]],
    ) -> StructuredResult[TModel]:
        """Call the LLM up to 1 + format_retries times until the output validates."""
        conversation = list(messages)
        call_ids: list[str] = []
        total_attempts = 1 + self._format_retries
        last_error = ""
        started = time.perf_counter()
        for attempt in range(1, total_attempts + 1):
            call_id = new_id()
            call_ids.append(call_id)
            request = [m.to_dict() for m in conversation]

            record = partial(self._record, call_id, key, purpose, attempt, request)

            attempt_start = time.perf_counter()
            try:
                raw = self._call(conversation, fmt, purpose)
            except CircuitOpenError as exc:
                record(AttemptStatus.CIRCUIT_OPEN, _ms_since(attempt_start), error=exc.to_dict())
                raise
            except RiskRadarError as exc:
                record(AttemptStatus.TRANSPORT_ERROR, _ms_since(attempt_start), error=exc.to_dict())
                raise
            if raw.refusal is not None:
                record(AttemptStatus.REFUSAL, raw.latency_ms, raw, {"refusal": raw.refusal})
                _logger.error("llm refused", extra=kv(purpose=purpose, attempt=attempt))
                raise LLMRefusalError(
                    "the model refused to answer",
                    details={"purpose": purpose, "refusal": raw.refusal, "attempt": attempt},
                )
            try:
                value = _parse_raw(raw, schema, validators)
            except _OutputRejectedError as exc:
                last_error = exc.reason
                record(exc.status, raw.latency_ms, raw, {"reason": exc.reason})
                _logger.warning(
                    "llm output rejected (attempt %d/%d): %s",
                    attempt,
                    total_attempts,
                    exc.reason,
                    extra=kv(purpose=purpose, attempt=attempt, status=exc.status.value),
                )
                conversation.extend(_correction(raw, exc.reason))
                continue
            record(AttemptStatus.SUCCESS, raw.latency_ms, raw)
            response_json = value.model_dump_json()
            entry = CachedLLMResponse(
                cache_key=key,
                purpose=purpose,
                model=raw.model,
                schema_name=fmt.name,
                prompt_version=self._prompt_version,
                response_json=response_json,
            )
            self._safe_store(partial(self._store.put_cached, entry), "put_cached", purpose)
            self._cache.set(CACHE_NAMESPACE, key, response_json, ttl=self._cache_ttl)
            _logger.info(
                "llm structured output obtained",
                extra=kv(
                    purpose=purpose,
                    attempts=attempt,
                    latency_ms=_ms_since(started),
                    input_tokens=raw.usage.input_tokens,
                    output_tokens=raw.usage.output_tokens,
                    cached_tokens=raw.usage.cached_tokens,
                    cache="miss",
                ),
            )
            return StructuredResult(value, raw.model, attempt, None, tuple(call_ids))
        _logger.error(
            "llm output invalid after %d attempts: %s",
            total_attempts,
            last_error,
            extra=kv(purpose=purpose, attempts=total_attempts),
        )
        raise LLMFormatError(
            "LLM output failed validation after all format retries",
            details={"purpose": purpose, "attempts": total_attempts, "last_error": last_error},
        )

    def _record(
        self,
        call_id: str,
        key: str,
        purpose: str,
        attempt: int,
        request: Sequence[dict[str, str]],
        status: AttemptStatus,
        latency_ms: int,
        raw: LLMRawResponse | None = None,
        error: dict[str, Any] | None = None,
    ) -> None:
        """Persist one attempt's audit record without failing the call."""
        rec = LLMAttemptRecord(
            call_id=call_id,
            cache_key=key,
            purpose=purpose,
            model=raw.model if raw else self._client.model,
            attempt=attempt,
            status=status,
            latency_ms=latency_ms,
            request_messages=request,
            usage=raw.usage if raw else None,
            error=error,
            response_text=raw.output_text if raw else None,
        )
        self._safe_store(partial(self._store.record_attempt, rec), "record_attempt", purpose)

    def _call(
        self, conversation: Sequence[LLMMessage], fmt: JsonSchemaFormat, purpose: str
    ) -> LLMRawResponse:
        """One bounded, breaker-guarded, transport-retried completion."""
        if not self._semaphore.acquire(timeout=self._lock_timeout):
            raise OperationTimeoutError(
                "timed out waiting for an LLM concurrency slot",
                details={
                    "purpose": purpose,
                    "max_concurrency": self._max_concurrency,
                    "timeout_seconds": self._lock_timeout,
                },
            )
        try:
            return self._breaker.call(
                lambda: self._transport_retry.call(
                    lambda: self._client.complete(
                        conversation,
                        response_format=fmt,
                        max_output_tokens=self._max_output_tokens,
                    ),
                    operation="llm.complete",
                    logger=_logger,
                )
            )
        finally:
            self._semaphore.release()


def _ms_since(start: float) -> int:
    """Return elapsed milliseconds since a perf_counter value."""
    return int((time.perf_counter() - start) * 1000)


def _parse_raw(
    raw: LLMRawResponse, schema: type[TModel], validators: Sequence[OutputValidator[TModel]]
) -> TModel:
    """Reject incomplete/empty responses, then parse and validate the output text."""
    if raw.status == "incomplete" or raw.incomplete_reason is not None:
        reason = raw.incomplete_reason or "unknown"
        raise _OutputRejectedError(
            AttemptStatus.INCOMPLETE,
            f"the response was incomplete ({reason}); return shorter, complete JSON",
        )
    if not raw.output_text or not raw.output_text.strip():
        raise _OutputRejectedError(AttemptStatus.FORMAT_ERROR, "the response was empty")
    return _parse(raw.output_text, schema, validators)


def _parse(
    text: Any, schema: type[TModel], validators: Sequence[OutputValidator[TModel]]
) -> TModel:
    """Run json.loads, schema validation and business validators; raise _OutputRejectedError."""
    if not isinstance(text, str):
        raise _OutputRejectedError(AttemptStatus.FORMAT_ERROR, "cached value is not a JSON string")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise _OutputRejectedError(AttemptStatus.FORMAT_ERROR, f"invalid JSON: {exc}") from exc
    try:
        value = schema.model_validate(data)
    except ValidationError as exc:
        raise _OutputRejectedError(
            AttemptStatus.FORMAT_ERROR, f"schema validation failed: {exc}"
        ) from exc
    for validator in validators:
        try:
            validator(value)
        except ValueError as exc:
            raise _OutputRejectedError(
                AttemptStatus.FORMAT_ERROR, f"business rule violated: {exc}"
            ) from exc
    return value


def _correction(raw: LLMRawResponse, reason: str) -> list[LLMMessage]:
    """Build the assistant echo plus the user correction request for the next attempt."""
    out: list[LLMMessage] = []
    if raw.output_text:
        out.append(LLMMessage("assistant", raw.output_text[:MAX_ECHOED_OUTPUT_CHARS]))
    out.append(
        LLMMessage(
            "user",
            "Your previous answer was rejected: "
            f"{reason}\nReturn only the corrected JSON object that satisfies the schema.",
        )
    )
    return out
