# risk_radar.api (+ `container.py`, `cli.py`)

HTTP API (FastAPI), composition root and command line.

## Composition root — `risk_radar/container.py`
- `Container(settings)` is the only place that instantiates concrete classes. Every component is a lazy singleton
  created once under one `threading.RLock` (double-checked `_lazy(name, factory, closer)`).
- Components: `cache`, `db` (audit hooks installed), `embedder`, `qdrant_client`, `vector_store` (collection per
  model/dimension), `neo4j_driver`, `graph_store`, `llm`, `model_registry`, `model_holder` (refreshed from the registry
  on first access), `versions`, `checklists`, `incidents`, `search`, `assessments`, `report_exporter`,
  `organizations`, `analytics`, `mitigation_vector_store` (own collection
  `collection_name_for(settings.mitigation.collection_prefix, model, dim)`), `mitigation_service` (also injected into
  `assessments` and the chat tools), `agent_executor` (bounded `ThreadPoolExecutor`, prefix `agent-tool`), `chat_service`
  (`risk_radar.agent.factory.build_chat_service`, imported lazily), `http_client`, `pipeline` (eight stages: the six AIID stages, then `load_mitigations`
  (`MitigationWorkbookSource` into `data/raw/mit`) and `index_mitigations`).
- Each component has its own creation lock (a short registry lock only hands out per-name locks), so a slow factory
  never blocks other components; failures are not cached.
- `model_provider` (`RefreshingModelProvider`) is what services and `/ready` use: at most every 30 s it reads
  `registry.active_version()` and refreshes the holder, so models activated by a separate `ingest` process are picked up.
- `graph_store` is a `LazyGraphStore` proxy: the Neo4j driver connects on first graph call (failed connects fail fast
  with `GraphStoreError` for 15 s; `ConfigurationError` is wrapped as `GraphStoreError`), so a graph outage never
  blocks startup; services degrade per their own contracts.
- `override(**components)` replaces components before first use (`ConfigurationError` after use or for unknown
  names); overridden components are owned by the caller and not closed.
- `close()` runs the owned closers in reverse creation order, each guarded (WARNING on failure); later access raises
  `ConfigurationError`.
- `notify_data_changed()` (the pipeline's `on_data_changed`) invalidates the data version and the data-dependent cache
  namespaces (`DATA_NAMESPACES`, including `mitigations`).
- `readiness()` → `ReadinessReport(checks, active_model_version, data_version)`; each check is `ok`,
  `error: <code>`, or `disabled` (LLM without key). `ready` is true when MySQL is reachable.

## API — `create_app(container=None)`
- Builds a container from `get_settings()` when none is given (and closes it in the lifespan); title
  "AI Risk Radar API", version `risk_radar.__version__`. Routes under `/api/v1`, all sync endpoints.
- `middleware.py`: `X-Request-ID` (validated `^[A-Za-z0-9._-]{1,64}$`, else generated, always echoed), binds
  `request_id` and `actor="api"`, access log INFO (WARNING for 4xx/5xx) with duration; converts unexpected exceptions
  to the generic 500. CORS only for `settings.api.cors_origins`.
- `errors.py`: envelope `{"error": {"code", "message", "details", "request_id"}}`. `RiskRadarError` → its
  `http_status` (5xx responses drop `details`, which stay in the logs); request validation → 400
  `validation_error` with `details.errors[{loc,msg,type}]`; unknown route → 404 `not_found`; anything else → 500
  `internal_error` (logged with traceback, never returned).
- `schemas.py`: response models built from service results via attributes; settings-bound request bodies
  (`build_request_models(api)`) document `max_text_chars` and `max_k` in OpenAPI. Query limits (`max_page_size`,
  `max_k`) are bound per app with `deps.annotate`.
- Routes: `GET /health`, `GET /ready` (503 when MySQL is down); `GET /incidents`, `/incidents/{id}`,
  `/incidents/{id}/history`, `/incidents/{id}/related` (graph hits hydrated from MySQL, inactive ids dropped;
  empty + warning when the graph is down);
  `POST /search/similar`; `GET /mitigations?risk_domain=&actor=&query=&cursor=&limit=` (repeatable
  `risk_domain` / `actor`, `limit ≤ max_page_size`, 400 on unknown domains; page + `attribution`);
  `POST /assessments` (201, response includes `mitigations` per top domain and `mitigation_attribution`), `GET /assessments/{id}`, `GET /assessments/{id}/report`
  (`text/markdown`); `GET /organizations?prefix`, `/organizations/{slug}`; `GET /analytics/trend`,
  `/analytics/top-organizations`, `/analytics/risk-distribution`, `/analytics/label-coverage`,
  `/analytics/organizations/{slug}/timeline` (`columns`, `rows`, `total`, `partial_period_end`);
  `GET /models/active` (404 without a model); `POST /chat/sessions` (201), `GET|POST
  /chat/sessions/{id}/messages`, `DELETE /chat/sessions/{id}` (204, soft delete). No ingestion endpoint.

## CLI — `risk-radar` (`risk_radar/cli.py`)
`init-db`, `ingest [--snapshot ID] [--stages a,b] [--force]` (prints the stage table), `serve [--host] [--port]
[--reload]` (uvicorn with the `create_app` factory), `doctor` (same checks as `/ready`). Exit codes: 0 success,
1 domain error (message on stderr, details logged), 2 usage error. The container is always closed.

Last updated: v0.1.5
