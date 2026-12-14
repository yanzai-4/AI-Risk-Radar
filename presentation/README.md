# presentation

The 15-minute class presentation for AI Risk Radar, built as code. Output: `AI-Risk-Radar.pptx`
(24 slides, 16:9, speaker notes on every slide with timing and presenter). Text is written for a
general audience: every technical term comes with a one-line plain meaning.

## Story

Problem (slides 2-4) → architecture: five layers, the four features, helpers and databases (5-7) →
how a risk check works (8) → OOP design: sockets, each interface, `container.py`, the chat
assistant (9-12) → data, design rules, deployment (13-15) → code walkthrough: OOP, pandas cleaning,
pandas statistics, model, tests (16-20) → live demo (21-22) → limitations and next steps (23) → Q&A
(24). The section rail at the top of each slide mirrors the app's process rail.

## Files

| File | Purpose |
|---|---|
| `build-assets.mjs` | Renders backgrounds (the real t-SNE incident galaxy from `assets/incident-map.json`, the contour stage, the light dot grid), lucide icons, the QR code and the logo into `assets/build/` |
| `build-deck.js` | Builds `AI-Risk-Radar.pptx` with pptxgenjs: slide chrome, diagrams from native shapes, code cards with syntax colors, screenshots |
| `assets/screens/` | Screenshots of the live site (1600 × 900 at 2×, JPEG) |
| `assets/incident-map.json` | `GET /api/v1/analytics/incident-map` from production, used for the galaxy background |
| `render.py` | QA only: LibreOffice → PDF → per-slide PNGs in `render/` (needs LibreOffice and PyMuPDF) |

## Build

```powershell
cd presentation
npm ci
npm run build                 # assets, then AI-Risk-Radar.pptx
py -3 render.py               # optional visual QA
```

## Invariants (Google Slides compatibility)

- Fonts are the app's own and both are Google Fonts: Host Grotesk (text) and JetBrains Mono
  (numbers, ids, code). Google Slides renders them without substitution.
- Images are PNG or JPEG only; no SVG, WebP, gradients or native chart objects (Slides turns
  charts into pictures). Diagrams and bar charts are native shapes, so they stay editable.
- Vertical text is a rotated text box, not a text direction (Slides ignores text direction).
- The package has no ZIP folder entries (`stripFolderEntries`); cloud importers reject them.
- Colors come from the Frost Teal tokens in `frontend/src/design/colors.css`; the dark stage and
  the seven risk-domain series match the app.

Last updated: v0.3.30 (deck 2)
