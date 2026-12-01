"""strict_schema_for, SqlLLMCallStore, DisabledStructuredOutput and build_structured_output."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from pydantic import BaseModel, SecretStr
from sqlalchemy import select

from risk_radar.cache.backend import TheineCacheBackend
from risk_radar.cache.service import CacheService
from risk_radar.core.context import bind_context
from risk_radar.core.errors import LLMUnavailableError
from risk_radar.db.models import LLMCacheEntry, LLMCallLog
from risk_radar.llm.base import (
    AttemptStatus,
    CachedLLMResponse,
    LLMAttemptRecord,
    LLMMessage,
    TokenUsage,
)
from risk_radar.llm.disabled import DisabledStructuredOutput
from risk_radar.llm.factory import build_structured_output
from risk_radar.llm.runner import StructuredOutputRunner
from risk_radar.llm.schema import sanitize_schema_name, strict_schema_for
from risk_radar.llm.store import SqlLLMCallStore


class Inner(BaseModel):
    """Nested model."""

    code: str
    note: str | None = None


class Outer(BaseModel):
    """Top-level model with a nested list and an optional field."""

    title: str
    items: list[Inner]
    extra: int = 0


def _objects(node: Any) -> list[dict[str, Any]]:
    """Collect every object schema in a JSON schema tree."""
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if node.get("type") == "object":
            found.append(node)
        for value in node.values():
            found.extend(_objects(value))
    elif isinstance(node, list):
        for value in node:
            found.extend(_objects(value))
    return found


def test_strict_schema_properties() -> None:
    """Every object (including nested) forbids extra keys and requires all properties."""
    fmt = strict_schema_for(Outer)
    assert fmt.name == "Outer"
    assert fmt.strict is True
    objects = _objects(fmt.schema)
    assert len(objects) >= 2
    for obj in objects:
        assert obj["additionalProperties"] is False
        assert set(obj["required"]) == set(obj["properties"])


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("risk domain.v1", "risk_domain_v1"),
        ("", "schema"),
        ("a" * 80, "a" * 64),
        ("ok-1_x", "ok-1_x"),
    ],
)
def test_sanitize_name(name: str, expected: str) -> None:
    """Names are reduced to the allowed character set and length."""
    assert sanitize_schema_name(name) == expected


def test_custom_name() -> None:
    """An explicit name overrides the class name."""
    assert strict_schema_for(Outer, name="my schema").name == "my_schema"


def _entry(text: str = '{"a":1}') -> CachedLLMResponse:
    """Build a cache entry."""
    return CachedLLMResponse("k" * 64, "classify", "gpt-6.2-sol", "Answer", "v1", text)


def test_store_put_idempotent_and_update(sqlite_db) -> None:
    """put_cached twice keeps one row; a changed payload updates it."""
    store = SqlLLMCallStore(sqlite_db)
    store.put_cached(_entry())
    store.put_cached(_entry())
    with sqlite_db.session() as s:
        rows = s.scalars(select(LLMCacheEntry)).all()
    assert len(rows) == 1
    assert rows[0].version == 1
    store.put_cached(_entry('{"a":2}'))
    assert store.get_cached("k" * 64) == '{"a":2}'
    assert store.get_cached("missing") is None


def test_store_ignores_soft_deleted(sqlite_db) -> None:
    """A soft-deleted entry is not returned; put restores it."""
    store = SqlLLMCallStore(sqlite_db)
    store.put_cached(_entry())
    with sqlite_db.session() as s:
        s.scalar(select(LLMCacheEntry)).soft_delete()
    assert store.get_cached("k" * 64) is None
    store.put_cached(_entry())
    assert store.get_cached("k" * 64) == '{"a":1}'


def test_store_touch_increments(sqlite_db) -> None:
    """touch_hit increments hit_count and sets last_hit_at."""
    store = SqlLLMCallStore(sqlite_db)
    store.put_cached(_entry())
    store.touch_hit("k" * 64)
    store.touch_hit("k" * 64)
    with sqlite_db.session() as s:
        row = s.scalar(select(LLMCacheEntry))
    assert row.hit_count == 2
    assert row.last_hit_at is not None


def test_store_record_appends(sqlite_db) -> None:
    """record_attempt appends rows tagged with context values."""
    store = SqlLLMCallStore(sqlite_db)
    for i in (1, 2):
        record = LLMAttemptRecord(
            call_id=f"00000000-0000-0000-0000-00000000000{i}",
            cache_key="k" * 64,
            purpose="classify",
            model="gpt-6.2-sol",
            attempt=i,
            status=AttemptStatus.FORMAT_ERROR if i == 1 else AttemptStatus.SUCCESS,
            latency_ms=12,
            request_messages=[{"role": "user", "content": "hi"}],
            usage=TokenUsage(3, 4, 1),
            error={"reason": "bad"} if i == 1 else None,
            response_text="{}",
        )
        with bind_context(request_id="req-1", actor="alice"):
            store.record_attempt(record)
    with sqlite_db.session() as s:
        rows = s.scalars(select(LLMCallLog).order_by(LLMCallLog.attempt)).all()
    assert [r.status for r in rows] == ["format_error", "success"]
    assert rows[0].request_id == "req-1"
    assert rows[0].actor == "alice"
    assert rows[0].error == {"reason": "bad"}
    assert rows[1].cached_tokens == 1


def test_disabled_port() -> None:
    """The disabled port is unavailable and raises LLMUnavailableError."""
    port = DisabledStructuredOutput()
    assert port.available is False
    with pytest.raises(LLMUnavailableError, match="OPENAI_API_KEY"):
        port.run(purpose="p", schema=Outer, messages=[LLMMessage("user", "x")])


def _cache() -> CacheService:
    """Return a small cache service."""
    return CacheService(TheineCacheBackend(10), default_ttl=timedelta(minutes=1))


def test_factory_disabled_without_key(settings, sqlite_db) -> None:
    """No key yields the disabled port."""
    port = build_structured_output(settings, cache=_cache(), db=sqlite_db)
    assert isinstance(port, DisabledStructuredOutput)


def test_factory_runner_with_key(settings, sqlite_db) -> None:
    """A key yields an available runner without network calls."""
    keyed = settings.model_copy(
        update={"openai": settings.openai.model_copy(update={"api_key": SecretStr("sk-test")})}
    )
    port = build_structured_output(keyed, cache=_cache(), db=sqlite_db)
    assert isinstance(port, StructuredOutputRunner)
    assert port.available is True
