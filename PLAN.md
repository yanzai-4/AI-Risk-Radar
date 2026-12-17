# AI Risk Radar: Project Plan (PLAN)

> **For every AI and teammate**: before any work, read this file and [`PROGRESS.md`](PROGRESS.md), then the coding rules in [`CLAUDE.md`](CLAUDE.md).
> Everything in the repo is written in English: plans, reports, code, comments, docstrings and package docs (`README.md`).
> This file is the **design authority**. If the implementation has to deviate from the design, first record the decision (Ruling) in the Rulings section of `PROGRESS.md`, then change the code, then update this file.

---

## 1. Product

| Item | Details |
|---|---|
| Users | Product managers or developers about to ship an AI feature; people doing AI vendor procurement or compliance review |
| Problem | They don't know "what went wrong with similar systems before". AIID's built-in search is keyword-only, so users must already know what to search for |
| Input | An English description of a system, a company name, or a natural-language question (handled by the chat assistant) |
| Output | The most similar past incidents (with source links), risk domain probabilities, risk subdomain distribution, a checklist, an exportable report, and chat answers with citations |
| Data | AI Incident Database snapshot, pinned to `backup-20261123100712`: 1,834 incidents and 8,191 reports; 1,498 incidents carry MIT risk labels. M5.5 adds the MIT mitigation repository; M8 adds external sources and public data from 5 AI vendors (see `design/M8-VENDOR-DATA-PLAN.md`) |
| Scope of this phase | **Backend + databases** (M0 to M5). Frontend is M6; M7 ships; M8 adds data sources |

## 2. Tech choices and decisions

| Area | Choice | Reason / notes |
|---|---|---|
| Language | Python 3.12 | The course requires Python; 3.12.10 is installed locally, run via `py -3` / `.venv` |
| Web API | FastAPI + Uvicorn, sync endpoint functions | The dependencies (SQLAlchemy, neo4j, qdrant, openai) all use sync clients. FastAPI runs sync endpoints in a thread pool, so thread safety is mandatory |
| Relational DB | MySQL 8.4 LTS (SQLAlchemy 2.1 + PyMySQL) | Unit tests use SQLite; dialect differences live in one place, `db/dialect.py` |
| Vector DB | Qdrant v1.20.3 | Unit tests use `QdrantClient(":memory:")`, which behaves like the server |
| Graph DB | Neo4j 2026.10 Community | Holds the knowledge graph the agent uses to find related incidents and companies |
| Cache | **theine** (instead of Caffeine) | Caffeine is a Java library and can't be used from Python. theine is a Python library modeled on Caffeine: same W-TinyLFU eviction, Rust core, thread safe, built-in cache-stampede protection |
| LLM | OpenAI `gpt-6.2-sol` (Responses API + Structured Outputs, strict json_schema) | The model is fixed and not switchable; reasoning effort is `low` to control cost (the API rejects `none`); the key is read only from the `OPENAI_API_KEY` env var |
| Embedding | fastembed `BAAI/bge-small-en-v1.5` (384 dims, local CPU) | Free, works without network or key, deterministic results; swappable through the `Embedder` interface |
| ML | scikit-learn | TF-IDF plus three classifiers compared; labels are MIT risk domains |
| Data processing | pandas 3 | Required by the course; used for import, cleaning and analysis. Note pandas 3 enables Copy-on-Write by default and strings default to the `str` dtype |
| Retry / timeout | tenacity + each client's own timeout + thread-pool timeout + a small home-grown circuit breaker | See §5.3 |
| Deployment | `docker compose` starts the 3 databases; the backend runs locally | No server deployment needed; all ports bind to 127.0.0.1 only |

## 3. Architecture

```mermaid
flowchart TB
  subgraph API["api/ (FastAPI routers, DTOs, middleware)"]
  end
  subgraph SVC["services/ + agent/ (use cases)"]
    S1[IncidentService]
    S2[SimilarIncidentSearch]
    S3[RiskAssessmentService]
    S4[OrganizationService]
    S5[AnalyticsService]
    S6[ChatService → ChatAgent]
  end
  subgraph INFRA["infrastructure adapters"]
    DB[(db/ MySQL<br/>UnitOfWork + Repositories)]
    VEC[(vector/ Qdrant<br/>VectorStore + Embedder)]
    GR[(graph/ Neo4j<br/>GraphStore)]
    LLM[llm/ OpenAI<br/>StructuredOutputRunner]
    ML[ml/ RiskClassifier]
    AN[analytics/ pandas]
  end
  subgraph CORE["core/ + cache/ (config, logging, errors, resilience, theine cache)"]
  end
  PIPE[pipeline/ IngestionPipeline] --> ING[ingestion/ snapshot → pandas clean]
  PIPE --> DB & VEC & GR & ML
  API --> SVC --> INFRA
  INFRA --> CORE
  SVC --> CORE
  CONT[container.py composition root] -.wires.-> API & SVC & INFRA
```

