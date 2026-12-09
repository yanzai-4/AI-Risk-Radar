# M9 design: visual upgrade and polish for the M8 screens

Date: 2026-12-08 (the user confirmed the scope, option A, and each section below item by item in chat)

## 1. Goal and scope

Bring the screens added in M8 up to the standard of the older pages: light pages, a full-width dark "stage" holding a signature animation built from real data, and polished styling for every other chart.

Scope (the user chose "change both kinds"):

| Kind | Pages / sections |
|---|---|
| 3 new pages | `/labs/usage`, `/labs/disclosures`, `/sources` |
| New sections in older pages | Results page: ATLAS techniques, similar vendor-disclosed cases, AI usage; company page: ratings, Epoch models, vendor block; trends page: "causes over time" and "court rulings"; incident page: extra info |

Not changing: the original parts of older pages (galaxy, radar, pipeline rail, knowledge graph, trends hero, etc.), global palette and fonts, backend scoring and APIs (except one new source registry entry).

## 2. Shared polish rules

Every new chart and section follows these rules, implemented as shared helpers rather than copied per page.

- **Color**: only existing color roles (`--c-*`, `--v-*`, `--c-stage-*`) and the fixed vendor colors (`features/labs/vendors.ts`). Red still means only high risk, error, and delete. Vendor colors on the stage use `--c-stage-series-*`.
- **Chart theme** (helpers added to `features/labs/chart.ts` and applied to the M8 ECharts options; the global `vizTheme` is untouched, so old charts are unaffected):
  - Bars: vertical gradient from the series color to a 60% mix with the panel color, 3 px rounded ends; on hover add a glow shadow (`shadowBlur` 12, series color at 40% opacity).
  - Lines: gradient area fading from 18% to 0; the last point is drawn as a haloed dot; its label keeps using `lastLabel`, still right-aligned and inside the plot.
  - Tooltip: dark translucent, matching `.fx-tip` on the stage; numbers in a monospace font.
  - Entrance: a single 600 ms animation (`--m-reveal`) when the chart first enters the viewport, with series staggered by 30 ms.
- **Numbers**: key numbers roll in with NumberFlow (900 ms, `--m-count`).
- **Motion**: at most one "reveal" per page; all other motion responds to user actions. With reduced motion on, everything is static.
- **Layout**: each page's most important chart is full-width and large; secondary charts sit in two columns. Section headings keep `ts-heading` plus a one-line description. `/labs/usage` gets a section rail: same style as the results-page pipeline rail; click to jump to a section, the current section lights up as you scroll.
- **Phone (390 px)**: follow the global rules: callouts stay inside the plot and are clamped, the last callout is right-aligned, callouts don't overlap, partial months are labeled "(so far)", no translucent bar over the header, no horizontal page overflow.

## 3. Three stages

All three stages build on the existing effects runtime (`src/fx/core.ts`): HiDPI canvas, about 30 fps, pause when off-screen or the tab is in the background, draw a single static frame under reduced motion, `.fx-tip` tooltips, keyboard-focusable. Each stage has a table version of the same data underneath (screen-reader and keyboard users get all the data from it). All three effects are lazy-loaded, each in its own chunk.

### 3.1 `/labs/usage`: dot world map (effect `worlddots`)

- **Placement**: after the page title and the AI labs tabs, full-width. The "How people use AI" heading and a one-line description sit at the stage's top left, as on the trends page. The original 3 KPIs (vendors with usage data, countries covered, months of OpenAI data) move to a stats bar at the bottom of the stage, with rolling numbers.
- **Map**: Equal Earth projection. Land is about 7,500 dots: a 1.5° lat/lon grid from 90°N to 60°S, no Antarctica. Small countries that don't land on any grid cell get a single dot at their label point.
- **Metrics**: a row of chips on the stage switches between:
  - Microsoft AI diffusion (`ms_diffusion`): pick a period, or press "Play" to step from 2025 H1 to 2026 Q2, 900 ms per period;
  - Anthropic usage index (`anthropic_usage_index`);
  - Google work share (`google.work_share_pct`);
  - OpenAI per-capita rank (`openai_rank`): higher rank is brighter; only the latest quarter's rank is compared.
