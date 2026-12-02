// Chat logic without React: stored session (sessionStorage, zod-checked), thinking phases, citation linking, starter questions.
import { z } from "zod";
import { UUID_RE } from "../../app/params";
import { readValue, removeValue, writeValue } from "../../lib/storage";

/** Max characters per question (matches the API's MAX_QUESTION_CHARS). */
export const MAX_CHARS = 2000;

const STORE_KEY = "chat";
const StoredSchema = z.object({
  // UUIDs only: the id goes into API paths, so ".." or "/" must never get through.
  sessionId: z.string().regex(UUID_RE),
  assessmentId: z.string().regex(UUID_RE).nullable(),
});
export type StoredChat = z.infer<typeof StoredSchema>;

/** The chat session of this tab (`rr:v1:chat` in sessionStorage). */
export const chatStore = {
  read: (): StoredChat | null => readValue(STORE_KEY, StoredSchema.nullable(), null, "session"),
  write: (v: StoredChat): boolean => writeValue(STORE_KEY, StoredSchema, v, "session"),
  clear: (): void => removeValue(STORE_KEY, "session"),
};

export type Phase = "plan" | "search" | "write";

/** Thinking phase hint for the elapsed wait (ms); the API gives no progress, so this follows typical timing. */
export function phaseFor(elapsedMs: number): Phase {
  if (elapsedMs < 1500) return "plan";
  if (elapsedMs < 5000) return "search";
  return "write";
}

/** Incident ids from the API's `citations` (numbers or numeric strings). */
export function citationIds(raw: readonly unknown[]): number[] {
  const out: number[] = [];
  for (const c of raw) {
    const n = typeof c === "number" ? c : typeof c === "string" && /^\d+$/.test(c) ? Number(c) : NaN;
    if (Number.isInteger(n) && n > 0 && !out.includes(n)) out.push(n);
  }
  return out;
}

/** Link scheme the markdown renderer turns into citation chips. */
export const CITE_SCHEME = "cite:";

/**
 * Turn bare mentions of cited incident ids ("1281", "#1281", "incident 1281") into `[#1281](cite:1281)` links.
 * Skips code spans, existing links, and numbers that are part of a larger number or word.
 */
export function linkCitations(markdown: string, ids: readonly number[]): string {
  if (ids.length === 0) return markdown;
  const alt = ids.map(String).join("|");
  const re = new RegExp(`(?<![\\w.,/-])#?(${alt})(?![\\w]|[.,]\\d)`, "g");
  // Split out code spans and markdown links so they stay untouched.
  return markdown
    .split(/(`[^`]*`|\[[^\]]*\]\([^)]*\))/g)
    .map((part, i) => (i % 2 === 1 ? part : part.replace(re, (_m, id: string) => `[#${id}](${CITE_SCHEME}${id})`)))
    .join("");
}

/** Incident id from a `cite:` href, else null. */
export function citeId(href: string | undefined): number | null {
  if (!href?.startsWith(CITE_SCHEME)) return null;
  const n = Number(href.slice(CITE_SCHEME.length));
  return Number.isInteger(n) && n > 0 ? n : null;
}

/** Page context the starter questions can use. */
export interface StarterContext {
  hasCheck: boolean;
  incidentId?: number;
  company?: string;
}

/** Starter keys (text keys in `chat.starter.*`) with variables, best fit first; always 3. */
export function starters(ctx: StarterContext): { key: string; vars?: Record<string, string | number> }[] {
  if (ctx.hasCheck) return [{ key: "chat.starter.checkTop" }, { key: "chat.starter.checkFix" }, { key: "chat.starter.checkPast" }];
  if (ctx.incidentId) return [{ key: "chat.starter.incident", vars: { id: ctx.incidentId } }, { key: "chat.starter.incidentLike", vars: { id: ctx.incidentId } }, { key: "chat.starter.medical" }];
  if (ctx.company) return [{ key: "chat.starter.company", vars: { name: ctx.company } }, { key: "chat.starter.trend" }, { key: "chat.starter.medical" }];
  return [{ key: "chat.starter.medical" }, { key: "chat.starter.trend" }, { key: "chat.starter.hiring" }];
}
