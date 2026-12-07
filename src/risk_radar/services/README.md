# risk_radar.services

Business layer used by the API and the chat agent. Services depend on Protocols (`Embedder`, `VectorStore`,
`GraphStore`, `ActiveModelProvider`, `StructuredOutputPort`) plus `Database`, `CacheService` and
`DataVersionProvider`; only the container wires concrete classes.

## Modules
| File | Contents |
|---|---|
| `versions.py` | `DataVersionProvider(db, *, ttl_seconds=30)`: `current()` = `IngestionRunRepository.cache_version()` (the relational data version plus a short hash of the latest runs of `EXTRA_DATA_STAGES`) cached for the TTL under a lock; `invalidate()`. |
| `incidents.py` | `IncidentService(db, cache, versions, *, max_page_size)`: `get_detail` (namespace `incident_detail`; detail carries `links`, `ratings`, `causal`, `gmf`, `cset` from `IncidentExtrasRepository`, GMF / CSET from published classifications only), `search` (keyset page; `page.extra["total"]` = `count(...)` for the same query/filters/organization, cached in `incident_count`), `history` (audit entries). `incident_source_ids(detail)` returns the `knowledge/sources.yaml` ids a detail shows. |
| `search.py` | `SimilarIncidentSearch(embedder, store, db, cache, versions, *, max_k, max_text_chars)`: `validate`, `search(text, *, k, filters)`. |
| `models.py` | `AssessmentRequest`, `RankedRisk` (computed `level`), `SubdomainShare`, `risk_level(score)` with the only copy of the thresholds `HIGH_RISK_SCORE` = 0.25 / `ELEVATED_RISK_SCORE` = 0.12. |
| `stats.py` | `StatsService(db, cache, versions, registry, *, snapshot_id, snapshot_date).overview()` -> `StatsOverview` (namespace `stats_overview`). |
| `incident_map.py` | `IncidentMapService(store, cache, versions, executor, *, wait_seconds).get()` -> `IncidentMap`: t-SNE (2 components, perplexity 30 (capped at n-1), cosine, PCA init, seed 7) of `VectorStore.active_points()`, x/y normalised to 0..1, domain = leading digit of the MIT label (0 = unlabeled). |
| `summary.py` | `AssessmentSummary` / `KeyRisk` (LLM schema), `SummaryCitationValidator`, `build_summary_messages`, `TemplateSummaryBuilder`. |
| `assessment.py` | `RiskAssessmentService.assess(request)` / `get(assessment_id)`, `AssessmentResult`, ranking helpers. |
| `report.py` | `ReportExporter.to_markdown(result)`. |
| `mitigations.py` | `MitigationService(db, embedder, store, cache, versions, *, per_domain, max_k)`: `recommend(text, risk_domains, *, actors=DEPLOYER_ACTORS, per_domain=None)`, `similar(text, *, risk_domain=None, actors=DEPLOYER_ACTORS, limit=None)`, `search(*, risk_domains, actors, query, cursor, limit)` -> `Page[MitigationRef]`. |
| `organizations.py` | `OrganizationService(db, graph, cache, versions)`: `search(prefix, *, limit)`, `profile(slug)` -> `OrganizationProfile`. |
| `analytics.py` | `AnalyticsService(db, cache, versions, registry, *, snapshot_date)`: trend / top organizations / risk distribution / label coverage / organization timeline as `AnalyticsTable`; `causal(dimension, *, granularity="year")` (human MIT causal labels of active incidents; frame cached in `analytics_frames` under `{"frame": "causal"}`); `model_report()` -> `ModelReport`. |
| `work_activities.py` | `WorkActivityMatcher(embedder, store, db, cache, versions, *, top_k, min_score)`: `match(text)` -> IWAs scoring >= `min_score`, best first (namespace `work_activities`, `WORK_ACTIVITY_NAMESPACE`; stale vector hits are skipped with a WARNING). `top_k` / `min_score` come from `ExternalSourcesSettings.work_activity_top_k` / `work_activity_min_score`; the 0.65 default was calibrated with `tools/calibrate_work_activities.py` (smallest threshold with no unrelated-text hits, plus 0.01). |

## Similar-incident search
Text is whitespace-normalised and validated (blank, longer than `max_text_chars`, `k` outside `1..max_k`,
`SearchFilters.validate()` -> `InputValidationError`), embedded with `embed_query`, searched in the vector store, then
hydrated with `IncidentRepository.summaries` in rank order. Hits missing in MySQL are dropped with a WARNING
"vector index is stale". Results are cached in namespace `similar` keyed by normalised text, `k` and filters, with the
data version as cache version. Each hit carries the MIT AI Incident Tracker `severity` (nullable, LLM-classified,
reference only: never used in scoring).