- **Color**: dots map by quantile of the chosen metric onto a 6-step "dark to vendor color" ramp; the top 10% get a halo. Countries without data use `--c-stage-unlabeled`. Switching metrics fades colors over 360 ms (a response to user action).
- **Right panel**: same style as the panel on the results stage; lists the top 10 countries, each with a small bar. Pointing at a country in the panel lights its dots on the map; pointing at a dot shows country, value, and period; clicking jumps to that row in the country table below.
- **Reveal**: on load, dots light up in one west-to-east sweep, 900 ms.
- **Keyboard**: with the stage focused, ←/→ move between countries by rank; Enter jumps to the country table.
- **Phone**: stage height 420 px, map scaled to width, chips scroll horizontally, the top-10 panel moves below the map (still inside the stage).
- **Data**: `world-dots.json` (see section 5) and the existing `usage-geography.json`.

### 3.2 `/labs/disclosures`: case swarm (effect `swarm`)

- **Placement**: replaces the current dark timeline card with a full-width stage; heading and description at the stage's top left.
- **Layout**: the x-axis is publication date, with one lane per vendor (5). The 285 cases are laid out with a deterministic beeswarm, so points at the same date are offset vertically without overlap. Shapes stay as today: circle = threat case, diamond = own-model incident, triangle = announcement. Color = vendor color.
- **Reveal**: on load, cases drop into their lanes in publication order, about 1.2 s total, played once.
- **Linking**: under the stage are chips for the 7 MIT risk domains, styled like the trends-stage legend. Pointing at a domain lights up that domain's cases across all lanes and dims the rest.
- **Interaction**: pointing at a case shows title, date, type, and domain; clicking scrolls to the case table below and opens that row.
- **Below the stage**:
  - The "vendor × category" heatmap becomes a glowing bubble matrix: bubble area proportional to count, count written beside the bubble. The two-view toggle (MIT risk domains / the vendor's own categories) stays.
  - The disclosure-gap chart, safety-evaluation documents, and case table get section 2 polish: glowing diamonds, a median band, a vendor-color bar on the left of each card, and uniformly styled small tags for frameworks and levels.
- **Phone**: stage height 440 px, time axis labels years only, shape legend wraps.

### 3.3 `/sources`: data lineage diagram (effect `lineage`)

- **Placement**: after the page title, full-width; the heading and "Third-party figures are selected, aggregated, normalised and rounded by AI Risk Radar." at the stage's top left.
- **Layout**:
  - Left column: the 32 sources (33 with Natural Earth), grouped by category, each group named;
  - Right column: the site's 6 feature areas: Assess, Trends, Companies, AI labs, incident and mitigation libraries, Chat;
  - Ribbons in between mean "this source is used in this area", with light dots flowing along them, built like the results-page `flow` effect (SVG ribbons plus a canvas for the dots).
- **Mapping**: the source-to-area mapping is a fixed table in the frontend (`features/labs/sourceAreas.ts`). A test checks every registry source maps to at least one area, so adding a source without a mapping fails the test.
- **Interaction**: pointing at a source highlights its ribbons and shows its license and attribution in the stage's right panel; clicking scrolls to its card below (`/sources#<id>`). Pointing at an area highlights every source flowing into it.
- **Reveal**: ribbons grow left to right once, 600 ms.
- **Source cards below the stage**: tighter layout (3 columns on wide screens); category filter chips and a search box on top; licenses use uniform badges: CC BY, CC BY-SA, Apache 2.0, MIT, public domain, vendor copyright (facts and links only), citation only.
- **Phone**: the diagram runs top to bottom (like the `flow` effect, vertical below 640 px wide); stage height 640 px.

## 4. New sections in older pages

### 4.1 Results page

- **MITRE ATLAS**: an attack chain on top showing the 16 tactics in ATLAS matrix order (from `atlas-tactics.json`). Matched tactics glow, brightness by number of matched techniques; pointing at a tactic highlights its techniques in the list below. Each technique in the list gets small tactic and mitigation tags and keeps its link to the ATLAS site.
- **Similar vendor-disclosed cases**: one card per case: a ring on the left for match score (0–100%, vendor color), the same shape icon as the disclosures page, then title, vendor, date, a "Self-reported by the vendor" tag, and the report link.
- **AI usage**: under each matched work activity, one row per vendor:
  - Usage share as a number, preceded by a vendor-color dot;
  - Anthropic automation / augmentation as a segmented bar;
  - Microsoft completion rate and impact scope as two small arcs (0–100%);
  - Autonomy level as 5 dots (1–5).

  Vendors use different samples, so values from different vendors are never drawn on the same scale. Value selection is unchanged (latest period of each dataset, usage share first).
- **Cause-share bar**: gets the gradient and entrance animation; structure unchanged.

### 4.2 Company page

- **FLI grade**: the latest overall grade as a large letter inside a ring whose fill shows its position between A+ and F; per-domain grades as a row of small tags shading from neutral to primary, no red. Links to the report.
- **FMTI**: the latest overall score as a semicircle gauge (0–100), with a small line linking versions beside it, and domain scores as gradient bars. When more than one entity is rated (e.g. Google and Google DeepMind), each is drawn separately, same rule as today.
- **Epoch models**: rolling numbers; the largest training compute is marked on a log scale from 10²⁰ to 10²⁷ FLOP.
- **Vendor block**: adds a small timeline of this company's disclosed cases over time (SVG, swarm style; data from `/disclosures?vendor=<v>`, at most 88 per vendor, fetched in one request).

### 4.3 Trends and incident pages

- The trends page's "causes over time" and "court rulings" charts get the section 2 chart theme; structure, "(so far)" labels, and phone rules are unchanged.
- Incident page: MIT severity becomes a 5-cell scale bar, still labeled "(AI-rated)"; the OECD link and GMF and CSET tags become uniformly styled small tags.

## 5. Data and build

Two new static files, both generated by `tools/build_vendor_static.py`, committed to the repo, and covered by `--check`. No new Python or npm dependencies.

| File | Contents | Source | Expected size |
|---|---|---|---|
| `world-dots.json` | Grid params (`step` 1.5, `lon0` -180, `lat0` 90, `cols` 240, `rows` 100), each country's (ISO alpha-2) list of cell indices, label points for small countries that hit no cell | Natural Earth 1:50m Admin 0 Map Units v5.1.1 GeoJSON, pinned sha256 (Map Units instead of Countries: Countries folds France's overseas departments into France, leaving 7 regions with data unmatched; Map Units only misses Gibraltar) | 40–80 KB |
| `atlas-tactics.json` | `atlas_id` and name of the 16 tactics, in ATLAS matrix column order | The pinned MITRE ATLAS 2026.09 YAML (`position` in `relationships["ATLAS-matrix"]["sequences"]`) | < 2 KB |

