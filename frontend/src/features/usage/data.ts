// Pure shaping of the static usage files for the /labs/usage charts and tables. Units: *_pct are 0-100, shares 0-1.
import type { UsageActivitiesFile, UsageAutomationFile, UsageGeographyFile, UsageOccupationsFile, UsageWorkShareFile } from "../../data/labsSchemas";
import { VENDORS, type Vendor } from "../labs/vendors";

type Activities = UsageActivitiesFile["data"];
type Series = Activities["series"][number];

/** Vendors that publish activity (O*NET IWA/GWA) shares; Google does not. */
export const ACTIVITY_VENDORS: readonly Vendor[] = ["openai", "microsoft", "anthropic"];

/** One activity group with each vendor's share (0-1) and rank (1 = most used). */
export interface ActivityRow {
  code: string;
  title: string;
  byVendor: Partial<Record<Vendor, { share: number; rank: number }>>;
  mean: number;
}

/** Activity comparison: vendors present, top rows, all rows, and the period behind each vendor. */
export interface ActivityView {
  vendors: Vendor[];
  rows: ActivityRow[];
  all: ActivityRow[];
  periods: Partial<Record<Vendor, { release: string; start: string; end: string; dataset: string }>>;
}

/** Dataset shown per vendor when it publishes several (Anthropic: consumer Claude.ai, not API traffic). */
const PREFERRED_DATASET: Partial<Record<Vendor, string>> = { anthropic: "claude_ai" };

/** Latest series per vendor (by period end, then release), restricted to the vendor's preferred dataset when present. */
function latest(series: Series[]): Map<Vendor, Series> {
  const out = new Map<Vendor, Series>();
  for (const s of series) {
    const want = PREFERRED_DATASET[s.vendor];
    if (want && s.dataset !== want && series.some((x) => x.vendor === s.vendor && x.dataset === want)) continue;
    const cur = out.get(s.vendor);
    if (!cur || s.period_end > cur.period_end || (s.period_end === cur.period_end && s.release > cur.release)) out.set(s.vendor, s);
  }
  return out;
}

