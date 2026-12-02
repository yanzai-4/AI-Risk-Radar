"""AiUsageGuard and GuardedStructuredOutput: per-client windows, daily budget, scoped decisions."""

from __future__ import annotations

from typing import Any

import pytest

from risk_radar.core.config import AiLimitSettings
from risk_radar.core.errors import LLMUnavailableError
from risk_radar.llm.usage import AiUsageGuard, GuardedStructuredOutput, UsageKind

DAY = 86_400.0


class Clock:
    """Mutable fake time source."""

    def __init__(self, now: float = 10 * DAY) -> None:
        """Start at a whole day boundary."""
        self.now = now

    def __call__(self) -> float:
        """Return the current fake time."""
        return self.now


class FakePort:
    """Always-available port that counts calls."""

    available = True

    def __init__(self) -> None:
        """Start with no calls."""
        self.calls = 0

    def run(self, **kwargs: Any) -> str:
        """Count the call and return a marker."""
        self.calls += 1
        return "ok"


def make_guard(clock: Clock, **limits: int) -> AiUsageGuard:
    """Return a guard with explicit limits."""
    base = {"assessments_per_hour": 2, "chat_messages_per_hour": 3, "llm_calls_per_day": 5}
    return AiUsageGuard(AiLimitSettings(**{**base, **limits}), now=clock)


def admit(guard: AiUsageGuard, kind: UsageKind, client: str) -> bool:
    """Return True when the admission was not limited."""
    with guard.admit(kind, client) as admission:
        return not admission.limited


def test_per_client_quota_is_a_sliding_hour() -> None:
    """The third check in an hour is limited; one hour after the first it is allowed again."""
    clock = Clock()
    guard = make_guard(clock)
    assert admit(guard, UsageKind.ASSESSMENT, "a")
    clock.now += 600
    assert admit(guard, UsageKind.ASSESSMENT, "a")
    assert not admit(guard, UsageKind.ASSESSMENT, "a")
    clock.now += 3000  # exactly one hour after the first hit
    assert admit(guard, UsageKind.ASSESSMENT, "a")
    assert not admit(guard, UsageKind.ASSESSMENT, "a")


def test_quotas_are_per_client_and_per_kind() -> None:
    """Another client and the chat quota are unaffected by one client's checks."""
    guard = make_guard(Clock())
    for _ in range(2):
        assert admit(guard, UsageKind.ASSESSMENT, "a")
    assert not admit(guard, UsageKind.ASSESSMENT, "a")
    assert admit(guard, UsageKind.ASSESSMENT, "b")
    for _ in range(3):
        assert admit(guard, UsageKind.CHAT, "a")
    assert not admit(guard, UsageKind.CHAT, "a")


def test_zero_quota_always_limits() -> None:
    """A quota of 0 disables AI for that endpoint."""
    guard = make_guard(Clock(), chat_messages_per_hour=0)
    assert not admit(guard, UsageKind.CHAT, "a")


def test_limited_scope_hides_llm_only_inside_the_request() -> None:
    """Inside a limited admission the port is unavailable; outside it is available again."""
    port = FakePort()
    guard = make_guard(Clock(), assessments_per_hour=0)
    guarded = GuardedStructuredOutput(port, guard)  # type: ignore[arg-type]
    with guard.admit(UsageKind.ASSESSMENT, "a") as admission:
        assert admission.limited
        assert not guarded.available
    assert guarded.available


def test_daily_budget_counts_calls_and_resets_next_utc_day() -> None:
    """Calls beyond the daily budget raise and mark the request; a new day restores it."""
    clock = Clock()
    port = FakePort()
    guard = make_guard(clock, llm_calls_per_day=2, chat_messages_per_hour=10)
    guarded = GuardedStructuredOutput(port, guard)  # type: ignore[arg-type]
    with guard.admit(UsageKind.CHAT, "a") as admission:
        guarded.run(purpose="p", schema=object, messages=())
        guarded.run(purpose="p", schema=object, messages=())
        assert not admission.limited
        with pytest.raises(LLMUnavailableError):
            guarded.run(purpose="p", schema=object, messages=())
        assert admission.limited
    assert port.calls == 2
    assert not guarded.available
    assert not admit(guard, UsageKind.CHAT, "b")
    clock.now += DAY
    assert guarded.available
    assert admit(guard, UsageKind.CHAT, "b")


def test_unavailable_backend_stays_unavailable() -> None:
    """The guard never makes a disabled LLM look available."""
    port = FakePort()
    port.available = False
    guarded = GuardedStructuredOutput(port, make_guard(Clock()))  # type: ignore[arg-type]
    assert not guarded.available
