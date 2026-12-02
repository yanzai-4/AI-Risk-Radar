// Pure helpers for the explore pages (companies, library): domain labels, URL filters, timeline shaping, reasons.
import type { Analytics } from "../../api/schemas";
import { domainIndex } from "../../lib/risk";

/** API risk domain labels (as stored by the backend) by MIT domain number 1-7. */
export const DOMAIN_LABELS: Record<number, string> = {
  1: "1. Discrimination and Toxicity",
  2: "2. Privacy & Security",
  3: "3. Misinformation",
  4: "4. Malicious Actors & Misuse",
  5: "5. Human-Computer Interaction",
  6: "6. Socioeconomic & Environmental Harms",
  7: "7. AI system safety, failures, and limitations",
};

/** Mitigation actors accepted by GET /mitigations?actor=. */
export const ACTORS = ["Developer", "Deployer"] as const;

/** Earliest incident year offered in the filters. */
export const FIRST_YEAR = 1983;

/** Parse a "1".."7" domain param; 0 when absent or invalid. */
export function parseDomain(raw: string | null): number {
  return raw && /^[1-7]$/.test(raw) ? Number(raw) : 0;
}

/** Parse a 4-digit year param inside [FIRST_YEAR, maxYear]; undefined otherwise. */
export function parseYear(raw: string | null, maxYear: number): number | undefined {
  if (!raw || !/^\d{4}$/.test(raw)) return undefined;
  const y = Number(raw);
  return y >= FIRST_YEAR && y <= maxYear ? y : undefined;
}

/** Trim and cap a free-text query param (API limit-safe). */
export function cleanQuery(raw: string | null, max = 200): string {
  return (raw ?? "").trim().slice(0, max);
}

/** Organization slug to a readable name when no display name is known ("openai-users" → "Openai users"). */
export function slugName(slug: string): string {
  const s = slug.replace(/-/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/** Organization role in an incident. */
export type Role = "developer" | "deployer" | "harmed";

/** Rows of one top-organizations board. */
export interface TopRow {
  slug: string;
  name: string;
  incidents: number;
}

/** Read GET /analytics/top-organizations rows defensively (unknown shapes dropped). */
export function topRows(data: Analytics | undefined): TopRow[] {
  if (!data) return [];
  const out: TopRow[] = [];
  for (const r of data.rows) {
    const slug = r.organization_slug;
    const n = r.incidents;
    if (typeof slug !== "string" || typeof n !== "number") continue;
    out.push({ slug, name: typeof r.display_name === "string" ? r.display_name : slugName(slug), incidents: n });
  }
  return out;
}

/** Year x domain counts of an organization timeline, for one role or all roles. */
export interface Timeline {
  years: number[];
  /** counts[d][k]: incidents of domain d (0 = unlabeled, 1-7) in years[k]. */
  counts: number[][];
  /** Incidents per domain (0..7) over all years. */
  totals: number[];
  /** Distinct incidents (each counted once even with several roles). */
  incidents: number;
  /** Incident ids in this selection. */
  ids: Set<number>;
}

/** Shape GET /analytics/organizations/{slug}/timeline rows (one per incident and role) into stacked counts. */
export function shapeTimeline(data: Analytics | undefined, role: Role | "all"): Timeline {
  const seen = new Map<number, { year: number | null; d: number }>();
  for (const r of data?.rows ?? []) {
    const id = r.incident_id;
    if (typeof id !== "number") continue;
    if (role !== "all" && r.role !== role) continue;
    if (seen.has(id)) continue;
    const year = typeof r.year === "number" ? r.year : null;
    seen.set(id, { year, d: domainIndex(typeof r.risk_domain === "string" ? r.risk_domain : null) });
  }
  const yearSet = new Set<number>();
  for (const v of seen.values()) if (v.year != null) yearSet.add(v.year);
  const years = [...yearSet].sort((a, b) => a - b);
  const pos = new Map(years.map((y, k) => [y, k]));
  const counts = Array.from({ length: 8 }, () => years.map(() => 0));
  const totals = Array.from({ length: 8 }, () => 0);
  for (const v of seen.values()) {
    totals[v.d] += 1;
    const k = v.year == null ? undefined : pos.get(v.year);
    if (k != null) counts[v.d][k] += 1;
  }
  return { years, counts, totals, incidents: seen.size, ids: new Set(seen.keys()) };
}

/** A graph link reason in plain words: key and value for the text library. */
export interface Reason {
  kind: "deployer" | "developer" | "harmed" | "subdomain" | "domain" | "other";
  value: string;
}

/** Split an API reason such as "deployer:amazon" or "subdomain:1.1. Unfair ..." into kind and value. */
export function parseReason(raw: string): Reason {
  const k = raw.indexOf(":");
  const head = k > 0 ? raw.slice(0, k) : "";
  const value = k > 0 ? raw.slice(k + 1) : raw;
  const kinds: Reason["kind"][] = ["deployer", "developer", "harmed", "subdomain", "domain"];
  const kind = (kinds as string[]).includes(head) ? (head as Reason["kind"]) : "other";
  return { kind, value: kind === "deployer" || kind === "developer" || kind === "harmed" ? slugName(value) : value };
}