**Layering rule**: dependencies only point downward. `core/` depends on no business package. `services/` depend only on abstract interfaces (Protocol / ABC); concrete implementations are injected in `container.py`.

| SOLID principle | How it's applied |
|---|---|
| S Single responsibility | Reading CSV (reader), cleaning (cleaner), validation (validator), persistence (repository) and orchestration (pipeline stage) are separate classes |
| O Open/closed | Adding an agent tool, classifier candidate, pipeline stage or taxonomy means registering a new class, not editing existing code |
| L Liskov substitution | Every implementation of `Embedder`, `VectorStore`, `GraphStore`, `LLMClient`, `CacheBackend` (including test fakes) is interchangeable |
| I Interface segregation | Small, focused Protocols; no do-everything "god services" |
| D Dependency inversion | Services receive interfaces in their constructors; `container.py` is the only place that knows concrete classes |

### 3.1 Directory layout

```
src/risk_radar/
  core/        config, logging, errors, context, resilience, hashing, clock
  cache/       CacheBackend protocol, TheineCacheBackend, CacheService (single-flight, namespaces)
  domain/      pure dataclasses/enums shared by all layers (no infrastructure imports)
  ingestion/   snapshot catalog/download/extract, pandas readers, cleaners, validators, CleanSnapshot
  db/          engine/session/UnitOfWork, mixins, models, audit, dialect helpers, bulk sync, repositories
  vector/      Embedder protocol + FastEmbed/Hashing embedders, QdrantVectorStore
  graph/       GraphStore protocol, Neo4jGraphStore, Cypher queries
  llm/         LLMClient protocol, OpenAIResponsesClient, strict schema builder, StructuredOutputRunner, call store
  ml/          classifier candidates, trainer/evaluator, model registry
  analytics/   pandas trend / top-N / distribution computations
  services/    use-case services consumed by the API
  agent/       tool registry, tools, planner, answer composer, ChatAgent (+ offline fallbacks)
  pipeline/    Stage protocol, IngestionPipeline, concrete stages, run tracking
  api/         FastAPI app factory, routers, schemas, middleware, error handlers
  knowledge/   checklists.yaml (MIT-domain mitigation checklists) + loader
  container.py composition root (thread-safe lazy singletons)
  cli.py       `risk-radar` CLI: init-db / ingest / serve / doctor
tests/
  fixtures/aiid_mini/   small real-schema CSVs incl. known data quirks
  unit/<package>/       no external services (SQLite, Qdrant :memory:, fakes)
  integration/          marker `integration`; needs `docker compose up -d`
```

## 4. Data design

### 4.1 MySQL common columns (mixins)

| Mixin | Columns | Purpose |
|---|---|---|
| `AuditMixin` | `created_at`, `updated_at` (DATETIME(6), stored in UTC), `created_by`, `updated_by`, `version` (optimistic lock; also equals the edit count) | Records who created/changed a row and when; prevents concurrent overwrites |
| `SoftDeleteMixin` | `is_deleted` (indexed), `deleted_at`, `deleted_by` | **Every deletion is a soft delete**; the session layer forbids hard deletes; default queries filter out deleted rows |
| `IngestedMixin` | `content_hash` CHAR(64), `source_snapshot_id`, `last_ingest_run_id` | Detects whether data changed (idempotency) and traces each row to its snapshot |
| `audit_log` table | `entity_table`, `entity_pk`, `action` (INSERT/UPDATE/SOFT_DELETE/RESTORE), `changes` (JSON: field → [old, new]), `actor`, `request_id`, `run_id`, `created_at` | Full record of every change; "recent changes" queries read this table directly |

### 4.2 MySQL tables

