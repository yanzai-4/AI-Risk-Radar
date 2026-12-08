# risk_radar.external

External data sources and AI-vendor public data (milestone M8): pinned downloads with provenance, readers that clean
each source into frames, and the frame/table contract the generic pipeline stages consume.

## Modules
- Contract (owned by the main thread): `base.py`, `schema.py`, `usage/base.py`.
  - `base.py`
    - `PinnedFile(file_id, source_id, url, filename, version, sha256=None)`; `pinned_files(ExternalSourcesSettings)`
      returns every pinned file of the settings keyed by file id (the settings field name).
    - `PinnedDownloader(http, retry, raw_dir, *, timeout_seconds, now=utc_now)`: `path_of(pinned)` and
      `acquire(pinned) -> AcquiredFile(path, sha256, reused, provenance)`.
      - Pinned mode (`sha256` set): a local file with the pinned hash is reused without a request; otherwise the URL
        is streamed into `<file>.part`, verified and renamed atomically.
      - Snapshot mode (`sha256 is None`, rolling sources): the first download is recorded and then reused for good;
        a file changed after its record raises `DataQualityError`.
      - Every acquire guarantees a `<file>.provenance.json` record next to the file
        (`Provenance(file_id, source_id, url, version, sha256, size_bytes, fetched_at)`).
    - `TableFrame(model, spec, frame)`, `ExternalLoad(snapshot_id, tables, quality, inputs)` and the
      `ExternalTableSource` protocol (`cleaning_version`, `inputs()`, `load()`) consumed by
      `pipeline.external_stages.ExternalTableStage`.
    - `VectorRow(point_id, content_hash, text, payload)` and the `VectorRowSource` protocol (`load_stage`,
      `vector_rows()`, `inactive_point_ids()`) consumed by `pipeline.external_stages.IndexCollectionStage`.
  - `schema.py`: one `FrameSpec` per external table (`INCIDENT_LINKS`, `INCIDENT_RATINGS`, `ONET_ACTIVITIES`,
    `OCCUPATION_ACTIVITIES`, `USAGE_ACTIVITY_METRICS`, `USAGE_OCCUPATION_METRICS`, `ORG_RATINGS`, `AI_MODELS`,
    `ATLAS_OBJECTS`, `ATLAS_RELATIONS`, `VENDOR_DISCLOSURES`), `EXTERNAL_TABLES` (model, spec) pairs, and stable
    60-bit Qdrant point ids: `stable_point_id(namespace, key)`, `disclosure_point_id`, `onet_point_id`,
    `atlas_point_id`.
  - `usage/base.py`: `VendorUsageReader` protocol (`vendor`, `pins()`, `activity_frame`, `occupation_frame`,
    `display_frames`) shared by the backend usage stage and the static JSON builder.
- Source packages (one per slice, documented below as they land): `incident_extras/`, `benchmarks/`, `atlas/`,
  `legal/`, `onet/`, `usage/`, `disclosures/`, `static/`.
  - `onet/`: `OnetSource` (O*NET GWA / IWA / DWA reference, per-occupation normalised IWA weights) and
    `OnetVectorRows` (IWA vectors); see `onet/README.md`.
  - `usage/`: one `VendorUsageReader` per vendor and `UsageSource` (`load_usage`); see `usage/README.md`.
  - `incident_extras/` (stages `load_incident_links`, `load_incident_ratings`):
    - `taxonomy.py`: `causal_labels(entity, intent, timing)` maps case-insensitively to `AI/Human/Other`,
      `Intentional/Unintentional/Other`, `Pre-deployment/Post-deployment/Other` (unknown -> `None`, all empty ->
      `None`); `gmf_labels(attributes)` / `cset_labels(attributes)` take attributes of *published*
      classifications only. GMF cells are comma-separated strings (JSON lists also accepted); the two CSET
      `Harm Distribution Basis` options that contain commas are kept whole (`COMPOUND_LABELS`).
    - `oecd.py`: `OecdLinksSource(downloader, pinned, known_incident_ids)` -> `incident_links`
      (`source="oecd_aim"`, `external_id` = last URL segment, snapshot id `aiid-oecd-<version>`); quality rules
      `invalid_row`, `other_namespace`, `invalid_url`, `unknown_incident`, `duplicate_key` (all dropped). Only
      links to OECD pages; their content is never copied.
    - `mit_tracker.py`: `MitTrackerSource(downloader, pinned, known_incident_ids)` -> `incident_ratings`
      (`source="mit_tracker"`, snapshot id `mit-tracker-YYYYMMDD` from the provenance `fetched_at`). Reads the
      local list snapshot only, never the per-incident detail endpoint; severity is an LLM classification
      (CC BY 4.0). Rules `invalid_id`, `unknown_incident`, `duplicate_incident` (dropped; last item wins),
      `invalid_severity`, `unknown_subdomain`, `ai_system_truncated` (repaired).
    - `_records.py`: JSON helpers shared by both readers, plus `ACTIVE_INCIDENTS_INPUT` /
      `active_incidents_hash(ids)`.
    - Invariants: both sources keep only rows of `known_incident_ids()` (active incidents; AIID duplicates are
      dropped as `unknown_incident`); `inputs()` and `ExternalLoad.inputs` include `aiid_active_incidents` (hash
      of the sorted active ids), so the stage re-runs when the active set changes; re-importing the same input
      writes 0 rows.
  - `benchmarks/`: FMTI (three editions), FLI (curated `knowledge/fli_index.yaml`) and Epoch notable-model readers
    and `BenchmarkSource` (`load_benchmarks` -> `org_ratings`, `ai_models`); see `benchmarks/README.md`.
  - `atlas/`: MITRE ATLAS reader, `AtlasSource` (`load_atlas` -> `atlas_objects`, `atlas_relations`) and
    `AtlasVectorRows` (`index_atlas`); see `atlas/README.md`.
  - `legal/`: `read_cases` for the Charlotin AI hallucination cases (static builder only, never a backend table);
    see `legal/README.md`.
  - `disclosures/`: `DisclosureSource` (`load_disclosures` -> `vendor_disclosures` from the curated YAML) and
    `DisclosureVectorRows` (`index_disclosures`); see `disclosures/README.md`.
  - `static/`: pure aggregations of the shared readers' frames into the ten deterministic labs JSON files
    (`frontend/public/data/labs/`, built by `tools/build_vendor_static.py`), including the Natural Earth dot map
    `world-dots.json` and the ATLAS tactic order `atlas-tactics.json`; see `static/README.md`.

## Invariants
- Pinned URLs and hashes live only in `core.config.ExternalSourcesSettings` (24 files: 21 pinned by sha256, three
  rolling sources in snapshot mode: `mit_tracker`, `charlotin`, `epoch_notable`); downloads land in
  `data/raw/external/` (`Container.external_downloader`).
- Readers never call the network; only `PinnedDownloader` does, with a timeout and `RetryPolicy`.
- Frames match their `FrameSpec` exactly; `ExternalTableStage` validates every frame before writing any table, so a
  bad source writes nothing. Each spec's natural key equals the model's `__natural_key__`.
- Vendor disclosures are never mixed into the incident collection and never feed risk scoring or LLM prompts.

## Errors
- `DataQualityError`: downloaded hash mismatch (the existing file is kept, `.part` removed), a snapshot file changed
  after it was recorded, frames that break their spec.
- `NotFoundError`: HTTP 404 (not retried). `ExternalServiceError`: 5xx / 429 / transport errors (retried), other 4xx
  (not retried).
- `ValueError` from `stable_point_id` for a blank key (a programming error).

Last updated: v0.3.5
