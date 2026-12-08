# risk_radar.core

Cross-cutting infrastructure used by every other package. Depends on nothing else in the project.

| Module | Main symbols | Notes |
|---|---|---|
| `config.py` | `Settings`, `get_settings()`, one `*Settings` class per subsystem | pydantic-settings; each group has its own env prefix (`RR_MYSQL_`, `RR_QDRANT_`, `RR_NEO4J_`, `RR_OPENAI_`, ...); the OpenAI key is read only from `OPENAI_API_KEY`; all settings are frozen; `ApiSettings` adds `cors_origin_regex` and `allowed_hosts` (JSON lists in env, e.g. `RR_API_CORS_ORIGINS='["https://..."]'`); `AiLimitSettings` (`RR_AI_LIMIT_ASSESSMENTS_PER_HOUR=10`, `RR_AI_LIMIT_CHAT_MESSAGES_PER_HOUR=30`, `RR_AI_LIMIT_LLM_CALLS_PER_DAY=500`, `RR_AI_LIMIT_WINDOW_SECONDS=3600`) |
| `errors.py` | `RiskRadarError` and subclasses, `ErrorCode` | each error carries `code`, `http_status`, `retryable`, `details`; adapters translate third-party exceptions into these with `raise ... from exc` |
| `context.py` | `bind_context`, `current_request_id/run_id/actor`, `with_current_context`, `new_id` | contextvars; use `with_current_context` when submitting work to thread pools |
| `logging.py` | `configure_logging`, `get_logger`, `log_duration`, `kv`, `redact` | console (human) + `logs/<process_label>.jsonl` (DEBUG+) + `logs/<process_label>-error.jsonl` (WARNING+), one file pair per process (`api` for `serve`, `cli-<command>` for other CLI commands) so Windows rotation never collides; every record carries request/run id and actor; attach fields with `extra=kv(...)` |
| `resilience.py` | `RetryPolicy`, `CircuitBreaker`, `run_with_timeout`, `KeyedLock`, `is_retryable` | tenacity-based exponential backoff with jitter; breaker counts only availability failures (`ExternalServiceError`, `OperationTimeoutError`); `KeyedLock` gives per-key re-entrant locks |
| `hashing.py` | `stable_json`, `sha256_hex`, `fingerprint` | canonical JSON (sorted keys, NaN rejected) for cache keys, content hashes and stage fingerprints |
| `clock.py` | `Clock`, `SystemClock`, `utc_now` | all timestamps are timezone-aware UTC |

Invariants
- No module-level mutable state except the logging-configured flag (guarded by a lock).
- Retry only errors whose `retryable` flag is true; format errors from the LLM are handled by `llm/`, not here.

Last updated: v0.2.27
