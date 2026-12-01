"""Fakes and fixtures for llm unit tests: scripted client, in-memory store, runner factory."""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from datetime import timedelta
from typing import Any

import pytest

from risk_radar.cache.backend import TheineCacheBackend
from risk_radar.cache.service import CacheService
from risk_radar.core.errors import DatabaseError
from risk_radar.core.resilience import CircuitBreaker, RetryPolicy
from risk_radar.llm.base import (
    CachedLLMResponse,
    JsonSchemaFormat,
    LLMAttemptRecord,
    LLMMessage,
    LLMRawResponse,
    TokenUsage,
)
from risk_radar.llm.runner import StructuredOutputRunner

MODEL = "gpt-6.2-sol"


def raw(text: str | None, **kwargs: Any) -> LLMRawResponse:
    """Build a completed raw response with the given output text."""
    defaults: dict[str, Any] = {
        "status": "completed",
        "model": MODEL,
        "latency_ms": 5,
        "usage": TokenUsage(10, 5, 0),
    }
    defaults.update(kwargs)
    return LLMRawResponse(output_text=text, **defaults)


class ScriptedLLMClient:
    """LLMClient fake that replays queued responses/exceptions and records every call."""

    def __init__(self, script: Sequence[LLMRawResponse | BaseException] = ()) -> None:
        """Queue the scripted outcomes."""
        self.script = list(script)
        self.calls: list[list[LLMMessage]] = []
        self.formats: list[JsonSchemaFormat] = []
        self.default: LLMRawResponse | None = None
        self.on_call: Callable[[], None] | None = None
        self._lock = threading.Lock()

    @property
    def model(self) -> str:
        """Return the fixed model name."""
        return MODEL

    def complete(
        self,
        messages: Sequence[LLMMessage],
        *,
        response_format: JsonSchemaFormat,
        max_output_tokens: int,
    ) -> LLMRawResponse:
        """Record the call and return/raise the next scripted item (or the default)."""
        with self._lock:
            self.calls.append(list(messages))
            self.formats.append(response_format)
            item = self.script.pop(0) if self.script else self.default
        if self.on_call is not None:
            self.on_call()
        if item is None:
            raise AssertionError("script exhausted")
        if isinstance(item, BaseException):
            raise item
        return item


class InMemoryCallStore:
    """LLMCallStore fake backed by dicts; can be told to fail with DatabaseError."""

    def __init__(self) -> None:
        """Start empty."""
        self.entries: dict[str, CachedLLMResponse] = {}
        self.hits: dict[str, int] = {}
        self.records: list[LLMAttemptRecord] = []
        self.fail = False
        self._lock = threading.Lock()

    def _check(self) -> None:
        """Raise DatabaseError when failure mode is on."""
        if self.fail:
            raise DatabaseError("store down")

    def get_cached(self, cache_key: str) -> str | None:
        """Return stored JSON for a key."""
        self._check()
        entry = self.entries.get(cache_key)
        return entry.response_json if entry else None

    def put_cached(self, entry: CachedLLMResponse) -> None:
        """Store an entry."""
        self._check()
        self.entries[entry.cache_key] = entry

    def touch_hit(self, cache_key: str) -> None:
        """Count a hit."""
        self._check()
        self.hits[cache_key] = self.hits.get(cache_key, 0) + 1

    def record_attempt(self, record: LLMAttemptRecord) -> None:
        """Append a record."""
        self._check()
        with self._lock:
            self.records.append(record)


@pytest.fixture
def client() -> ScriptedLLMClient:
    """Return an empty scripted client."""
    return ScriptedLLMClient()


@pytest.fixture
def store() -> InMemoryCallStore:
    """Return an empty in-memory store."""
    return InMemoryCallStore()


@pytest.fixture
def cache() -> CacheService:
    """Return a real in-process cache service."""
    return CacheService(TheineCacheBackend(1000), default_ttl=timedelta(minutes=5))


@pytest.fixture
def sleeps() -> list[float]:
    """Collect retry sleeps instead of sleeping."""
    return []


@pytest.fixture
def make_runner(
    client: ScriptedLLMClient,
    cache: CacheService,
    store: InMemoryCallStore,
    sleeps: list[float],
) -> Callable[..., StructuredOutputRunner]:
    """Return a factory building a runner around the shared fakes."""

    def factory(**overrides: Any) -> StructuredOutputRunner:
        """Build a runner; keyword overrides replace defaults."""
        kwargs: dict[str, Any] = {
            "prompt_version": "v1",
            "reasoning_effort": "low",
            "breaker": CircuitBreaker("test", failure_threshold=5),
            "transport_retry": RetryPolicy(max_attempts=3, sleep=sleeps.append),
            "cache_ttl": timedelta(minutes=5),
            "max_output_tokens": 500,
        }
        kwargs.update(overrides)
        return StructuredOutputRunner(client, cache, store, **kwargs)

    return factory


@pytest.fixture
def make_raw() -> Callable[..., LLMRawResponse]:
    """Return the raw-response builder."""
    return raw
