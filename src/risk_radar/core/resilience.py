"""Resilience primitives: retry policy, circuit breaker, deadline execution, per-key locks."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Hashable, Iterator
from concurrent.futures import Executor
from concurrent.futures import TimeoutError as FutureTimeoutError
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TypeVar

from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

from risk_radar.core.context import with_current_context
from risk_radar.core.errors import (
    CircuitOpenError,
    ExternalServiceError,
    OperationTimeoutError,
    RiskRadarError,
)
from risk_radar.core.logging import get_logger, kv

T = TypeVar("T")

_logger = get_logger(__name__)


def is_retryable(exc: BaseException) -> bool:
    """Return True when an exception is marked retryable (domain errors) or is transient I/O."""
    if isinstance(exc, RiskRadarError):
        return exc.retryable
    return isinstance(exc, (ConnectionError, TimeoutError))


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """Exponential-backoff-with-jitter retry for transient failures (built on tenacity)."""

    max_attempts: int = 3
    initial_backoff_seconds: float = 0.5
    max_backoff_seconds: float = 8.0
    jitter_seconds: float = 0.25
    should_retry: Callable[[BaseException], bool] = is_retryable
    sleep: Callable[[float], None] = field(default=time.sleep, compare=False, repr=False)

    def __post_init__(self) -> None:
        """Validate the policy parameters."""
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")

    def call(
        self, fn: Callable[[], T], *, operation: str, logger: logging.Logger | None = None
    ) -> T:
        """Run `fn`, retrying retryable failures; re-raise the last error when exhausted."""
        log = logger or _logger

        def before_sleep(state: RetryCallState) -> None:
            """Log each retry at WARNING with attempt number and cause."""
            exc = state.outcome.exception() if state.outcome else None
            log.warning(
                "%s failed (attempt %d/%d), retrying: %s",
                operation,
                state.attempt_number,
                self.max_attempts,
                exc,
                extra=kv(operation=operation, attempt=state.attempt_number),
            )

        retrying = Retrying(
            stop=stop_after_attempt(self.max_attempts),
            wait=wait_exponential_jitter(
                multiplier=self.initial_backoff_seconds,
                max=self.max_backoff_seconds,
                jitter=self.jitter_seconds,
            ),
            retry=retry_if_exception(self.should_retry),
            before_sleep=before_sleep,
            sleep=self.sleep,
            reraise=True,
        )
        return retrying(fn)


class CircuitState(StrEnum):
    """Circuit breaker states."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


def _counts_as_failure(exc: BaseException) -> bool:
    """Return True for transient availability failures that should trip a breaker.

    Permanent errors (retryable=False, e.g. a 400 for one malformed request) are excluded so
    that one bad request type cannot open the breaker for every caller.
    """
    if isinstance(exc, CircuitOpenError):
        return False
    return isinstance(exc, (ExternalServiceError, OperationTimeoutError)) and exc.retryable