| Table | Natural key / unique constraint | Main indexes | Notes |
|---|---|---|---|
| `snapshots` | `snapshot_id` | — | Snapshot download records: url, sha256, size, status |
| `ingestion_runs` | `run_id` (UUID) | (`stage`, `status`, `finished_at`) | One row per pipeline stage run: input fingerprint, stats, errors; drives idempotent skipping |
| `incidents` | `incident_id` | (`is_deleted`,`year`), (`is_deleted`,`incident_date`), `mit_risk_domain`, FULLTEXT(`title`,`description`) | MIT labels are denormalized into this table so filters need no join |
| `organizations` | `slug` | `canonical_slug` | Deployers, developers and harmed parties stored as one entity type; duplicates merged via an alias map (e.g. facebook → meta) |
| `incident_entities` | (`incident_id`,`organization_id`,`role`) | (`organization_id`,`role`,`incident_id`) covering index | Company-incident lookups hit the index only |
| `reports` | `report_number` | `source_domain`, `date_published` | **Report body text is not stored** (copyright); only title, link, source, date, language |
| `incident_reports` | (`incident_id`,`report_number`) | `report_number` | Incident-report links |
| `incident_duplicates` | `duplicate_incident_id` | `canonical_incident_id` | Duplicate chains already resolved (342 → 88 → 1057) |
| `classifications` | (`namespace`,`incident_id`) | `incident_id` | Raw MIT, GMF and CSETv1 attributes stored as JSON for future use |
| `ml_models` | `model_version` | `is_active` | Training metrics, confusion matrix, model file path |
| `risk_predictions` | (`incident_id`,`model_version`) | `predicted_domain` | Predictions for incidents missing labels, kept apart from the source labels (MIT AI Incident Tracker; stored as `human`) |
| `llm_cache` | `cache_key` | — | Second-level persistent LLM cache: validated JSON, hit count, last hit time |
| `llm_call_log` | `id` | (`cache_key`), (`purpose`,`created_at`), `request_id` | One row per call attempt: status, latency, token counts, error; for post-mortems |
| `risk_assessments` | `assessment_id` (UUID) | `input_hash` | Snapshot of an assessment's input and result, reproducible |
| `chat_sessions` / `chat_messages` | UUID | (`session_id`,`created_at`) | Chat history: citations, execution plan, tool evidence, linked LLM call ids |

**SQL performance rules**
- All queries are parameterized (injection-safe).
- Pagination is keyset (`WHERE incident_id > :cursor`), never OFFSET.
- Bulk writes go in batches of 1000 rows using SQLAlchemy insertmanyvalues.
- Bulk lookups by id use `IN`, at most 1000 ids per batch.
- Large files (reports.csv, 45 MB) are read in slices with `chunksize`, and `usecols` skips the body column.
- Analytics DataFrames are fetched with a single SQL query, then cached by `data_version`.

### 4.3 Qdrant
- Collection name: `incidents__bge-small-en-v1.5__384`. The name includes model and dimensions, so switching models never collides with old vectors.
- Cosine distance. The point id is the `incident_id`, so upserts are naturally idempotent.
- Payload fields: `incident_id, title, year, incident_date, mit_risk_domain, deployers, content_hash, snapshot_id, is_deleted`.
- Payload indexes on `year`, `mit_risk_domain`, `deployers`, `is_deleted`.
- Incremental updates: if `content_hash` hasn't changed, the embedding is not recomputed. Deletes are soft: set `is_deleted` to true in the payload and filter it out at search time.

### 4.4 Neo4j knowledge graph

```mermaid
flowchart LR
  E1[Entity] -- DEPLOYED --> I[Incident]
  E2[Entity] -- DEVELOPED --> I
  I -- HARMED --> E3[Entity]
  I -- IN_SUBDOMAIN --> RS[RiskSubdomain] -- PART_OF --> RD[RiskDomain]
  R[Report] -- ABOUT --> I
  I -- DUPLICATE_OF --> I2[Incident]
```
- Every node type's key has a unique constraint. Writes use `UNWIND $rows … MERGE` in batches of 1000, naturally idempotent.
- Deletes are soft: set `is_deleted=true`; every query filters it out.
- Two typical queries:
  1. Related incidents: incidents sharing a deployer, developer or risk subdomain, ranked by weighted overlap.
  2. Company profile: a company's incidents counted by role and risk domain, plus companies that often appear alongside it.

### 4.5 Idempotency
- Each pipeline stage first computes an "input fingerprint". If a successful run with the same fingerprint exists, the stage is skipped; `--force` reruns it.
- Relational sync splits rows by `content_hash` into four groups: new, changed, unchanged, gone. Gone rows are soft-deleted; soft-deleted rows that reappear are restored. Importing the same snapshot twice gives 0 writes the second time.
- Qdrant and Neo4j data are derived from MySQL (MySQL is the single source of truth); point ids and MERGE both key on primary keys.
- LLM calls: the same input yields the same cache key; a hit returns the already validated result.
- Model training: model version = hash(training data + params + sklearn version). An existing version is not retrained.

## 5. Cross-cutting concerns

### 5.1 Logging (levels)
| Level | Used for |
|---|---|
| DEBUG | Cache hit/miss, SQL batch sizes, parameter summaries of external calls |
| INFO | Stage start and end (with counts and duration), request access log, model training results |
| WARNING | Retries, fallbacks (offline mode), data quality issues (bad rows repaired or dropped), circuit breaker opening |
| ERROR | Failed stages or requests (with `exc_info`), format retries exhausted |
| CRITICAL | Invalid config at startup that prevents the service from running |

