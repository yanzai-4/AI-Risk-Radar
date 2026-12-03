// Browser storage: versioned `rr:v1:*` keys, zod-validated reads, size caps, quota/private-mode safe.
// Never store secrets. localStorage: prefs + recent checks; sessionStorage: chat session id. No cookies.
import { useCallback, useSyncExternalStore } from "react";
import { z } from "zod";

/** Key prefix of every value the app stores. */
export const STORAGE_PREFIX = "rr:v1:";
/** Largest serialized value accepted (bytes of UTF-16 text, roughly). */
export const MAX_VALUE_CHARS = 32_000;
/** Most recent checks kept. */
export const MAX_RECENT = 20;

/** One remembered check: id, headline and date only. */
export const RecentCheckSchema = z.object({
  id: z.string().uuid(),
  headline: z.string().max(300),
  createdAt: z.string().max(40),
});
export type RecentCheck = z.infer<typeof RecentCheckSchema>;
const RecentListSchema = z.array(RecentCheckSchema).max(MAX_RECENT);

/** Storage area: "local" (persistent) or "session" (this tab). */
export type Area = "local" | "session";

/** Return the Storage object or null when unavailable (private mode, disabled, SSR). */
function area(kind: Area): Storage | null {
  try {
    return kind === "local" ? window.localStorage : window.sessionStorage;
  } catch {
    return null;
  }
}

const listeners = new Set<() => void>();
/** Notify subscribers (same tab) that stored values changed. */
function emit(): void {
  for (const fn of listeners) fn();
}

/** Read and validate `key`; invalid, oversized or unreadable values are removed and `fallback` returned. */
export function readValue<T>(key: string, schema: z.ZodType<T>, fallback: T, kind: Area = "local"): T {
  const store = area(kind);
  if (!store) return fallback;
  try {
    const raw = store.getItem(STORAGE_PREFIX + key);
    if (raw == null) return fallback;
    if (raw.length > MAX_VALUE_CHARS) throw new Error("oversized");
    const parsed = schema.safeParse(JSON.parse(raw));
    if (parsed.success) return parsed.data;
    throw new Error("invalid");
  } catch {
    try {
      store.removeItem(STORAGE_PREFIX + key);
    } catch {
      /* storage unavailable: nothing to clean */
    }
    return fallback;
  }
}

/** Validate and write `value`; returns false when it is invalid, too large, or storage refuses (quota). */
export function writeValue<T>(key: string, schema: z.ZodType<T>, value: T, kind: Area = "local"): boolean {
  const store = area(kind);
  const parsed = schema.safeParse(value);
  if (!store || !parsed.success) return false;
  const raw = JSON.stringify(parsed.data);
  if (raw.length > MAX_VALUE_CHARS) return false;
  try {
    store.setItem(STORAGE_PREFIX + key, raw);
    emit();
    return true;
  } catch {
    return false;
  }
}

/** Remove one key. */
export function removeValue(key: string, kind: Area = "local"): void {
  try {
    area(kind)?.removeItem(STORAGE_PREFIX + key);
    emit();
  } catch {
    /* storage unavailable */
  }
}

/** Remove every `rr:*` key from both areas (the "clear" button). */
export function clearAll(): void {
  for (const kind of ["local", "session"] as const) {
    const store = area(kind);
    if (!store) continue;
    try {
      const keys: string[] = [];
      for (let i = 0; i < store.length; i++) {
        const k = store.key(i);
        if (k?.startsWith("rr:")) keys.push(k);
      }
      for (const k of keys) store.removeItem(k);
    } catch {
      /* storage unavailable */
    }
  }
  emit();
}

const RECENT_KEY = "recent-checks";

/** Recent checks, newest first (validated). */
export function readRecentChecks(): RecentCheck[] {
  return readValue(RECENT_KEY, RecentListSchema, []);
}

/** Add or move a check to the top of the recent list (deduplicated by id, capped at MAX_RECENT). */
export function addRecentCheck(check: RecentCheck): boolean {
  const next = [check, ...readRecentChecks().filter((c) => c.id !== check.id)].slice(0, MAX_RECENT);
  return writeValue(RECENT_KEY, RecentListSchema, next);
}

/** Chat session id for this tab (sessionStorage). */
export const chatSession = {
  read: (): string | null => readValue("chat-session", z.string().max(100).nullable(), null, "session"),
  write: (id: string | null): boolean => writeValue("chat-session", z.string().max(100).nullable(), id, "session"),
};

const LAST_KEY = "lastCheck";
const LastSchema = z.string().uuid().nullable();

/** Remember the check last viewed or created in this tab (sessionStorage). */
export function setLastCheck(id: string): boolean {
  if (readValue(LAST_KEY, LastSchema, null, "session") === id) return true;
  const ok = writeValue(LAST_KEY, LastSchema, id, "session");
  emit();
  return ok;
}

/** Where "Assess" leads: the last check this session, else the newest recent check, else the question page. */
export function lastCheckPath(): string {
  const id = readValue(LAST_KEY, LastSchema, null, "session") ?? readRecentChecks()[0]?.id;
  return id ? `/checks/${id}` : "/";
}

/** React hook: the current lastCheckPath(), updating when either store changes. */
export function useLastCheckPath(): string {
  return useSyncExternalStore(subscribe, lastCheckPath, () => "/");
}

/** Subscribe to same-tab changes and cross-tab `storage` events. */
function subscribe(fn: () => void): () => void {
  listeners.add(fn);
  const onStorage = (e: StorageEvent) => {
    if (!e.key || e.key.startsWith(STORAGE_PREFIX)) fn();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(fn);
    window.removeEventListener("storage", onStorage);
  };
}

let recentCache: { raw: string | null; value: RecentCheck[] } = { raw: null, value: [] };
/** Stable snapshot of the recent list (same array until the stored text changes). */
function recentSnapshot(): RecentCheck[] {
  let raw: string | null = null;
  try {
    raw = area("local")?.getItem(STORAGE_PREFIX + RECENT_KEY) ?? null;
  } catch {
    raw = null;
  }
  if (raw !== recentCache.raw) recentCache = { raw, value: readRecentChecks() };
  return recentCache.value;
}

/** React hook: recent checks plus add/clear actions; updates across components and tabs. */
export function useRecentChecks() {
  const items = useSyncExternalStore(subscribe, recentSnapshot, () => []);
  const add = useCallback((c: RecentCheck) => addRecentCheck(c), []);
  const clear = useCallback(() => removeValue(RECENT_KEY), []);
  return { items, add, clear };
}
