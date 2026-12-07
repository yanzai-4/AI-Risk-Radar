# risk_radar.knowledge

Curated, versioned knowledge shipped with the package.

## Contents
- `checklists.yaml`: one pre-deployment mitigation section per MIT AI Risk Repository domain (`domain`, `summary`,
  `items[id, title, detail]`). Wording is original guidance, not legal advice.
- `checklists.py`: `ChecklistItem`, `ChecklistSection` (frozen pydantic models with `to_dict()`), and
  `ChecklistProvider(path=None)`:
  - `all()` returns every section in file order;
  - `for_domains(domains)` returns the sections in the requested order (duplicates collapsed, known domains without
    a section skipped).
- `curated.py` (contract, owned by the main thread): pydantic models for the hand-curated M8 files and
  `CuratedLoader(root=None).load() -> CuratedData(disclosures, safety_cards, fli, org_map, geo, hashes)`.
  - `disclosures/<vendor>.yaml` (`DisclosureFile`, entries `DisclosureEntry`), `safety_cards.yaml`,
    `fli_index.yaml`, `org_map.yaml`, `geo_aliases.yaml`; `hashes` maps each relative file name to its sha256 (stage
    input fingerprints).
  - `OrgMap.resolve(name)` maps external organization names to AIID slugs (case-insensitive);
    `OrgMap.family(slug)` returns the slug followed by related slugs (`families`, e.g. google + google-deepmind).
  - `GeoAliases.resolve / ignored / require` map country names and ISO alpha-3 codes to alpha-2; `require` raises
    `DataQualityError` for names that are neither mapped nor ignored.
- `disclosures/<vendor>.yaml`: curated vendor disclosures (threat cases, self-reported model incidents, notices),
  285 entries in total as of 2026-12-07; curation rules in `design/m8-plans/S8.5-curation.md`, counts, skipped items
  and QA sample results in `design/m8-curation-report.md`. Summaries are our own wording; only facts, vendor case
  titles and links are stored.
- `safety_cards.yaml`: 113 model safety documents (OpenAI, Anthropic, Google DeepMind, 2024-2026) with the framework
  levels each vendor states.
- `geo_aliases.yaml`: Microsoft AI Diffusion economy names plus every ISO 3166-1 alpha-3 code (and `XKX`) ->
  alpha-2, and an ignore list of aggregates (`GLOBAL`, `World`). Alpha-2 values must be quoted (YAML 1.1 reads `NO`
  as false); an unmapped name stops the build.
- `fli_index.yaml`: FLI AI Safety Index grades, 4 editions (2024-12, 2025-07, 2025-12, 2026-07; 30 company
  gradings), transcribed from each edition's scorecard with its URL. `organization_key` is stable across editions
  (`x.AI` -> `xAI`, `Zhipu AI` -> `Z.ai`).
- `sources.yaml` + `sources.py` (contract): the single citation and licence registry. `SourceCatalog(path=None)`:
  `all()`, `get(id)`, `attribution(ids)` (requested order, duplicates collapsed), `registry_sha256` (sha256 of the
  YAML bytes, copied into the static JSON manifests).

## Invariants
- The file is read and validated once per provider, lazily, under a lock (double-checked); later file changes are
  not picked up until a new provider is created.
- Domains must be canonical labels from `risk_radar.domain.risk.MIT_RISK_DOMAINS`; domains and item ids are unique;
  every section has at least one item.
- Disclosure entries: id `<vendor>-<yyyy>-<slug>` with yyyy = published year and the file's vendor as prefix; ids
  unique across files; `mit_subdomain` normalised to one of the 24 `MIT_RISK_SUBDOMAINS`; `self_incident` needs a
  `setting` and `ai_role: agent`, `threat_case` never uses `agent`; dates ordered incident <= discovered <=
  published; https URLs; OpenAI entries need `case_url`; summaries are our own words, <= 400 chars, at most two
  sentences ('.?!' before whitespace and a capital, or at the end).
- Curated files are read once per loader / catalog under a lock; edits need a new process.

## Errors
- Unreadable file, invalid YAML, unknown domain, duplicate domain or item id, empty items -> `ConfigurationError`
  (with the validation errors in `details`); the same for invalid curated files or registry entries.
- `for_domains` with a label that is not an MIT domain -> `InputValidationError`.
- `SourceCatalog.get` of an unknown id -> `NotFoundError`; `attribution` with an unknown id -> `ConfigurationError`.

Last updated: v0.2.16
