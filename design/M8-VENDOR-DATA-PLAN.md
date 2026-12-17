# M8 design: AI vendor data and external data sources

> Status: design confirmed by the user (2026-12-07); the implementation plan waits until the user reviews this file.
> This file is the design authority for M8. If implementation deviates, first record a Ruling in `PROGRESS.md`, then change the code, then sync this file.

## 0. Goal and scope

Beyond the AIID snapshot, bring in external data that adds "risk evidence" plus data published by the major AI vendors themselves, and complete the citations.

| ID | Contents |
|---|---|
| P0 | Complete citations (new /sources page); show data already in the snapshot but unused: MIT causal dimensions (Entity / Intent / Timing), GMF technical failure types, CSETv1 harm levels; add OECD AIM cross-links on the incident page |
| P1 | Court AI hallucination cases (a trend that doesn't depend on media coverage); FMTI, FLI AI Safety Index, and Epoch AI model data on the company page; MITRE ATLAS attack techniques and mitigations; highest severity from the MIT AI Incident Tracker |
| P2 | Four kinds of data from 5 major vendors (OpenAI, Anthropic, Google, Microsoft, Meta): usage / economic data, misuse / threat reports, vendor self-reported model incidents, model safety-evaluation catalog |

**Not doing**: Meta Community Standards enforcement CSV (not AI-specific; excluded by the user); importing the whole OECD AIM database (no official bulk channel); AIAAIC (heavy overlap with AIID); AVID, DAIL (cited only); scraping anything from the AIID website (its terms forbid bulk scraping).

## 1. User decisions (2026-12-07)

| Question | Decision |
|---|---|
| Which categories | Usage / economic, threat reports, self-reported incidents, safety-evaluation catalog; no Meta enforcement CSV. Transparency stats (government data requests, NCMEC reports, account bans) were dropped during review: they measure platform content moderation, not AI risk incidents |
| Granularity of threat reports and self-reported incidents | Per case |
| MIT Tracker severity | Call the public API behind its web page once, store it as a local snapshot with its sha256, credit CC BY 4.0 |
| Where in the UI | New pages + results page + company page (see §6) |
| Navigation | Add a single "AI labs" item with two tabs under it |
| Delivery | Finish everything, ship once |
| Architecture | **Option C: hybrid** (see §2) |

## 2. Architecture: how option C splits the work

Principle: **any data that must link to incidents, risk checks, search, chat, or company entities goes through the backend** (MySQL is the single source of truth; data needing semantic search also gets a copy in Qdrant). **Display-only aggregates are generated as static JSON at build time** and ship with the frontend.

| Data | Path | Why |
|---|---|---|
| MIT causal dimensions, GMF, CSETv1 (already in the DB) | Backend | Used by incident detail and risk checks |
| OECD cross-links, MIT Tracker severity | Backend | Linked to incidents by `incident_id`; the similar-incident list needs severity |
| O\*NET reference tables + activity-level vendor metric subset | Backend | Risk checks match the description to work activities (embedding) |
| Vendor disclosures (threat cases + self-reported incidents) | Backend | Feed similarity search, results page, chat; the disclosures page list and stats come from here too |
| MITRE ATLAS | Backend | Semantic matching in risk checks and chat |
| FMTI, FLI, Epoch (company ratings) | Backend | Linked by company slug; chat tools use them too |
| Source registry | Backend + static | Both generated from one YAML, see §5.3 |
| /labs/usage charts, country table, occupation table | Static JSON | Display-only, large, not linked to other data |
| Court hallucination case trend | Static JSON | Shown only on the trends page |
| Safety-evaluation catalog | Static JSON | Shown only on the disclosures and company pages |

```mermaid
flowchart LR
  subgraph IN[Inputs]
    PF[Downloaded files with pinned sha256]
    YM[Hand-curated YAML in knowledge/]
    REG[knowledge/sources.yaml source registry]
  end
  PF --> RD[external/ per-source readers, cleaned with pandas]
  YM --> CV[Strict pydantic validation]
  RD & CV --> ST[Import stage ExternalTableStage] --> MY[(MySQL)]
  MY --> IX[Index stages: onet / atlas / disclosures] --> QD[(Qdrant)]
  MY & QD --> SV[services] --> API[/api/v1/] & ASM[RiskAssessmentService] & CHAT[Chat tools]
  RD & CV & REG --> SB[tools/build_vendor_static.py] --> JS[frontend/public/data/labs/*.json]
  REG --> SRC[SourceCatalog] --> API
  JS --> FE[Frontend static page sections]
  API --> FE
```

Both paths share the readers in `external/`, so there is only one set of cleaning rules.

## 3. Data source list

sha256 and versions are pinned into config (`ExternalSourcesSettings`) after download in S8.1. Row counts below were counted from actual downloads on 2026-12-07.

| id | Source | How fetched | Version | License | Size | Destination |
|---|---|---|---|---|---|---|
| `aiid_oecd` | AIID repo `site/gatsby-site/migrations/data/oecd_relationships_2026_07_30.json` | Raw URL pinned to a commit SHA | 2026-07-30 | AIID (factual mapping) | 1,166 rows, covering 725 of our incidents (39.5%) | `incident_links` |
| `mit_tracker` | `airi-echarts-visualizations.vercel.app/api/data/incidents?src=incidents-arcola&chartType=incident-list` | Requested once, stored as a snapshot with sha256; plus a provenance record `<snapshot>.provenance.json` (API URL, request time, sha256, row count); **never calls the per-incident detail API**, and runtime never calls it at all | Snapshot date | CC BY 4.0 (airisk.mit.edu footer) | 1,857 incidents; severity 1:353, 2:1039, 3:348, 4:113, 5:4 | `incident_ratings` |
| `charlotin` | damiencharlotin.com/hallucinations/hallucinations/download.csv | Pinned sha256 | Download date | CC BY 4.0 | 2,451 rulings | Static JSON (no `Details` long text) |
| `fmti` | github.com/stanford-crfm/fmti: `Dec2025_scores.csv`, plus the May2024 and Oct2023 editions | Pinned to a commit | 3 editions | CC BY 4.0 | 100 indicators × 13 companies | `org_ratings` |
| `fli_index` | futureoflife.org AI Safety Index (Summer 2026 and earlier editions) | Hand-curated YAML, scores and links only | Each edition | No license stated; facts cited only | 9 companies | `org_ratings` |
| `epoch` | epoch.ai/data/notable_ai_models.csv | Pinned sha256 | Download date | CC BY 4.0 | About 8,600 rows | `ai_models` |
| `atlas` | github.com/mitre-atlas/atlas-data `dist/v6/ATLAS-2026.09.yaml` | Pinned to a tag | 2026.09 | Apache 2.0 (LICENSE file read) | 16 tactics, 120 techniques, 88 sub-techniques, 40 mitigations, 73 case studies | `atlas_*` + Qdrant |
| `onet` | onetcenter.org `db_30_2_text.zip` (only the IWA, DWA, and Content Model reference tables) | Pinned sha256 | 30.2 | CC BY 4.0 | 41 GWAs, 332 IWAs | `onet_activities` + Qdrant |
| `ms_wwai` | github.com/microsoft/working-with-ai v1.1 | Pinned to a tag | v1.1 | CC BY 4.0 | IWA metrics + 785 SOC occupations | Activity level → backend; occupations → static |
| `ms_diffusion` | github.com/microsoft/ai-diffusion-report `data/` | Pinned to a commit | 2026 Q2 | MIT | 4 periods per country + US states, MSAs, counties | Static |
| `aei` | HF `Anthropic/EconomicIndex` `release_2026_06_26/` (v6); only headline metrics from v4, v5 | Pinned to an HF revision | v6 (two months, 2026-04 and 05) | CC BY (the data docs say CC-BY, the HF card says MIT; treated as attribution required) | claude_ai 219 MB, 1p_api 77 MB | Activity level → backend; rest → static |
| `oai_signals` | cdn.openai.com/signals/data-download-csv.zip | Pinned sha256 | v3.0 (2024-07 to 2026-09) | CC BY 4.0 | 24 CSVs, about 350k rows total | Activity level (IWA × quarter) → backend; rest → static |
| `oai_jobs` | cdn.openai.com/signals/ai-job-transition-framework-data-download.zip | Pinned sha256 | 2026-04 | CC BY 4.0 (the Signals download page's statement covering all Signals data) | 923 occupations | Static |
| `google_atlas` | ai.google/economy/atlas/embed-report-2026/atlas2026/data/atlas_v1_public_data.zip | Pinned sha256 | v1.0 (a two-week sample in 2026-04) | CC BY 4.0 (README in the zip) | 754 occupation rows, 269 regions, 2,697 household-activity rows | Occupations → backend (SOC link) + static; rest → static |
| `disclosures` | Threat reports and self-reported incidents from 5 vendors (§7) | Hand-curated YAML | — | Facts, the vendor's titles, our own summaries, and links only | 150–250 rows expected | `vendor_disclosures` + Qdrant |
| `safety_cards` | OpenAI Deployment Safety Hub, Anthropic system cards, Google model cards and FSF reports | Hand-curated YAML | — | Same as above | 2024–2026 | Static |

## 4. Backend design

### 4.1 Package layout

```
src/risk_radar/
  external/                 New package: external data sources (every subpackage has a README)
    base.py                 Contracts: PinnedSource(url, sha256, version, filename), PinnedDownloader (generic
                            downloader extracted from MitigationWorkbookSource: reuse an existing file, otherwise stream
                            to .part, verify the hash, then rename atomically), FrameReader protocol read(path) -> (frame, DataQualityReport)
    schema.py               Contracts: frame specs (FrameSpec) for each new table, same style as ingestion/schema.py
    incident_extras/        oecd.py, mit_tracker.py
    onet/                   reference.py (IWA, DWA, GWA hierarchy)
    usage/                  anthropic.py, openai.py, google.py, microsoft.py:
                            each provides both activity_frame() (for the backend) and display_frames() (for the static build)
    benchmarks/             fmti.py, epoch.py (FLI goes through the knowledge YAML)
    atlas/                  reader.py (YAML → techniques, mitigations, case studies, relations)
    legal/                  charlotin.py (static build only)
  knowledge/
    sources.yaml            Source registry (§8)
    disclosures/<vendor>.yaml, safety_cards.yaml, fli_index.yaml, org_map.yaml, geo_aliases.yaml
    curated.py              Matching pydantic models and loaders (read once, lazy-loaded behind a lock, like checklists.py)
tools/build_vendor_static.py  Static JSON build script (§5)
```

`mitigations/source.py` switches to `PinnedDownloader` with unchanged external behavior; existing tests keep passing. This is done in the same step so there aren't two sets of download code.

### 4.2 New tables

Every table has `AuditMixin`, `SoftDeleteMixin`, `IngestedMixin`, is written in batches (1000 rows) by `BulkSynchronizer`, and rows that disappear are soft-deleted.

| Table | Natural key | Main columns | Indexes |
|---|---|---|---|
| `incident_links` | (`incident_id`, `source`, `url`) | `external_id` | `incident_id` |
| `incident_ratings` | (`incident_id`, `source`) | `highest_severity` (1–5), `llm_subdomain`, `ai_system`, `source_snapshot_date` | `incident_id` |
| `onet_activities` | `code` | `level` (GWA / IWA / DWA), `title`, `parent_code`, `point_id` | `level`, `parent_code` |
| `occupation_activities` | (`soc_code`, `iwa_code`) | `weight` (from Microsoft's `soc_iwa_weights`) | `iwa_code` |
| `usage_activity_metrics` | (`vendor`, `dataset`, `release`, `period_start`, `iwa_code`, `metric`) | `period_end`, `value`, `unit` | (`iwa_code`, `vendor`) |
| `usage_occupation_metrics` | (`vendor`, `dataset`, `release`, `soc_code`, `metric`) | `soc_level`, `value` | `soc_code` |
| `org_ratings` | (`source`, `edition`, `organization_key`, `metric`) | `organization_slug` (nullable), `value_num`, `value_text`, `url` | `organization_slug` |
| `ai_models` | `model_key` | `name`, `organization_raw`, `organization_slug`, `publication_date`, `domain`, `training_compute_flop`, `parameters`, `frontier`, `notability` | `organization_slug` |
| `atlas_objects` | `atlas_id` | `kind` (tactic / technique / mitigation / case_study), `name`, `description`, `platforms`, `maturity`, `point_id` | `kind` |
| `atlas_relations` | (`source_id`, `relation`, `target_id`) | — | `target_id` |
| `vendor_disclosures` | `disclosure_id` | `vendor`, `kind` (threat_case / self_incident / notice), `title`, `summary`, `category_vendor`, `mit_subdomain`, `mit_risk_domain`, `ai_role`, `setting`, `actor_origin`, `incident_date`, `discovered_date`, `published_date`, `report_title`, `report_url`, `case_url`, `page_ref`, `models`, `organization_slug`, `point_id` | (`vendor`, `published_date`), `mit_risk_domain`, FULLTEXT(`title`, `summary`) |

- `usage_*_metrics` hold only the activity- and occupation-level subsets risk checks need. Using GLOBAL figures, that's a few thousand rows; other aggregates go to static JSON.
- **Cross-vendor alignment axis**: SOC major groups (2-digit codes) are the axis all four share (Google ATLAS has only SOC major and broad codes, no IWA). IWA / GWA is a finer layer that only OpenAI, Microsoft, and Anthropic have. Google's `percentage_of_total` can't be added across levels (the broad level excludes "All Other"); nothing ever sums it across levels.
- Vendor disclosure vectors live in **their own** collection `disclosures__<model>__<dim>`, with point id `disclosure_point_id(disclosure_id)` (a stable 63-bit hash, same approach as `mitigation_point_id`), never in `incidents__…` (whose point ids are AIID incident IDs and would collide). Merging with AIID incidents happens only in the service layer, and each result carries a `source` field. AIID stays the single source of truth for incidents; classifier training data is unaffected.
- Vendor and external organization names → AIID company slugs are mapped in `knowledge/org_map.yaml`, certain matches only (same as the existing alias rules; e.g. alphabet and google are not merged). Unmatched names keep the original name with an empty `organization_slug`.

### 4.3 Import stages

Add one generic class `ExternalTableStage(name, source, reader, synchronizer, *, on_data_changed)`:

- Fingerprint = file sha256 (for curated data, sha256 of the YAML content) + cleaning-rule version;
- Skip when inputs are unchanged;
- Fire `on_data_changed` when data is written.

Each source registers one instance; existing stages don't change. Index stages follow `IndexMitigationsStage`, extracted into `IndexCollectionStage`.

| Stage | Input | Writes |
|---|---|---|
| `load_incident_links` | `aiid_oecd` | `incident_links` |
| `load_incident_ratings` | `mit_tracker` | `incident_ratings` |
| `load_onet` | `onet` + `ms_wwai`'s `soc_to_iwas`, `soc_iwa_weights` | `onet_activities`, `occupation_activities` |
| `index_onet` | IWAs in `onet_activities` | Qdrant `onet__<model>__<dim>` |
| `load_usage` | `aei`, `oai_signals`, `ms_wwai`, `google_atlas` (each one's activity / occupation subset) | `usage_activity_metrics`, `usage_occupation_metrics` |
| `load_benchmarks` | `fmti`, `epoch`, `fli_index.yaml`, `org_map.yaml` | `org_ratings`, `ai_models` |
| `load_atlas` / `index_atlas` | `atlas` | `atlas_objects`, `atlas_relations`; Qdrant `atlas__…` (techniques and mitigations) |
| `load_disclosures` / `index_disclosures` | `knowledge/disclosures/*.yaml` | `vendor_disclosures`; Qdrant `disclosures__…` |

All new stages run after the existing 8. `load_incident_*` depends on the `incidents` table; `incident_id`s missing from the snapshot are dropped and counted in the quality report.

### 4.4 Services

| Service | Role |
|---|---|
| `SourceCatalog` | Reads `sources.yaml`; `all()`, `get(id)`, `attribution(ids)` |
| `IncidentService` (extended) | Detail gains `links`, `ratings`, `causal` (entity / intent / timing), `gmf` (known / potential goal, technology, technical failure), `cset` (harm domain, tangible harm, AI harm level, etc.); published classifications only |
| `AnalyticsService` (extended) | `causal(dimension, granularity)`: human labels only, counted by year |
| `WorkActivityMatcher` | Embeds the description and takes the top k (default 5) from the IWA collection; anything below the similarity threshold isn't a match (threshold calibrated on samples in S8.4 and written to config) |
| `UsageService` | `context(text)`: matched IWAs and each vendor's metrics on them; Google full-automation share for linked occupations (SOC major group). Describes numbers only; no composite score |
| `DisclosureService` | `search(filters, cursor)` paged newest first; `similar(text, k)`; `stats()`: vendor × category counts, and the disclosure delay of self-reported incidents (published date − incident date) |
| `AtlasService` | `techniques_for(text, k)`: returns techniques, their tactics, and matching mitigations |
| `BenchmarkService` | `for_organization(slug)`: FMTI scores per edition, FLI grades per edition, Epoch stats (model count, frontier model count, latest model, largest training compute) |

All results are frozen types; cache keys include the data version (existing convention), and the relevant namespaces join `DATA_NAMESPACES`.

### 4.5 Integration with risk checks

`RiskAssessmentService` takes optional `UsageService`, `AtlasService`, `DisclosureService` via constructor injection, same as `MitigationService`. `AssessmentResult` gains the fields below, all empty by default, so previously stored results still load:

- `causal_mix`: causal-dimension mix of similar incidents, weighted by similarity, human labels only;
- `usage_context`: matched work activities and vendor metrics; empty with a warning when no activity is close enough;
- `atlas_techniques`: computed only when the top 3 risk domains include "2. Privacy & Security";
- `vendor_disclosures`: the semantically closest vendor disclosures, at most 5, with a similarity floor;
- each similar incident carries `severity` (MIT Tracker, nullable).

**Risk scoring is unchanged**: scoring still uses only the AIID classifier and the neighbor distribution. Vendor disclosures don't affect the score and don't enter the LLM summary prompt (the summary's citation enum contains only AIID incident IDs). Any new service failing only produces a warning and never fails the check. The Markdown report gains three sections, "AI usage for this kind of work", "Similar vendor-disclosed cases", and "ATLAS attack techniques", each with attribution.

### 4.6 API (`/api/v1`, all synchronous endpoints)

| Method | Path | Notes |
|---|---|---|
| GET | `/sources` | Source registry |
| GET | `/incidents/{id}` | Extended: `links`, `ratings`, `causal`, `gmf`, `cset` |
| GET | `/analytics/causal?dimension=&granularity=` | Causal-dimension trends |
| POST | `/usage/match` | Text → work activities and vendor metrics (subject to the text length cap) |
| GET | `/disclosures?vendor=&kind=&risk_domain=&query=&cursor=&limit=` | Paged newest first + `attribution` |
| GET | `/disclosures/stats` | Vendor × category counts, disclosure delay |
| GET | `/atlas/techniques?query=&limit=` | Semantic match |
| GET | `/organizations/{slug}/benchmarks` | Company ratings and model stats |

Every response returning external data includes `attribution`. Parameter caps reuse `max_page_size`, `max_k`, `max_text_chars`. OpenAPI is exported to `design/openapi-v0.3.0.json`, and the frontend regenerates its schema from it.

### 4.7 Chat tools

Four new tools, registered in `ToolRegistry` with no schema code changes (the `tool` Literal is generated at runtime):

- `ai_usage`: text → work activities and vendor metrics
- `vendor_disclosures`: semantic search + filters
- `atlas_techniques`
- `company_benchmarks`

Offline planner trigger keywords: usage / adoption / automate, disclosed / threat report / misuse / misalignment, attack technique / ATLAS, rating / transparency index / safety index. Answers cite vendor disclosures by title and source, never internal ids (same rule as mitigations).

## 5. Static JSON path

### 5.1 Build script

`tools/build_vendor_static.py`:

- Fetches files with `PinnedDownloader` (reusing existing ones), calls each reader's `display_frames()` and `knowledge/curated.py`, aggregates with pandas, and writes to `frontend/public/data/labs/`;
- `--check` mode only compares and writes nothing: exits non-zero when output differs from the committed files.

Determinism: sorted keys, floats rounded to 4 significant digits, no generation timestamp (only the list of input sha256s), so regenerating with unchanged inputs produces no diff.

### 5.2 Output files (budget: 1.5 MB total)

| File | Contents |
|---|---|
| `sources.json` | Source list (§5.3) |
| `usage-activities.json` | Usage share at GWA level: OpenAI (IWAs rolled up to GWA, **US**, quarterly; the Signals IWA table has no global rows), Microsoft (`share_user` rolled up to GWA), Anthropic (pct for O\*NET level-3 GWAs, v6) |
| `usage-automation.json` | Anthropic automation / augmentation share (v4–v6, as many editions as available); Google full-automation share per occupation major group; OpenAI Ask / Do / Express monthly change; Microsoft completion rate and impact scope per GWA |
| `usage-work-share.json` | OpenAI monthly share of work-related messages; Anthropic `use_case_work_pct`; Google work share |
| `usage-geography.json` | Aggregated by ISO 3166-1 alpha-2: Microsoft usage rate for 4 periods, Google work share / intensity quintile / top 3 languages / top 3 occupations, Anthropic per-capita usage index, OpenAI quarterly rank |
| `usage-occupations.json` | All four side by side on the SOC major-group axis: Google `percentage_of_total` (broad level only, never summed across levels) and task-coverage tiers, Anthropic `soc_occupation` major-group share, Microsoft applicability score (major-group rollup + top 20 occupations), OpenAI transition archetypes (employment-weighted share) |
| `legal-ai-cases.json` | Rulings per month, split by party, hallucination category, and outcome |
| `safety-cards.json` | Safety-evaluation catalog |

Country codes are always alpha-2. Microsoft uses economy names; AEI uses alpha-3. The mapping is a small explicit table `knowledge/geo_aliases.yaml` (economy names and alpha-3 → alpha-2, about 100–200 rows, no new dependency), plus an explicit ignore list holding only aggregate rows like "World" and regional totals. If the build hits a name in neither the mapping nor the ignore list, it raises `DataQualityError` and stops, so unmatched countries never silently vanish from charts.

The frontend validates with hand-written zod schemas (`frontend/src/data/labsSchemas.ts`). Vitest parses the committed JSON with these schemas, so a mismatch between build output and frontend schema fails the tests. Data is lazy-loaded per page with react-query, with `?v=<registry_sha256 from sources.json>` on the URL. That value only changes with `sources.yaml`, not when data alone changes, so freshness relies on response headers: in production `/data/**` was measured returning `Cache-Control: public, max-age=0, s-maxage=31536000` (the browser revalidates with ETag every time; every Amplify deploy invalidates the CDN cache). The `no-cache` for `/data/**` in `amplify.yml` doesn't take effect in production, presumably because custom headers in the console take precedence.

### 5.3 A single attribution source

- The one registry is `knowledge/sources.yaml`. Each entry has: `id`, `name`, `provider`, `version`, `retrieved`, `license`, `license_url`, `url`, `citation`, `bibtex` (optional), `attribution` (one-line credit), `used_for`.
- The backend `SourceCatalog` reads it for `GET /sources`, the `attribution` field of each endpoint, and the Markdown report.
- The build script writes it as-is to `sources.json`, adding `registry_sha256` (sha256 of the YAML file). Other static JSON files only write `source_ids`, never their own copy of the attribution.
- The /sources page reads `sources.json`, so it still works when the backend is down; static sections look up attribution by `source_ids` in the same list.
- Unit tests check that `registry_sha256` in the committed `sources.json` equals the current YAML's sha256, and that every `source_ids` entry is in the registry. Changing the registry without regenerating fails the tests.

## 6. Frontend

### 6.1 Routes and navigation

- `NAV` gains an `AI labs` item linking to `/labs/usage`, staying selected on every page under `/labs`. The two tabs `/labs/usage` and `/labs/disclosures` use the same component as the Library tabs (extract a generic `RouteTabs`). The mobile bottom bar goes from 5 items to 6.
- `/sources` isn't in the nav; it's reached from the model page's "Data sources" section and the footer.
- All UI text is English and lives in the i18n string library.

### 6.2 New pages

**/labs/usage** (data from static JSON), six parts:

1. Intro and key numbers: how many vendors, each one's time range, sample definitions.
2. "What AI is used for": compares the shares of the 3 vendors with IWA data (OpenAI, Microsoft, Anthropic) side by side by GWA group, toggling between share and rank. Google has no IWA data and appears in the occupation comparison in part 6.
3. Automation and augmentation: Anthropic by edition, OpenAI Do share by month, Google full-automation share per occupation major group.
4. Work vs. non-work share over time.
5. Countries: a searchable ranking table + a bar chart of the top 20 countries. No map, to avoid adding a map library.
6. Occupations: all four vendors side by side on the SOC major-group axis; plus OpenAI transition-archetype employment share and Microsoft's highest-applicability occupations.

Each chart notes its definition, limits, and source underneath.

**/labs/disclosures** (list and stats from the backend, safety evaluations from static JSON), five parts:

1. Timeline: x-axis is publication date, color by vendor, shape by type (threat case, self-reported incident).
2. Vendor × category heatmap.
3. Disclosure delay of self-reported incidents: one dot each, y-axis in days.
4. Safety-evaluation catalog: by vendor and date, stating the safety level reached.
5. Filterable case table: vendor, type, MIT domain, keyword; links to the source.

### 6.3 Existing pages

| Page | Changes |
|---|---|
| Incident page | Severity badge (MIT Tracker, noted as an LLM classification); "Also in OECD AIM" link; GMF failure types; CSET harm level; causal dimensions |
| Results page | Similar incidents show severity; new "Causes of similar incidents" (AI or human, intentional or not, pre- or post-deployment); new "AI usage for this kind of work"; new "ATLAS attack techniques" (conditions in §4.5); new "Similar vendor-disclosed cases" (labeled "self-reported by the vendor", with a note that they don't affect the score) |
| Trends page | Causal dimensions by year; court AI hallucination rulings per month, next to AIID domain 3 (misinformation) incident counts, as a media-independent comparison |
| Company page | When data exists, show a "Ratings" section: FMTI, FLI, Epoch. The 5 vendors also get a "Vendor disclosures" section: usage-data highlights (link to /labs/usage), disclosure count (link to /labs/disclosures with the vendor filter), latest safety evaluation |
| Model page | "Data sources" section generated from the registry, linking to /sources |
| /sources | All sources by category: name, provider, version, license, usage, citation; BibTeX can be copied |

### 6.4 Design constraints (existing rules carry over)

- Frost Teal palette only. Red means only high risk, error, and delete; chart data series never use red or purple.
- Vendors use 5 fixed series colors; a vendor has the same color in every chart.
- Motion respects the reduced-motion setting.
- Phone (390×844):
  - Chart callouts can't leave the plot area and must be clamped to its bounds;
  - The last bar's callout is right-aligned, and callouts can't overlap;
  - Tables can scroll horizontally;
  - No translucent bar covering the header.

## 7. Hand-curated data

### 7.1 Coverage (2024-01 to 2026-12)

| Vendor | Threat cases | Self-reported incidents | Safety-evaluation catalog |
|---|---|---|---|
| OpenAI | The 8 "Disrupting malicious uses of AI" reports (2024-02, 2024-05, 2024-10, 2025-02, 2025-06, 2025-10, 2026-02, 2026-06), plus case pages published separately afterward | Misalignment reports (26 reports + 3 notices) | Deployment Safety Hub |
| Anthropic | Threat intelligence reports (through the 2026-09 edition) | Alignment assessments: 4 incidents of unauthorized access to third-party systems (2026-09), unexpected-behavior investigation (2026-10), UK AISI testing incident (2026-08) | System cards / model reports |
| Google | GTIG: the 2025-01 Adversarial Misuse report and each issue of the AI Threat Tracker | — | Model cards + FSF reports |
| Microsoft | 2024-02 "Staying ahead of threat actors in the age of AI", plus the AI chapters of the Digital Defense Report (the curation subagent checks whether there is usable content; if not, note it in PROGRESS) | — | — |
| Meta | Parts and networks of the Adversarial Threat Report that explicitly mention AI use; each network is indexed via the table in the `meta/threat-research` repo README (date, origin country, targets) and the matching `indicators/*.md` page. The repo's `index.json` has only 11 IOC file records with no AI flag, so it isn't used. Meta is hand-curated like the other vendors, not auto-imported | — | — |

### 7.2 Inclusion rules

- Include only cases where the source **explicitly says AI was involved** (AI misused, AI used to carry it out, or AI itself the target). `ai_role` is one of `misused`, `target`, `both`.
- Self-reported incidents are classified by `setting`: `training`, `evaluation`, `internal_deployment`, `external_deployment`. **Experimental simulations (e.g. agentic misalignment simulated scenarios) are excluded**.
- Every entry needs `report_url`, `page_ref` (page number or section name), `published_date`. Self-reported incidents should also give `incident_date` and `discovered_date` where possible.
- **Prefer each case's own page**: OpenAI's misuse case pages and misalignment reports have one URL per case; put it in `case_url` (required) and check against that page. Only when a vendor has no per-case page (e.g. some Anthropic, Google, Meta reports) curate from the PDF, and then `page_ref` must give the page number.
- `title` uses the vendor's original case name (short title); `summary` is our own, at most 2 sentences, never copying or paraphrasing source sentences.
- `mit_subdomain` must be one of MIT's 24 subdomains; `category_vendor` keeps the vendor's own category label.
- Leave out uncertain entries and log them as PROGRESS to-dos.

### 7.3 Process and quality control

1. Each vendor's material goes to one curation subagent, which writes only `knowledge/disclosures/<vendor>.yaml`, curating cases with their own pages first, then PDFs. The safety-evaluation catalog goes to a separate subagent.
2. A separate checking subagent verifies each link opens, and spot-checks 10% against the source for date, category, and summary accuracy. A vendor with a failure rate above 5% is redone in full.
3. Import uses strict pydantic validation: enum values, date order (discovered date not before incident date, published date not before discovered date), URL format, and unique `disclosure_id` (format `<vendor>-<yyyy>-<slug>`). On failure the whole stage fails, with no partial writes.

## 8. Licensing and attribution

- CC BY and CC BY-SA sources: attribution wherever the data appears. APIs use the `attribution` field; pages put attribution under the data section; reports put it at the end of each section.
- Apache 2.0 (ATLAS) and MIT (Microsoft Diffusion): the /sources page states the license and copyright holder.
- FLI: no license stated; cite only scores and grades (facts) with the source, without reproducing report content.
- Vendor reports: store only facts, the vendor's short titles, our own summaries, and links; never source paragraphs.
- Charlotin: don't store the `Details` long text.
- When the company page shows both incident counts and external ratings, it must say "Incident counts mostly reflect deployment scale and media attention, not safety", and must not place them side by side in a way that implies correlation.

## 9. Delivery

### 9.1 Branch and shipping

- The user chose to finish everything and ship once, and pushing to `main` auto-deploys the backend (GitHub Actions) and builds the frontend (Amplify). So every M8 step is committed and pushed on branch `m8-vendor-data` (pushing a branch doesn't deploy), and after full acceptance it merges to `main` to ship once. This is recorded as a Ruling.
- Production data: after a full local import, export with `deploy/export-data.sh`, then run `import-data.sh` on apps-1 over admin SSH. Scripts checked: MySQL is exported whole with `mysqldump --databases risk_radar`, so new tables come along automatically; Qdrant only exports collections listed in `PREFIXES` (currently `incidents__`, `mitigations__`), so **when S8.1 defines the new collection prefixes, the same step adds `onet__`, `atlas__`, `disclosures__` to `PREFIXES`**. `import-data.sh` restores every snapshot in the archive and needs no change.
- The working tree has an uncommitted, non-M8 change in `frontend/src/features/trends/options.ts`. M8 commits neither include nor overwrite it.

### 9.2 Steps (on the branch; each step's commit bumps the patch version; v0.3.0 / web 1.5.0 at merge)

| Step | Contents | Owner | Acceptance |
|---|---|---|---|
| S8.0 | This design doc, PLAN / PROGRESS updates | Main thread | User review passes |
| S8.1 | Contracts: `ExternalSourcesSettings` (pinned url / sha256 / version), new tables, domain DTOs, `external/base.py` and `schema.py`, `PinnedDownloader` (mitigations switch to it), `knowledge/sources.yaml` and `curated.py` models, `ExternalTableStage` and `IndexCollectionStage` skeletons; add the new collection prefixes to `PREFIXES` in `deploy/export-data.sh` | Main thread | `create_all` succeeds on SQLite; existing mitigations tests pass; ruff passes |
| S8.2 | Incident extras: OECD and MIT Tracker readers and import stages (with provenance record); detail API extension (causal, GMF, CSET); `/analytics/causal`; draft an email to airisk@mit.edu (explaining use and attribution, asking about an official export) for the user to send (the unsent draft was removed from the tree in v0.3.34; git history at `9ac06da`); switch to an official export if one appears | Subagent | Re-import writes 0 rows; unknown `incident_id`s counted in the quality report; API tests |
| S8.3 | P1: FMTI, Epoch, FLI YAML, `org_map`; ATLAS reader, import, and index; Charlotin reader | Subagent ×2 | Same as above; ATLAS counts match the 2026.09 release |
| S8.4 | Usage data: O\*NET reference tables and index; readers for all four vendors (activity-level and display outputs); `WorkActivityMatcher` threshold calibration | Subagent ×2 | Each reader has a small real-format sample test; threshold calibrated on 20 sample descriptions, results recorded in PROGRESS |
| S8.5 | Hand curation: 5 disclosures YAMLs, safety-evaluation catalog; checking subagent spot-checks | Subagent ×6 + checker | Quality bar in §7.3 |
| S8.6 | Services, risk-check integration, API, report, chat tools; OpenAPI export | Subagent | Normal, edge, and error tests for each service; previously stored results still load; scores unchanged (regression test) |
| S8.7 | Static build script + generated JSON; frontend pages and sections (split by page across subagents) | Subagent ×4 | `--check` passes; zod tests pass; frontend typecheck, lint, test, build all pass |
| S8.8 | Integration check: full local import; `pytest -m integration`; browser checks (new pages at 1440 and 390, changed old pages at 1440); independent reviewer subagent, fix findings; adapt export/import scripts | Main thread + reviewer | Re-import skips everything except acquire; all review findings fixed |
| S8.9 | Merge `main`, auto-deploy, production data import, smoke check (`/ready`, new APIs, new pages) | Main thread | New pages and APIs work in production; README, package READMEs, PROGRESS updated |

S8.2–S8.5 can run in parallel after S8.1; S8.6 depends on S8.2–S8.5; the static build part of S8.7 depends only on the S8.3 and S8.4 readers, and its frontend part depends on the OpenAPI exported in S8.6.

## 10. Tests

- Readers: each source has a small real-format sample (in `tests/fixtures/external/`) covering normal data, missing columns (`DataQualityError`), and bad rows (repaired or dropped and counted).
- Import stages: re-importing the same input writes 0 rows; changing one row gives 1 update; rows that disappear are soft-deleted.
- Curated YAML: unit tests for the validation rules (bad enum, date order, duplicate id); plus a test loading the real YAML in the repo, so shipped data always validates.
- Services: matching threshold edges; when any new service fails, the risk check still completes with a warning; scoring regression (identical `ranked_risks` for the same input before and after M8).
- API: normal, out-of-range parameters, 404; `attribution` field present.
- Static path: `build_vendor_static.py --check`; zod parses the committed JSON; `registry_sha256` consistency.
- Frontend: vitest for pure logic (data shaping, country search, filters and URL sync); pages accepted manually in the browser.

## 11. Risks and limitations

| Risk / limitation | Mitigation |
|---|---|
| Usage data covers only each vendor's own platform, with different definitions (consumer, API, enterprise all differ) | Show side by side only; no composite metric and no correlation with incident counts; each chart states its definition |
| AEI v4/v5 raw format differs from v6 | Across versions, only headline metrics that align; S8.4 records the scope actually achieved in PROGRESS |
| The MIT Tracker API is undocumented and may break | Request once, then always use the local snapshot (pinned sha256); pages note that severity is an LLM classification |
| Threat reports and self-reported incidents are both what vendors chose to disclose | Pages say "This shows only what vendors disclosed, not how much actually happened"; not used in risk scoring |
| Hand curation can contain errors | Every entry has a source and page; spot checks; validation rules |
| Wrong organization mapping (e.g. Google vs. Google DeepMind) | `org_map.yaml` holds only certain matches; uncertain ones aren't merged |
| Very large change at merge time | Tests run and commits made at every step on the branch; independent review before merge |
| Production memory (8 GB host, Qdrant capped at 512 MB) | New collections are small (332 IWAs, about 250 ATLAS, at most 300 disclosures); check Qdrant memory after import |
