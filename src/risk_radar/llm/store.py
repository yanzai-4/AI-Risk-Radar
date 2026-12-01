"""SQL implementation of LLMCallStore on `llm_cache` and `llm_call_log`."""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from risk_radar.core.clock import utc_now
from risk_radar.core.context import context_snapshot
from risk_radar.core.errors import DatabaseError
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.models import LLMCacheEntry, LLMCallLog
from risk_radar.db.session import Database
from risk_radar.llm.base import CachedLLMResponse, LLMAttemptRecord

_logger = get_logger(__name__)


class SqlLLMCallStore:
    """Persistent L2 cache (soft-deletable entries) and append-only attempt log."""

    def __init__(self, db: Database) -> None:
        """Bind the store to a database."""
        self._db = db

    def get_cached(self, cache_key: str) -> str | None:
        """Return the response JSON of a non-deleted cache entry, or None."""
        with self._db.session() as s:
            return s.scalar(
                select(LLMCacheEntry.response_json).where(
                    LLMCacheEntry.cache_key == cache_key, LLMCacheEntry.is_deleted.is_(False)
                )
            )

    def put_cached(self, entry: CachedLLMResponse) -> None:
        """Insert or update the entry for its cache key (idempotent, race-safe)."""
        try:
            self._upsert(entry)
        except DatabaseError as exc:
            if not isinstance(exc.__cause__, IntegrityError):
                raise
            _logger.debug("llm cache insert raced, updating", extra=kv(purpose=entry.purpose))
            self._upsert(entry)

    def _upsert(self, entry: CachedLLMResponse) -> None:
        """Update the existing row (only when it differs) or insert a new one."""
        with self._db.session() as s:
            row = s.scalar(select(LLMCacheEntry).where(LLMCacheEntry.cache_key == entry.cache_key))
            if row is None:
                s.add(
                    LLMCacheEntry(
                        cache_key=entry.cache_key,
                        purpose=entry.purpose,
                        model=entry.model,
                        schema_name=entry.schema_name,
                        prompt_version=entry.prompt_version,
                        response_json=entry.response_json,
                        hit_count=0,
                    )
                )
                return
            fields = {
                "purpose": entry.purpose,
                "model": entry.model,
                "schema_name": entry.schema_name,
                "prompt_version": entry.prompt_version,
                "response_json": entry.response_json,
            }
            for name, value in fields.items():
                if getattr(row, name) != value:
                    setattr(row, name, value)
            row.restore()

    def touch_hit(self, cache_key: str) -> None:
        """Atomically increment `hit_count` and set `last_hit_at`."""
        with self._db.session() as s:
            s.execute(
                update(LLMCacheEntry)
                .where(LLMCacheEntry.cache_key == cache_key, LLMCacheEntry.is_deleted.is_(False))
                .values(hit_count=LLMCacheEntry.hit_count + 1, last_hit_at=utc_now())
                .execution_options(synchronize_session=False)
            )

    def record_attempt(self, record: LLMAttemptRecord) -> None:
        """Append one attempt row tagged with the current actor/request/run context."""
        ctx = context_snapshot()
        usage = record.usage
        with self._db.session() as s:
            s.add(
                LLMCallLog(
                    call_id=record.call_id,
                    cache_key=record.cache_key,
                    purpose=record.purpose,
                    model=record.model,
                    attempt=record.attempt,
                    status=record.status.value,
                    latency_ms=record.latency_ms,
                    input_tokens=usage.input_tokens if usage else None,
                    output_tokens=usage.output_tokens if usage else None,
                    cached_tokens=usage.cached_tokens if usage else None,
                    error=dict(record.error) if record.error is not None else None,
                    request_messages=[dict(m) for m in record.request_messages],
                    response_text=record.response_text,
                    request_id=ctx["request_id"],
                    run_id=ctx["run_id"],
                    actor=ctx["actor"] or "system",
                )
            )