- Every log line automatically carries `request_id`, `run_id`, `actor` (passed via contextvars).
- Console output is human-readable; file output is JSON Lines: `logs/<process-name>.jsonl` gets DEBUG and up, `logs/<process-name>-error.jsonl` gets WARNING and up, rotated by size. The API and CLI use different process names so two processes never rotate the same file on Windows (which fails).
- The `log_duration()` context manager records duration and failures uniformly.

### 5.2 Error hierarchy
The base class is `RiskRadarError(code, message, details, retryable, http_status)`, with subclasses by domain: `InputValidationError`, `NotFoundError`, `ConflictError`, `ConfigurationError`, `DataQualityError`, `ExternalServiceError` (with `LLMUnavailableError`, `LLMFormatError`, `LLMRefusalError`, `VectorStoreError`, `GraphStoreError`, `DatabaseError`, `CircuitOpenError` under it), `OperationTimeoutError`, `IngestionLockedError`.
- Third-party exceptions are caught only in adapters, converted to the types above and re-raised with `raise … from exc`, keeping the original traceback.
- The API always returns `{"error": {"code", "message", "details", "request_id"}}`.

### 5.3 Timeouts, retries, circuit breaking, rate limiting
| Call | Timeout | Retries | Other |
|---|---|---|---|
| OpenAI | 60s | Network or 5xx errors retried up to 3 times (exponential backoff with jitter); **format errors get a separate 3 retries** | Circuit breaker opens for 30s after 5 consecutive failures; `BoundedSemaphore(4)` caps concurrency |
| Qdrant | 10s | 3 times | Raises `VectorStoreError` on failure |
| Neo4j | Connect 5s, transaction 15s | Driver auto-retries transient errors | One session per operation |
| MySQL | Connect 5s, read/write 30s | Retries only connection errors | `pool_pre_ping` on; pool size matches the API thread pool |
| Snapshot download | 120s | 3 times, Range resume supported | sha256 verified |
| Agent tools | 15s per tool | — | Run in parallel on a thread pool; a tool timeout only drops that tool's result, it never fails the whole request |

### 5.4 Caching
- **Level 1**: in-process theine `CacheService`, providing:
  - namespaces
  - cache key = `namespace:generation:data_version:sha256(params)`
  - `get_or_compute`: check, lock by key, check again (single-flight), so each key is computed only once at a time
  - invalidation of a whole namespace (bump the generation)
- **Level 2**: LLM only, stored in the MySQL `llm_cache` table; survives process restarts and is traceable.
- Cached values are read-only; callers must not mutate them. DataFrames rely on pandas CoW against accidental edits.

### 5.5 LLM structured-output flow
1. Convert the pydantic model to a strict JSON Schema (`additionalProperties: false`, all fields required) and send it as `text.format = json_schema`.
2. Check the level 1 cache, then level 2. On a hit, revalidate against the schema; a failure counts as a miss.
3. On a miss, call the API behind the circuit breaker, concurrency limit and network retries.
4. **Format checks**:
   - `status` must be `completed`; check for a refusal.
   - Parse with `json.loads`, then validate with `schema.model_validate`.
   - Finally run business validators, e.g. "cited incident ids must be in the context".
5. If the format is bad, append the error as a correction prompt and ask again, **at most 3 retries** (so at most 4 attempts total). If all fail, raise `LLMFormatError`.
6. Every attempt is written to `llm_call_log`; successful results go into the level 2 and level 1 caches.
7. The agent works in three steps: **plan, execute, answer**:
   - Step 1: the LLM outputs a structured `QueryPlan` choosing which tools to call and with what arguments.
   - Step 2: tools run deterministically per the plan, possibly in parallel.
   - Step 3: the LLM outputs a structured `ChatAnswer`, and its citations are validated.

   Both LLM calls are single-turn requests, so they can be cached, retried and tested. With no key or an open circuit breaker, it falls back to a heuristic planner plus template answers.

### 5.6 Thread-safety checklist
- SQLAlchemy: one global engine; one Session (UnitOfWork) per request or unit of work, never shared across threads.
- Container singletons: lazy loading behind a lock (Python 3.12's `cached_property` no longer locks, so it can't be used).
- theine itself is thread safe; single-flight uses per-key reentrant locks (`KeyedLock`). No striped locks: when different keys share one lock, nested loads can deadlock.
- Classifier model: read-only `predict`; swapping models atomically replaces the reference under a lock.
- Neo4j, Qdrant, OpenAI clients: globally shared (they are thread safe); Neo4j sessions are created per operation.
- Ingestion: double locking, `threading.Lock` in-process plus MySQL `GET_LOCK` at the database level, so two imports can never run at once.
- No mutable state at module level.

