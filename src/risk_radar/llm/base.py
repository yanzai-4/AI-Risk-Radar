"""LLM client, call-store and structured-output port abstractions (shared contract)."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Generic, Literal, Protocol, TypeVar

from pydantic import BaseModel

TModel = TypeVar("TModel", bound=BaseModel)

Role = Literal["system", "developer", "user", "assistant"]

#: A business-rule validator: raise ValueError with a reason the model can act on.
OutputValidator = Callable[[TModel], None]


@dataclass(frozen=True, slots=True)
class LLMMessage:
    """One input message."""

    role: Role
    content: str

    def to_dict(self) -> dict[str, str]:
        """Return the Responses-API input item for this message."""
        return {"role": self.role, "content": self.content}


@dataclass(frozen=True, slots=True)
class JsonSchemaFormat:
    """Strict JSON-schema response format sent as `text.format`."""

    name: str
    schema: Mapping[str, Any]
    strict: bool = True


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """Token accounting of one call."""

    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0


@dataclass(frozen=True, slots=True)
class LLMRawResponse:
    """Provider-neutral raw result of one completion call (no parsing applied)."""

    output_text: str | None
    status: str
    model: str
    latency_ms: int
    refusal: str | None = None
    incomplete_reason: str | None = None
    usage: TokenUsage = field(default_factory=TokenUsage)
    response_id: str | None = None


class LLMClient(Protocol):
    """Transport to an LLM provider; raises core.errors types, never provider exceptions."""

    @property
    def model(self) -> str:
        """Return the fixed model identifier."""
        ...

    def complete(
        self,
        messages: Sequence[LLMMessage],
        *,
        response_format: JsonSchemaFormat,
        max_output_tokens: int,
    ) -> LLMRawResponse:
        """Run one completion constrained to `response_format`."""
        ...


class AttemptStatus(StrEnum):
    """Outcome of one LLM call attempt."""

    SUCCESS = "success"
    FORMAT_ERROR = "format_error"
    REFUSAL = "refusal"
    INCOMPLETE = "incomplete"
    TRANSPORT_ERROR = "transport_error"
    CIRCUIT_OPEN = "circuit_open"


@dataclass(frozen=True, slots=True)
class CachedLLMResponse:
    """A validated structured output stored in the persistent (L2) cache."""

    cache_key: str
    purpose: str
    model: str
    schema_name: str
    prompt_version: str
    response_json: str


@dataclass(frozen=True, slots=True)
class LLMAttemptRecord:
    """Audit record of one LLM call attempt."""

    call_id: str
    cache_key: str
    purpose: str
    model: str
    attempt: int
    status: AttemptStatus
    latency_ms: int
    request_messages: Sequence[Mapping[str, str]]
    usage: TokenUsage | None = None
    error: Mapping[str, Any] | None = None
    response_text: str | None = None


class LLMCallStore(Protocol):
    """Persistent L2 cache and attempt log for LLM calls."""

    def get_cached(self, cache_key: str) -> str | None:
        """Return the cached response JSON for a key, or None."""
        ...

    def put_cached(self, entry: CachedLLMResponse) -> None:
        """Insert or replace a cache entry (idempotent)."""
        ...

    def touch_hit(self, cache_key: str) -> None:
        """Increment the hit counter and last-hit time of a cache entry."""
        ...

    def record_attempt(self, record: LLMAttemptRecord) -> None:
        """Append an attempt record."""
        ...


@dataclass(frozen=True, slots=True)
class StructuredResult(Generic[TModel]):
    """A validated structured output plus how it was obtained."""

    value: TModel
    model: str
    attempts: int
    cache_hit: Literal["l1", "l2"] | None = None
    call_ids: tuple[str, ...] = ()


class StructuredOutputPort(Protocol):
    """What services use to obtain validated structured outputs from the LLM."""

    @property
    def available(self) -> bool:
        """Return False when no LLM is configured (callers should use offline fallbacks)."""
        ...

    def run(
        self,
        *,
        purpose: str,
        schema: type[TModel],
        messages: Sequence[LLMMessage],
        validators: Sequence[OutputValidator[TModel]] = (),
        use_cache: bool = True,
    ) -> StructuredResult[TModel]:
        """Return a schema- and validator-checked output, using caches and format retries.

        Raises LLMUnavailableError, CircuitOpenError, LLMFormatError or LLMRefusalError.
        """
        ...
