// Pure helpers for the Assess and Results pages: input checks, link hubs, changed rows, file names, clipboard.
import type { AssessmentResult, IncidentMap, IncidentSummary, RelatedIncidents } from "../../api/schemas";
import { UUID_RE } from "../../app/params";
import { placeCheck } from "../../fx/galaxyData";
import { domainIndex, rankedRisks } from "../../lib/risk";

/** Longest description the API accepts. */
export const MAX_DESCRIPTION = 4000;

/** Why a description can't be sent yet ("empty" | "long"), or null when it is fine. */
export function descriptionProblem(text: string): "empty" | "long" | null {
  if (!text.trim()) return "empty";
  if (text.length > MAX_DESCRIPTION) return "long";
  return null;
}

/** Newest incidents first by incident date (undated last), capped at `n`. */
export function newestIncidents<T extends Pick<IncidentSummary, "incident_id" | "incident_date">>(items: T[], n = 20): T[] {
  return [...items]
    .sort((a, b) => (b.incident_date ?? "").localeCompare(a.incident_date ?? "") || b.incident_id - a.incident_id)
    .slice(0, n);
}

/** One shared company or kind of harm linking the closest matches with their graph neighbours. */
export interface LinkHub {
  key: string;
  type: string;
  value: string;
  ids: number[];
}

/** Related incidents per matched incident id, in the shape the graph effect reads. */
export type RelatedMap = Record<number, RelatedIncidents["items"]>;

/** Strongest shared links (most incidents first) between matched incidents and their related incidents. */
export function strongLinks(matchIds: number[], related: RelatedMap, n = 5): LinkHub[] {
  const hubs = new Map<string, { type: string; value: string; ids: Set<number> }>();
  for (const id of matchIds) {
    for (const r of related[id] ?? []) {
      for (const reason of r.reasons ?? []) {
        const at = reason.indexOf(":");
        if (at < 0) continue;
        const hub = hubs.get(reason) ?? { type: reason.slice(0, at), value: reason.slice(at + 1), ids: new Set<number>() };
        hub.ids.add(id).add(r.incident_id);
        hubs.set(reason, hub);
      }
    }
  }
  return [...hubs.entries()]
    .map(([key, h]) => ({ key, type: h.type, value: h.value, ids: [...h.ids] }))
    .sort((a, b) => b.ids.length - a.ids.length || a.key.localeCompare(b.key))
    .slice(0, n);
}

/** Readable name of a link hub: subdomain without its number, company slug in title case. */
export function hubName(h: Pick<LinkHub, "type" | "value">): string {
  if (h.type === "subdomain") return h.value.replace(/^[\d.]+\s*/, "");
  return h.value.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/** Graph node name the graph effect gives a hub ("s<subdomain>" or "o<org>"). */
export const hubNode = (h: Pick<LinkHub, "type" | "value">): string => (h.type === "subdomain" ? "s" : "o") + h.value;

/** Domain index of a hub (subdomains only; 0 for companies). */
export const hubDomain = (h: Pick<LinkHub, "type" | "value">): number => (h.type === "subdomain" ? domainIndex(h.value) : 0);

/** Domains whose shown score (whole percent) differs between two checks; empty without a previous check. */
export function changedDomains(prev: AssessmentResult | null | undefined, next: AssessmentResult): Set<number> {
  const out = new Set<number>();
  if (!prev) return out;
  const before = new Map(rankedRisks(prev).map((r) => [r.i, Math.round(r.score * 100)]));
  for (const r of rankedRisks(next)) {
    const p = before.get(r.i);
    if (p === undefined || p !== Math.round(r.score * 100)) out.add(r.i);
  }
  return out;
}

/** Report file name: risk-check-<first 8 chars of the id>.md. */
export const reportFilename = (id: string): string => `risk-check-${id.slice(0, 8)}.md`;

/** Save `text` as a download named `name`. */
export function downloadText(text: string, name: string, type = "text/markdown"): void {
  const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

/** Copy text with the Clipboard API, falling back to a hidden textarea + execCommand; true on success. */
export async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    /* fall through to the legacy path */
  }
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.setAttribute("readonly", "");
  ta.style.position = "fixed";
  ta.style.opacity = "0";
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  ta.remove();
  return ok;
}

/**
 * Add `assessment` to the galaxy map's check list (in place, so a mounted galaxy can switch to it with
 * update({check})) and return its index, or null when none of its matches are on the map.
 */
export function placeOnMap(map: IncidentMap, assessment: AssessmentResult): number | null {
  map.checks ??= [];
  const known = map.checks.findIndex((c) => c.id === assessment.assessment_id);
  if (known >= 0) return known;
  const placed = placeCheck(map, assessment).checks?.[0];
  if (!placed) return null;
  map.checks.push(placed);
  return map.checks.length - 1;
}

/** Id of the check a new one was edited from (router state set by Edit description), if valid. */
export function prevIdFrom(state: unknown): string | null {
  return state && typeof state === "object" && "prevId" in state && typeof state.prevId === "string" && UUID_RE.test(state.prevId) ? state.prevId : null;
}
