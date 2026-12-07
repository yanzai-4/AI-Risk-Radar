# risk_radar.external.benchmarks

External ratings of AI organizations and Epoch AI model statistics, loaded by the `load_benchmarks`
stage into `org_ratings` and `ai_models`.

## Modules
- `ratings.py`: `rating_record`, `ratings_frame` (typed ORG_RATINGS frame with content_hash) and
  `fli_records` (curated FLI AI Safety Index grades from `knowledge/fli_index.yaml`).
- `fmti.py`: `read_fmti(paths, org_map, quality)` reads the October 2023, May 2024 and December 2025
  Foundation Model Transparency Index files. One `total` row (0-100) and one `domain:<Upstream|Model|Downstream>`
  row per company and edition (`source="fmti"`, editions `2023-10`, `2024-05`, `2025-12`).
- `epoch.py`: `read_epoch(path, org_map, quality)` reads Epoch AI's notable-models CSV into AI_MODELS rows
  (`model_key` = case-folded name; `organization_slug` = first comma-separated organization that maps;
  `frontier` = the `Frontier model` flag).
- `source.py`: `BenchmarkSource(downloader, settings, curated)` implements `ExternalTableSource` for the
  `load_benchmarks` stage: tables `org_ratings` (FMTI + FLI) and `ai_models` (Epoch); inputs are the five
  pinned files plus `curated/fli_index.yaml` and `curated/org_map.yaml` hashes, so editing either YAML
  reloads the stage. Snapshot id `benchmarks-<16 hex>`.

## Invariants
- FMTI company headers renamed between editions are merged via `fmti.COMPANY_ALIASES`
  (`Stability` -> `Stability AI`); otherwise `organization_key` is the name exactly as in the source file; `organization_slug` comes only
  from `OrgMap.resolve` (unmapped names keep a null slug).
- FMTI cells other than 0/1 count as 0 (`fmti_invalid_score`); file Total rows are only checked
  (`fmti_total_row_mismatch`). May 2024 domains come from October 2023 first (same indicator set),
  then December 2025, after two renames (`MAY2024_ALIASES`); unmatched indicators count only in the
  total (`fmti_indicator_without_domain`).
- Epoch repairs are counted, never silent: `invalid_publication_date`, `invalid_number`, `invalid_frontier`,
  `organization_truncated`, `text_truncated` (repaired); `missing_model_name`, `model_name_too_long`,
  `duplicate_model_key` (dropped); `multi_organization` (kept, 295 rows in the 2026-12 snapshot).
- `BenchmarkSource.load` logs every quality issue once at WARNING (table, rule, count, action).

Last updated: v0.2.27
