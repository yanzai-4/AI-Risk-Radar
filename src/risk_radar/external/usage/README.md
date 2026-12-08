# risk_radar.external.usage

Readers for the public usage data of four AI vendors (Anthropic, Google, Microsoft, OpenAI). Each reader yields the
backend subsets (`activity_frame` -> `usage_activity_metrics`, `occupation_frame` -> `usage_occupation_metrics`) and
the tidy display tables used by the static JSON build (`display_frames`).

## Modules
- `base.py` (contract, main thread): `VendorUsageReader` protocol.
- `files.py`: zip members, string-typed CSV parsing (`parse_table`, `read_zip_table`, `read_table`),
  `require_columns`, chunked reads of large files (`iter_chunks`), `to_number` (nullable `Float64`).
- `codes.py`: GWA / IWA / DWA / SOC patterns, `SOC_MAJOR_GROUPS`, `gwa_of`, `soc_major`, `month_end`, `quarter_end`,
  `parse_date`, `typed_frame` / `concat_typed` (frames built from a `FrameSpec`).
- `openai.py`: `OpenAIUsageReader` — IWA shares for the **United States only** (Signals v3.0 has no global rows),
  quarterly periods, the `Other IWA` bucket dropped and counted; the misaligned `Mathematicians` row of the jobs
  table is dropped with a WARNING (display only).
- `microsoft.py`: `MicrosoftUsageReader` — Working with AI v1.1 covers US Bing Copilot conversations only;
  Copilot IWA metrics for 2024-01..2024-09, every `unit` is a share (the
  applicability score is a score); occupation metrics are **unweighted** means per SOC major group; the AI Diffusion
  CSV is Mac Roman encoded (CRLF), country names resolved through `geo_aliases.yaml`.
- `anthropic.py`: `AnthropicUsageReader` — AEI v6 levels: `onet` 2 = IWA, 3 = GWA, `soc_occupation` 1 = major group;
  `date_end` is exclusive (period end = `date_end` - 1 day). v4 / v5 headline metrics use v6's definition:
  automation = directive + feedback loop and augmentation = learning + task iteration + validation, each as a
  share of automation + augmentation ('none' excluded, so the two sum to 100; a missing mode leaves both unknown).
  Each v6 file is scanned once per reader instance (cache keyed by path + mtime + size, under a lock).
- `google.py`: `GoogleUsageReader` — ATLAS: the backend gets GLOBAL major-group metrics only (period 2026-04);
  broad occupations feed the static build only; `percentage_of_total` is never summed across levels.
- `source.py`: `UsageSource(downloader, readers)` (`ExternalTableSource`, `cleaning_version` "1", snapshot id
  `usage-` + 26 hex chars of the input fingerprint) reads 11 file ids (`aei_v6_claude_ai`, `aei_v6_1p_api`,
  `aei_v5_claude_ai`, `aei_v4_claude_ai`, `google_atlas`, `ms_wwai_iwa`, `ms_wwai_soc`, `ms_wwai_applicability`,
  `ms_diffusion`, `oai_signals`, `oai_jobs`); `default_usage_readers(settings, curated)` returns the readers in the
  order anthropic, google, microsoft, openai. Wired to the `load_usage` stage. On the real files this yields 5,390
  activity rows (Anthropic 3,250, OpenAI 1,148, Microsoft 992) and 519 occupation rows (Anthropic 344,
  Microsoft 88, Google 87).

## Invariants
- Input files are read as strings (`dtype=str, keep_default_na=False`); a missing required column raises
  `DataQualityError`.
- Cell-level problems are recorded in the `DataQualityReport` (table = target table, rule name prefixed with the
  vendor) and the row is dropped.
- `period_end` is always the inclusive last day.
- Frames carry no `content_hash`; `UsageSource` adds it.
- The backend stores GLOBAL rows only, except OpenAI Signals and Microsoft Working with AI (both United States
  only; dataset names unchanged).

Last updated: v0.2.27
