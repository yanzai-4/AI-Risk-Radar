"""Tests for RetryPolicy, CircuitBreaker, run_with_timeout and KeyedLock."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from risk_radar.core.context import bind_context, current_request_id
from risk_radar.core.errors import (
    CircuitOpenError,
    ExternalServiceError,
    InputValidationError,
    OperationTimeoutError,
)
from risk_radar.core.resilience import CircuitBreaker, CircuitState, KeyedLock, RetryPolicy


def _policy(attempts: int = 3) -> tuple[RetryPolicy, list[float]]:
    """Return a policy whose sleeps are recorded instead of performed."""
    sleeps: list[float] = []
    return RetryPolicy(max_attempts=attempts, sleep=sleeps.append), sleeps


def test_retry_succeeds_after_transient_failures() -> None:
    """Two retryable failures then success -> three attempts, two sleeps."""
    policy, sleeps = _policy()
    calls = {"n": 0}

    def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 3:
            raise ExternalServiceError("down")
        return "ok"

    assert policy.call(flaky, operation="flaky") == "ok"
    assert calls["n"] == 3
    assert len(sleeps) == 2


def test_retry_does_not_retry_non_retryable() -> None:
    """Validation errors propagate immediately."""
    policy, sleeps = _policy()
    calls = {"n": 0}

    def bad() -> None:
        calls["n"] += 1
        raise InputValidationError("bad input")

    with pytest.raises(InputValidationError):
        policy.call(bad, operation="bad")
    assert calls["n"] == 1
    assert sleeps == []


def test_retry_reraises_last_error_when_exhausted() -> None:
    """After max_attempts the original exception type is raised."""
    policy, _ = _policy(attempts=2)
    with pytest.raises(ExternalServiceError):
        policy.call(lambda: (_ for _ in ()).throw(ExternalServiceError("x")), operation="x")


def test_retry_respects_instance_retryable_override() -> None:
    """An ExternalServiceError marked retryable=False is not retried."""
    policy, _ = _policy()
    calls = {"n": 0}

    def auth_failure() -> None:
        calls["n"] += 1
        raise ExternalServiceError("bad key", retryable=False)

    with pytest.raises(ExternalServiceError):
        policy.call(auth_failure, operation="auth")
    assert calls["n"] == 1


class _FakeClock:
    """Manually advanced monotonic clock."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _fail() -> None:
    raise ExternalServiceError("down")


def test_breaker_opens_after_threshold_and_fails_fast() -> None:
    """Consecutive failures open the circuit; later calls are rejected without running."""
    breaker = CircuitBreaker("t", failure_threshold=2, reset_timeout_seconds=10, clock=_FakeClock())
    for _ in range(2):
        with pytest.raises(ExternalServiceError):
            breaker.call(_fail)
    assert breaker.state is CircuitState.OPEN
    ran = {"n": 0}
    with pytest.raises(CircuitOpenError):
        breaker.call(lambda: ran.__setitem__("n", 1))
    assert ran["n"] == 0


def test_breaker_half_open_trial_success_closes() -> None:
    """After the reset timeout one trial runs; success closes the circuit."""
    clock = _FakeClock()
    breaker = CircuitBreaker("t", failure_threshold=1, reset_timeout_seconds=10, clock=clock)
    with pytest.raises(ExternalServiceError):
        breaker.call(_fail)
    clock.now = 10.0
    assert breaker.state is CircuitState.HALF_OPEN
    assert breaker.call(lambda: 42) == 42
    assert breaker.state is CircuitState.CLOSED


def test_breaker_half_open_trial_failure_reopens() -> None:
    """A failed half-open trial re-opens the circuit immediately."""
    clock = _FakeClock()
    breaker = CircuitBreaker("t", failure_threshold=3, reset_timeout_seconds=5, clock=clock)
    for _ in range(3):
        with pytest.raises(ExternalServiceError):
            breaker.call(_fail)
    clock.now = 5.0
    with pytest.raises(ExternalServiceError):
        breaker.call(_fail)
    assert breaker.state is CircuitState.OPEN


def test_breaker_ignores_non_availability_errors() -> None:
    """Caller errors do not count towards opening the circuit."""
    breaker = CircuitBreaker("t", failure_threshold=1, clock=_FakeClock())

    def invalid() -> None:
        raise InputValidationError("nope")

    with pytest.raises(InputValidationError):
        breaker.call(invalid)
    assert breaker.state is CircuitState.CLOSED


def test_breaker_ignores_permanent_external_errors() -> None:
    """Non-retryable dependency errors (e.g. one rejected request) never open the circuit."""
    breaker = CircuitBreaker("t", failure_threshold=1, clock=_FakeClock())

    def rejected() -> None:
        raise ExternalServiceError("400 bad request", retryable=False)

    for _ in range(3):
        with pytest.raises(ExternalServiceError):
            breaker.call(rejected)
    assert breaker.state is CircuitState.CLOSED


def test_run_with_timeout_returns_and_propagates_context() -> None:
    """The callable runs in the pool with the caller's context."""
    from risk_radar.core.resilience import run_with_timeout

    with ThreadPoolExecutor(max_workers=1) as pool, bind_context(request_id="req-1"):
        result = run_with_timeout(
            current_request_id, timeout_seconds=2, operation="ctx", executor=pool
        )
    assert result == "req-1"


def test_run_with_timeout_raises_on_deadline() -> None:
    """A slow callable produces OperationTimeoutError."""
    from risk_radar.core.resilience import run_with_timeout

    with ThreadPoolExecutor(max_workers=1) as pool, pytest.raises(OperationTimeoutError):
        run_with_timeout(
            lambda: time.sleep(0.5), timeout_seconds=0.05, operation="slow", executor=pool
        )


def test_keyed_lock_serialises_same_key() -> None:
    """Threads holding the same key never overlap."""
    locks = KeyedLock()
    active = {"now": 0, "max": 0}
    guard = threading.Lock()

    def work() -> None:
        with locks.hold("k"):
            with guard:
                active["now"] += 1
                active["max"] = max(active["max"], active["now"])
            time.sleep(0.01)
            with guard:
                active["now"] -= 1

    threads = [threading.Thread(target=work) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert active["max"] == 1
    assert len(locks) == 0


def test_keyed_lock_different_keys_do_not_block() -> None:
    """Holding key A does not prevent another thread from taking key B."""
    locks = KeyedLock()
    acquired = threading.Event()

    def take_b() -> None:
        with locks.hold("b", timeout_seconds=1):
            acquired.set()

    with locks.hold("a"):
        t = threading.Thread(target=take_b)
        t.start()
        t.join(timeout=2)
    assert acquired.is_set()


def test_keyed_lock_is_reentrant_and_times_out_across_threads() -> None:
    """The owner can re-enter; another thread times out with OperationTimeoutError."""
    locks = KeyedLock()
    errors: list[BaseException] = []

    def contender() -> None:
        try:
            with locks.hold("k", timeout_seconds=0.05):
                pass
        except OperationTimeoutError as exc:
            errors.append(exc)

    with locks.hold("k"), locks.hold("k"):
        t = threading.Thread(target=contender)
        t.start()
        t.join()
    assert len(errors) == 1
    assert len(locks) == 0
