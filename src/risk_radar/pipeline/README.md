# risk_radar.pipeline

Idempotent ingestion pipeline: AIID snapshot → MySQL (system of record) → Qdrant vectors / Neo4j graph →
risk model → predictions. Every stage can be skipped or re-run safely because stages communicate only
through the database, never through memory.

## Modules
- `base.py`: `Stage` protocol (`name`, `always_run`, `fingerprint(ctx)`, `run(ctx) -> stats`),
  `PipelineContext` (snapshot id, pipeline run id, current stage `run_id`, `force`, `state` scratch space,
  `defer(callback)`), `StageOutcome`, `PipelineReport` (`outcome(stage)`, `statuses()`, `to_dict()`).
- `pipeline.py`: `IngestionPipeline(stages, db, locks, *, lock_timeout_seconds=5)`.
  `run(snapshot_id, *, only=None, force=False) -> PipelineReport`.
- `stages.py`: the six stages (constructor injection only) and `GraphSnapshotReader`.
- `mitigation_stages.py`: `LoadMitigationsStage(source, reader, synchronizer, *, on_data_changed)` and
  `IndexMitigationsStage(db, embedder, store, *, embed_batch_size=64)` (an `IndexCollectionStage` over
  `MitigationVectorRows`) for the MIT AI Risk Mitigation Repository; `MITIGATION_CLEANING_VERSION`.
