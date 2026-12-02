# AI Risk Radar style lab

A local page for choosing the M6 frontend style. It shows the same real content (from the running API) in five
style directions and eight palettes, page by page. Nothing here is the product; it only settles the look.

Open `index.html` in Chrome or Edge (works from `file://`), or serve the folder:
`py -3 -m http.server 5180 -d design/style-lab`. Use the dark bar on top to switch page, style, palette, toast
position, text (English or pseudo-locale) and motion. Keys: `[` `]` change style, `,` `.` change palette.

## Files

| Path | Role |
|---|---|
| `lib/colors.css` | Color library: palettes as `[data-palette]` blocks of roles (`--c-*`). The one reserved warning color is `--c-critical`. |
| `lib/type.css` | Text style library: fixed size scale (`--t-*`), families per direction, `.ts-*` text styles. |
| `lib/motion.css` | Motion library: duration and curve tokens (`--m-*`, `--e-*`), named `.mo-*` animations, reduced-motion rules. |
| `lib/components.css` | Component library: buttons, chips, inputs, tabs, tables, levels, meters, citations, notes, toasts, drawer, dialog. |
| `lib/strings.en-US.js` | Text library: every visible word, read through `t("key", vars)`. |
| `lib/core.js` | `LabCore`: `t`, formatters, domain helpers and the component builders (`ui.*`). |
| `lib/charts.js` | `LabCharts`: ECharts builders (`perYear`, `byRisk`, `topOrgs`, `coverage`, `spark`) themed from the tokens. |
| `lib/mark.js` | `LabMark.svg()`: the product mark (seven ring segments around one dot), also the favicon. |
| `lab.js` | Lab engine: state in the URL hash, lab bar, rendering, toasts, tooltips, chat drawer, incident dialog, System page. |
| `directions/<id>.js/.css` | One style direction each: shell and page compositions plus its signature move. |
| `data/demo-data.js` | Real data from the API, written by `tools/build-demo-data.mjs`. |
| `vendor/` | ECharts, Lucide, Floating UI, qrcode-generator (licenses next to them). |

## Direction contract

A direction file calls `LAB.registerDirection(def)`:

- `id`, `name`, `palette` (default palette id), `info` (shown in the lab's About dialog: `kind`, `thesis`, `world`,
  `layout`, `density`, `type`, `signature`, `kept[]`, `risk`, `source`).
- `shell(ctx, pageHtml)` returns the whole app frame (navigation, top bar) with `pageHtml` inside `<main id="main">`.
- `pages.assess(ctx)`, `pages.results(ctx)`, `pages.trends(ctx)`, `pages.error(ctx)` return page HTML. The Assess
  page holds a `[data-working]` slot and a `[data-action="submit"]` button; `working(ctx)` fills the slot while a
  check runs, then the lab opens Results.
- Optional: `chatFrame(ctx, innerHtml)` wraps the shared chat panel; `mount(ctx, app)` runs after render (charts,
  marks, motion); `onAction(name, el, ctx, app)`, `onTab(id, ctx, app)`, `onSegment(name, value, ctx, app)`.

`ctx` carries `t`, `ui`, `icon`, `esc`, `num`, `pct`, `date`, `domainIndex`, `level`, `richText`, `data`,
`assessment`, `risks`, `similar`, `mitigations`, `recent`, `rerun`, `rerunRisks`, `page`, `palette`, `code`,
`pinned`, and `go`, `toast`, `openChat`, `openIncident`.

Wiring by attribute (handled by `lab.js`): `data-go="assess|results|trends|error"` navigates, `data-action="chat"`
opens the chat panel, `data-action="submit"` runs a check, `data-action="pin" data-id` pins, `data-toast="exported|
copied|saved|pinned|template|partial|network|tooLong"` fires a toast, `data-incident="37"` opens an incident,
`data-tip` shows a tooltip. Any other `data-action` reaches the direction's `onAction`.

## Rules every direction follows

- Colors only through `--c-*` roles; type only through `.ts-*` / `--t-*` / `--f-*`; timings only through `--m-*`
  and `--e-*`; words only through `t()`. Add a token or key instead of hard-coding.
- Words only one style needs are added at the top of its file with
  `Object.assign(window.STRINGS["en-US"], { "<id>.key": "..." })`; the chosen style's keys move into the text library.
- Shells (header bands, board header rows) use `--c-shell`, `--c-shell-text`, `--c-shell-muted`; small status text
  on soft tints uses `--c-critical-text`, `--c-caution-text`, `--c-success-text` (AA contrast).
- `--c-critical` marks high risk, errors and destructive actions only, always with an icon and words.
- The style lends type, palette, density and one signature move; navigation and controls stay standard web ones.
- No eyebrow labels above headings, no gradient text, no glass or blur, no side-stripe borders, no nested cards, no
  emoji, no violet, no monospace as decoration, no "Learn more" or "Explore", no page-load choreography.
- One authored reveal per view; everything else answers a user action. Reduced motion keeps only short fades.

## Animated effects (`lib/fx/`)

Every animation that carries data lives in `lib/fx/<name>.js` and registers with `LabFx.register(name, { mount(el,
opts, kit) })`. Directions call `ctx.fx.mount(name, el, opts)` inside `mount()`; the lab calls `LabFx.disposeAll()`
before each render. `mount` returns an instance with optional `update(opts)`, `pause()`, `resume()`, `destroy()`.

- `kit.color("--c-stage-series-1", alpha)` resolves any token (including `color-mix`) to `rgba()`; `kit.rgb01()` gives
  shader floats; `kit.canvas({ webgl })` makes a HiDPI canvas filling the element; `kit.loop(draw)` runs frames only
  while visible and allowed (reduced motion draws one still frame); `kit.pauseButton(loop)` adds the standard pause
  control to any continuously moving stage; `kit.rng(seed)` is deterministic.
- Effects draw on a dark stage (`.fx-stage`, tokens `--c-stage*`, `--c-glow`, `--c-stage-series-1..7`,
  `--c-stage-critical`) on every palette. `--c-stage-critical` is the reserved red: high risk only.
- Data is real: `window.DEMO_DATA` (API output) and `window.INCIDENT_MAP` (t-SNE of the 1,832 incident embeddings in
  Qdrant; checks are placed at the similarity-weighted mean of their matches, an approximation the UI must label).
