"""StructuredOutputRunner behaviour: retries, caches, breaker, single-flight, concurrency."""

from __future__ import annotations

import threading
import time

import pytest
from pydantic import BaseModel

from risk_radar.core.errors import (
    CircuitOpenError,
    InputValidationError,
    LLMFormatError,
    LLMRefusalError,
    LLMUnavailableError,
    OperationTimeoutError,
)
from risk_radar.core.resilience import CircuitBreaker
from risk_radar.llm.base import AttemptStatus, CachedLLMResponse, LLMMessage
from risk_radar.llm.runner import CACHE_NAMESPACE

GOOD = '{"label": "bias", "score": 3}'
MSGS = [LLMMessage("system", "be strict"), LLMMessage("user", "classify this")]


class Answer(BaseModel):
    """Structured output under test."""

    label: str
    score: int


class Other(BaseModel):
    """A different schema for key-sensitivity tests."""

    name: str


def _run(runner, **kw):
    """Run the runner with default purpose/schema/messages."""
    args = {"purpose": "classify", "schema": Answer, "messages": MSGS}
    args.update(kw)
    return runner.run(**args)


def test_two_format_errors_then_valid(make_runner, client, store, make_raw) -> None:
    """Two invalid outputs are corrected on the third attempt with correction messages."""
    client.script = [make_raw("not json"), make_raw('{"label": 1}'), make_raw(GOOD)]
    result = _run(make_runner())
    assert result.value == Answer(label="bias", score=3)
    assert result.attempts == 3
    assert result.cache_hit is None
    assert len(result.call_ids) == 3
    assert [r.status for r in store.records] == [
        AttemptStatus.FORMAT_ERROR,
        AttemptStatus.FORMAT_ERROR,
        AttemptStatus.SUCCESS,
    ]
    assert len(client.calls[0]) == 2
    second = client.calls[1]
    assert second[2] == LLMMessage("assistant", "not json")
    assert second[3].role == "user"
    assert "invalid JSON" in second[3].content
    third = client.calls[2]
    assert len(third) == 6
    assert "schema validation failed" in third[5].content


def test_four_invalid_raises_format_error(make_runner, client, store, make_raw) -> None:
    """Exhausting 1 + 3 attempts raises LLMFormatError with details."""
    client.script = [make_raw("{}")] * 4
    with pytest.raises(LLMFormatError) as info:
        _run(make_runner())
    assert len(client.calls) == 4
    assert info.value.details["attempts"] == 4
    assert info.value.details["purpose"] == "classify"
    assert "schema validation" in info.value.details["last_error"]
    assert len(store.records) == 4


def test_echo_truncated(make_runner, client, make_raw) -> None:
    """The echoed previous output is truncated to 4000 characters."""
    client.script = [make_raw("x" * 9000), make_raw(GOOD)]
    _run(make_runner())
    assert len(client.calls[1][2].content) == 4000


def test_validator_failure_retries(make_runner, client, make_raw) -> None:
    """A ValueError from a business validator triggers a corrective retry."""

    def positive(a: Answer) -> None:
        """Require a positive score."""
        if a.score <= 0:
            raise ValueError("score must be positive")

    client.script = [make_raw('{"label": "x", "score": 0}'), make_raw(GOOD)]
    result = _run(make_runner(), validators=[positive])
    assert result.attempts == 2
    assert "score must be positive" in client.calls[1][-1].content


def test_refusal_not_retried(make_runner, client, store, make_raw) -> None:
    """A refusal raises LLMRefusalError after a single attempt."""
    client.script = [make_raw(None, refusal="I can't help")]
    with pytest.raises(LLMRefusalError):
        _run(make_runner())
    assert len(client.calls) == 1
    assert [r.status for r in store.records] == [AttemptStatus.REFUSAL]


