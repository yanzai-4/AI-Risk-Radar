# presentation

The 15-minute class presentation for AI Risk Radar, built as code. Output: `AI-Risk-Radar.pptx`
(15 slides plus 6 backup slides for Q&A, 16:9). Every slide has speaker notes with the presenter and
the timing. The text is written for a general audience in plain American English.

## Story

| Section | Slides | Time |
|---|---|---|
| Problem | 1 title, 2 AI incidents are rising, 3 our solution | 0:00-2:00 |
| Design | 4 architecture, 5 three retrieval methods (SQL, RAG, GraphRAG), 6 class diagram, 7 design decisions, 8 data pipeline | 2:00-6:15 |
| Code | 9 object-oriented design, 10 data processing with pandas, 11 testing and code quality | 6:15-8:50 |
| Demo | 12 visualizations (six charts), 13 live demo | 8:50-14:00 |
| Next | 14 limitations and next steps, 15 questions | 14:00-15:00, then Q&A |

Backup slides B1 to B6 follow the questions slide: risk score calculation, semantic search, the
risk-type model, the chat agent, data sources and storage, deployment. The notes of slide 15 map
likely questions to these slides.

## Files

| File | Purpose |
|---|---|
| `build_deck.py` | One function per slide, with its speaker notes; builds `AI-Risk-Radar.pptx` with python-pptx |
| `deck_kit.py` | Drawing helpers: text, boxes, arrows, pictures, code blocks with syntax colors, small tables, the color tokens |
| `assets/` | Backgrounds (`bg-*.png`), the logo, the QR code of the live site, three icons, and screenshots of the live site (`demo-*.jpg`, `chart-*.jpg`, `input.jpg`, `trend-stage.jpg`) |
| `requirements.txt` | Pinned build dependencies (python-pptx, Pillow, lxml) |
| `render.ps1` | QA only: PowerPoint renders the deck to `render/slide-NN.png` (Windows, needs PowerPoint) |
| `ruff.toml` | Extends the root lint config; speaker-note lines in `build_deck.py` may exceed the line length |

## Build

```powershell
cd presentation
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe build_deck.py          # writes AI-Risk-Radar.pptx
powershell -File render.ps1                     # optional visual QA, writes render/
powershell -File render.ps1 -Slides "5,9"       # only some slides
```

For a faithful local render, put the Host Grotesk and JetBrains Mono TTF files (both are Google
Fonts) in `.fonts/`; `render.ps1` loads them for the session. `.venv/`, `.fonts/` and `render/` are
git-ignored.

## Invariants

- The build fails if an asset is missing, if a code line is wider than its block, or if the slide
  count differs from `TOTAL` and `BACKUPS`.
- Fonts are the app's own and both are Google Fonts: Host Grotesk (text) and JetBrains Mono
  (numbers, ids, code). Google Slides renders them without substitution.
- Every text box has a fixed font size and no auto-fit, so an importer cannot rescale text.
- Code blocks are one group with one fixed-position text box per line, so a wider fallback font
  cannot push lines out of the block.
- Images are PNG or JPEG only; diagrams are native shapes and stay editable.
- Every number on a slide comes from the code, the ingest log or `PROGRESS.md`. When the data or the
  tests change, update the numbers in `build_deck.py` and rebuild.
- The first generator (pptxgenjs, `build-assets.mjs` and `build-deck.js`) was removed in favor of
  this one. The backgrounds, logo, QR code and icons in `assets/` were rendered by it and are now
  static files; it is still available in git history at commit `91ae783`.

Last updated: v0.3.34 (deck 6)
