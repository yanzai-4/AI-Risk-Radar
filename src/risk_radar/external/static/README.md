# risk_radar.external.static

Builds the ten static labs JSON files in `frontend/public/data/labs/` from the same readers the backend
uses (`external.usage` display frames, `onet.reference.read_gwas`, `legal.charlotin.read_cases`) and the curated
catalogs (`knowledge/sources.yaml`, `knowledge/safety_cards.yaml`). Everything here is a pure function of
already-read frames; `tools/build_vendor_static.py` does the wiring and the CLI.

## Modules
- `fmt.py`: `SCHEMA_VERSION`, `round_sig`, `clean`, `envelope`, `dumps` (deterministic bytes).
- `usage.py`: `activities_data`, `automation_data`, `work_share_data`, `geography_data`, `occupations_data`.
- `legal.py`: `legal_data`, `TOP_OUTCOMES`.
- `catalog.py`: `sources_data`, `safety_cards_data`.
- `world_dots.py`: `read_map_units`, `rasterize`, `check_coverage`, `EXTRA_POINTS` (unreadable files and missing fields raise `DataQualityError`).
- `atlas_tactics.py`: `tactic_order`, `EXPECTED_TACTICS`.
- `build.py`: `StaticInputs` (pinned paths/hashes, `catalog`, `curated`, precomputed `world_dots` and `atlas_tactics`), `FILE_SOURCES`, `build_catalog_files`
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
- `legal-ai-cases`: monthly decision totals and `last_decision_date` only (party, category and outcome breakdowns
  are not emitted because no page shows them).
- `safety-cards`: sorted by vendor, newest first, then model.
- `world-dots` (Natural Earth 1:50m Admin 0 Map Units 5.1.1): grid `step` 1.5, `lon0` -180, `lat0` 90, 240 x 100
  cells (90N to 60S, no Antarctica); cell = `row * cols + col`. Each row is scanned at its centre latitude with
  the even-odd rule over all rings of a unit, so holes are cut out. Units are processed sorted by `ISO_A2_EH`
  (then file order, `-99` units last so coded units win shared cells) and a cell belongs to the first unit that claims it; units sharing a code merge. `-99` units
  (Somaliland, N. Cyprus, Siachen) fill `unassigned`. A unit with no cell goes to `points` at
  `LABEL_X`/`LABEL_Y` unless the label lies south of `lat_min` (Antarctica is not drawn). `EXTRA_POINTS` adds Gibraltar (GI) by hand: it is no separate unit at 1:50m but
  `usage-geography` reports it. The build fails when any `usage-geography` `iso2` has neither cells nor a point.
- `atlas-tactics`: the 16 ATLAS tactics in `relationships["ATLAS-matrix"]["sequences"]` `position` order, names
  from `tactics[id].name`, `release` from the pinned version; any other count fails the build.

## Build, check and budget
`build_files` raises `DataQualityError` when the ten files exceed `SIZE_BUDGET_BYTES` (1.5 MB).
`check_files` lists files that are missing or differ plus stray `.json` files in the output directory;
`tools/build_vendor_static.py --check` exits 1 when that list is not empty.

Last updated: v0.3.21
