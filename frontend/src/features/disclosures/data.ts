// /labs/disclosures helpers: case filters <-> URL params <-> API query, and pure shaping for the charts.
import type { DisclosureQuery } from "../../api/queries";
import type { DisclosureRef, DisclosureStats } from "../../api/schemas";
import type { SafetyCardEntry } from "../../data/labsSchemas";
import { domainIndex } from "../../lib/risk";
import { DOMAIN_LABELS } from "../explore/model";
import { isVendor, VENDORS, type Vendor } from "../labs/vendors";

/** Disclosure kinds (same keys as the API). */
export const KINDS = ["threat_case", "self_incident", "notice"] as const;
/** One disclosure kind. */
export type Kind = (typeof KINDS)[number];

/** Case table filters kept in the URL: `vendor` (comma list), `kind`, `risk` (1-7), `q`. */
export interface DisclosureFilters {
  vendors: Vendor[];
  kind: Kind | null;
  domain: number;
  query: string;
}

const MAX_QUERY = 200;

/** Read filters from URL params; unknown values are dropped, vendors kept in display order without duplicates. */
export function parseDisclosureFilters(sp: URLSearchParams): DisclosureFilters {
  const asked = new Set((sp.get("vendor") ?? "").split(","));
  const kind = sp.get("kind");
  const domain = Number(sp.get("risk"));
  return {
    vendors: VENDORS.filter((v) => asked.has(v)),
    kind: (KINDS as readonly string[]).includes(kind ?? "") ? (kind as Kind) : null,
    domain: Number.isInteger(domain) && domain >= 1 && domain <= 7 ? domain : 0,
    query: (sp.get("q") ?? "").trim().slice(0, MAX_QUERY),
  };
}

/** Write filters as URL params, leaving out defaults. */
export function writeDisclosureFilters(f: DisclosureFilters): URLSearchParams {
  const sp = new URLSearchParams();
  if (f.vendors.length) sp.set("vendor", f.vendors.join(","));
  if (f.kind) sp.set("kind", f.kind);
  if (f.domain) sp.set("risk", String(f.domain));
  if (f.query) sp.set("q", f.query);
  return sp;
}

/** API query for GET /disclosures (domain number -> full MIT label). */
export function toDisclosureQuery(f: DisclosureFilters, limit: number): DisclosureQuery {
  return {
    vendor: f.vendors,
    kind: f.kind ? [f.kind] : [],
    risk_domain: f.domain ? [DOMAIN_LABELS[f.domain]] : [],
    query: f.query || undefined,
    limit,
  };
}

/** Timeline points of the five vendors' disclosures, oldest first. */
export function timelinePoints(items: DisclosureRef[]) {
  return items
    .filter((d): d is DisclosureRef & { vendor: Vendor } => isVendor(d.vendor))
    .map((d) => ({ vendor: d.vendor, kind: d.kind, date: d.published_date, title: d.title, id: d.disclosure_id, domain: domainIndex(d.mit_risk_domain) }))
    .sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id));
}

/** The seven MIT risk domain labels in order (heatmap columns). */
export const domainKeys = (): string[] => [1, 2, 3, 4, 5, 6, 7].map((d) => DOMAIN_LABELS[d]);

/** The `n` vendor categories with the most cases across vendors. */
export function topCategoryKeys(counts: DisclosureStats["by_category"], n: number): string[] {
  const total = new Map<string, number>();
  for (const c of counts) total.set(c.key, (total.get(c.key) ?? 0) + c.count);
  return [...total.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, n).map(([k]) => k);
}

/** Heatmap cells [keyIndex, vendorIndex, count] for the given column keys; other keys are skipped. */
export function heatCells(counts: DisclosureStats["by_domain"], keys: string[]) {
  const vendors = [...VENDORS];
  const cells: [number, number, number][] = [];
  for (const c of counts) {
    const x = keys.indexOf(c.key);
    const y = vendors.indexOf(c.vendor as Vendor);
    if (x >= 0 && y >= 0 && c.count > 0) cells.push([x, y, c.count]);
  }
  return { vendors, keys, cells, max: Math.max(0, ...cells.map((c) => c[2])) };
}

/** Median days from incident to publication (null without data). */
export function medianLag(lags: DisclosureStats["lags"]): number | null {
  if (!lags.length) return null;
  const xs = lags.map((l) => l.lag_days).sort((a, b) => a - b);
  const mid = Math.floor(xs.length / 2);
  return xs.length % 2 ? xs[mid] : (xs[mid - 1] + xs[mid]) / 2;
}

/** Safety documents in vendor order, newest first within a vendor. */
export function latestCards(cards: SafetyCardEntry[]): SafetyCardEntry[] {
  return [...cards].sort((a, b) => VENDORS.indexOf(a.vendor) - VENDORS.indexOf(b.vendor) || b.published_date.localeCompare(a.published_date));
}

/** Value at quantile q (0..1) of ascending numbers, linear interpolation between ranks. */
function quantile(sorted: number[], q: number): number {
  const pos = (sorted.length - 1) * q;
  const lo = Math.floor(pos);
  return sorted[lo] + (sorted[Math.min(lo + 1, sorted.length - 1)] - sorted[lo]) * (pos - lo);
}

/** 25th-75th percentile band of the disclosure lags in days (null without data). */
export function lagBand(lags: DisclosureStats["lags"]): [number, number] | null {
  if (!lags.length) return null;
  const xs = lags.map((l) => l.lag_days).sort((a, b) => a - b);
  return [quantile(xs, 0.25), quantile(xs, 0.75)];
}

/** Bubble diameter in px for a count, area proportional to the count: 6 + 26 * sqrt(count / max); 0 draws nothing. */
export function bubbleSize(count: number, max: number): number {
  if (count <= 0 || max <= 0) return 0;
  return 6 + 26 * Math.sqrt(Math.min(count, max) / max);
}

/** Calendar months covered by two ISO dates (either order), both ends included. */
export function monthSpan(a: string, b: string): number {
  const m = (d: string) => Number(d.slice(0, 4)) * 12 + Number(d.slice(5, 7));
  return Math.abs(m(a) - m(b)) + 1;
}