### 5.7 Traceability
- Every row can be traced to its snapshot and run.
- Every change is written to `audit_log`.
- Every LLM call is written to `llm_call_log`.
- Every risk check and chat stores its input, result and citations.
- Every model is registered with its version and metrics.

## 6. Milestones and steps (each step has a small goal and acceptance criteria)

> Status lives in `PROGRESS.md`. Versioning: small steps bump the third number, milestones bump the second. Commit right after each step with subject `vX.Y.Z 📌 <summary>`; the body says what changed so the next AI can follow.

### M0 Repo and planning → v0.0.0
- **S0.1 Repo skeleton**: git init; add `.gitignore` (secrets, data, models, logs), `.env.example`, `pyproject.toml`, `requirements.txt`, `docker-compose.yml`.
  - Acceptance: `git status` does not show `.env`, `data/`, `.venv/`.
- **S0.2 Planning docs**: `PLAN.md`, `PROGRESS.md`, `CLAUDE.md`, `README.md`.
  - Acceptance: a fresh AI reading only these files knows what to do next and how.

### M1 Infrastructure and shared contracts → v0.0.1 (done on the main thread, not by subagents)
- **S1.1 core**:
  - `Settings` (pydantic-settings, a separate env var prefix per config group, immutable)
  - `configure_logging` and `log_duration`
  - error hierarchy
  - contextvars context
  - `RetryPolicy`, `CircuitBreaker`, `run_with_timeout`, `KeyedLock`
  - `stable_json` and `sha256_hex`
  - `Clock`
  - Acceptance: unit tests cover retry counts, circuit breaker state transitions, timeouts, per-key locking under multiple threads.
- **S1.2 cache**: `CacheBackend` protocol, `TheineCacheBackend`, `CacheService`.
  - Acceptance: with 16 threads requesting the same key at once, the loader runs exactly once; namespace invalidation works; TTL expiry works.
- **S1.3 Shared contracts**:
  - `domain/`: enums, DTOs, MIT risk domain constants
  - `ingestion/schema.py`: column-name constants for each CleanSnapshot DataFrame
  - `db/base.py`, `db/types.py`, `db/models.py`: all table definitions
  - `db/session.py`: skeletons of `Database` and `UnitOfWork`
  - `vector/base.py`, `graph/base.py`, `llm/base.py`: Protocol definitions
  - Acceptance: `Base.metadata.create_all` succeeds on SQLite; ruff passes.

### M2 Parallel modules (after M1, 5 subagents, one directory each) → v0.0.3 – v0.0.7
> v0.0.2 inserted an extra step: an isolated test environment (MySQL test database, neo4j-test container) and the analytics/ml frame contracts, so every later version shifted by one.
- **S2.1 ingestion** (v0.0.3):
  - Rewrite the teammate's script as three classes, `SnapshotCatalog`, `SnapshotDownloader`, `SnapshotExtractor`:
    - use the pinned snapshot by default;
    - support Range resume;
    - verify sha256 after download;
    - guard against path traversal when extracting.
  - Write pandas readers (reports read in slices), cleaners and validators that produce `CleanSnapshot` and `DataQualityReport`.
  - Cleaning rules:
    - repair or drop JSON list columns that fail to parse, with counts;
    - resolve duplicate chains;
    - normalize slugs and merge by alias;
    - derive `source_domain` from the url when the domain is missing;
    - count date parse failures;
    - compute each row's content_hash.
  - Test fixtures are sampled from real data, with known bad data added.
  - Acceptance:
    - tests for normal data, edge cases and invalid input;
    - missing required columns raise `DataQualityError`;
    - stats on the mini fixture are correct;
    - the CleanSnapshot built from the real snapshot matches the row counts in §1.
- **S2.2 db** (v0.0.4):
  - `Database`: pool settings, timeouts, SQLite test mode.
  - `UnitOfWork`: creates the repositories.
  - Audit listener: writes `audit_log` automatically and forbids hard deletes.
  - `dialect.py`: MySQL and SQLite upsert variants, advisory lock.
  - `BulkSynchronizer`: four-way grouping, batched writes, batched audit.
  - Repositories: keyset pagination; bulk lookup by id; FULLTEXT search (falls back to LIKE on SQLite); analytics DataFrames; change-history queries.
  - Acceptance:
    - importing the same data twice gives 0 writes the second time;
    - changing one row gives 1 update and 1 audit row;
    - deleting a row is a soft delete, hidden from default queries;
    - restoring a row gives a RESTORE audit row;
    - an optimistic-lock conflict raises `ConflictError`;
    - hard deletes are rejected.