def test_incomplete_is_retried(make_runner, client, store, make_raw) -> None:
    """An incomplete response counts as a format failure and is retried."""
    client.script = [
        make_raw('{"label": "bi', status="incomplete", incomplete_reason="max_output_tokens"),
        make_raw(GOOD),
    ]
    result = _run(make_runner())
    assert result.attempts == 2
    assert store.records[0].status is AttemptStatus.INCOMPLETE
    assert "max_output_tokens" in client.calls[1][-1].content


def test_empty_output_is_retried(make_runner, client, make_raw) -> None:
    """Empty output text is a format failure."""
    client.script = [make_raw(""), make_raw(GOOD)]
    assert _run(make_runner()).attempts == 2


def test_transient_error_retried_by_transport(make_runner, client, store, sleeps, make_raw) -> None:
    """A retryable LLMUnavailableError is retried by the transport policy, not format retries."""
    client.script = [LLMUnavailableError("rate limited"), make_raw(GOOD)]
    result = _run(make_runner())
    assert result.attempts == 1
    assert len(client.calls) == 2
    assert len(sleeps) == 1
    assert [r.status for r in store.records] == [AttemptStatus.SUCCESS]


def test_transport_exhaustion_recorded_and_raised(make_runner, client, store) -> None:
    """Exhausted transport retries record TRANSPORT_ERROR and re-raise."""
    client.script = [LLMUnavailableError("down")] * 3
    with pytest.raises(LLMUnavailableError):
        _run(make_runner())
    assert len(client.calls) == 3
    assert [r.status for r in store.records] == [AttemptStatus.TRANSPORT_ERROR]


def test_breaker_open_skips_client(make_runner, client, store) -> None:
    """An open circuit raises CircuitOpenError without calling the client."""
    breaker = CircuitBreaker("t", failure_threshold=1, reset_timeout_seconds=999)
    with pytest.raises(LLMUnavailableError):
        breaker.call(lambda: (_ for _ in ()).throw(LLMUnavailableError("x")))
    with pytest.raises(CircuitOpenError):
        _run(make_runner(breaker=breaker))
    assert client.calls == []
    assert [r.status for r in store.records] == [AttemptStatus.CIRCUIT_OPEN]


def test_l2_hit_skips_client(make_runner, client, store) -> None:
    """A valid L2 entry is returned without calling the client and counts a hit."""
    runner = make_runner()
    key = runner.cache_key(purpose="classify", schema=Answer, messages=MSGS)
    store.entries[key] = CachedLLMResponse(key, "classify", "m", "Answer", "v1", GOOD)
    result = _run(runner)
    assert result.cache_hit == "l2"
    assert result.value.score == 3
    assert client.calls == []
    assert store.hits[key] == 1
    assert _run(runner).cache_hit == "l1"


def test_stale_l2_regenerated(make_runner, client, store, make_raw) -> None:
    """An L2 entry that no longer validates is ignored and regenerated."""
    runner = make_runner()
    key = runner.cache_key(purpose="classify", schema=Answer, messages=MSGS)
    store.entries[key] = CachedLLMResponse(key, "classify", "m", "Answer", "v1", '{"old": 1}')
    client.script = [make_raw(GOOD)]
    result = _run(runner)
    assert result.cache_hit is None
    assert len(client.calls) == 1
    assert store.entries[key].response_json == Answer(label="bias", score=3).model_dump_json()


def test_l1_hit_after_generation(make_runner, client, cache, make_raw) -> None:
    """A second identical call is served from L1."""
    client.script = [make_raw(GOOD)]
    runner = make_runner()
    _run(runner)
    result = _run(runner)
    assert result.cache_hit == "l1"
    assert len(client.calls) == 1
    key = runner.cache_key(purpose="classify", schema=Answer, messages=MSGS)
    assert cache.get(CACHE_NAMESPACE, key)[1]


def test_use_cache_false_bypasses_lookup(make_runner, client, make_raw) -> None:
    """use_cache=False always calls the client."""
    client.script = [make_raw(GOOD), make_raw(GOOD)]
    runner = make_runner()
    _run(runner)
    assert _run(runner, use_cache=False).cache_hit is None
    assert len(client.calls) == 2


