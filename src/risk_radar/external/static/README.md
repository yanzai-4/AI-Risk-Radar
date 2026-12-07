# risk_radar.external.static

Builds the eight static labs JSON files in `frontend/public/data/labs/` from the same readers the backend
uses (`external.usage` display frames, `onet.reference.read_gwas`, `legal.charlotin.read_cases`) and the curated
catalogs (`knowledge/sources.yaml`, `knowledge/safety_cards.yaml`). Everything here is a pure function of
already-read frames; `tools/build_vendor_static.py` does the wiring and the CLI.

## Modules
- `fmt.py`: `SCHEMA_VERSION`, `round_sig`, `clean`, `envelope`, `dumps` (deterministic bytes).
- `usage.py`: `activities_data`, `automation_data`, `work_share_data`, `geography_data`, `occupations_data`.
- `legal.py`: `legal_data`, `TOP_OUTCOMES`.
- `catalog.py`: `sources_data`, `safety_cards_data`.
- `build.py`: `StaticInputs` (pinned paths/hashes, `catalog`, `curated`), `FILE_SOURCES`, `build_catalog_files`
  (`sources.json` and `safety-cards.json` from the registry and curated data only; also used by the committed-file
  test), `build_files`, `check_files`, `write_files`, `SIZE_BUDGET_BYTES`, `DEFAULT_OUT`.

## Envelope
Every file is `{schema_version, registry_sha256, source_ids, inputs, data}`. `registry_sha256` is the hash of
`knowledge/sources.yaml`; `source_ids` come from `FILE_SOURCES` (empty for `sources.json`, the registry itself);
`inputs` maps each pinned `file_id` read to its sha256 (`sources.json` / `safety-cards.json` instead map the
curated YAML path to its hash).

## Determinism
- Keys sorted, compact separators, UTF-8, trailing newline, `allow_nan=False`.
- Floats keep 4 significant digits; NaN / NA become `null`; dates are `YYYY-MM-DD`, months `YYYY-MM`.
- No build timestamps: only input hashes, so rebuilding from the same inputs gives identical bytes.

## Data rules
- `usage-activities`: one series per vendor period; IWA values are summed per GWA, codes outside the 41 O*NET
  GWAs (and OpenAI's `Other IWA`) are dropped, then each series is normalised to sum to 1. OpenAI is the US
  series (`signals_iwa_us`).
- `usage-automation`: Anthropic rows only when both automation and augmentation exist; Microsoft GWA
  completion / impact scope are `share_user`-weighted means over the GWA's IWAs.
- `usage-work-share`: Anthropic claude_ai rows only; Google is the median over reporting countries.
- `usage-geography`: one row per alpha-2 code from any vendor; name prefers Google, then Microsoft, then the
  code; Anthropic index from the newest month only and the latest OpenAI rank quarter (the quarter is shown).
- `usage-occupations`: SOC major rows carry Google's own major metric (`non_negligible_ai_use`), never a sum of
  broad shares; Google broad shares are a separate top-20 list; `ms_applicability` is the unweighted mean
  within the major group; Anthropic uses the newest claude_ai month only (no fill from older months).
- `legal-ai-cases`: monthly totals; each party / category counted once per case. Outcomes are split on `;`,
  whitespace collapsed, merged case-insensitively (most common spelling kept); the top `TOP_OUTCOMES` (12)
  labels are kept, the rest count as `Other`, missing outcomes as `Not stated`.
- `safety-cards`: sorted by vendor, newest first, then model.

## Build, check and budget
`build_files` raises `DataQualityError` when the eight files exceed `SIZE_BUDGET_BYTES` (1.5 MB).
`check_files` lists files that are missing or differ plus stray `.json` files in the output directory;
`tools/build_vendor_static.py --check` exits 1 when that list is not empty.

Last updated: v0.2.17
