# risk_radar.llm

Validated, cached, retried structured outputs from OpenAI (`gpt-6.2-sol`, Responses API, strict JSON schema).

## Modules
- `base.py` (contract, main thread): `LLMClient`, `LLMCallStore`, `StructuredOutputPort` protocols and value types.
- `schema.py`: `strict_schema_for(model, *, name=None) -> JsonSchemaFormat`. Wraps the private SDK helper
  `openai.lib._pydantic.to_strict_json_schema` (only place it is used). Every object has
  `additionalProperties: false` and all properties required; the name is sanitised to `^[A-Za-z0-9_-]{1,64}$`.
- `openai_client.py`: `OpenAIResponsesClient(settings, *, http_client=None)` — one `responses.create` call with
  `text.format` json_schema strict, `reasoning.effort`, `max_output_tokens`, `store=False`; SDK retries disabled
  (`max_retries=0`), timeout from settings. Returns `LLMRawResponse` (text, status, refusal, incomplete reason, usage).
- `runner.py`: `StructuredOutputRunner` — the `StructuredOutputPort` implementation.
- `store.py`: `SqlLLMCallStore(db)` — L2 cache (`llm_cache`) and attempt log (`llm_call_log`).
- `disabled.py`: `DisabledStructuredOutput` — `available` is False, `run` raises `LLMUnavailableError`.
- `factory.py`: `build_structured_output(settings, *, cache, db)` — disabled port without a key, runner otherwise.
- `usage.py`: public-traffic AI limits. `AiUsageGuard(AiLimitSettings)` — per client IP sliding hourly quotas
  (`UsageKind.ASSESSMENT` 10, `UsageKind.CHAT` 30) and a site-wide budget of LLM calls per UTC day (500);
  `admit(kind, client)` is a context manager that scopes the decision (`Admission.limited`) to the request via a
  contextvar. `GuardedStructuredOutput(inner, guard)` wraps the port: `available` is False inside a limited request
  or once the day's budget is spent, and each `run` consumes one budget unit (raises `LLMUnavailableError` when
  spent), so services take their normal offline fallbacks. Counters are in process memory: correct only with one
  API worker, reset on restart. The container exposes the raw port as `llm_backend` and the guarded one as `llm`.

## Runner flow
1. Validate arguments (`InputValidationError` on empty purpose/messages).
2. Cache key = SHA-256 of canonical JSON of model, purpose, schema name, strict schema, messages, prompt version,
   reasoning effort and max output tokens.
3. L1 (`CacheService`, namespace `llm`) then L2 (`store.get_cached`); cached JSON is re-validated with the schema and
   validators (stale → WARNING, treated as a miss). L2 hits call `touch_hit` and populate L1.
4. Single-flight per key (`KeyedLock`), caches re-checked inside the lock: identical concurrent requests call the
   LLM once.
5. Up to `1 + format_retries` attempts. Each attempt runs inside a bounded semaphore (`max_concurrency`) as
   `breaker.call(transport_retry.call(client.complete))`. Waiting for a slot is bounded by `lock_timeout_seconds`;
   on expiry the attempt is recorded as `transport_error` and `OperationTimeoutError` is raised.
   - Transport failures / open circuit: recorded (`transport_error` / `circuit_open`) and re-raised; not format retries.
   - Refusal: recorded, `LLMRefusalError`, no retry.
   - Incomplete, empty, invalid JSON, schema or validator failure: recorded, then the next attempt appends the
     previous output (assistant, truncated to 4000 chars) and a user message with the exact error.
6. Success: recorded, written to L2 (`model_dump_json()`) and L1. Exhaustion: `LLMFormatError`
   (details: purpose, attempts, last_error).

## Invariants and errors
- Provider exceptions never leave `openai_client.py`: timeouts → `OperationTimeoutError` (retryable); connection,
  429, 5xx → `LLMUnavailableError` (retryable); other HTTP errors → `LLMUnavailableError(retryable=False)` with
  status code and message. Missing key → `ConfigurationError`. The key is never logged.
- Store failures (`DatabaseError`) never fail a call; they are logged at WARNING.
- `put_cached` is idempotent (insert or update by `cache_key`, IntegrityError race handled, soft-deleted entries are
  restored); `touch_hit` is an atomic SQL increment; `record_attempt` is append-only and tagged with
  actor/request_id/run_id from `core.context`. No physical deletes.

Last updated: v0.2.1