- **S2.3 vector + graph** (v0.0.5):
  - vector:
    - `FastEmbedEmbedder`: lazy loading, locked while loading, batched;
    - `HashingEmbedder`: deterministic, for tests and offline fallback;
    - `CachedEmbedder`: decorator that caches query embeddings;
    - `QdrantVectorStore`: creates the collection and payload indexes, incremental upsert, soft delete, filtered search.
  - graph:
    - `Neo4jGraphStore`: constraints, batched MERGE, soft delete, related-incident query, company-profile query.
  - Acceptance:
    - Qdrant in `:memory:` mode passes search, filter and idempotency tests;
    - Neo4j integration tests pass under docker (marked integration).
- **S2.4 llm** (v0.0.6):
  - strict schema builder;
  - `OpenAIResponsesClient`: converts openai exceptions to our error types;
  - `StructuredOutputRunner`: two-level cache, single-flight, circuit breaker, concurrency limit, network retries, 3 format retries with correction prompts, a log row per attempt;
  - `SqlLLMCallStore`.
  - Acceptance (all with `ScriptedLLMClient`, no network):
    - 2 format errors then success: 3 attempts, 3 log rows;
    - 4 format errors in a row: raises `LLMFormatError`;
    - refusal: raises `LLMRefusalError`;
    - network errors are retried;
    - fast failure once the circuit breaker is open;
    - a level 2 cache hit does not call the client;
    - 8 threads requesting the same key call the client only once.
- **S2.5 ml + analytics** (v0.0.7):
  - Three candidate classifiers: LogReg, calibrated LinearSVC, ComplementNB.
  - `ModelTrainer`: stratified 5-fold cross-validation, macro-F1 and confusion matrix.
  - `ModelRegistry`: saves models with joblib, registers them in `ml_models`, switches the active model thread-safely.
  - `IncidentAnalytics` (pandas):
    - trends by year or month;
    - outputs `partial_period_end` to flag that 2026 data is incomplete;
    - Top-N companies;
    - risk distribution;
    - label coverage per year.
  - Acceptance:
    - results are reproducible with a fixed random seed;
    - no retraining when training data hasn't changed;
    - empty input returns an empty result, no exception;
    - invalid params (reversed year range, N≤0) raise `InputValidationError`.

### M3 Business layer → v0.0.8 – v0.0.10
- **S3.1 services** (v0.0.8):
  - `DataVersionProvider`;
  - `IncidentService` (detail, search, change history);
  - `SimilarIncidentSearch`;
  - `RiskAssessmentService`: combines similarity search, classifier, subdomain distribution, checklist and an optional LLM summary (citations validated); stores the risk check and caches it;
  - `OrganizationService`;
  - `AnalyticsService`;
  - `knowledge/checklists.yaml`: 7 MIT risk domains, 3 to 5 checklist items each, crediting the MIT AI Risk Repository.
  - Acceptance:
    - risk checks are reproducible;
    - without a key the summary uses a deterministic template;
    - an empty, too long or non-English description returns a clear error or warning.
- **S3.2 agent + chat** (v0.0.9):
  - `Tool` abstract base class and `ToolRegistry`;
  - 5 tools: semantic search, incident detail, related incidents from the graph, company profile, risk stats;
  - `LLMQueryPlanner` and `HeuristicPlanner`;
  - `LLMAnswerComposer` and `TemplateAnswerComposer`;
  - `ChatAgent`: runs tools in parallel, each with a timeout;
  - `ChatService`: stores sessions; deleting a session is a soft delete.
  - Acceptance:
    - an unknown tool or invalid arguments in the plan fall back and are logged;
    - an answer citing a nonexistent id triggers a format retry;
    - when one tool times out, the other evidence still comes back;
    - offline mode answers end to end.
- **S3.3 pipeline** (v0.0.10):
  - `Stage` protocol;
  - 6 stages: acquire, load_relational, index_vectors, sync_graph, train_model, predict_risks;
  - `IngestionPipeline`: takes the ingestion lock, skips completed stages by input fingerprint, records runs, resumes after failure.
  - Acceptance:
    - running twice in a row skips every stage the second time;
    - rerunning after a mid-way failure resumes from the failed stage;
    - with two threads running at once, one gets `IngestionLockedError`.

### M4 API and wiring → v0.0.13 (actual version)
- **S4.1 container**:
  - lazy singletons behind a lock;
  - components replaceable in tests;
  - `close()` releases resources in reverse dependency order.
- **S4.2 API**:
  - middleware: request id, access log, timing;
  - unified exception handling;
  - 8 router groups: health/ready, incidents, search, assessments, organizations, analytics, models, chat;
  - parameter limits: `limit≤100`, `k≤50`, text length ≤4000;
  - OpenAPI docs.
- **S4.3 CLI**: `risk-radar init-db | ingest [--stages] [--force] | serve | doctor`.
- Acceptance:
  - with TestClient plus SQLite, Qdrant `:memory:` and fakes, every router has tests for normal, edge and error cases;
  - `/ready` reports the state of each dependency.

