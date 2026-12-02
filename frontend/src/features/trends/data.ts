// Trends data helpers: URL filter parsing/writing and pure transforms of the analytics rows for the charts.
import { z } from "zod";
import { DOMAINS, type SeriesIndex } from "../../design/tokens";
import { domainIndex } from "../../lib/risk";

/** Default first year (earlier years hold only a handful of incidents). */
export const DEFAULT_FROM = 2012;
const YEAR_MIN = 1900;
const YEAR_MAX = 2100;

/** Company role shown in the top organizations chart. */
export type Role = "developer" | "deployer";

/** Filters kept in the URL: `from`, `to` (null = latest year), `risk` (comma list 1-7), `model`, `role`. */
export interface TrendFilters {
  from: number;
  to: number | null;
  risks: SeriesIndex[];
  model: boolean;
  role: Role;
}

/** Parse an integer year within sane bounds, or null. */
function year(value: string | null): number | null {
  if (!value || !/^\d{4}$/.test(value)) return null;
  const n = Number(value);
  return n >= YEAR_MIN && n <= YEAR_MAX ? n : null;
}

/** Read filters from URL params; invalid values fall back to defaults and a reversed range is swapped. */
export function parseFilters(sp: URLSearchParams): TrendFilters {
  let from = year(sp.get("from")) ?? DEFAULT_FROM;
  let to = year(sp.get("to"));
  if (to != null && to < from) [from, to] = [to, from];
  const risks = [...new Set((sp.get("risk") ?? "").split(",").map(Number))]
    .filter((d): d is SeriesIndex => DOMAINS.includes(d as SeriesIndex))
    .sort((a, b) => a - b);
  return { from, to, risks, model: sp.get("model") === "1", role: sp.get("role") === "deployer" ? "deployer" : "developer" };
}

/** Write filters as URL params, leaving out defaults (short, shareable links). */
export function writeFilters(f: TrendFilters): URLSearchParams {
  const sp = new URLSearchParams();
  if (f.from !== DEFAULT_FROM) sp.set("from", String(f.from));
  if (f.to != null) sp.set("to", String(f.to));
  if (f.risks.length) sp.set("risk", f.risks.join(","));
  if (f.model) sp.set("model", "1");
  if (f.role !== "developer") sp.set("role", f.role);
  return sp;
}

/** Number of filters that differ from the defaults (role is a view choice, not a filter). */
export function activeFilterCount(f: TrendFilters): number {
  return Number(f.from !== DEFAULT_FROM) + Number(f.to != null) + Number(f.risks.length > 0) + Number(f.model);
}

const TrendRowSchema = z.object({ period: z.coerce.string(), risk_domain: z.string(), label_source: z.string(), count: z.number() });
const CoverageRowSchema = z.object({ year: z.number(), total: z.number(), human_labeled: z.number(), model_labeled: z.number(), unlabeled: z.number() });
const TopRowSchema = z.object({ organization_slug: z.string(), display_name: z.string(), incidents: z.number() });

/** One trend row from /analytics/trend. */
export type TrendRow = z.infer<typeof TrendRowSchema>;
/** One coverage row from /analytics/label-coverage. */
export type CoverageRow = z.infer<typeof CoverageRowSchema>;
/** One row from /analytics/top-organizations. */
export type TopRow = z.infer<typeof TopRowSchema>;

/** Keep the rows that match `schema` (the generic analytics envelope types rows as records). */
const pick = <T>(schema: z.ZodType<T>, rows: unknown[] | undefined): T[] =>
  (rows ?? []).flatMap((r) => {
    const p = schema.safeParse(r);
    return p.success ? [p.data] : [];
  });

export const trendRows = (rows: unknown[] | undefined) => pick(TrendRowSchema, rows);
export const coverageRows = (rows: unknown[] | undefined) => pick(CoverageRowSchema, rows);
export const topRows = (rows: unknown[] | undefined) => pick(TopRowSchema, rows);

/** Last year that has data (or null when there are no rows). */
export function lastYear(rows: TrendRow[]): number | null {
  let max: number | null = null;
  for (const r of rows) {
    const y = Number(r.period);
    if (Number.isFinite(y) && (max == null || y > max)) max = y;
  }
  return max;
}

/** First year that has data (or null). */
export function firstYear(rows: TrendRow[]): number | null {
  let min: number | null = null;
  for (const r of rows) {
    const y = Number(r.period);
    if (Number.isFinite(y) && (min == null || y < min)) min = y;
  }
  return min;
}

/** Year × domain counts after filtering; index 0 of each domain array is "no label". */
export interface YearMatrix {
  years: number[];
  /** human[d][k]: people-labeled incidents of domain d (1-7) in years[k]; human[0] is unlabeled. */
  human: number[][];
  /** model[d][k]: model-labeled incidents (all zero unless the model filter is on). */
  model: number[][];
  totals: number[];
  total: number;
}

/** Build the filtered year × domain matrix: years in range, selected risk types (none = all + unlabeled), model labels on/off. */
export function yearMatrix(rows: TrendRow[], f: TrendFilters, latest: number): YearMatrix {
  const to = f.to ?? latest;
  const years: number[] = [];
  for (let y = f.from; y <= to; y++) years.push(y);
  const blank = () => years.map(() => 0);
  const human = Array.from({ length: 8 }, blank);
  const model = Array.from({ length: 8 }, blank);
  for (const r of rows) {
    const k = Number(r.period) - f.from;
    if (k < 0 || k >= years.length) continue;
    const d = domainIndex(r.risk_domain);
    if (f.risks.length && !f.risks.includes(d as SeriesIndex)) continue;
    if (r.label_source === "model") {
      if (f.model && d) model[d][k] += r.count;
    } else if (r.label_source === "human" && d) human[d][k] += r.count;
    else if (!d) human[0][k] += r.count;
  }
  const totals = years.map((_, k) => human.reduce((s, a) => s + a[k], 0) + model.reduce((s, a) => s + a[k], 0));
  return { years, human, model, totals, total: totals.reduce((s, n) => s + n, 0) };
}

/** Incidents per domain (1-7) over the whole range, people + model labels, largest first; zero domains dropped. */
export function byDomain(m: YearMatrix): { d: SeriesIndex; human: number; model: number; count: number }[] {
  const sum = (a: number[]) => a.reduce((s, n) => s + n, 0);
  return DOMAINS.map((d) => ({ d, human: sum(m.human[d]), model: sum(m.model[d]) }))
    .map((r) => ({ ...r, count: r.human + r.model }))
    .filter((r) => r.count > 0)
    .sort((a, b) => b.count - a.count);
}

/** Coverage rows inside the year range. */
export function coverageInRange(rows: CoverageRow[], f: TrendFilters, latest: number): CoverageRow[] {
  const to = f.to ?? latest;
  return rows.filter((r) => r.year >= f.from && r.year <= to).sort((a, b) => a.year - b.year);
}

/** Year of `partial_period_end` when the last period is incomplete (null when complete or missing). */
export function partialYear(end: string | null | undefined): number | null {
  const y = end ? Number(end.slice(0, 4)) : NaN;
  return Number.isFinite(y) ? y : null;
}