def test_key_sensitivity(make_runner) -> None:
    """Purpose, messages and schema change the key; identical inputs share it."""
    runner = make_runner()
    base = runner.cache_key(purpose="classify", schema=Answer, messages=MSGS)
    assert base == runner.cache_key(purpose="classify", schema=Answer, messages=list(MSGS))
    assert base != runner.cache_key(purpose="other", schema=Answer, messages=MSGS)
    assert base != runner.cache_key(
        purpose="classify", schema=Answer, messages=[LLMMessage("user", "different")]
    )
    assert base != runner.cache_key(purpose="classify", schema=Other, messages=MSGS)
    assert base != make_runner(prompt_version="v2").cache_key(
        purpose="classify", schema=Answer, messages=MSGS
    )


def test_single_flight(make_runner, client, make_raw) -> None:
    """Eight threads with identical input trigger exactly one client call."""
    client.default = make_raw(GOOD)
    client.on_call = lambda: time.sleep(0.05)
    runner = make_runner()
    results = []
    barrier = threading.Barrier(8)

    def work() -> None:
        """Run once after all threads are ready."""
        barrier.wait()
        results.append(_run(runner))

    threads = [threading.Thread(target=work) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(client.calls) == 1
    assert len(results) == 8
    assert sum(r.cache_hit is None for r in results) == 1


def test_store_failure_does_not_fail(make_runner, client, store, make_raw) -> None:
    """DatabaseError from the store is logged and the call still succeeds."""
    store.fail = True
    client.script = [make_raw(GOOD)]
    assert _run(make_runner()).value.label == "bias"


def test_max_concurrency_respected(make_runner, client, make_raw) -> None:
    """No more than max_concurrency client calls run at the same time."""
    client.default = make_raw(GOOD)
    lock = threading.Lock()
    state = {"now": 0, "peak": 0}

    def on_call() -> None:
        """Track concurrent in-flight calls."""
        with lock:
            state["now"] += 1
            state["peak"] = max(state["peak"], state["now"])
        time.sleep(0.05)
        with lock:
            state["now"] -= 1

    client.on_call = on_call
    runner = make_runner(max_concurrency=2)
    threads = [threading.Thread(target=lambda i=i: _run(runner, purpose=f"p{i}")) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(client.calls) == 6
    assert state["peak"] == 2


@pytest.mark.parametrize(("purpose", "messages"), [("", MSGS), ("  ", MSGS), ("classify", [])])
def test_invalid_arguments(make_runner, purpose, messages) -> None:
    """Empty purpose or messages raise InputValidationError."""
    with pytest.raises(InputValidationError):
        _run(make_runner(), purpose=purpose, messages=messages)


def test_available(make_runner) -> None:
    """The runner reports itself available."""
    assert make_runner().available is True


def test_concurrency_slot_timeout(make_runner, client, store, make_raw) -> None:
    """A caller waiting longer than the lock timeout for a slot gets OperationTimeoutError."""
    release = threading.Event()
    entered = threading.Event()
    client.default = make_raw(GOOD)

    def block() -> None:
        """Hold the only slot until released."""
        entered.set()
        release.wait(5)

    client.on_call = block
    runner = make_runner(max_concurrency=1, lock_timeout_seconds=0.1)
    holder = threading.Thread(target=lambda: _run(runner, purpose="first"))
    holder.start()
    assert entered.wait(5)
    try:
        with pytest.raises(OperationTimeoutError) as info:
            _run(runner, purpose="second")
    finally:
        release.set()
        holder.join()
    assert info.value.details["purpose"] == "second"
    assert info.value.details["max_concurrency"] == 1
    assert len(client.calls) == 1
    second = [r for r in store.records if r.purpose == "second"]
    assert [r.status for r in second] == [AttemptStatus.TRANSPORT_ERROR]
