# Style lab credits

Everything the style lab borrows, what for, and under which license. The lab's Credits dialog shows the same list.

## Design method

| Source | License | Used for |
|---|---|---|
| [pbakaus/impeccable](https://github.com/pbakaus/impeccable) | Apache-2.0 | `PRODUCT.md` template (init), Operate-mode rules, craft floor and bans, the detector used for contrast and layout checks. Round 1 used its concept roll (seed `seed:9f6e9feeeddf2070`). |
| [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) | MIT | Palettes `cool-white-slate`, `cool-grey-cobalt`, `stone-blueprint`, `white-link-blue`, `blue-black-cornflower`, `green-black-bone`; motion timings; copy rules; spacing and radius scales; contour and dot terrain technique ported into `lib/fx/field.js` (credited in the file). |
| [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | MIT | Analytics Dashboard palette, dashboard neutrals (Graphite Slate), chart choices per data type, UX rules for toasts, tooltips, drawers and forms. |

## Visual references (looked at for round 2, nothing copied)

| Reference | What it informed |
|---|---|
| [Apple Embedding Atlas](https://apple.github.io/embedding-atlas/), [TensorFlow Embedding Projector](https://projector.tensorflow.org/), [AIID Spatial View](https://incidentdatabase.ai/summaries/spatial/) | The risk star map of incident embeddings |
| [Kaspersky Cyberthreat Live Map](https://cybermap.kaspersky.com/) | Glowing links and particles that show data moving |
| [Cloudflare Radar](https://radar.cloudflare.com/) | Premium dark data shell (style B) |
| [MIT AI Risk Initiative](https://airisk.mit.edu/) | Animated contour hero (field effect) |
| [Linear](https://linear.app/), [Stripe](https://stripe.com/) | Light-page polish: type, spacing, elevation |

## Code libraries (vendored in `vendor/`, licenses beside them)

| Library | Version | License |
|---|---|---|
| [Apache ECharts](https://github.com/apache/echarts) | 6.1.0 | Apache-2.0 |
| [Lucide](https://github.com/lucide-icons/lucide) | 1.86.0 | ISC |
| [Floating UI](https://github.com/floating-ui/floating-ui) | 1.8.0 | MIT |
| [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator) | 2.0.4 | MIT |

## Fonts (Google Fonts, SIL Open Font License 1.1)

Host Grotesk, Manrope, Onest, JetBrains Mono, IBM Plex Mono. Loaded from fonts.googleapis.com; offline, the lab
falls back to system fonts.

## Data

- [AI Incident Database](https://incidentdatabase.ai), snapshot `backup-20261123100712`: incident titles,
  descriptions, dates, entities and report links.
- [MIT AI Risk Repository](https://airisk.mit.edu) causal and domain taxonomy, CC BY 4.0.
- [MIT AI Risk Mitigation Repository](https://airisk.mit.edu/ai-risk-mitigations), Saeri, Zhao, Slattery et al.,
  CC BY 4.0.
- `data/demo-data.js` comes from the running Risk Radar API (`tools/build-demo-data.mjs`); nothing is invented.
- `data/incident-map.js` is a t-SNE projection (perplexity 30, cosine, seed 7) of the 1,832 real incident embeddings
  (BAAI/bge-small-en-v1.5) read from Qdrant (`tools/build-incident-map.py`). A check cannot be projected by t-SNE, so
  it is placed at the similarity-weighted center of its matches; the UI says so.
