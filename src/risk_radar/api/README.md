# risk_radar.api (+ `container.py`, `cli.py`)

HTTP API (FastAPI), composition root and command line.

## Composition root — `risk_radar/container.py`
- `Container(settings)` is the only place that instantiates concrete classes. Every component is a lazy singleton
  created once under one `threading.RLock` (double-checked `_lazy(name, factory, closer)`).
- Components: `cache`, `db` (audit hooks installed), `embedder`, `qdrant_client`, `vector_store` (collection per
  model/dimension), `neo4j_driver`, `graph_store`, `llm_backend`, `ai_guard`, `llm` (guarded), `model_registry`, `model_holder` (refreshed from the registry
  on first access), `versions`, `checklists`, `incidents`, `search`, `assessments`, `report_exporter`,
  `organizations`, `analytics`, `stats`, `incident_map` (+ `incident_map_executor`, one thread, prefix
  `incident-map`; requests wait at most `INCIDENT_MAP_WAIT_SECONDS` = 60 s), `mitigation_vector_store`,
  `onet_vector_store`, `atlas_vector_store`, `disclosure_vector_store` (each its own collection
  `collection_name_for(<prefix>, model, dim)` built by `_collection_store(name, prefix)`; prefixes from
  `settings.mitigation` / `settings.external`), `external_downloader` (`PinnedDownloader` into `data/raw/external`),
  `curated` (`CuratedLoader().load()`), `source_catalog` (`SourceCatalog`), `mitigation_service` (also injected into
  `assessments` and the chat tools), `work_activity_matcher` (`WorkActivityMatcher` over `onet_vector_store`),
  `usage_service`, `disclosure_service`, `atlas_service` and `benchmark_service` (all four plus `source_catalog`
  injected into `assessments`; `report_exporter` is `ReportExporter(source_catalog)`), `agent_executor` (bounded
  `ThreadPoolExecutor`, prefix `agent-tool`), `chat_service`
  (`risk_radar.agent.factory.build_chat_service`, imported lazily), `http_client`, `pipeline` (eighteen stages: the six
  AIID stages, `load_mitigations` (`MitigationWorkbookSource` into `data/raw/mit`) and `index_mitigations`, then the ten
  M8 stages `load_incident_links`, `load_incident_ratings`, `load_onet`, `index_onet`, `load_usage`, `load_benchmarks`,
  `load_atlas`, `index_atlas`, `load_disclosures`, `index_disclosures`; the incident-extras sources keep only rows of
  active incidents via the private `_active_incident_ids`).
- `DATA_NAMESPACES` (invalidated by `notify_data_changed`) also holds the M8 namespaces `work_activities`, `usage`,
  `disclosures`, `atlas` and `benchmarks`.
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
  namespaces (`DATA_NAMESPACES`, including `mitigations`, `incident_count`, `stats_overview`, `incident_map`).
- `readiness()` → `ReadinessReport(checks, active_model_version, data_version)`; each check is `ok`,
  `error: <code>`, or `disabled` (LLM without key). `ready` is true when MySQL is reachable.

## API — `create_app(container=None)`

M8 external-data endpoints (all under `/api/v1`; attribution lines always come from `SourceCatalog`):
| Endpoint | Limits | Attribution |
|---|---|---|
| `GET /sources` | – | `registry_sha256` + every registry entry |
| `POST /usage/match` body `{text}` | `text` 1..`max_text_chars`, extra fields rejected | the usage context's `source_ids` |
| `GET /disclosures?vendor=&kind=&risk_domain=&query=&cursor=&limit=` | repeatable filters (unknown values 400), `query ≤ 200`, `cursor ≤ 40` (`"<YYYY-MM-DD>:<id>"`), `limit` 1..`max_page_size` (default 20); response `items`, `next_cursor`, `total` | vendors on the page |
| `GET /disclosures/stats` | – | vendors with a total > 0 |
| `GET /atlas/techniques?query=&limit=` | `query` 1..`max_text_chars` required, `limit` 1..`min(max_k, 20)` | `mitre_atlas` |
| `GET /organizations/{slug}/benchmarks` | unknown slug 404; no data -> empty `ratings`, `models: null` | the result's `source_ids` |

`GET /incidents/{id}`, `POST /search/similar` and `GET /analytics/causal` return `attribution` lines next to their
`source_ids`. `AssessmentResult` (POST / GET `/assessments`) also carries `causal_mix`, `usage_context`, `atlas_techniques`,
`vendor_disclosures` and `external_attribution` (defaults null / `[]`), and `similar_incidents[].severity`.
- Builds a container from `get_settings()` when none is given (and closes it in the lifespan); title
  "AI Risk Radar API", version `risk_radar.__version__`. Routes under `/api/v1`, all sync endpoints.
