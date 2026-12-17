# M6 frontend: use cases, interaction, and design-library plan

Last updated: v0.1.6 (style-lab phase). Product facts live in `PRODUCT.md`. The visual style is picked in `design/style-lab/`; no React code until a style is chosen.

Note (v0.3.34): the style lab was a prototype and is no longer in the tree. Its last version is in git history at commit `9ac06da`; the chosen style lives in `frontend/src/design/` and its credits in `frontend/CREDITS.md`.

## 1. Use cases

| ID | Who | Goal | Shortest path (actions) | Success criteria |
|---|---|---|---|---|
| UC1 | PM or developer about to ship an AI feature | Paste a system description, see the main risks and what to do | Paste → click "Check risks" (2 steps) | Within about 9 s the first screen shows the top risk, its evidence (incident IDs), and the first mitigation |
| UC2 | Same | Take the result with them | On the results page click "Export report" or "Copy link" (1 step) | A Markdown report downloads; the link opens the same result on another computer |
| UC3 | Procurement or compliance reviewer | See what incidents a company has had | Ctrl K → type company name → Enter (3 steps) | Company incident timeline, risk breakdown, and incident list; every item opens the source article |
| UC4 | Everyone | Ask a specific follow-up question | Click "Ask" on any page, type the question (2 steps) | Every incident ID in the answer is clickable; "Ask about this" on the results page carries the current check along |
| UC5 | Instructor / TA, the public | See overall trends | Click "Trends" in the top bar (1 step) | 4+ interactive charts; hover shows values; data limitations written next to the charts |
| UC6 | Reviewers, developers | Browse the incident or mitigation library | "Library" → filter by risk type / year / implementer | Sortable, filterable list; details open in a side panel without leaving the list |
| UC7 | Instructor / TA | Judge whether the model is reliable | "Model" (1 step) | Metrics, per-category performance, and data limitations |
| UC8 | Everyone | Know what to do when something fails | — | Errors appear in a fixed toast area, say what went wrong and what to do next, and include the request ID |

## 2. Pages and routes

```mermaid
flowchart LR
  A["/ Assess"] -->|Check risks| R["/checks/:id Results"]
  R -->|incident| I["Incident detail (dialog or side panel)"]
  R -->|Ask about this| C["Chat side panel (opens from any page)"]
  R -->|Export / Copy link| T["Toast: Report exported / Link copied"]
  S["Ctrl K search"] --> O["/companies/:slug Company"]
  S --> I
  S --> A
  N["Top nav"] --> TR["/trends"]
  N --> L["/library Incidents / Mitigations"]
  N --> M["/model"]
  X["Any unknown URL"] --> E404["404 page"]
```

- The top-level nav has only 5 items: Assess (home), Trends, Companies, Library, Model. "Ask" and search work on every page.
- The results URL is the share link (`/checks/<assessment_id>`). "Recent checks" are stored in the browser (max 20, clearable); no login.
- Error pages: 404 (unknown URL), 500 (page crash, caught by a React ErrorBoundary), 503 (backend `/ready` unavailable), offline (top banner when the browser loses network; disappears on reconnect).

## 3. Interaction principles

- **Important things first**: the first screen of results holds only three things: a one-line verdict, the ranked risks, and their evidence IDs. Similar incidents and mitigations follow; the checklist is collapsed by default.
- **Less text**: use icons with hover tooltips instead of explanatory copy (how the score works, what a risk type means, whether a label is model-predicted). Collapse long content; show it on click or hover.
- **Feedback for every action**: buttons react within 90 ms; invisible actions like copy, export, and save get a toast; loads over 300 ms show skeletons; a check takes about 9 s and shows which step it is on.
- **Fixed toast area** (position switchable in the style lab; default top right):
  - Success: green, disappears after 4.5 s
  - Info: primary color, 4.5 s
  - Warning: amber, 6 s
  - Error: the reserved alert red, never auto-dismisses, includes the request ID and "Try again"
  - Form errors show the same message under the input as well as in a toast.
- **Reserved alert color**: red means only "high risk", "error", or "delete", and always comes with an icon and text. Charts, links, branding, and decoration never use red.
- **Keyboard**: Ctrl K opens search; Ctrl Enter submits the description; Esc closes dialogs and side panels; every interactive element has a clear focus ring.
- **Motion**:
  - At most one "reveal" animation per page (when results arrive); all other motion responds to user actions.
  - Durations come from the motion library: press 90 ms, hover 160 ms, side panel 240 ms, reorder 360 ms, reveal 600 ms.
  - When the OS has reduced motion on, keep only short fades.

## 4. Five design libraries (built in the style lab first, then moved into React as-is)

