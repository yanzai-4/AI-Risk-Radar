"""Builds the configured StructuredOutputPort (runner with a key, disabled port without)."""

from __future__ import annotations

from datetime import timedelta

from risk_radar.cache.service import CacheService
from risk_radar.core.config import Settings
from risk_radar.core.logging import get_logger, kv
from risk_radar.core.resilience import CircuitBreaker, RetryPolicy
from risk_radar.db.session import Database
from risk_radar.llm.base import StructuredOutputPort
from risk_radar.llm.disabled import DisabledStructuredOutput
from risk_radar.llm.openai_client import OpenAIResponsesClient
from risk_radar.llm.runner import StructuredOutputRunner
from risk_radar.llm.store import SqlLLMCallStore

_logger = get_logger(__name__)


def build_structured_output(
    settings: Settings, *, cache: CacheService, db: Database
) -> StructuredOutputPort:
    """Return the runner wired from settings, or the disabled port when no key is set."""
    llm = settings.openai
    if not llm.enabled:
        _logger.warning("OPENAI_API_KEY not set; LLM features disabled")
        return DisabledStructuredOutput()
    _logger.info("llm enabled", extra=kv(model=llm.model, effort=llm.reasoning_effort))
    return StructuredOutputRunner(
        OpenAIResponsesClient(llm),
        cache,
        SqlLLMCallStore(db),
        prompt_version=llm.prompt_version,
        reasoning_effort=llm.reasoning_effort,
        breaker=CircuitBreaker(
            "openai",
            failure_threshold=llm.breaker_failure_threshold,
            reset_timeout_seconds=llm.breaker_reset_seconds,
        ),
        transport_retry=RetryPolicy(max_attempts=1 + llm.transport_retries),
        format_retries=llm.format_retries,
        max_concurrency=llm.max_concurrency,
        cache_ttl=timedelta(seconds=settings.cache.llm_ttl_seconds),
        max_output_tokens=llm.max_output_tokens,
        lock_timeout_seconds=settings.cache.lock_timeout_seconds,
    )
