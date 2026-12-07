# risk_radar.db

MySQL system of record (SQLite in unit tests): schema, audit trail, bulk snapshot sync and repositories.

## Modules
- Contract (owned by the main thread): `types.py`, `base.py`, `models.py`, public API of `session.py`.
  - Mixins: `AuditMixin` (created/updated at+by, optimistic-lock `version`), `SoftDeleteMixin`
    (`is_deleted`, `deleted_at`, `deleted_by`), `IngestedMixin` (`content_hash`, `source_snapshot_id`, `last_ingest_run_id`).
  - `Database`: `from_settings`, `sqlite`, `session()` (commit/rollback; `StaleDataError` -> `ConflictError`,
    operational errors -> `DatabaseError`), `create_schema`, `ping`, `dispose`.
- `audit.py`: `install_audit_hooks(session_factory)` is a `SessionHook`; pass it as
  `Database(..., session_hooks=(install_audit_hooks,))`. A `before_flush` listener writes one `audit_log` row per new or
  modified `AuditMixin` instance: `INSERT` (natural key + `content_hash`), `UPDATE` (`{column: [old, new]}`, bookkeeping
  columns excluded), `SOFT_DELETE` / `RESTORE` (detected from the `is_deleted` transition). Actor, request id and run id
  come from `core.context`. `build_audit_rows` / `insert_audit_rows` serve the Core (bulk) path.
- `dialect.py`: `upsert_statement(table, rows, *, key_columns, update_columns, dialect)` (MySQL
  `ON DUPLICATE KEY UPDATE`, SQLite `ON CONFLICT`), `fulltext_condition(columns, query, *, dialect)` (MySQL
  `MATCH ... AGAINST` natural language mode; SQLite case-insensitive `LIKE`, all terms must match, wildcards escaped),
  `AdvisoryLocks(db).hold(name, *, timeout_seconds)` (MySQL `GET_LOCK` on a dedicated connection; SQLite per-instance
  named thread locks).
- `bulk.py`: `BulkSynchronizer(db, batch_size=1000).sync(model, records, *, snapshot_id, soft_delete_missing=True)`
  reads (natural key, pk, hash, is_deleted) once, partitions records into new / changed / restored / unchanged /
  missing and writes them with batched Core statements plus batched audit rows, all in one transaction per table.
  Returns `SyncStats`. `SnapshotLoader(sync).load(clean, snapshot_id=...)` maps `FRAME_SPECS` onto `SNAPSHOT_TABLES`.
- `unit_of_work.py`: `with UnitOfWork(db) as uow:` opens one session, exposes lazily created repositories
  (`incidents`, `organizations`, `audit`, `runs`, `snapshots`, `predictions`, `assessments`, `chat`,
  `mitigations`), plus `uow.repo(RepositoryClass)` for repositories without a named property (M8 slices), commits
  on success and rolls back on error.
