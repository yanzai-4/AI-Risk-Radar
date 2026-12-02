# AI Risk Radar security rules

- Frontend (`frontend/`): no `dangerouslySetInnerHTML`, `eval`, `new Function` or `document.write`. HTML strings are
  allowed only in `src/fx/*.js` and ECharts tooltip/label formatters, and every dynamic value in them must go through
  `esc()` from `src/lib/risk.ts`.
- Markdown (chat answers) renders only via `react-markdown` with `skipHtml`, links through `safeHref`/`ExternalLink`,
  images dropped.
- In-app redirects (`?from=`) go through `safeReturnPath`; external links through `safeHref` (http/https only).
- Values from URL, localStorage or sessionStorage that end up in API paths must be validated to a strict format
  (positive int, slug, UUID) and encoded with `encodeURIComponent`.
- Never put secrets in `VITE_*` env vars; they ship in the bundle.
- Backend: request text fields must have max lengths; LLM-calling endpoints must stay idempotent-safe against repeat
  submits.