/** Compare the vendors' latest activity shares: rows sorted by mean share (missing = 0), `top` rows kept. */
export function activityView(a: Activities, top: number): ActivityView {
  const last = latest(a.series);
  const vendors = ACTIVITY_VENDORS.filter((v) => last.has(v));
  const ranks = new Map<Vendor, Map<string, number>>();
  for (const v of vendors) {
    const sorted = Object.entries(last.get(v)?.values ?? {}).sort((x, y) => y[1] - x[1] || x[0].localeCompare(y[0]));
    ranks.set(v, new Map(sorted.map(([code], i) => [code, i + 1])));
  }
  const all: ActivityRow[] = a.gwa
    .map((g) => {
      const byVendor: ActivityRow["byVendor"] = {};
      for (const v of vendors) {
        const share = last.get(v)?.values[g.code];
        const rank = ranks.get(v)?.get(g.code);
        if (share != null && rank != null) byVendor[v] = { share, rank };
      }
      const mean = vendors.length ? vendors.reduce((s, v) => s + (byVendor[v]?.share ?? 0), 0) / vendors.length : 0;
      return { code: g.code, title: g.title, byVendor, mean };
    })
    .sort((x, y) => y.mean - x.mean || x.code.localeCompare(y.code));
  const periods: ActivityView["periods"] = {};
  for (const v of vendors) {
    const s = last.get(v);
    if (s) periods[v] = { release: s.release, start: s.period_start, end: s.period_end, dataset: s.dataset };
  }
  return { vendors, rows: vendors.length ? all.slice(0, top) : [], all, periods };
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "Apr 2026" from an ISO date (locale-independent). */
const monthLabel = (iso: string): string => `${MONTHS[Number(iso.slice(5, 7)) - 1] ?? iso.slice(5, 7)} ${iso.slice(0, 4)}`;

/** Anthropic automation vs. augmentation per release, source and period, oldest first (Claude.ai before API). */
export function anthropicAutomation(rows: UsageAutomationFile["data"]["anthropic"]) {
  const order = { claude_ai: 0, "1p_api": 1 } as const;
  return [...rows]
    .sort((a, b) => a.period_end.localeCompare(b.period_end) || order[a.source] - order[b.source])
    .map((r) => ({
      key: `${r.release} ${r.source} ${r.period_end}`,
      release: r.release,
      source: r.source,
      month: monthLabel(r.period_end),
      start: r.period_start,
      end: r.period_end,
      automation: r.automation_pct,
      augmentation: r.augmentation_pct,
    }));
}

/** Google's top detailed occupations labelled "code · SOC major title" (title without "Occupations"); shares never summed. */
export function broadRows(o: UsageOccupationsFile["data"]): { code: string; label: string; share: number }[] {
  const titles = new Map(o.soc_major.map((m) => [m.code, m.title.replace(/\s*Occupations$/, "")]));
  return o.google_broad_top.map((r) => {
    const title = titles.get(r.soc_major);
    return { code: r.soc_code, label: title ? `${r.soc_code} · ${title}` : r.soc_code, share: r.share_pct };
  });
}

/** OpenAI "doing" share (percent) per month, split by work-related; months without a value are null. */
export function openaiDoing(rows: UsageAutomationFile["data"]["openai_ask_do_express"]) {
  const months = [...new Set(rows.map((r) => r.month))].sort();
  const pick = (work: boolean) =>
    months.map((m) => {
      const r = rows.find((x) => x.month === m && x.work_related === work);
      return r ? Math.round(r.doing * 1000) / 10 : null;
    });
  return { months, work: pick(true), nonWork: pick(false) };
}

/** Google occupation groups with the highest full-automation share, largest first. */
export function googleAutomation(rows: UsageAutomationFile["data"]["google_full_automation"], top: number) {
  return [...rows]
    .sort((a, b) => b.full_automation_pct - a.full_automation_pct || a.soc_major.localeCompare(b.soc_major))
    .slice(0, top)
    .map((r) => ({ title: r.title, pct: r.full_automation_pct }));
}

/** Work share over time: OpenAI monthly points [date, pct]; Anthropic points [period end, pct, period month label]. */
export function workShareSeries(w: UsageWorkShareFile["data"]) {
  return {
    openai: [...w.openai].sort((a, b) => a.month.localeCompare(b.month)).map((r): [string, number] => [`${r.month}-01`, Math.round(r.work_share * 1000) / 10]),
    anthropic: [...w.anthropic].sort((a, b) => a.period_end.localeCompare(b.period_end)).map((r): [string, number, string] => [r.period_end, r.work_pct, monthLabel(r.period_end)]),
  };
}

/** One country row with each vendor's measure (null = not published). */
export interface CountryRow {
  iso2: string;
  name: string;
  ms: number | null;
  anthropic: number | null;
  google: number | null;
  openai: number | null;
  openaiQuarter: string | null;
  /** Sort key for the OpenAI rank: latest-quarter ranks first, older quarters after them, missing last. */
  openaiSort: number;
  languages: string;
}

/** Measures the top-20 chart can rank by (OpenAI publishes ranks only, shown in the table). */
export type CountryMetric = "ms" | "anthropic" | "google";

/** Flatten countries; Microsoft uses the latest period listed in `ms_periods` that the country has. */
export function countryRows(g: UsageGeographyFile["data"]): { rows: CountryRow[]; msPeriod: string | null } {
  const periods = [...g.ms_periods].reverse();
  const latestQuarter = g.countries.reduce((q, c) => (c.openai_rank && c.openai_rank.quarter > q ? c.openai_rank.quarter : q), "");
  const rows = g.countries
    .map((c) => {
      const period = c.ms_diffusion ? periods.find((p) => c.ms_diffusion?.[p] != null) : undefined;
      return {
        iso2: c.iso2,
        name: c.name,
        ms: period && c.ms_diffusion ? c.ms_diffusion[period] : null,
        anthropic: c.anthropic_usage_index,
        google: c.google?.work_share_pct ?? null,
        openai: c.openai_rank?.rank ?? null,
        openaiQuarter: c.openai_rank ? `Q${Math.floor((Number(c.openai_rank.quarter.slice(5, 7)) - 1) / 3) + 1} ${c.openai_rank.quarter.slice(0, 4)}` : null,
        openaiSort: !c.openai_rank ? Number.MAX_SAFE_INTEGER : c.openai_rank.quarter === latestQuarter ? c.openai_rank.rank : 1e6 + c.openai_rank.rank,
        languages: (c.google?.top_languages ?? []).map(([name]) => name).join(", "),
      };
    })
    .sort((a, b) => a.name.localeCompare(b.name));
  return { rows, msPeriod: g.ms_periods.at(-1) ?? null };
}

/** Lower-case text without accents (for search). */
const fold = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/** Countries whose name contains `query` (accent- and case-insensitive) or whose ISO code equals it; blank = all. */
export function searchCountries(rows: CountryRow[], query: string): CountryRow[] {
  const q = fold(query.trim());
  if (!q) return rows;
  return rows.filter((r) => fold(r.name).includes(q) || r.iso2.toLowerCase() === q);
}

/** The `n` countries with the highest value of `metric` (countries without it are skipped). */
export function topCountries(rows: CountryRow[], metric: CountryMetric, n: number): CountryRow[] {
  return rows
    .filter((r) => r[metric] != null)
    .sort((a, b) => (b[metric] ?? 0) - (a[metric] ?? 0) || a.name.localeCompare(b.name))
    .slice(0, n);
}

/** One SOC major group with each vendor's measure; OpenAI shows its largest outlook by employment. */
export interface OccupationRow {
  code: string;
  title: string;
  google: number | null;
  anthropic: number | null;
  microsoft: number | null;
  openai: { archetype: string; share: number } | null;
}

/** Occupation groups sorted by SOC code, plus each numeric column's maximum (for per-column shading). */
export function occupationRows(o: UsageOccupationsFile["data"]) {
  const rows: OccupationRow[] = [...o.soc_major]
    .sort((a, b) => a.code.localeCompare(b.code))
    .map((r) => {
      const entries = Object.entries(r.openai_archetype_employment);
      const total = entries.reduce((s, [, n]) => s + n, 0);
      const best = entries.sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0];
      return {
        code: r.code,
        title: r.title,
        google: r.google_non_negligible_pct,
        anthropic: r.anthropic_pct,
        microsoft: r.ms_applicability,
        openai: best && total ? { archetype: best[0], share: best[1] / total } : null,
      };
    });
  const max = (f: (r: OccupationRow) => number | null) => Math.max(0, ...rows.map((r) => f(r) ?? 0));
  return { rows, max: { google: max((r) => r.google), anthropic: max((r) => r.anthropic), microsoft: max((r) => r.microsoft) } };
}