- `repositories/`: session-bound queries. `IncidentRepository` (get/require, summaries, detail, keyset search, vector
  rows, inactive ids, analytics/training/prediction frames), `OrganizationRepository` (prefix search, alias
  resolution, incident ids, role counts), `AuditRepository`, `IngestionRunRepository` (start/succeed/fail,
  skip lookups, `data_version()` for stage fingerprints, `cache_version()` = data version + hash of the latest runs of
  `EXTRA_DATA_STAGES` for service caches), `SnapshotRepository`, `PredictionRepository`, `AssessmentRepository`,
  `ChatRepository`, `MitigationRepository` (`vector_rows`, `inactive_point_ids`, `by_point_ids` -> `MitigationRef`,
  keyset `search` by risk domains / actors / full text on name+definition with `id` descending, `count_active`;
  active rows only), `BenchmarkRepository` (via `uow.repo(...)`: `ratings_for(slugs)` -> active `OrgRating`s of an
  organization family with the rated entity name, ordered by source / edition / organization key / metric;
  `model_stats(slugs)` -> merged `OrgModelStats` or None; empty or blank slugs -> `InputValidationError`),
  `AtlasRepository` (via `uow.repo(...)`: `vector_rows()` -> `VectorRow`s of active techniques and mitigations
  whose hash covers the row hash and the display name,
  `inactive_point_ids()`, `techniques_by_point_ids(ids)` -> `AtlasTechniqueRef` with tactics via `achieves` and
  mitigations via `mitigates`; sub-techniques are named "Parent: Sub" and inherit tactics / mitigations they lack),
  `DisclosureRepository` (via `uow.repo(...)`: `vector_rows` -> `VectorRow`s with text `title. summary`,
  `inactive_point_ids`, `by_point_ids` -> `DisclosureRef`, keyset `search` by vendors / kinds / MIT domains / full
  text on title+summary ordered by `published_date` then `id` descending with cursor `"<YYYY-MM-DD>:<id>"`, `count`
  with the same filters, `stats` -> `DisclosureStats`; unknown filter values or malformed cursors ->
  `InputValidationError`), `UsageRepository` (via `uow.repo(...)`, active rows only: `onet_vector_rows`,
  `onet_inactive_point_ids`, `activities_by_point_ids` -> `WorkActivityMatch` with score 0.0, `activity_metrics(iwa_codes)`
  -> `VendorMetric`s per IWA, `top_occupations(iwa_codes, *, limit=5)` -> `(soc_major "NN-0000", weight)` pairs with
  `limit` in 1..50, `occupation_metrics(soc_codes)` -> `OccupationUsage`).
- `repositories/incident_extras.py`: `IncidentExtrasRepository` (via `uow.repo(...)`, active rows only, `IN` lists
  chunked to 1000): `active_incident_ids`, `links_for`, `ratings_for`, `severity_for` (MIT Tracker), `causal_for`,
  `published_taxonomies` (published classifications only), `causal_frame`.
- M8 external tables (`models.py`, section "external sources"): `incident_links`, `incident_ratings`,
  `onet_activities`, `occupation_activities`, `usage_activity_metrics`, `usage_occupation_metrics`, `org_ratings`,
  `ai_models`, `atlas_objects`, `atlas_relations`, `vendor_disclosures`; frame specs live in
  `risk_radar.external.schema`.

## Invariants
- Deletes are always soft: physical deletes of soft-delete rows, `audit_log` or `llm_call_log` (ORM `delete()` or
  `session.delete`) raise `SoftDeleteViolationError` once the audit hooks are installed.
- Re-running a sync with identical records performs zero writes and adds zero audit rows; a reappearing soft-deleted
  row is restored (`RESTORE`); every update bumps `version`.
- "Active" incidents are not soft-deleted and not duplicates (`canonical_incident_id IS NULL`); search, vector rows and
  frames only return active incidents. Risk labels prefer the human MIT domain, else the active model's prediction.
- Organization slugs are reported as canonical slugs; aliases resolve to their canonical organization.
- `IncidentRepository.count(...)` uses the same conditions as `search` (without cursor); `overview_counts()` returns
  active / human-labelled incidents and live reports. `ChatSession.assessment_id` (nullable) links a chat to a check.
- `data_version()` reads only `load_relational` and drives stage fingerprints; `cache_version()` also hashes the
  latest runs of `EXTRA_DATA_STAGES` and keys service caches, so external loads never re-run AIID-derived stages.
- `Database.create_schema()` also adds nullable model columns missing from existing tables (`ALTER TABLE ... ADD
  COLUMN`, WARNING per column), so additive upgrades need only `risk-radar init-db`.
- Queries are parameterised, paginate by keyset (`incident_id < cursor`, newest first), chunk `IN` lists to 1000 ids
  and batch lookups to avoid N+1 queries.

## Errors
- `NotFoundError` for missing or soft-deleted entities (`require`, `detail`, `get(slug)`, chat sessions, assessments).
- `InputValidationError` for bad limits, blank queries, unknown roles, incomplete prediction rows.
- `ConflictError` for optimistic-lock failures, finishing a run twice, reusing an assessment id for another input.
- `IngestionLockedError` when an advisory lock is held; `ConfigurationError` for unsupported dialects or models;
  `DataQualityError` for records that do not fit the table; `DatabaseError` wraps SQLAlchemy failures.

Last updated: v0.2.14