- `middleware.py`: `X-Request-ID` (validated `^[A-Za-z0-9._-]{1,64}$`, else generated, always echoed), binds
  `request_id` and `actor="api"`, access log INFO (WARNING for 4xx/5xx) with duration; converts unexpected exceptions
  to the generic 500. CORS only for `settings.api.cors_origins` plus the optional full-match
  `settings.api.cors_origin_regex` (default: Vite dev `http://127.0.0.1:5173`,
  `http://localhost:5173`, preview `http://127.0.0.1:4173`; production sets them from env; methods GET/POST/DELETE, headers `Content-Type`,
  `X-Request-ID`, exposes `X-Request-ID`). `SecurityHeadersMiddleware` (pure ASGI, outermost) adds
  `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer` to every response and
  `Cache-Control: no-store` to JSON responses. `Cross-Origin-Resource-Policy` is deliberately not sent (the web
  app runs on another origin).
- `TrustedHostMiddleware` only when `settings.api.allowed_hosts` is non-empty (production: the API host plus
  `127.0.0.1`/`localhost` for the deploy health checks).
- AI usage limits (`llm/usage.py`): `POST /assessments` and `POST /chat/sessions/{id}/messages` run inside
  `container.ai_guard.admit(kind, client_ip)`. Over a limit the request still succeeds on the offline path and the
  response carries `notice: "ai_limit"` (assessments only when a summary was requested and the result is
  offline; never stored, so `GET /assessments/{id}` returns `notice: null`). `deps.client_ip` is
  `request.client.host`; behind nginx uvicorn runs with `--proxy-headers --forwarded-allow-ips 127.0.0.1`, so
  `X-Forwarded-For` is trusted only from the local proxy.
- `errors.py`: envelope `{"error": {"code", "message", "details", "request_id"}}`. `RiskRadarError` → its
  `http_status` (5xx responses drop `details`, which stay in the logs); request validation → 400
  `validation_error` with `details.errors[{loc,msg,type}]`; unknown route → 404 `not_found`; anything else → 500
  `internal_error` (logged with traceback, never returned).
- `schemas.py`: response models built from service results via attributes; settings-bound request bodies
  (`build_request_models(api)`) document `max_text_chars` and `max_k` in OpenAPI. Query limits (`max_page_size`,
  `max_k`) are bound per app with `deps.annotate`.
- Routes: `GET /health`, `GET /ready` (503 when MySQL is down); `GET /stats/overview` (`incidents`, `reports`,
  `labeled_incidents`, `mitigations`, `snapshot_id`, `snapshot_date`, `model_version`, `data_version`);
  `GET /incidents` (page + `total` for the same filters), `/incidents/{id}` (with `links`, `ratings`, `causal`,
  `gmf`, `cset`, `source_ids`),
  `/incidents/{id}/history`, `/incidents/{id}/related` (graph hits hydrated from MySQL, inactive ids dropped;
  empty + warning when the graph is down);
  `POST /search/similar` (each item has `severity`; `source_ids` = `["mit_tracker"]` when any severity is shown,
  else `[]`); `GET /mitigations?risk_domain=&actor=&query=&cursor=&limit=` (repeatable
  `risk_domain` / `actor`, `limit ≤ max_page_size`, 400 on unknown domains; page + `attribution`);
  `POST /assessments` (201, response includes `mitigations` per top domain and `mitigation_attribution`), `GET /assessments/{id}`, `GET /assessments/{id}/report`
  (`text/markdown`); `GET /organizations?prefix`, `/organizations/{slug}`, `/organizations/{slug}/benchmarks`; `GET /analytics/trend`,
  `/analytics/top-organizations`, `/analytics/risk-distribution`, `/analytics/label-coverage`,
  `/analytics/organizations/{slug}/timeline`, `/analytics/causal?dimension=&granularity=` (`columns`, `rows`,
  `total`, `partial_period_end`, `source_ids`: `["aiid", "mit_risk_repository"]` for causal, `[]` elsewhere);
  `GET /analytics/incident-map` (`method`, `columns` = id/x/y/domain/year/title, `rows`, `data_version`; 503
  `map_unavailable` with `details.retry_after_seconds` and `Retry-After` when the vector store is down or the first
  build is still running);
  `GET /models/active` (404 without a model; `candidates` = name → `CandidateScoreOut` with fold-mean macro-F1, its
  spread and fold-mean accuracy; `baselines` = `majority` / `random` → `BaselineScoreOut`; computed, deprecated
  `candidates_macro_f1` kept for web builds older than 1.7.1);
  `POST /chat/sessions` (201; optional `assessment_id` UUID, 400 when malformed, 404 when unknown),
  `GET|POST /chat/sessions/{id}/messages`, `DELETE /chat/sessions/{id}` (204, soft delete). No ingestion endpoint.

## CLI — `risk-radar` (`risk_radar/cli.py`)
`init-db`, `ingest [--snapshot ID] [--stages a,b] [--force]` (prints the stage table), `serve [--host] [--port]
[--reload]` (uvicorn with the `create_app` factory), `doctor` (same checks as `/ready`). Exit codes: 0 success,
1 domain error (message on stderr, details logged), 2 usage error. The container is always closed.

Last updated: v0.3.32
