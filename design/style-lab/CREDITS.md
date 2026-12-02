# Style lab credits

Everything the style lab borrows, what for, and under which license. The lab's Credits dialog shows the same list.

## Design method

| Source | License | Used for |
|---|---|---|
| [pbakaus/impeccable](https://github.com/pbakaus/impeccable) | Apache-2.0 | `PRODUCT.md` template (init), Operate-mode rules, craft floor and bans, the concept roll (`concept-seed --scope direction --mode operate`, seed `seed:9f6e9feeeddf2070`). Dealt catalog worlds: `wayfinding-cartography-signage-midnight-transit-diagram` (style C), `vernacular-ephemera-boarding-pass-and-gate-board` (style D); declined and kept as raises: `rw-manual-acetate-tab-board`, `pop-culture-shelf-doujin-event-catalog`, `digital-design-canon-warm-consumer-app-surface`, `signals-instruments-split-flap-concourse`. |
| [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) | MIT | Palettes `cool-white-slate` (Frost Teal), `cool-grey-cobalt` (Cobalt Lab), `stone-blueprint` (Stone Blueprint), `white-link-blue` (Sheet & Biro), `blue-black-cornflower` (Midnight Enamel accent), `green-black-bone` (Green-black Bone); motion timings and curves; copy rules; spacing and radius scales. |
| [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | MIT | Analytics Dashboard palette (Analytics Navy), dashboard neutrals (Graphite Slate), chart choices per data type, UX rules for toasts, tooltips, drawers and forms, pre-delivery checklist. |

## Style worlds (inspiration only, no assets copied)

- A. Outlook: NOAA Storm Prediction Center convective outlooks (U.S. government work).
- B. Bulletin: CDC Morbidity and Mortality Weekly Report and its summary box (U.S. government work).
- C. Transit: the schematic metro map tradition (Harry Beck, 1933) and round route bullets.
- D. Gate: airline boarding passes and airport departure boards.
- E. Console: the common SaaS analytics dashboard layout.

## Code libraries (vendored in `vendor/`, licenses beside them)

| Library | Version | License |
|---|---|---|
| [Apache ECharts](https://github.com/apache/echarts) | 6.1.0 | Apache-2.0 |
| [Lucide](https://github.com/lucide-icons/lucide) | 1.86.0 | ISC |
| [Floating UI](https://github.com/floating-ui/floating-ui) | 1.8.0 | MIT |
| [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator) | 2.0.4 | MIT |

## Fonts (Google Fonts, SIL Open Font License 1.1)

Public Sans, Source Serif 4, Source Sans 3, Source Code Pro, Fira Sans, Fira Code, Barlow, Barlow Condensed,
JetBrains Mono, IBM Plex Sans, IBM Plex Mono. Loaded from fonts.googleapis.com; offline, the lab falls back to
system fonts.

## Data

- [AI Incident Database](https://incidentdatabase.ai), snapshot `backup-20261123100712`: incident titles,
  descriptions, dates, entities and report links.
- [MIT AI Risk Repository](https://airisk.mit.edu) causal and domain taxonomy, CC BY 4.0.
- [MIT AI Risk Mitigation Repository](https://airisk.mit.edu/ai-risk-mitigations), Saeri, Zhao, Slattery et al.,
  CC BY 4.0.
- Every number and text in `data/demo-data.js` comes from the running Risk Radar API
  (`tools/build-demo-data.mjs`); nothing is invented.
