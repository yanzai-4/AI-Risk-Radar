# Security measures (risk-radar-web)

Last updated: web 0.1.0

- **No accounts, no secrets.** The app has no login and stores no tokens or keys. It sets no cookies; API calls use
  `credentials: "omit"` and `referrerPolicy: "no-referrer"`.
- **Content-Security-Policy** (injected as a `<meta>` at build by `vite.config.ts`): `default-src 'self'`;
  `script-src 'self'`; `connect-src 'self' <API origin>`; `style-src 'self' 'unsafe-inline' https://fonts.googleapis.com`
  (inline styles are needed for React style props, sonner and the effects; no inline scripts);
  `font-src 'self' https://fonts.gstatic.com`; `img-src 'self' data:`; `object-src 'none'`; `base-uri 'none'`;
  `form-action 'self'`. `frame-ancestors` must be sent as a header by the static host (meta tags cannot set it).
  Dev mode skips the meta so Vite's HMR preamble works.
- **No HTML injection in React.** No `dangerouslySetInnerHTML` (oxlint `react/no-danger` is an error), no `eval`
  (`no-eval`, `no-implied-eval`). Markdown must go through `react-markdown` with raw HTML skipped and links passed
  through `safeHref`.
  Exception: the ported canvas effects in `src/fx/*.js` build small overlay labels and tooltips from template
  strings. Every dynamic value in those strings goes through `esc()` from `src/lib/risk.ts`; nothing from the API
  is inserted unescaped. React code never does this.
- **Safe links.** `ExternalLink`/`safeHref` allow only absolute `http:`/`https:` URLs and always add
  `target="_blank" rel="noopener noreferrer"`. In-app return paths (`/offline?from=`) go through `safeReturnPath`
  (same-origin paths only, no `//host`).
- **Validated input from the URL.** Route params are checked in the route loader (positive ints, slug regex, UUID);
  anything else is a 404 before any API call. Query values are URL-encoded by `buildUrl`; path segments with
  `encodeURIComponent`.
- **Validated API responses.** Every response is parsed with zod (`src/api/schemas.ts`); unexpected shapes become
  `ApiError("invalid_response")` instead of reaching the UI.
- **Storage.** `localStorage` keeps only the recent-check list (id, headline, date; max 20) under versioned
  `rr:v1:*` keys, validated with zod on every read, size-capped, wrapped in try/catch for quota and private mode,
  with a clear-all action. `sessionStorage` keeps only the chat session id.
- **Timeouts and retries.** Every request has an AbortController timeout per call class; only idempotent GETs
  retry (network/5xx, with backoff). Each request carries a fresh `X-Request-ID` shown in error toasts for support.
- **Dependencies.** Run `npm audit --omit=dev` before each release.
