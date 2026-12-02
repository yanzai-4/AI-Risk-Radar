# risk-radar-web

The AI Risk Radar web app: React 19 + Vite 8 + TypeScript (strict). Deployed separately from the API; it talks to
`VITE_API_BASE_URL` over CORS. No login, no cookies, no secrets in the browser.

Last updated: web 1.0.0

## Scripts

| Command | What it does |
|---|---|
| `npm run dev` | Dev server on http://127.0.0.1:5173 |
| `npm run build` | Type-check, then production build into `dist/` (CSP meta injected) |
| `npm run preview` | Serve `dist/` on http://127.0.0.1:4173 |
| `npm run typecheck` | `tsc -b` (app + config) |
| `npm run lint` | oxlint over `src/` |
| `npm run test` | Vitest unit tests (jsdom) |
| `npm run gen:schemas` | Regenerate `src/api/schemas.generated.ts` from the OpenAPI snapshot |

## Env

| Variable | Default | Meaning |
|---|---|---|
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000` | API origin (no `/api/v1`). Also added to the CSP `connect-src`. Production (Amplify, `amplify.yml`): `https://api.riskradar.ryan-yan.site`. |

Copy `.env.example` to `.env.local` to override. The web version comes from `package.json` (`__APP_VERSION__`).
Versioning: patch for small steps, minor for big ones; delivery is `1.0.0`.

## Structure

```
src/
  main.tsx            providers + router + splash + toaster
  app/                platform: router, Shell, rail, health monitor, toasts, chat host, search palette, error pages
  api/                client.ts (fetch, timeouts, retry, ApiError), schemas.ts (zod), queries.ts (TanStack hooks)
  components/         shared UI (barrel: components/index.ts)
  design/             colors/type/motion/components/fx CSS libraries, atlas.css (direction), app.css, tokens.ts
  fx/                 effects (galaxy, radar, flow, reasoning, stream, graph, field, ticker) + useEffectFx
  i18n/               en-US.ts text library, t()/useT()
  lib/                risk.ts (domain/level helpers), storage.ts (localStorage), echarts.ts (tree-shaken build)
  pages/<area>/       one lazy page module per route (default export)
  features/<area>/    page-specific pieces; features/chat/ChatPanel.tsx is the chat drawer slot
```

## Routes

`/` Assess · `/checks/:id` Results (uuid) · `/trends` · `/companies` · `/companies/:slug` (slug) ·
`/library/incidents` · `/library/incidents/:id` (int) · `/library/fixes` · `/model` · `/status` · `/offline` · `*` 404.
Redirects: `/assess` → `/`, `/library` → `/library/incidents`. Invalid params throw a 404 in the route loader,
so pages can trust `useParams()` (`parsePositiveInt` from `app/params.ts` to read ints).

## Rules for page agents

- Add files only under `src/pages/<area>/` and `src/features/<area>/`. Replace the placeholder page file with the
  same path and a default export. Need something shared changed? Ask the foundation owner.
- Words: only through `t("key", vars)` from `src/i18n`. Add keys to `en-US.ts` (short, plain American English).
  Check for hard-coded text with `?locale=en-XA` in dev.
- Colors only through `--c-*` roles, type through `.ts-*` / `--t-*`, timings through `--m-*` / `--e-*`
  (JS: `design/tokens.ts`). `--c-critical` is for High risk, errors and destructive actions only, always with icon
  and words. Prefix new page CSS classes with the area name and keep them in a CSS file next to the page.
- Data only through hooks in `api/queries.ts` (add new hooks there via the owner). Every response is zod-validated.
  Errors are `ApiError {code, message, status, requestId}`; show them with `notifyError(err, retry)` from
  `app/toast`. Slow things get `ProgressBar`/`PhasedProgress` with text; lists, tables and charts get `EmptyState`
  with a next-step action.
- Assessment: `useCreateAssessment()` returns the mutation plus `progress` (0..1) and `phase` (rail stage). Drive
  the shell rail with `useRailControl({active, playing, onJump})` from `app/rail`.
- Chat: `useChat().open({assessmentId?, prompt?})` from `app/chat`.
- Recent checks: `useRecentChecks()` from `lib/storage` (`add`, `clear`); never store anything else without a
  zod schema and a `rr:v1:` key.
- Effects: `<Stage fx="radar" opts={...} label=... />` or `useEffectFx(name, ref, opts, deps)`;
  `<GalaxyStage assessment={a} />` loads the incident map (empty state if unavailable). Effects respect reduced
  motion and add their own pause button.
- Charts: `<Chart option={...} label=... loading error onRetry empty emptyAction />` (SVG renderer, token theme,
  inits when scrolled into view). Register extra ECharts types in `lib/echarts.ts`.
- Links out: `<ExternalLink href>` (http/https only). Markdown: `react-markdown` with `skipHtml` and the same
  `safeHref` check for links. Never use `dangerouslySetInnerHTML`.

## Shared API (most used)

- `components`: `Button`, `IconButton`, `Chip`, `Segmented`, `Tabs`, `Badge`, `LevelBadge`, `Meter`, `SplitMeter`,
  `Cite`, `Kbd`, `Tooltip`, `Popover`, `Dialog`, `Drawer`, `EmptyState`, `Note`, `Skeleton`, `ProgressBar`,
  `PhasedProgress`, `Stage`, `GalaxyStage`, `Kpi`, `DataTable`, `Chart`, `ExternalLink`, `Page`, `Mark`.
- `lib/risk`: `domainIndex`, `level`, `rankedRisks`, `similar`, `mitigations`, `num`, `pct`, `date`.
- `app/toast`: `notify(tone, title, {body, requestId, onRetry, action})`, `notifyError(err, retry)`.
- `app/health`: `useHealthStatus()` (`status`, `apiVersion`, `browserOnline`).
- `api/queries`: `useReady({refetchInterval})`; `useRelatedMany(ids)`; `fetchers.assessment(id)`;
  `useCreateAssessment().cancel()` aborts the request; `useSendChatMessage` takes `{...body, signal}`;
  `useEntityNames(slugs)` returns `name(slug)` ("xAI"; one `/organizations/names` batch per tick, per-slug fallback,
  then `slugToName`).
- `GalaxyStage caption`; `Popover className` (popovers sit above the chat drawer); chat restores focus on close.
- API status: badge/banner flip to offline only after 2 consecutive failed `/health` polls (`isApiDown`).
- `ApiError`: `code`, `message`, `status`, `requestId`, `details`, `body` (parsed error body, e.g. /ready 503 checks).
- `Chart onReady={(inst) => ...}`: live ECharts instance (null on dispose) for `dispatchAction` cross-hover.
- Effects: galaxy `highlightIds: number[]` (lights those incidents, dims the rest; `autopilot` tours them when no
  check is set; also `instance.setHighlight(ids)`). stream `fromYear` (fewer years on phones).

## Platform behavior

- First load: splash with a real progress bar (fonts, `/health`, `/stats/overview`), hides when all settle (max 8 s).
- Health monitor: polls `/health` every 30 s (5 s while failing). Two failures in a row → banner + `/offline?from=`;
  recovery → "Back online" toast and return to `from`. Browser offline → banner.
- Corner badge: `Web x.y.z · API a.b.c`; tooltip shows the data snapshot date.
- Toasts: top-right; success/info/caution auto-hide, critical stays with request id and Try again.

See `SECURITY.md` for the security measures.
