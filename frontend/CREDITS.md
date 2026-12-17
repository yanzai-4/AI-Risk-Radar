# Frontend credits

What the web app borrows, what for, and under which license. The look was chosen in a prototype (the M6 style lab,
in git history at commit `9ac06da`) and ported here; this file carries over the credits that still apply.

## Design sources

| Source | License | Used for |
|---|---|---|
| [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) | MIT | The Frost Teal palette (`cool-white-slate`, `src/design/colors.css`); the contour and dot terrain technique adapted in `src/fx/field.js` (credited in the file); motion timings, copy rules, spacing and radius scales. |
| [pbakaus/impeccable](https://github.com/pbakaus/impeccable) | Apache-2.0 | The `PRODUCT.md` template and the design rules and checks used while building the style. |
| [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | MIT | Chart choices per data type; UX rules for toasts, tooltips, drawers and forms. |

## Visual references (looked at, nothing copied)

| Reference | What it informed |
|---|---|
| [Apple Embedding Atlas](https://apple.github.io/embedding-atlas/), [TensorFlow Embedding Projector](https://projector.tensorflow.org/), [AIID Spatial View](https://incidentdatabase.ai/summaries/spatial/) | The star map of incident embeddings |
| [Kaspersky Cyberthreat Live Map](https://cybermap.kaspersky.com/) | Glowing links and particles that show data moving |
| [MIT AI Risk Initiative](https://airisk.mit.edu/) | The animated contour background |
| [Linear](https://linear.app/), [Stripe](https://stripe.com/) | Light-page polish: type, spacing, elevation |

## Code libraries

Installed from npm; the full list with versions is in `package.json`, and each package ships its own license.
The main ones: React, Apache ECharts (Apache-2.0), Lucide (ISC), Radix UI (MIT), TanStack Query (MIT), Motion (MIT),
zod (MIT), qrcode-generator (MIT).

## Fonts

Host Grotesk and JetBrains Mono, from Google Fonts, SIL Open Font License 1.1. Offline, the app falls back to
system fonts.

## Data

Data sources and their licenses are listed in the root `README.md` and on the app's Sources page.
