// Company page helpers: shape external ratings (FMTI, FLI) and pick a vendor's latest usage numbers.
import type { OrgBenchmarks } from "../../api/schemas";
import type { UsageAutomationFile, UsageGeographyFile, UsageWorkShareFile } from "../../data/labsSchemas";
import type { Vendor } from "../labs/vendors";

/** Ratings ready for display: FMTI totals per edition and rated entity, latest FMTI domains, latest FLI edition. */
export interface BenchmarkView {
  fmti: { edition: string; rated: string | null; total: number; url: string | null }[];
  fmtiDomains: { name: string; value: number }[];
  fmtiRated: string | null;
  fli: { edition: string; grade: string; score: number | null; rated: string | null; domains: [string, string][]; url: string | null } | null;
  hasAny: boolean;
}

type Rating = OrgBenchmarks["ratings"][number];

/** True when a rating belongs to this edition and this rated entity. */
function sameEntity(r: Rating, edition: string | undefined, rated: string | null | undefined): boolean {
  return r.edition === edition && (r.organization_key ?? null) === (rated ?? null);
}

/**
 * Shape OrgBenchmarks ratings (editions sort as strings: "YYYY-MM"). A company page can carry
 * ratings of several related entities (e.g. Google and Google DeepMind); rows keep their entity
 * and domain lists never mix two entities.
 */
export function shapeBenchmarks(b: OrgBenchmarks): BenchmarkView {
  const fmtiRows = b.ratings.filter((r) => r.source === "fmti");
  const fmti = fmtiRows
    .filter((r) => r.metric === "total" && r.value_num != null)
    .map((r) => ({ edition: r.edition, rated: r.organization_key ?? null, total: r.value_num as number, url: r.url ?? null }))
    .sort((a, b2) => a.edition.localeCompare(b2.edition) || (a.rated ?? "").localeCompare(b2.rated ?? ""));
  const last = fmti.at(-1);
  const fmtiDomains = fmtiRows
    .filter((r) => sameEntity(r, last?.edition, last?.rated) && r.metric.startsWith("domain:") && r.value_num != null)
    .map((r) => ({ name: r.metric.slice("domain:".length), value: r.value_num as number }));
  const entities = [...new Set(fmti.map((r) => r.rated))];
  const fmtiRated = entities.length === 1 ? entities[0] : null;
  const fliRows = b.ratings.filter((r) => r.source === "fli_index");
  const lastFli = [...new Set(fliRows.map((r) => r.edition))].sort().at(-1);
  const gradeRow = fliRows.find((r) => r.edition === lastFli && r.metric === "overall_grade" && r.value_text);
  const fliRated = gradeRow?.organization_key ?? null;
  const of = (r: Rating) => sameEntity(r, lastFli, fliRated);
  const fli = gradeRow
    ? {
        edition: gradeRow.edition,
        grade: gradeRow.value_text as string,
        score: fliRows.find((r) => of(r) && r.metric === "overall_score")?.value_num ?? null,
        rated: fliRated,
        domains: fliRows
          .filter((r) => of(r) && r.metric.startsWith("domain:") && r.value_text)
          .map((r): [string, string] => [r.metric.slice("domain:".length), r.value_text as string]),
        url: gradeRow.url ?? null,
      }
    : null;
  return { fmti, fmtiDomains, fmtiRated, fli, hasAny: fmti.length > 0 || fli != null || b.models != null };
}

/** Compute in FLOP as "m × 10^e" with one decimal. */
export function formatFlop(x: number): string {
  const e = Math.floor(Math.log10(x));
  const m = Math.round((x / 10 ** e) * 10) / 10;
  return `${m} × 10^${e}`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "YYYY-MM-DD" -> "Mon YYYY". */
const monthLabel = (iso: string): string => `${MONTHS[Number(iso.slice(5, 7)) - 1] ?? iso.slice(5, 7)} ${iso.slice(0, 4)}`;

/** One usage number for the company page. */
export interface UsageHighlight {
  key: "workShare" | "automation" | "medianWork" | "diffusion";
  pct: number;
  period: string;
}

/** A vendor's latest published usage numbers from the static files (empty when none). */
export function usageHighlights(vendor: Vendor, work: UsageWorkShareFile["data"] | undefined, auto: UsageAutomationFile["data"] | undefined, geo?: UsageGeographyFile["data"]): UsageHighlight[] {
  const out: UsageHighlight[] = [];
  if (vendor === "openai") {
    const last = [...(work?.openai ?? [])].sort((a, b) => a.month.localeCompare(b.month)).at(-1);
    if (last) out.push({ key: "workShare", pct: Math.round(last.work_share * 1000) / 10, period: last.month });
  }
  if (vendor === "anthropic") {
    const w = [...(work?.anthropic ?? [])].sort((a, b) => a.period_end.localeCompare(b.period_end)).at(-1);
    if (w) out.push({ key: "workShare", pct: w.work_pct, period: monthLabel(w.period_end) });
    const a = [...(auto?.anthropic ?? [])].filter((r) => r.source === "claude_ai").sort((x, y) => x.period_end.localeCompare(y.period_end)).at(-1);
    if (a) out.push({ key: "automation", pct: a.automation_pct, period: monthLabel(a.period_end) });
  }
  if (vendor === "google" && work?.google.median_work_share_pct != null) {
    out.push({ key: "medianWork", pct: work.google.median_work_share_pct, period: "" });
  }
  if (vendor === "microsoft" && geo) {
    const period = geo.ms_periods.at(-1);
    const xs = period ? geo.countries.map((c) => c.ms_diffusion?.[period]).filter((x): x is number => x != null).sort((a, b) => a - b) : [];
    if (period && xs.length) {
      const mid = Math.floor(xs.length / 2);
      out.push({ key: "diffusion", pct: xs.length % 2 ? xs[mid] : (xs[mid - 1] + xs[mid]) / 2, period });
    }
  }
  return out;
}

const USAGE_SOURCE: Partial<Record<Vendor, string>> = { openai: "openai_signals", anthropic: "anthropic_aei", google: "google_atlas", microsoft: "ms_ai_diffusion" };

/** Source ids behind the vendor block: the vendor's own usage source, the safety catalog, its disclosures. */
export function vendorSourceIds(vendor: Vendor, hasUsage: boolean, hasCard: boolean, hasCases: boolean): string[] {
  const out: string[] = [];
  const usage = USAGE_SOURCE[vendor];
  if (hasUsage && usage) out.push(usage);
  if (hasCard) out.push("safety_cards");
  if (hasCases) out.push(`disclosures_${vendor}`);
  return out;
}

/** One FMTI report link; `label` null means the single shared report of every edition. */
export interface ReportLink {
  key: string;
  label: string | null;
  url: string;
}

/** FMTI report links: one link when every edition shares a URL, else one per edition (entity named when several are rated). */
export function fmtiReportLinks(rows: BenchmarkView["fmti"], oneEntity: boolean): ReportLink[] {
  const linked = rows.filter((r): r is typeof r & { url: string } => !!r.url);
  const urls = new Set(linked.map((r) => r.url));
  if (urls.size === 1) return [{ key: linked[0].url, label: null, url: linked[0].url }];
  return linked.map((r) => ({ key: `${r.edition}:${r.rated ?? ""}`, label: oneEntity || !r.rated ? r.edition : `${r.edition} · ${r.rated}`, url: r.url }));
}