- `external_stages.py` (M8): `ExternalTableStage(name, source, synchronizer, *, on_data_changed)` validates every
  frame of an `ExternalTableSource` first, then syncs each table with `BulkSynchronizer` (fingerprint = input file
  hashes + cleaning version; stats `inputs`, per-table `SyncStats`, `writes`, `quality`; notifies when anything was
  written; logs one WARNING "external data repaired or dropped" when the load's quality report has repaired or
  dropped rows). `IndexCollectionStage(name, db, rows, embedder, store, *, embed_batch_size=64)` embeds the changed active
  rows of a `VectorRowSource` into its collection and hides inactive ones (fingerprint = latest run of the row
  source's `load_stage` + collection + model + dimension; payload = row payload + `content_hash`).

## Stages (in order)
| Stage | Fingerprint | Work |
|---|---|---|
| `acquire` (always runs) | snapshot id | `SnapshotSource.acquire` (reuses the archive, skips extracted files), `SnapshotRepository.record`; puts CSV paths into `ctx.state["csv_paths"]`. |
| `load_relational` | sha256 of the CSV file hashes + alias mapping + `CLEANING_VERSION` | `CleanSnapshotBuilder` → `SnapshotLoader`; stats = per-table `SyncStats` + quality report; notifies `on_data_changed` when any table was written. |
| `index_vectors` | data version + collection + embedding model + dimension | ensures the collection; embeds (batched) only active incidents whose point hash (incident `content_hash` + deployers) differs from the stored payload hash; upserts; soft-deletes points of inactive incidents. |
| `sync_graph` | data version | `GraphSnapshotReader` reads live incidents (duplicates keep their canonical id), canonical organizations, de-duplicated canonical entity links, human MIT risk links and report links; `GraphStore.sync(run_id=<stage run id>)`. |
| `train_model` | `ModelTrainer.training_fingerprint(training_frame())` | reuses a registered model with the same training fingerprint, otherwise trains and registers; activates it and swaps it into `ActiveModelHolder`; notifies when the active version changed. |
| `predict_risks` | data version + active model version | predicts `prediction_input_frame()` (unlabelled active incidents) in batches; `PredictionRepository.upsert_many`; notifies when rows were written. |

### Mitigation stages
| Stage | Fingerprint | Work |
|---|---|---|
| `load_mitigations` | workbook sha256 + `MITIGATION_CLEANING_VERSION` | `MitigationWorkbookSource.acquire` (once per run, cached in `ctx.state`) → `MitigationReader.read` → `BulkSynchronizer.sync(Mitigation, records, snapshot_id="mit-<data_version>")`; stats = `SyncStats` + quality report; notifies `on_data_changed` when rows were written. |
| `index_mitigations` | run id of the latest successful `load_mitigations` + collection + embedding model + dimension | ensures the mitigation collection; embeds `name + ". " + definition` (batched) only for active rows whose `content_hash` differs from the stored payload hash; upserts points keyed by `point_id` with payload `mitigation_id`, `name`, `actor`, `content_hash` and `mit_risk_domain` (omitted when uncoded); soft-deletes points of soft-deleted mitigations. |

### External stages (M8, after the mitigation stages)
| Stage | Kind | Source / row source | Collection |
|---|---|---|---|
| `load_incident_links` | `ExternalTableStage` | `OecdLinksSource` (AIID's OECD map; active incidents only) | — |
| `load_incident_ratings` | `ExternalTableStage` | `MitTrackerSource` (MIT AI Incident Tracker list snapshot; active incidents only) | — |
| `load_onet` | `ExternalTableStage` | `OnetSource` (O*NET activities + normalised occupation weights) | — |
| `index_onet` | `IndexCollectionStage` | `OnetVectorRows` (IWAs) | `onet__…` |
| `load_usage` | `ExternalTableStage` | `UsageSource` over the four `default_usage_readers` | — |
| `load_benchmarks` | `ExternalTableStage` | `BenchmarkSource` (FMTI, FLI, Epoch) | — |
| `load_atlas` | `ExternalTableStage` | `AtlasSource` (MITRE ATLAS) | — |
| `index_atlas` | `IndexCollectionStage` | `AtlasVectorRows` | `atlas__…` |
| `load_disclosures` | `ExternalTableStage` | `DisclosureSource` (curated vendor disclosures) | — |
| `index_disclosures` | `IndexCollectionStage` | `DisclosureVectorRows` | `disclosures__…` |

The data version is `IngestionRunRepository.data_version()` (`<snapshot_id>:<run_id>` of the latest successful
`load_relational`), so downstream stages re-run exactly when the relational load ran again. Service caches use
`cache_version()` instead, which also changes after external loads; stage fingerprints never use it.

## Run protocol
1. Hold the advisory lock `risk_radar_ingest` (MySQL `GET_LOCK`; thread lock on SQLite) for the whole run;
   a concurrent run raises `IngestionLockedError`.
2. New `pipeline_run_id`. Stage selection: all stages, or with `only` the named stages plus every
   `always_run` stage (unknown names → `InputValidationError`, nothing runs).
3. Per stage: compute the fingerprint; if `last_success(stage, fingerprint)` exists and not `force`, the stage
   is reported `skipped` (INFO log, no database write). Otherwise `start` → bind the stage `run_id` in
   `core.context` (audit rows, logs, graph `sync_run_id` carry it) → `run` → `succeed(stats)` → deferred
   callbacks (`on_data_changed`) run after the success is committed, so they observe the new data version.
4. On error the run is marked `failed` with `{type, message[, code, details]}` and the exception is
   re-raised; later stages do not run. A re-run resumes at the failed stage because finished stages skip.

## Invariants
- Re-running unchanged input writes nothing except the `acquire` run row: no table rows, no audit rows,
  no embeddings, no upserts, no graph syncs, no predictions, no notifications.
- `force=True` re-executes every stage; the underlying writers are idempotent, so unchanged data still
  produces zero data writes.
- Changing one source row re-runs `load_relational` and the data-version dependent stages; only the changed
  incident is re-embedded; training re-runs only if the labelled training rows changed.
- `on_data_changed: Callable[[], None]` is a constructor argument (the container passes the function that
  invalidates the data version and data-dependent cache namespaces); this package never imports services.

## Errors
Stage errors propagate unchanged (domain errors from the injected collaborators). `load_relational` without
acquired CSV paths raises `DataQualityError`; invalid batch sizes or duplicate stage names raise
`InputValidationError`; a held lock raises `IngestionLockedError`.

Last updated: v0.2.27
