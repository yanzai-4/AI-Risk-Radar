// Status helpers: map /ready check strings (and request failures) to ok / degraded / down / unknown per part.
import { ApiError } from "../../api/client";

/** Parts reported by GET /ready, in display order. */
export const PARTS = ["mysql", "qdrant", "neo4j", "llm"] as const;
export type Part = (typeof PARTS)[number];

/** Display state of one part. */
export type PartState = "ok" | "degraded" | "down" | "unknown";

/** One part's state plus the raw error code, if any. */
export interface PartCheck {
  state: PartState;
  code?: string;
}

/** Map one check string: "ok" → ok, "disabled" → degraded (offline mode), "error: <code>" → down. */
export function checkState(value: string | undefined): PartCheck {
  if (value == null) return { state: "unknown" };
  if (value === "ok") return { state: "ok" };
  if (value === "disabled") return { state: "degraded" };
  const code = /^error:\s*(.+)$/.exec(value)?.[1];
  return { state: "down", code: code ?? value };
}

/**
 * State of every part from the latest /ready result. A 503 carries the per-part checks in its body (MySQL down
 * makes the API not ready); any other failure means the API itself can't be reached.
 */
export function readChecks(checks: Record<string, string> | undefined, error: unknown): Record<Part, PartCheck> {
  const out = {} as Record<Part, PartCheck>;
  const failed = error instanceof ApiError && error.status === 503 ? (error.body as { checks?: unknown } | null)?.checks : undefined;
  const bodyChecks = failed && typeof failed === "object" ? (failed as Record<string, string>) : undefined;
  for (const p of PARTS) out[p] = error ? (bodyChecks ? checkState(bodyChecks[p]) : { state: "unknown" }) : checkState(checks?.[p]);
  if (error instanceof ApiError && error.status === 503 && !bodyChecks) out.mysql = { state: "down", code: error.code };
  return out;
}

/** Worst state across parts (unknown counts as down when the API itself failed). */
export function overall(parts: Record<Part, PartCheck>, apiDown: boolean): "ok" | "degraded" | "down" | "api" {
  if (apiDown) return "api";
  const states = PARTS.map((p) => parts[p].state);
  if (states.includes("down")) return "down";
  if (states.includes("degraded") || states.includes("unknown")) return "degraded";
  return "ok";
}