### M5 Integration check → v0.1.0 (backend milestone)
- **S5.1** Start services with `docker compose up -d`, all three dependencies healthy; then run `risk-radar ingest` on the real snapshot.
  - Acceptance: counts in MySQL, Qdrant and Neo4j match the snapshot; a second run gives 0 writes.
- **S5.2** Integration tests: `pytest -m integration` all pass.
- **S5.3** End-to-end smoke check: the risk check, chat and analytics endpoints return meaningful results. Verify offline mode; with `OPENAI_API_KEY` set, also verify LLM mode and that cache hits cost nothing.
- **S5.4** Docs: README covers install and run; every package README is current; a full review (by a reviewer subagent).
- **Status (v0.1.0)**: S5.1, S5.2, S5.4 done, and S5.3 offline mode done. The real-call check of S5.3 LLM mode is still open until `OPENAI_API_KEY` is set in `.env`; it is tracked in the to-do list in `PROGRESS.md`.

### M5.5 MIT risk mitigation repository → v0.1.3 – v0.1.5
- **Data**: MIT AI Risk Mitigation Repository, pinned snapshot 2026-10-08, sha256 pinned in config, license CC BY 4.0. 2,206 mitigations from 47 documents. Each is tagged with an MIT risk domain (domain codes 1–7 map one-to-one to our 7 domains; 27 are uncoded), actor (Developer 894, Deployer 723, Governance Actor 403, etc.), lifecycle stage, NIST AI RMF function and source document.
- **S5.5a Contracts (v0.1.3, main thread)**: `MitigationSettings`, the `mitigations` table (audit, soft delete, provenance, FULLTEXT index), the `MitigationRef` DTO, `mitigations/schema.py` (`MITIGATIONS` frame spec, stable `mitigation_point_id`, domain code map, attribution text).
- **S5.5b Import (v0.1.4, subagent)**:
  - download the workbook (pinned URL, sha256 verified, atomic write, reused if present with a matching hash);
  - read and clean the Mitigations and Documents sheets with pandas;
  - two new pipeline stages: `load_mitigations` (written by BulkSynchronizer, fingerprint = workbook hash + cleaner version) and `index_mitigations` (writes a separate Qdrant collection, re-embedding only changed content).
  - Acceptance: re-import gives 0 writes; the real workbook has 2,206 rows; missing header columns raise `DataQualityError`.
- **S5.5c Service and endpoint (v0.1.5, subagent)**:
  - `MitigationService.recommend`: picks mitigations by semantic similarity within the top-ranked risk domains, by default only deployer and developer ones;
  - risk check results include sourced mitigations, the Markdown report carries the CC BY attribution, and the LLM summary context includes these mitigations;
  - new chat tool `mitigation_search`;
  - new endpoint `GET /api/v1/mitigations`;
  - the original hand-written checklists stay, as a per-domain summary.

