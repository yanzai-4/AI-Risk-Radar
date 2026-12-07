# risk_radar.ingestion

Acquires an AIID snapshot and turns its CSV exports into a validated `CleanSnapshot` of pandas
frames (contract in `schema.py`, owned by the main thread; column kinds `int`, `str`, `date`, `datetime`, `bool`,
`json` and `float` (`Float64`, used by the M8 external frame specs)).

## Modules and collaboration
- `snapshot.py` — acquisition.
  - `SnapshotCatalog(settings, http, retry)`: `ref(id)` builds `{archive_base_url}/backup-{id}.tar.bz2`
    offline (id must be 14 digits); `list_available()` scrapes the snapshot page (newest first);
    `latest()` returns the newest one.
  - `SnapshotDownloader(http, retry, *, timeout_seconds, chunk_bytes)`: `download(ref, dest_dir)`
    streams to `backup-{id}.tar.bz2.part` with HTTP Range resume (206 appends, 200 restarts),
    checks Content-Length, hashes while streaming, renames atomically and writes a `.sha256`
    sidecar. Reuses a final file whose sidecar matches; adopts a final file without sidecar
    (hashes it, writes the sidecar, logs WARNING "adopted existing archive"); re-downloads on
    hash mismatch.
  - `SnapshotExtractor.extract(archive, out_dir, members=REQUIRED_CSVS)`: streams the bz2 tar,
    matches members by basename only (archive paths are never trusted), skips targets that already
    exist with the member size, writes temp file + rename. With `archive_sha256=` it writes
    `out_dir/.extract-manifest.json` (`archive_sha256`, member sizes) atomically and, on later calls,
    returns immediately without opening the archive when hash and all file sizes still match;
    a corrupt or stale manifest logs WARNING and triggers a full extraction.
  - `extract(..., optional=OPTIONAL_MEMBERS)` also extracts `entities.bson` when present; an absent optional member
    logs WARNING and is recorded under `absent` in the manifest (still a manifest hit later).
  - `SnapshotSource(catalog, downloader, extractor, raw_dir).acquire(id)` → `AcquiredSnapshot`,
    CSVs land in `raw_dir/<id>/`; passes the archive hash to the extractor and exposes `archive_url`.
- `entities.py` — `read_entity_names(path)`: minimal BSON reader of the Mongo `entities` dump →
  `{normalised entity_id: original name}` (e.g. `openai` → `OpenAI`); corrupt data → `DataQualityError`.
- `readers.py` — `AiidCsvReader`: one method per file, all cells as `string` (blank → NA),
  required-column check; `reports(path, chunksize=2000)` reads only the used columns (never `text`).
- `aliases.py` + `aliases.yaml` — `AliasResolver`: one-hop slug → canonical slug map
  (`facebook: meta`, `x-(twitter): twitter`, `amazon-web-services-(aws): amazon-web-services`,
  `deepseek-ai: deepseek`); chains and self-aliases are rejected.
- `cleaning.py` — one cleaner per concern: `DuplicateResolver`, `IncidentCleaner`, `EntityCleaner`,
  `ReportCleaner`, `IncidentReportLinker`, `ClassificationCleaner`.
- `builder.py` — `CleanSnapshotBuilder(reader, alias_resolver, *, reports_chunksize).build(id, csv_paths)`
  runs the cleaners in dependency order, adds content hashes, fills `quality.raw_rows/clean_rows`,
  validates, and logs one WARNING per quality issue.

## Cleaning rules (rule names as recorded in `DataQualityReport`)
- duplicates: chains resolved to the final id (`duplicate_chain`); any mapping whose chain reaches
  a cycle is dropped (`duplicate_cycle`); non-integer ids (`invalid_id`).
- incidents: non-integer/duplicate ids dropped (`invalid_id`, `duplicate_key`, keep last); blank
  title dropped (`missing_title`); blank description → `""` (`missing_description`); `date` must
  be `YYYY-MM-DD`, otherwise NaT (`invalid_date`); `year`/`month` derived; `report_count` = number
  of clean links; `canonical_incident_id` set for incidents that are still listed although marked
  duplicate (`duplicate_still_listed`, kept).
- MIT columns: joined from classifications_MIT rows with `Published == True` only (unpublished
  rows are drafts: `unpublished_mit_not_joined`, still kept in `classifications`). In snapshot
  `20261123100712` all 1,498 MIT rows are published. `Risk Domain` goes through
  `normalize_risk_domain`; unknown labels → NA (`unknown_risk_domain`).
- entities: JSON lists parsed strictly; bracketed/comma junk is split leniently
  (`malformed_entity_list`); anything else drops that cell (`unparseable_entity_list`); slugs are
  stripped + lower-cased, blank slugs dropped (`empty_slug`); links use canonical slugs and are
  de-duplicated per (incident, slug, role) (`duplicate_key`). `organizations` has one row per raw
  slug plus every alias target, `display_name` = original AIID entity name
  from `entities.bson` (fallback: title-cased words, with a WARNING when the dump is missing), `canonical_slug` = alias target.
- reports: missing/non-integer number (`missing_report_number`) and missing URL (`missing_url`)
  are dropped; duplicate numbers keep last; blank title falls back to the URL (`title_from_url`);
  blank `source_domain` derived from the URL host, lower-cased without `www.`
  (`derived_source_domain`); `date_published` from `epoch_date_published` (day precision), falling
  back to the ISO column (`date_from_iso_fallback`), else NaT (`invalid_date`); `language`
  lower-cased; `authors` → list of names (JSON list or comma-separated) or None.
- incident_reports: from `incidents.reports`; non-JSON lists recovered by extracting integers
  (`malformed_report_list`); links to unknown reports dropped (`orphan_link`).
- classifications: MIT/GMF/CSETv1 → `namespace`, `incident_id`, `published`, `attributes` (all
  other columns, strings stripped, blanks/NaN → None; pandas renames repeated CSET headers to
  `X.1`); unknown incidents dropped (`orphan_classification`); duplicate keys keep last.

## Invariants
- Output frames match the `schema.py` specs exactly (columns, order, dtypes), are sorted by natural
  key and carry `content_hash`; building the same input twice yields identical hashes.
- Extraction and download are idempotent.

## Errors
- HTTP: transport errors / 5xx / 429 → retryable `ExternalServiceError` (via `RetryPolicy`);
  404 → `NotFoundError`; other 4xx → `ExternalServiceError(retryable=False)`.
- Bad snapshot id → `InputValidationError`; unreadable alias file → `ConfigurationError`.
- Missing CSV columns, missing/corrupt archive members, missing CSV paths → `DataQualityError`.

Last updated: v0.2.4
