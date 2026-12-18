// Route parameter guards: invalid params become a 404 before any page code or API call runs.
// Also the navigation options every in-page URL filter uses.

/** Options for a filter that lives in the URL: no new history step, and the page keeps its scroll position. */
export const FILTER_NAV = { replace: true, preventScrollReset: true } as const;

/** Slug format used by the API for organizations (lowercase words joined by single hyphens). */
export const SLUG_RE = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
/** RFC 4122 UUID (any version), as used for assessment ids. */
export const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Parse a positive integer id ("37"); null for anything else ("037", "1e3", "-1", "3.0", too large). */
export function parsePositiveInt(raw: string | undefined): number | null {
  if (!raw || !/^[1-9]\d{0,8}$/.test(raw)) return null;
  return Number(raw);
}

/** True for a valid organization slug of at most 128 characters. */
export function isSlug(raw: string | undefined): raw is string {
  return !!raw && raw.length <= 128 && SLUG_RE.test(raw);
}

/** True for a UUID string. */
export function isUuid(raw: string | undefined): raw is string {
  return !!raw && UUID_RE.test(raw);
}

/** Param kinds a route can require. */
export type ParamKind = "int" | "slug" | "uuid";

/** Validate one param by kind. */
export function isValidParam(kind: ParamKind, raw: string | undefined): boolean {
  if (kind === "int") return parsePositiveInt(raw) != null;
  if (kind === "slug") return isSlug(raw);
  return isUuid(raw);
}

/** Sanitize an in-app return path (from `?from=`): must be a same-origin path, never "//host" or a URL. */
export function safeReturnPath(raw: string | null | undefined): string {
  if (!raw || !raw.startsWith("/")) return "/";
  // Resolve like the browser does (it drops tabs/newlines and reads "\" as "/"), then require the same origin.
  const base = "http://app.invalid";
  let u: URL;
  try {
    u = new URL(raw, base);
  } catch {
    return "/";
  }
  if (u.origin !== base || u.pathname.startsWith("/offline")) return "/";
  return u.pathname + u.search + u.hash;
}