| Library | File in the style lab | Form in React | One-switch toggle |
|---|---|---|---|
| Colors | `lib/colors.css` | `src/design/tokens/colors.css` plus typed role names | `data-palette` attribute on the root element |
| Strings | `lib/strings.en-US.js` | react-i18next, `src/i18n/en-US.json`; an ESLint rule bans hard-coded text | Switch locale (the lab demos the pseudo-locale en-XA) |
| Text styles | `lib/type.css` (`.ts-*`) | Same CSS plus a `<Text variant>` component | Each style maps to a set of font variables |
| Components | `lib/components.css` + `ui.*` in `lib/core.js` | `src/components/ui/*`: Radix primitives, shadcn/ui pattern (code copied into the repo and owned by us) | Reads tokens only; no hard-coded values |
| Motion | `lib/motion.css` | Same tokens plus `src/design/motion.ts` (Motion presets, `useReducedMotion`) | Change `--m-*` / `--e-*` to apply globally |

## 5. Tech stack (prefer existing open-source libraries; don't reinvent)

| Need | Choice | License |
|---|---|---|
| Build | Vite + React + TypeScript | MIT |
| Routing | React Router v7 | MIT |
| Requests and caching | TanStack Query, with types generated from the backend OpenAPI by `openapi-typescript` | MIT |
| Base components (tooltip, dialog, side panel, tabs, dropdown) | Radix UI Primitives, organized the shadcn/ui way | MIT |
| Toasts | sonner | MIT |
| Search palette | cmdk | MIT |
| Charts | Apache ECharts + echarts-for-react | Apache-2.0 / MIT |
| Tables | TanStack Table + TanStack Virtual | MIT |
| Icons | lucide-react | ISC |
| Motion | Motion (`motion/react`); NumberFlow for rolling numbers | MIT |
| Markdown (summaries, chat) | react-markdown + remark-gfm | MIT |
| Testing | Vitest + Testing Library; Playwright for smoke tests | MIT / Apache-2.0 |

## 6. Backend changes needed (done together with the frontend once a style is chosen)

1. `GET /api/v1/stats/overview`: return counts of incidents, reports, human labels, mitigations, plus the snapshot date and model version. No endpoint returns totals today, so dashboard numbers have no source.
2. Company display name: today the slug is title-cased ("Openai"); use the original AIID entity name ("OpenAI") instead.
3. The backend supplies the risk `level`: the lab currently uses score ≥ 0.25 = High, ≥ 0.12 = Elevated. Thresholds belong in the backend so the report, LLM summary, and frontend stay consistent.
4. Chat sessions can carry an `assessment_id`, so "Ask about this" answers against the current check.
5. Incident library list: keyword, risk type, year, and company filters already work; it still needs a total count (for "N results" in pagination).
6. CORS: add the Vite dev origin to config.

## 7. Style lab

`design/style-lab/index.html` (round 2): all real data, 3 styles × 8 palettes (5 light, 3 dark). Pages are light and premium; animations live in a dark "stage" area. Switchable pages: Assess, Results, Trends, Chat, error pages, and System. You can also switch toast position, pseudo-locale, and reduced motion.

Every style uses the seven animation types (`lib/fx/`):

| Animation | What it shows | Data source |
|---|---|---|
| Risk galaxy | The AI doing semantic matching: your system flies in as a new point into a galaxy of 1,832 incidents, links to the 8 most similar, with light dots flowing along the lines | Real vectors from Qdrant, reduced to 2D with t-SNE |
| Risk radar | A scan across 7 risk types: longer sectors mean higher risk; as the beam sweeps, similar incidents light up as dots; high risk uses the reserved red | Check result |
| Data flow | Data flows from your system to risk types, then to mitigations; particle count and speed follow the score | Check result and recommended mitigations |
| AI reasoning | Plays the real steps during a check: tokenize → 384-dim vector → search 1,832 incidents → score 7 risks → type out the summary | Check result |
| Incident stream | Each incident is a dot that drops into its year's bar | Trend data |
| Knowledge graph | Network of similar incidents, related incidents, companies, and risk subtypes; draggable nodes, light dots flowing along links | Related incidents from Neo4j |
| Risk field | Flowing contour lines in the background; higher risk flows faster and warmer | Top risk score |
| Latest-incident ticker | Horizontally scrolling latest incidents | Latest incident list |

Three styles:

- **A Atlas**: galaxy-centered. The home page is a full-screen galaxy; on the results page your system "lands" in it.
- **B Radar**: radar-centered. Mimics the Cloudflare Radar data-product look (left nav, dark data area).
- **C Pipeline**: flow-centered. A pipeline rail stays visible at the top, from description to taking action; clicking a step jumps to that part of the results.

Credits are in the Credits dialog and `design/style-lab/CREDITS.md` (now `frontend/CREDITS.md`). The 5 static styles from round 1 were rejected; their code is in git history (v0.1.6).

**The user picked A Atlas (v0.1.8)**; B and C are dropped (code in git history). Three things were merged in from B and C:
- Ripple contour background: laid under the galaxy; higher risk flows faster and warmer.
- Pipeline rail: on every page; lights up step by step with the AI reasoning during a check; on the results page it is clickable to jump to a section, and the current section lights up as you scroll.
- Large knowledge graph: "How the incidents connect", with the strongest links listed beside it.

Also new: linked highlighting. Pointing at any risk type or incident highlights it in the galaxy, radar, graph, and lists together. The camera stays continuous from the check in progress to the results page, with no re-zoom.