/** Shading intensity 0..1 of `value` within its column (0 when missing or the column is empty). */
export const shade = (value: number | null, max: number): number => (value == null || max <= 0 ? 0 : value / max);

/** Each vendor's dated period span (null when none), an extra undated coverage note, and whether it has any usage data. */
export interface VendorCoverage {
  vendor: Vendor;
  start: string | null;
  end: string | null;
  /** Coverage the ISO span cannot express: Microsoft diffusion periods, Google's registry version. */
  extra: string | null;
  hasData: boolean;
}

/** Last day of a "YYYY-MM" month as an ISO date. */
const monthEnd = (month: string): string => new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5, 7)), 0)).toISOString().slice(0, 10);

/** Coverage per vendor: dated periods from activity, work-share and automation; Microsoft diffusion periods; Google's registry version. */
export function vendorCoverage(
  a: Activities | undefined,
  w: UsageWorkShareFile["data"] | undefined,
  auto: UsageAutomationFile["data"] | undefined,
  geo?: UsageGeographyFile["data"],
  occ?: UsageOccupationsFile["data"],
  versions?: Readonly<Record<string, string | null | undefined>>,
): VendorCoverage[] {
  const spans: { vendor: Vendor; start: string; end: string }[] = [
    ...(a?.series ?? []).map((s) => ({ vendor: s.vendor, start: s.period_start, end: s.period_end })),
    ...(w?.openai ?? []).map((r) => ({ vendor: "openai" as const, start: `${r.month}-01`, end: monthEnd(r.month) })),
    ...(w?.anthropic ?? []).map((r) => ({ vendor: "anthropic" as const, start: r.period_start, end: r.period_end })),
    ...(auto?.anthropic ?? []).map((r) => ({ vendor: "anthropic" as const, start: r.period_start, end: r.period_end })),
  ];
  const google =
    !!auto?.google_full_automation.length ||
    !!geo?.countries.some((c) => c.google) ||
    !!occ?.google_broad_top.length ||
    !!occ?.soc_major.some((m) => m.google_non_negligible_pct != null);
  const msPeriods = geo?.countries.some((c) => c.ms_diffusion) ? geo.ms_periods : [];
  const extras: Partial<Record<Vendor, string | null>> = {
    microsoft: msPeriods.length ? (msPeriods.length > 1 ? `${msPeriods[0]} to ${msPeriods.at(-1)}` : msPeriods[0]) : null,
    google: google ? (versions?.google_atlas ?? null) : null,
  };
  return VENDORS.map((vendor) => {
    const mine = spans.filter((s) => s.vendor === vendor);
    const extra = extras[vendor] ?? null;
    const undated = (vendor === "google" && google) || extra != null;
    if (!mine.length) return { vendor, start: null, end: null, extra, hasData: undated };
    return { vendor, start: mine.map((s) => s.start).sort()[0], end: mine.map((s) => s.end).sort().at(-1) ?? null, extra, hasData: true };
  });
}
