// Trends extras: MIT causal labels per year, and court AI-hallucination decisions next to AIID misinformation
// incidents per month (a media-independent check on the incident counts).
import { z } from "zod";
import type { ChartInput } from "../../components";
import type { LegalAiCasesFile } from "../../data/labsSchemas";
import { t } from "../../i18n";
import { barFill, stagger } from "../../lib/viz/theme";
import { LABS_GRID, lastLabel } from "../labs/chart";
import type { TrendRow } from "../trends/data";
import { causalLabel } from "./incident";

const ORDER: Record<"entity" | "intent" | "timing", string[]> = {
  entity: ["AI", "Human", "Other"],
  intent: ["Intentional", "Unintentional", "Other"],
  timing: ["Pre-deployment", "Post-deployment", "Other"],
};
const CausalRowSchema = z.object({ period: z.coerce.string(), value: z.string(), incidents: z.number() });
const SERIES = [2, 3, 7, 1] as const;

/** Period x causal label counts (labels in fixed order, unknown labels after). */
export function causalMatrix(rows: unknown[] | undefined, dimension: "entity" | "intent" | "timing") {
  const ok = (rows ?? []).flatMap((r) => {
    const p = CausalRowSchema.safeParse(r);
    return p.success ? [p.data] : [];
  });
  if (!ok.length) return { periods: [] as string[], values: [] as string[], counts: [] as number[][], total: 0 };
  const periods = [...new Set(ok.map((r) => r.period))].sort();
  const known = ORDER[dimension];
  const values = [...new Set(ok.map((r) => r.value))].sort((a, b) => {
    const ia = known.indexOf(a);
    const ib = known.indexOf(b);
    return (ia < 0 ? known.length : ia) - (ib < 0 ? known.length : ib) || a.localeCompare(b);
  });
  const counts = values.map(() => periods.map(() => 0));
  for (const r of ok) counts[values.indexOf(r.value)][periods.indexOf(r.period)] += r.incidents;
  return { periods, values, counts, total: ok.reduce((s, r) => s + r.incidents, 0) };
}

/** "YYYY-MM" months from `first` to `last` inclusive. */
function monthRange(first: string, last: string): string[] {
  const out: string[] = [];
  let [y, m] = first.split("-").map(Number);
  const [ly, lm] = last.split("-").map(Number);
  while (y < ly || (y === ly && m <= lm)) {
    out.push(`${y}-${String(m).padStart(2, "0")}`);
    m += 1;
    if (m > 12) [y, m] = [y + 1, 1];
  }
  return out;
}

/** Court decisions and AIID misinformation incidents (people labels) per month over the court data's range. */
export function legalVsAiid(months: LegalAiCasesFile["data"]["months"], aiid: TrendRow[]) {
  if (!months.length) return { months: [] as string[], court: [] as number[], aiid: [] as number[] };
  const sorted = [...months].sort((a, b) => a.month.localeCompare(b.month));
  const range = monthRange(sorted[0].month, sorted[sorted.length - 1].month);
  const court = new Map(sorted.map((m) => [m.month, m.total]));
  const inc = new Map<string, number>();
  for (const r of aiid) if (r.label_source === "human") inc.set(r.period, (inc.get(r.period) ?? 0) + r.count);
  return { months: range, court: range.map((m) => court.get(m) ?? 0), aiid: range.map((m) => inc.get(m) ?? 0) };
}

/** Causal labels per year: stacked bars, one series color per label (no red or purple). */
export function causalOption(m: ReturnType<typeof causalMatrix>): ChartInput {
  return (k) => ({
    grid: { ...LABS_GRID, top: 32 },
    legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10, icon: "roundRect", textStyle: { color: k.muted } },
    tooltip: { trigger: "axis", confine: true, axisPointer: { type: "shadow" } },
    xAxis: { type: "category", data: m.periods },
    yAxis: { type: "value", minInterval: 1, splitNumber: 4 },
    series: m.values.map((v, i) => {
      const color = k.series[SERIES[Math.min(i, SERIES.length - 1)]];
      return { type: "bar", stack: "c", name: causalLabel(v), data: m.counts[i], barWidth: "62%", itemStyle: { color: barFill(k, color), borderColor: k.gap, borderWidth: 0.5 }, emphasis: { focus: "series" }, ...stagger(24, 700) };
    }),
  });
}

/** Court decisions (bars) and AIID misinformation incidents (line) per month; last values labeled right-aligned. */
export function legalOption(s: ReturnType<typeof legalVsAiid>): ChartInput {
  return (k) => {
    const n = s.months.length;
    return {
      grid: { ...LABS_GRID, top: 40 },
      legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10, textStyle: { color: k.muted } },
      tooltip: { trigger: "axis", confine: true },
      xAxis: { type: "category", data: s.months, axisLabel: { hideOverlap: true } },
      yAxis: { type: "value", minInterval: 1, splitNumber: 4 },
      series: [
        { type: "bar", name: t("extras.trends.legal.court"), data: s.court, barWidth: "62%", itemStyle: { color: barFill(k, k.series[2]) }, label: lastLabel(n, n ? String(s.court[n - 1]) : "", k), ...stagger(10, 600) },
        { type: "line", name: t("extras.trends.legal.aiid"), data: s.aiid, symbol: "none", lineStyle: { color: k.series[3], width: 2 }, itemStyle: { color: k.series[3] } },
      ],
    };
  };
}