### M6 Frontend → v0.1.6 (design), v0.2.0 (implementation)
- The frontend uses **React** (user's choice, replacing the originally planned Gradio) and calls the backend `/api/v1`: risk check, company lookup, trends dashboard (at least 4 interactive charts), incident and mitigation libraries, model notes, chat side panel, plus 404, 500, 503 and offline error pages.
- **S6.1 Design (v0.1.6)**:
  - write `PRODUCT.md` (audience, purpose, constraints) following impeccable's init flow;
  - write `design/M6-UX-PLAN.md`: user scenarios, routes, interaction principles, five design libraries, tech stack, required backend changes;
  - build the style lab `design/style-lab/`: 5 styles × 8 palettes, all on real data (a prototype; removed from the tree after M6, see the `PROGRESS.md` rulings);
  - write the implementation plan after the user decides.
- **S6.2 onward (v0.2.0)**: implementation. Port the five libraries into React in the chosen style, then build the pages; the required backend changes (see section 6 of the UX plan) are done alongside.
- **S6.3 Polish and security (v0.2.1, web 1.0.0)**: three polish passes in order: unslop, make-interfaces-feel-better, web-design-guidelines; a security review with security-guidance, then simulated attack tests; check every page at four widths: phone, iPad, laptop, ultrawide. The frontend version is kept separately in `frontend/package.json`; the delivered version is 1.0.0.

### M8 AI vendor data and external sources → v0.3.0 / web 1.5.0
- Design authority: `design/M8-VENDOR-DATA-PLAN.md` (source list, table schemas, import stages, endpoints, pages, curation rules, steps S8.0–S8.9).
- Scope:
  - P0: complete citations and add a /sources page; show MIT causal dimensions (3), GMF, CSETv1; add OECD AIM cross-links.
  - P1: court AI hallucination cases, FMTI, FLI, Epoch, MITRE ATLAS, MIT Tracker severity.
  - P2: four kinds of public data from OpenAI, Anthropic, Google, Microsoft, Meta: usage / economics, threat reports, self-reported incidents, safety eval catalogs (transparency stats were dropped during review).
- Architecture (user chose option C): data that must link to incidents, risk checks, search, chat or company entities goes through the backend (MySQL + Qdrant); display-only aggregates are generated as static JSON at build time and shipped with the frontend. Both paths share the `external/` readers; attribution has a single source registry, `knowledge/sources.yaml`.
- Risk scoring is unchanged: vendor disclosures and external data take no part in scoring and stay out of the LLM summary.
- Delivery: step-by-step commits and pushes on branch `m8-vendor-data`, merged to `main` after full acceptance and shipped in one go; production data is exported locally and imported on apps-1.
- Actual delivery (branch v0.2.4–v0.2.26; see the `PROGRESS.md` version log and Rulings): 11 new tables (incident cross-links 1,166, incident severity 1,832, O*NET activities 2,460 and occupation-activity 13,538, vendor usage metrics 5,390 + occupation metrics 519, company ratings 388, models 1,103, ATLAS 337 objects / 1,302 relations, vendor disclosures 285), 3 new vector collections (O*NET, ATLAS 248, disclosures 285), 8 static labs JSON files; 7 new endpoints (`/sources`, `/disclosures`, `/disclosures/stats`, `/atlas/techniques`, `/organizations/{slug}/benchmarks`, `/usage/match`, `/analytics/causal`) and 4 chat tools; 3 new pages (`/labs/usage`, `/labs/disclosures`, `/sources`), with matching sections added to the results, incident, company, trends and model pages. Curated data: 285 disclosures and 113 safety eval documents; spot-check report in `design/m8-curation-report.md`. Regression: the bank customer-service example's `ranked_risks` is identical before and after M8.

### M9 Visual upgrade and polish of the M8 UI → web 1.6.0
- Design authority: `design/M9-UI-POLISH-DESIGN.md` (the user confirmed the scope, option A and every section in chat).
- Scope: the 3 new pages (`/labs/usage`, `/labs/disclosures`, `/sources`) and the sections M8 added to existing pages (results, company, trends, incident).
- Approach (user chose option A):
  - each new page opens with a full-width dark stage holding a new effect built on real data: dot-matrix world map, case dot swarm, data flow diagram;
  - the remaining charts get polished under one shared set of finish rules;
  - the new sections on existing pages become small visualizations: ATLAS attack chain, match-score ring, grade ring, half-circle gauge, etc.
- New data: Natural Earth 1:50m (public domain) converted at build time to the dot grid `world-dots.json`; ATLAS tactic order `atlas-tactics.json`. No new dependencies; production needs no data re-import.
- Delivery: on branch `m9-ui-polish`, sliced into U0 (main thread: source registry, config, static files, shared helpers) and U1–U5 (one per page, in parallel), merged to `main` after review.

## 7. Working agreement (summary; details in `CLAUDE.md`)
- Every class and function gets a one-line English docstring. Every package has an English `README.md` stating purpose, main classes and `Last updated: vX.Y.Z`. Code changes update these docs too.
- After each step: run that step's tests and ruff, update `PROGRESS.md`, then commit with subject `vX.Y.Z 📌 …`.
- Parallel subagents edit only their assigned directories; shared contracts (the output of M1) change only on the main thread.
- Secrets live only in `.env` (git-ignored); no real key ever appears in code or tests.

## 8. Risks and mitigations
| Risk | Mitigation |
|---|---|
| Graders face a complex setup (3 databases plus a key) | One command, `docker compose up -d`; offline mode without a key; unit tests need no external services |
| Being asked about architecture details at the defense | Every package has a README with architecture and class diagrams; both teammates read them all |
| LLM cost | Two-level cache, reasoning set to low, concurrency cap, circuit breaker |
| Copyright of report content | Report body text is never stored or shown, only linked; the dataset is credited under CC BY-SA 4.0 |
| Reporting bias, incomplete 2026 data | Analytics endpoints return `partial_period_end` and label coverage; the frontend must flag them |
| `openai.lib._pydantic.to_strict_json_schema` is a private API | Called in one place only, `llm/schema.py`, with tests; if an SDK upgrade changes it, the tests fail |
| Licensing and attribution of external data (M8) | The single registry `knowledge/sources.yaml` generates both the endpoints' `attribution` field and the static `sources.json`, and a test checks they match; vendor reports store only facts, short titles, our own summaries and links |
| Vendor usage data uses different definitions (M8) | Shown side by side only: no composite metric, no correlation with incident counts; each chart states its definition and limits |
