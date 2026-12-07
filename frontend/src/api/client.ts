// HTTP client for the Risk Radar API: timeouts per call class, GET retry with backoff, typed errors, request ids.
import type { z } from "zod";
import { ErrorEnvelopeSchema } from "./schemas";
import { deferred } from "../lib/idle";

/** Base URL of the API origin (no trailing slash), from VITE_API_BASE_URL. */
export const API_BASE_URL: string = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
/** Path prefix of every endpoint. */
export const API_PREFIX = "/api/v1";

/** Timeout classes: quick reads, heavy analytics, assessment/chat LLM calls. */
export const TIMEOUTS = { fast: 10_000, slow: 30_000, llm: 90_000 } as const;
export type CallClass = keyof typeof TIMEOUTS;

/** Typed API failure. `status` 0 means the server was unreachable; `code` "timeout" means it took too long. */
export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly requestId: string | null;
  readonly details: unknown;
  /** Parsed response body of a failed request (e.g. /ready 503 with per-check status), or null. */
  readonly body: unknown;

  /** Build an error from its parts. */
  constructor(init: { code: string; message: string; status: number; requestId?: string | null; details?: unknown; body?: unknown }) {
    super(init.message);
    this.name = "ApiError";
    this.code = init.code;
    this.status = init.status;
    this.requestId = init.requestId ?? null;
    this.details = init.details;
    this.body = init.body ?? null;
  }

  /** True for failures worth retrying (network, timeout, 5xx). */
  get transient(): boolean {
    return this.status === 0 || this.status >= 500;
  }
}

/** Generate a request id for X-Request-ID (uuid v4). */
export function newRequestId(): string {
  return crypto.randomUUID();
}

/** Best human-readable message in a non-envelope error body (message, detail, error, or status word). */
export function serverMessage(body: unknown): string | null {
  if (typeof body === "string" && body.trim()) return body.trim().slice(0, 300);
  if (!body || typeof body !== "object") return null;
  const b = body as Record<string, unknown>;
  for (const k of ["message", "detail", "error"]) {
    const v = b[k];
    if (typeof v === "string" && v) return v;
  }
  if (typeof b.status === "string" && b.status) return `The server reports: ${b.status}.`;
  return null;
}

/** Plain message when the body says nothing. */
function fallbackMessage(status: number): string {
  if (status === 503) return "The data service is restarting. Try again soon.";
  if (status >= 500) return "Something broke on the server. Try again in a minute.";
  if (status === 404) return "That item doesn't exist.";
  if (status === 429) return "Too many requests. Wait a moment and try again.";
  return "The request didn't work. Try again.";
}

/** Turn a non-2xx response body into an ApiError (error envelope, FastAPI `detail`, or plain status). */
export function parseError(status: number, body: unknown, headerRequestId: string | null): ApiError {
  const env = ErrorEnvelopeSchema.safeParse(body);
  if (env.success) {
    const e = env.data.error;
    return new ApiError({
      code: e.code,
      message: e.message,
      status,
      requestId: e.request_id ?? headerRequestId,
      details: e.details,
      body,
    });
  }
  const detail = (body as { detail?: unknown } | null)?.detail;
  return new ApiError({
    code: status === 422 ? "validation_error" : `http_${status}`,
    message: serverMessage(body) ?? fallbackMessage(status),
    status,
    requestId: headerRequestId,
    details: detail ?? body,
    body,
  });
}

/** Options for one API call. */
export interface RequestOptions<T> {
  method?: "GET" | "POST" | "DELETE";
  /** Query parameters; undefined/null/"" values are dropped, the rest URL-encoded. */
  /** Query parameters; undefined/null/""/[] values are dropped, arrays repeat the parameter, the rest URL-encoded. */
  query?: Record<string, string | number | boolean | readonly string[] | null | undefined>;
  body?: unknown;
  /** zod schema the response must match; responses that do not match raise ApiError("invalid_response"). */
  schema?: z.ZodType<T>;
  callClass?: CallClass;
  /** External abort (TanStack Query passes one). */
  signal?: AbortSignal;
  /** Extra attempts for GET on transient failures (default 2). */
  retries?: number;
  /** Fetch priority hint (e.g. "high" for the health check). */
  priority?: RequestPriority;
  /** Return the raw text instead of JSON (Markdown report). */
  text?: boolean;
}