class CircuitBreaker:
    """Thread-safe circuit breaker: fail fast after repeated dependency failures."""

    def __init__(
        self,
        name: str,
        *,
        failure_threshold: int = 5,
        reset_timeout_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
        counts_as_failure: Callable[[BaseException], bool] = _counts_as_failure,
    ) -> None:
        """Create a breaker that opens after `failure_threshold` consecutive failures."""
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        self.name = name
        self._threshold = failure_threshold
        self._reset_timeout = reset_timeout_seconds
        self._clock = clock
        self._counts_as_failure = counts_as_failure
        self._lock = threading.Lock()
        self._state = CircuitState.CLOSED
        self._failures = 0
        self._opened_at = 0.0
        self._trial_in_flight = False

    @property
    def state(self) -> CircuitState:
        """Return the current state, promoting OPEN to HALF_OPEN once the timeout elapsed."""
        with self._lock:
            self._maybe_half_open()
            return self._state

    def _maybe_half_open(self) -> None:
        """Move OPEN -> HALF_OPEN when the reset timeout has elapsed (lock must be held)."""
        if (
            self._state is CircuitState.OPEN
            and self._clock() - self._opened_at >= self._reset_timeout
        ):
            self._state = CircuitState.HALF_OPEN
            self._trial_in_flight = False

    def _acquire_permission(self) -> bool:
        """Return whether a call may proceed and whether it is the half-open trial."""
        with self._lock:
            self._maybe_half_open()
            if self._state is CircuitState.OPEN:
                raise CircuitOpenError(
                    f"circuit '{self.name}' is open", details={"breaker": self.name}
                )
            if self._state is CircuitState.HALF_OPEN:
                if self._trial_in_flight:
                    raise CircuitOpenError(
                        f"circuit '{self.name}' is half-open and probing",
                        details={"breaker": self.name},
                    )
                self._trial_in_flight = True
                return True
            return False

    def call(self, fn: Callable[[], T]) -> T:
        """Run `fn` through the breaker, recording success or failure."""
        is_trial = self._acquire_permission()
        try:
            result = fn()
        except BaseException as exc:
            if self._counts_as_failure(exc):
                self._record_failure()
            elif is_trial:
                self._release_trial()
            raise
        self._record_success()
        return result

    def _record_success(self) -> None:
        """Close the circuit and reset the failure counter."""
        with self._lock:
            if self._state is not CircuitState.CLOSED:
                _logger.info("circuit '%s' closed", self.name, extra=kv(breaker=self.name))
            self._state = CircuitState.CLOSED
            self._failures = 0
            self._trial_in_flight = False

    def _record_failure(self) -> None:
        """Count a failure and open the circuit at the threshold or on a failed trial."""
        with self._lock:
            self._failures += 1
            if self._state is CircuitState.HALF_OPEN or self._failures >= self._threshold:
                self._state = CircuitState.OPEN
                self._opened_at = self._clock()
                self._trial_in_flight = False
                _logger.warning(
                    "circuit '%s' opened after %d failure(s)",
                    self.name,
                    self._failures,
                    extra=kv(breaker=self.name, failures=self._failures),
                )

    def _release_trial(self) -> None:
        """Let another half-open trial proceed after a non-counted failure."""
        with self._lock:
            self._trial_in_flight = False

    def reset(self) -> None:
        """Force the breaker back to CLOSED (used by admin tooling and tests)."""
        with self._lock:
            self._state = CircuitState.CLOSED
            self._failures = 0
            self._trial_in_flight = False


def run_with_timeout(
    fn: Callable[[], T], *, timeout_seconds: float, operation: str, executor: Executor
) -> T:
    """Run `fn` on `executor` and raise OperationTimeoutError if it misses the deadline.

    Python threads cannot be killed: a timed-out worker keeps running in the background,
    so the executor must be bounded and `fn` must itself use client-level timeouts.
    """
    future = executor.submit(with_current_context(fn))
    try:
        return future.result(timeout=timeout_seconds)
    except FutureTimeoutError as exc:
        future.cancel()
        raise OperationTimeoutError(
            f"{operation} exceeded {timeout_seconds:.1f}s",
            details={"operation": operation, "timeout_seconds": timeout_seconds},
        ) from exc


class KeyedLock:
    """Per-key re-entrant locks created on demand and discarded when no longer used.

    Unlike lock striping, unrelated keys never share a lock, so nested acquisition of
    different keys cannot deadlock unless the computation itself has a cyclic dependency.
    """

    def __init__(self) -> None:
        """Create an empty lock table."""
        self._guard = threading.Lock()
        self._locks: dict[Hashable, list] = {}

    @contextmanager
    def hold(self, key: Hashable, *, timeout_seconds: float | None = None) -> Iterator[None]:
        """Hold the lock for `key`; raise OperationTimeoutError if it cannot be acquired."""
        with self._guard:
            entry = self._locks.get(key)
            if entry is None:
                entry = [threading.RLock(), 0]
                self._locks[key] = entry
            entry[1] += 1
        lock: threading.RLock = entry[0]
        acquired = lock.acquire(timeout=-1 if timeout_seconds is None else timeout_seconds)
        try:
            if not acquired:
                raise OperationTimeoutError(
                    "timed out waiting for keyed lock",
                    details={"key": str(key), "timeout_seconds": timeout_seconds},
                )
            yield
        finally:
            if acquired:
                lock.release()
            with self._guard:
                entry[1] -= 1
                if entry[1] == 0:
                    del self._locks[key]

    def __len__(self) -> int:
        """Return the number of keys currently locked or awaited."""
        with self._guard:
            return len(self._locks)