## Mitigation recommendations
`MitigationService` works on its own vector collection (MIT AI Risk Mitigation Repository, CC BY 4.0). `recommend`
validates the text (blank -> `InputValidationError`) and domains (MIT labels only), embeds the text once and, per
domain in request order, searches with `SearchFilters(risk_domains=(domain,))`, over-fetching 4 x `per_domain`. Hits are
hydrated in one query with `MitigationRepository.by_point_ids`; hits missing in MySQL are dropped with a WARNING
"mitigation index is stale". Mitigations whose actor is not in `actors` are skipped (empty tuple = all actors; default
Deployer / Developer / Other (Multiple Actors)); the rest keep vector rank, carry `score` and are cut to `per_domain`
(`1..max_k`). Results are cached in namespace `mitigations` (data version as cache version; the namespace is in the
container's data-changed invalidation list). `similar` is the same search for one optional domain (no domain = whole
collection, including uncoded mitigations). `search` delegates to the repository (keyset page, domain/actor filters,
full-text query).

## Risk assessment
1. Normalise the request (collapsed whitespace, sorted unique domains) and validate it like a search.
2. Warnings: "description looks non-English" (< 50 % of letters ASCII), "no trained model yet", LLM fallbacks.
3. Retrieve `k` similar incidents; ask the active model (if any) for domain probabilities.
4. Neighbour distribution: each similar incident's risk label (human label, else model label) contributes its
   similarity score; shares are normalised over labelled neighbours. Subdomain shares use the same weights.
5. Ranking score per MIT domain:

   `score = 0.5 * classifier_probability + 0.5 * neighbour_share` (with a model),
   `score = neighbour_share` (no model). Zero scores are omitted; ties follow taxonomy order.
6. The top 3 domains select the checklist sections (`ChecklistProvider.for_domains`) and, when a
   `MitigationService` is wired, the recommended mitigations: `AssessmentResult.mitigations` maps each of those
   domains that has matches to its mitigations, plus `mitigation_attribution` (the CC BY 4.0 line). A vector
   store / database outage (`ExternalServiceError`, `OperationTimeoutError`) adds the warning "mitigation
   recommendations unavailable (<code>)", an empty collection the warning "no mitigations available yet"; the
   assessment never fails because of mitigations. Both fields default to empty, so older stored results still load.
7. Summary: if `include_summary` and `llm.available`, `StructuredOutputPort.run(purpose="assessment_summary",
   schema=AssessmentSummary)` with `SummaryCitationValidator` (every cited id must be a retrieved incident, every
   domain a ranked one). The prompt holds only the description, retrieved incident titles/descriptions/labels and up
   to 3 recommended mitigations (name + id) per top domain; the model is told to prefer them in
   `recommended_actions` (free text, no schema change). The response schema is built per request
   (`summary_schema_for(ids, domains)`): `cited_incident_ids` is an integer enum of the prompt's incident ids and
   `risk_domain` a string enum of the ranked domains, so Structured Outputs cannot cite anything else; the validator
   stays as a second line of defence. The template puts the best mitigation per domain first.
   `LLMUnavailableError`, `CircuitOpenError`, `OperationTimeoutError`, `LLMFormatError`, `LLMRefusalError` ->
   `TemplateSummaryBuilder`,
   `mode=offline`, warning. Without an LLM the template is used directly.
8. Persist with `AssessmentRepository.save` (uuid id, `input_hash` = fingerprint of the normalised request, data
   version, model version, mode, full result JSON) and cache in namespace `assessment` keyed by input hash + model
   version + LLM availability, with the data version as cache version. Concurrent identical requests are
   single-flighted with a per-key lock. An offline result produced because the requested LLM failed is returned but
   NOT cached, so identical requests retry the LLM once it recovers. The active model is read once per request and
   the same instance is used for the key, the stored row and the classification.

Reproducibility: an identical request returns the cached result; after a cache loss the newest stored assessment
with the same input hash, data version and model version is reused (unless the LLM is now available and the
stored one was offline).

## Incident map
The map is cached in namespace `incident_map` per data version. `get()` returns a cache hit directly; otherwise it
submits `CacheService.get_or_compute` to the injected executor (single-flight: concurrent first calls compute once)
and waits `wait_seconds`. A caller that times out gets `OperationTimeoutError` while the build continues, so a retry
finds the finished map; vector-store errors propagate and nothing is cached.

## Risk levels
`RankedRisk.level` is `high` (score >= 0.25), `elevated` (>= 0.12) or `low`; it is serialised with the result, shown
in the Markdown report's risk table and passed to the LLM summary prompt.

## Invariants
- All results are frozen dataclasses or frozen pydantic models with `to_dict()` returning JSON-compatible data;
  `AssessmentResult.model_validate(result.to_dict())` round-trips (used by `get`).
- Cached values are shared between threads and never mutated.
- Every cache entry is versioned by the cache version, so a new relational load or a new external load (mitigations,
  M8 sources) invalidates them implicitly, also in processes that did not run the ingest.

## Errors
- `InputValidationError` for invalid input (limits, blank/long text, filters, blank slugs/prefixes).
- `NotFoundError` for unknown incidents, organizations, assessments and when no model is active (`model_report`).
- `OrganizationService.profile` never fails because of the graph: `GraphStoreError` (or the slug missing in the
  graph) yields the MySQL part plus a warning, and that partial profile is not cached.
- Other infrastructure errors (`DatabaseError`, `VectorStoreError`) propagate unchanged.

The Markdown report adds a "Recommended mitigations (MIT AI Risk Mitigation Repository)" section per domain (name,
id, actor, lifecycle stage, linked source reference) followed by the attribution line.

Last updated: v0.2.8