/** Build the full URL for `path` with encoded query parameters (array values repeat the parameter). */
export function buildUrl(path: string, query?: RequestOptions<unknown>["query"]): string {
  const url = new URL(API_BASE_URL + API_PREFIX + path);
  for (const [k, v] of Object.entries(query ?? {})) {
    if (Array.isArray(v)) {
      for (const item of v) if (item !== "") url.searchParams.append(k, item);
    } else if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
  }
  return url.toString();
}

/** Backoff before retry `attempt` (1-based): 400 ms, 1200 ms, ... with jitter. */
export function backoffMs(attempt: number): number {
  return 400 * 3 ** (attempt - 1) + Math.floor(Math.random() * 150);
}

/** Wait `ms`, rejecting early when `signal` aborts. */
function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  const { promise, resolve, reject } = deferred<void>();
  const id = setTimeout(resolve, ms);
  signal?.addEventListener(
    "abort",
    () => {
      clearTimeout(id);
      reject(signal.reason);
    },
    { once: true },
  );
  return promise;
}

/** One attempt: fetch with a timeout, parse JSON, map failures to ApiError. */
async function attempt<T>(path: string, o: RequestOptions<T>): Promise<T> {
  const requestId = newRequestId();
  const timeout = AbortSignal.timeout(TIMEOUTS[o.callClass ?? "fast"]);
  const signal = o.signal ? AbortSignal.any([o.signal, timeout]) : timeout;
  let res: Response;
  try {
    res = await fetch(buildUrl(path, o.query), {
      method: o.method ?? "GET",
      headers: {
        Accept: o.text ? "text/markdown, text/plain" : "application/json",
        "X-Request-ID": requestId,
        ...(o.body !== undefined ? { "Content-Type": "application/json" } : {}),
      },
      body: o.body !== undefined ? JSON.stringify(o.body) : undefined,
      signal,
      credentials: "omit",
      priority: o.priority,
      referrerPolicy: "no-referrer",
    });
  } catch (exc) {
    if (o.signal?.aborted) throw exc;
    const timedOut = timeout.aborted;
    throw new ApiError({
      code: timedOut ? "timeout" : "network",
      message: timedOut ? "The server took too long to answer." : "Can't reach the server.",
      status: 0,
      requestId,
    });
  }
  const headerId = res.headers.get("X-Request-ID") ?? requestId;
  if (!res.ok) {
    const raw = await res.text().catch(() => "");
    let body: unknown = raw || null;
    try {
      body = JSON.parse(raw);
    } catch {
      /* plain-text error body */
    }
    throw parseError(res.status, body, headerId);
  }
  if (res.status === 204) return undefined as T;
  if (o.text) return (await res.text()) as T;
  const json: unknown = await res.json().catch(() => {
    throw new ApiError({ code: "invalid_response", message: "The server sent an unreadable answer.", status: res.status, requestId: headerId });
  });
  if (!o.schema) return json as T;
  const parsed = o.schema.safeParse(json);
  if (!parsed.success) {
    if (import.meta.env.DEV) console.warn("API response failed validation", path, parsed.error.issues);
    throw new ApiError({
      code: "invalid_response",
      message: "The server sent an unexpected answer.",
      status: res.status,
      requestId: headerId,
      details: parsed.error.issues,
    });
  }
  return parsed.data;
}

/** Call the API; GET requests retry transient failures with backoff, other methods never retry. */
export async function apiRequest<T>(path: string, options: RequestOptions<T> = {}): Promise<T> {
  const method = options.method ?? "GET";
  const retries = method === "GET" ? (options.retries ?? 2) : 0;
  for (let n = 0; ; n++) {
    try {
      return await attempt(path, options);
    } catch (exc) {
      if (!(exc instanceof ApiError) || !exc.transient || n >= retries) throw exc;
      await sleep(backoffMs(n + 1), options.signal);
    }
  }
}
