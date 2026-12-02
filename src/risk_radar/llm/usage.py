"""Public-traffic AI limits: per-client hourly quotas, a daily LLM budget and the guarded port.

All counters live in process memory: the API runs as one uvicorn worker, so one guard sees every
request. Counters reset on restart (acceptable: limits only protect cost, not correctness).
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from enum import StrEnum

from risk_radar.core.config import AiLimitSettings
from risk_radar.core.errors import LLMUnavailableError
from risk_radar.core.logging import get_logger, kv
from risk_radar.llm.base import (
    LLMMessage,
    OutputValidator,
    StructuredOutputPort,
    StructuredResult,
    TModel,
)

_logger = get_logger(__name__)

#: Response `notice` value telling the client that AI was skipped because of a usage limit.
AI_LIMIT_NOTICE = "ai_limit"
SECONDS_PER_DAY = 86_400
#: Admissions between sweeps that drop clients with no hit inside the window.
SWEEP_EVERY = 1024


class UsageKind(StrEnum):
    """Which public endpoint an admission is for."""

    ASSESSMENT = "assessment"
    CHAT = "chat"


class Admission:
    """Per-request AI decision; `limited` turns True when a limit denies or stops LLM use."""

    __slots__ = ("limited",)

    def __init__(self, limited: bool) -> None:
        """Record whether the request starts out limited."""
        self.limited = limited


class AiUsageGuard:
    """Thread-safe in-process limiter: sliding hourly window per client, fixed UTC-day budget."""

    def __init__(self, settings: AiLimitSettings, *, now: Callable[[], float] = time.time) -> None:
        """Store the limits and the time source (seconds since the epoch)."""
        self._settings = settings
        self._now = now
        self._lock = threading.Lock()
        self._hits: dict[tuple[UsageKind, str], deque[float]] = {}
        self._admissions = 0
        self._day = -1
        self._calls_today = 0
        self._scope: ContextVar[Admission | None] = ContextVar("ai_admission", default=None)

    def _quota(self, kind: UsageKind) -> int:
        """Return the hourly per-client quota of one endpoint kind."""
        if kind is UsageKind.ASSESSMENT:
            return self._settings.assessments_per_hour
        return self._settings.chat_messages_per_hour

    def _roll_day(self, now: float) -> None:
        """Reset the daily counter when the UTC day changed (caller holds the lock)."""
        day = int(now // SECONDS_PER_DAY)
        if day != self._day:
            self._day = day
            self._calls_today = 0

    def _sweep(self, cutoff: float) -> None:
        """Drop clients whose newest hit is older than the window (caller holds the lock)."""
        stale = [key for key, hits in self._hits.items() if not hits or hits[-1] <= cutoff]
        for key in stale:
            del self._hits[key]

    def _take(self, kind: UsageKind, client: str) -> bool:
        """Record one AI-eligible request; return False when the client or site is over limit."""
        now = self._now()
        cutoff = now - self._settings.window_seconds
        with self._lock:
            self._roll_day(now)
            self._admissions += 1
            if self._admissions % SWEEP_EVERY == 0:
                self._sweep(cutoff)
            if self._calls_today >= self._settings.llm_calls_per_day:
                return False
            hits = self._hits.setdefault((kind, client), deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self._quota(kind):
                return False
            hits.append(now)
            return True

    @contextmanager
    def admit(self, kind: UsageKind, client: str) -> Iterator[Admission]:
        """Decide whether this request may use the LLM and scope the decision to the context."""
        admission = Admission(limited=not self._take(kind, client))
        if admission.limited:
            _logger.warning("ai usage limit reached; using offline path", extra=kv(kind=kind.value))
        token = self._scope.set(admission)
        try:
            yield admission
        finally:
            self._scope.reset(token)

    def llm_allowed(self) -> bool:
        """Return False inside a limited request or once today's budget is spent."""
        admission = self._scope.get()
        if admission is not None and admission.limited:
            return False
        with self._lock:
            self._roll_day(self._now())
            return self._calls_today < self._settings.llm_calls_per_day

    def consume_call(self) -> bool:
        """Count one LLM call against today's budget; False (and mark the request) when spent."""
        with self._lock:
            self._roll_day(self._now())
            allowed = self._calls_today < self._settings.llm_calls_per_day
            if allowed:
                self._calls_today += 1
        if not allowed:
            admission = self._scope.get()
            if admission is not None:
                admission.limited = True
        return allowed


class GuardedStructuredOutput:
    """StructuredOutputPort decorator that reports unavailable and refuses calls over the limits."""

    def __init__(self, inner: StructuredOutputPort, guard: AiUsageGuard) -> None:
        """Wrap `inner` with `guard`."""
        self._inner = inner
        self._guard = guard

    @property
    def available(self) -> bool:
        """Return True when the wrapped LLM is configured and the limits allow a call."""
        return self._inner.available and self._guard.llm_allowed()

    def run(
        self,
        *,
        purpose: str,
        schema: type[TModel],
        messages: Sequence[LLMMessage],
        validators: Sequence[OutputValidator[TModel]] = (),
        use_cache: bool = True,
    ) -> StructuredResult[TModel]:
        """Delegate one call when the daily budget allows it, else raise LLMUnavailableError."""
        if not self._guard.consume_call():
            raise LLMUnavailableError(
                "daily AI budget reached", details={"purpose": purpose}, retryable=False
            )
        return self._inner.run(
            purpose=purpose,
            schema=schema,
            messages=messages,
            validators=validators,
            use_cache=use_cache,
        )


__all__ = [
    "AI_LIMIT_NOTICE",
    "Admission",
    "AiUsageGuard",
    "GuardedStructuredOutput",
    "UsageKind",
]