- **Dot generation**: scan line by line by latitude: for each row, compute where each unit's polygons cross that latitude and fill cells by the even-odd rule. Units merge by `ISO_A2_EH` (e.g. GB's 4 units become GB); cells of units coded `-99` (Somaliland, N. Cyprus, Siachen Glacier) are recorded as "no country". A small unit with no cells gets a single dot at its `LABEL_X` / `LABEL_Y`; Gibraltar is not in the 1:50m data and is added from an explicit supplement table. If a country with data in `usage-geography.json` still can't be found on the map, the build fails with an error.
- **Registry**: `sources.yaml` gains `natural_earth` (category `methods`, public-domain license, attribution "Made with Natural Earth."), used for the "world map on the AI usage page". Changing the registry means regenerating all labs files (`registry_sha256` changes).
- **Download**: the Natural Earth URL and sha256 go into the external source config in `core/config.py` and use the existing `PinnedDownloader` (with timeout and retry). This is a shared contract, so the main thread changes it.
- **Frontend**: `labsSchemas.ts` gains zod schemas for both files and `LABS_FILES` gains two entries; vitest parses the committed files with the schemas.

## 6. Components and files

| Location | New or changed |
|---|---|
| `src/fx/worlddots.js`, `swarm.js`, `lineage.js`, `src/fx/index.ts` | 3 new effects and their loaders |
| `src/fx/geo.ts` (new) | Equal Earth projection, pure functions, tested |
| `features/labs/chart.ts` | Shared chart polish helpers: gradient fill, glow hover, gradient area, end-point dot, dark tooltip, entrance animation params |
| `features/labs/SectionRail.tsx` (new) | Section rail for `/labs/usage` |
| `features/labs/sourceAreas.ts` (new) | Source-to-area mapping table |
| `features/labs/LicenseBadge.tsx` (new) | License badge |
| `features/usage/*`, `pages/labs/UsagePage.tsx` | World map stage, metric switch and playback, top-10 panel, chart polish |
| `features/disclosures/*`, `pages/labs/DisclosuresPage.tsx` | Swarm stage, domain chips, bubble matrix, other polish |
| `pages/sources/*` | Lineage stage, filter and search, badges |
| `features/extras/*` | ATLAS attack chain, match rings, small usage visuals, severity scale bar, polish for the two trends charts |
| `features/disclosures/CompanyBlocks.tsx`, `benchmarks.ts` | Grade ring, semicircle gauge, compute scale, vendor mini timeline |
| `src/risk_radar/external/static/*`, `tools/build_vendor_static.py` | Generation and checks for the two new files |
| `knowledge/sources.yaml`, `core/config.py` (main thread) | Natural Earth registration and pinned download URL |

