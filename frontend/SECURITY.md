# Security measures (risk-radar-web)

Last updated: web 0.2.1 (security review and red-team pass, 2026-12-02)

## Threat model

Public, read-mostly app with no accounts or secrets. Untrusted input: the user's own text (descriptions, chat
questions), URL params, browser storage, and API data that is authored by third parties (incident titles, LLM
answers). Main risks: HTML/script injection through those values, open redirects, crafted storage values steering
API paths, and costly repeat LLM calls. Out of scope: backend auth, rate limiting, and data integrity (backend owns
them).

## Measures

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
- **Host headers (required in production).** Meta CSP cannot set these; the static host must send
  `Content-Security-Policy: frame-ancestors 'none'` (or `X-Frame-Options: DENY`) against clickjacking,
  `Strict-Transport-Security: max-age=31536000; includeSubDomains`, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: no-referrer`, and ideally the same CSP as a header. Production: `amplify.yml` (repo root) sends
  all of these on AWS Amplify, plus long-lived caching for `/assets/**` and `no-cache` for `index.html`; its CSP
  header pins `connect-src` to `https://api.riskradar.ryan-yan.site`, so change it together with `VITE_API_BASE_URL`.

## Findings (2026-12-02 review)

| Id | Severity | Finding | Status |
| --- | --- | --- | --- |
| SEC-1 | Medium | Related-incidents chart tooltip (`IncidentPage`) rendered incident titles as raw HTML (ECharts tooltips are HTML). | Fixed: `esc()`; test |
| SEC-2 | Medium | Open redirect: `/offline?from=%2F%09%2Fevil.com` (decodes to `/<tab>/evil.com`) passed `safeReturnPath`; the browser drops the tab and goes to `//evil.com`. | Fixed: resolve with `URL`, require same origin; test |
| SEC-3 | Low | Chat session id from sessionStorage only length-checked; `..` reached API paths (`/chat/sessions/../messages`). | Fixed: UUID-only schema; test |
| SEC-4 | Low | Rapid repeat clicks on Check risks started several LLM assessment requests before `isPending` re-rendered. | Fixed: synchronous in-flight guard; test |
| SEC-5 | Info | Clickjacking/HSTS cannot be set by meta. | Documented: host headers above |
| SEC-6 | Info | `npm audit` (full and `--omit=dev`): 0 vulnerabilities. Bundle has no secrets or `.env` values. | OK |