Every new function and component gets a one-line English comment; touched packages update their README and `Last updated`.

## 7. Tests and acceptance

- **Build script** (pytest, small GeoJSON fixtures, no network):
  - The cell containing Berlin belongs to DE;
  - Ocean cells are empty;
  - Small countries that hit no cell have a label point;
  - With real data, all 223 countries in `usage-geography.json` are found on the map, and any missing ones are listed explicitly;
  - Tactic order matches the ATLAS matrix, 16 total;
  - Committed files match a fresh regeneration.
- **Frontend pure functions** (vitest):
  - A few known points of the Equal Earth projection;
  - Quantile color scale (including all-null, single value, lower rank is brighter);
  - Swarm layout has no overlaps and is deterministic;
  - All 33 sources have a feature area;
  - Tactic chain: matched techniques map to the right tactic;
  - Company page: grade-to-ring-position conversion, compute position on the log scale;
  - Zod schemas for the new files.
- **Checks**: frontend typecheck, lint, test, build; backend unit tests, ruff, `build_vendor_static.py --check`.
- **Browser**: view each changed page once at 1440; also view the 3 new pages at 390, check page width equals 390, and go through each phone rule in section 2; view the static frame once with reduced motion on; keep screenshots as evidence.
- **Performance**: each new effect is its own chunk; the world dot map drawing about 7,500 dots per frame stays at or above 30 fps (measured once at 1440 in the Chrome performance panel).

## 8. Slices and shipping

- Work on branch `m9-ui-polish`, following the superpowers subagent-driven-development flow: subagents implement, the main thread commits and reviews, then fixes.
- **U0 (main thread)**: `sources.yaml`, `core/config.py`, generation of the two static files, `labsSchemas.ts`, the shared helpers in `features/labs/chart.ts`. Every other slice depends on it.
- **U1–U5 (parallel, no overlapping files)**:
  - U1 `/labs/usage`;
  - U2 `/labs/disclosures`;
  - U3 `/sources`;
  - U4 new sections on the results, incident, and trends pages;
  - U5 company page.
- **Versions**: each backend commit bumps the patch version (starting at v0.3.1); on merge and ship, the frontend becomes web 1.6.0 and the backend takes whatever patch version it is at.
- **Shipping**: after merging to `main`, Amplify builds the frontend and GitHub Actions deploys the backend (the `/sources` endpoint gains the Natural Earth entry). Production needs no data re-import.

## 9. Risks and trade-offs

- **Borders**: the dot map uses Natural Earth's de facto boundaries. At 1.5° resolution, small countries are just one dot. Below the map: "Boundaries from Natural Earth; dots are approximate".
- **Vendor values aren't comparable**: the world map shows one vendor's metric at a time, and the legend states the sample (e.g. for Microsoft, the share of each country's working-age population using AI); the results page never puts different vendors on one scale.
- **Performance**: the dot map and swarm stamp a pre-rendered dot sprite per point (like the `stream` effect), with no live blur.
- **Accessibility**: a canvas exposes no data, so each stage has a table of the same data underneath; the stage's `aria-label` summarizes what it shows.
- **Effort**: the 3 new effects are the bulk. If an effect doesn't work well on phones, fall back to a static SVG of the same data, but keep all the interaction and data.
