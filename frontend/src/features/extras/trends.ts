// Trends extras: MIT causal labels per year, and court AI-hallucination decisions next to AIID misinformation
// incidents per month (a media-independent check on the incident counts).
import { z } from "zod";
import type { ChartInput } from "../../components";
import type { LegalAiCasesFile } from "../../data/labsSchemas";
import { t } from "../../i18n";
import { alpha, type VizTokens } from "../../lib/viz/theme";
import { LABS_GRID, darkTip, endDot, labsArea, labsBar, labsGlow, lastLabel, reveal } from "../labs/chart";
import type { TrendRow } from "../trends/data";
import { causalLabel } from "./incident";

const ORDER: Record<"entity" | "intent" | "timing", string[]> = {
  entity: ["AI", "Human", "Other"],
  intent: ["Intentional", "Unintentional", "Other"],
  timing: ["Pre-deployment", "Post-deployment", "Other"],
};
const CausalRowSchema = z.object({ period: z.coerce.string(), value: z.string(), incidents: z.number() });
const SERIES = [2, 3, 7, 1] as const;

/** Period x causal label counts. */
export interface CausalMatrix {
  periods: string[];
  values: string[];
  counts: number[][];
  total: number;
}

/** Court decisions and AIID incidents per month (AIID null after its last labelled month), with whether the last month is still running. */
export interface LegalSeries {
  months: string[];
  court: number[];
  aiid: (number | null)[];
  partial: boolean;
}

/** Period x causal label counts over a continuous year axis (labels in fixed order, unknown labels after). */
export function causalMatrix(rows: unknown[] | undefined, dimension: "entity" | "intent" | "timing", range?: { from: number; to: number }): CausalMatrix {
  const ok = (rows ?? []).flatMap((r) => {
    const p = CausalRowSchema.safeParse(r);
    if (!p.success) return [];
    const y = Number(p.data.period);
    return range && !(y >= range.from && y <= range.to) ? [] : [p.data];
  });
  if (!ok.length) return { periods: [], values: [], counts: [], total: 0 };
  const years = ok.map((r) => Number(r.period));
  const first = range?.from ?? Math.min(...years);
  const last = range?.to ?? Math.max(...years);
  const periods = Array.from({ length: last - first + 1 }, (_, i) => String(first + i));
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

/** Court decisions and AIID misinformation incidents (people labels) per month over the court data's range; the AIID
 * series is null after its last month with people labels and after `aiidEnd`'s month; `partial` when the last decision
 * date falls before the end of the last month. */
export function legalVsAiid(months: LegalAiCasesFile["data"]["months"], aiid: TrendRow[], lastDecisionDate?: string | null, aiidEnd?: string | null): LegalSeries {
  if (!months.length) return { months: [], court: [], aiid: [], partial: false };
  const sorted = [...months].sort((a, b) => a.month.localeCompare(b.month));
  const lastMonth = sorted[sorted.length - 1].month;
  const range = monthRange(sorted[0].month, lastMonth);
  const court = new Map(sorted.map((m) => [m.month, m.total]));
  const endMonth = aiidEnd ? aiidEnd.slice(0, 7) : null;
  const inc = new Map<string, number>();
  for (const r of aiid) if (r.label_source === "human") inc.set(r.period, (inc.get(r.period) ?? 0) + r.count);
  const lastHuman = [...inc.keys()].sort().at(-1) ?? "";
  const lastLabelled = endMonth && endMonth < lastHuman ? endMonth : lastHuman;
  const [y, mo] = lastMonth.split("-").map(Number);
  const monthEnd = `${lastMonth}-${String(new Date(Date.UTC(y, mo, 0)).getUTCDate()).padStart(2, "0")}`;
  const partial = !!lastDecisionDate && lastDecisionDate.startsWith(lastMonth) && lastDecisionDate.slice(0, 10) < monthEnd;
  return {
    months: range,
    court: range.map((m) => court.get(m) ?? 0),
    aiid: range.map((m) => (m > lastLabelled ? null : (inc.get(m) ?? 0))),
    partial,
  };
}

/** Top causal label of the last full year (skipping `partial`), or null when that year has no labelled incidents. */
export function leadingLabel(m: CausalMatrix, partial: number | null): { year: string; value: string } | null {
  const col = m.periods.findLastIndex((p) => Number(p) !== partial);
  if (col < 0) return null;
  let best = -1;
  m.values.forEach((_v, i) => {
    if (m.counts[i][col] > 0 && (best < 0 || m.counts[i][col] > m.counts[best][col])) best = i;
  });
  return best < 0 ? null : { year: m.periods[col], value: m.values[best] };
}

/** Diagonal stripes marking the partial year (same look as the other trends charts). */
const hatch = (k: VizTokens) => ({ symbol: "rect", symbolSize: 1, dashArrayX: [1, 0], dashArrayY: [2, 3], rotation: -Math.PI / 4, color: alpha(k.hatch, 0.6) });

/** Causal labels per year: stacked bars, one series color per label (no red or purple); the partial year is striped and marked "(so far)". */
export function causalOption(m: CausalMatrix, partial: number | null): ChartInput {
  return (k) => ({
    grid: { ...LABS_GRID, top: 32 },
    legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10, icon: "roundRect", textStyle: { color: k.muted } },
    tooltip: { ...darkTip(k), trigger: "axis", confine: true, axisPointer: { type: "shadow" } },
    // The partial year's label wraps to "2026\n(so far)"; containLabel in the grid leaves room for the second line.
    xAxis: { type: "category", data: m.periods.map((p) => (Number(p) === partial ? t("extras.trends.partialYear", { year: p }) : p)), axisLabel: { formatter: (v: string) => (v.length > 4 ? `${v.slice(0, 4)}\n${v.slice(5)}` : v), lineHeight: 14 } },
    yAxis: { type: "value", minInterval: 1, splitNumber: 4 },
    series: m.values.map((v, i) => {
      const color = k.series[SERIES[Math.min(i, SERIES.length - 1)]];
      const data = m.counts[i].map((n, j) => (Number(m.periods[j]) === partial ? { value: n, itemStyle: { decal: hatch(k) } } : n));
      // Only the top segment of the stack gets the rounded data end.
      const bar = labsBar(color);
      const radius = i === m.values.length - 1 ? bar.borderRadius : 0;
      return { type: "bar", stack: "c", name: causalLabel(v), data, barWidth: "62%", itemStyle: { color: bar.color, borderRadius: radius, borderColor: k.gap, borderWidth: 0.5 }, emphasis: labsGlow(color), ...reveal(i) };
    }),
  });
}

/** Court decisions (bars, left axis) and AIID misinformation incidents (line, right axis) per month; last bar labeled right-aligned, "(so far)" when partial. */
export function legalOption(s: LegalSeries): ChartInput {
  return (k) => {
    const n = s.months.length;
    const soFar = (m: string) => (s.partial ? t("extras.trends.soFar", { v: m }) : m);
    const months = s.months.map((m, i) => (i === n - 1 ? soFar(m) : m));
    const lastAiid = s.aiid.findLastIndex((v) => v != null);
    const { animationDelay: _delay, ...lineReveal } = reveal(2);
    const axisName = { nameTextStyle: { color: k.muted, fontSize: 11 }, nameGap: 8 };
    return {
      grid: { ...LABS_GRID, top: 56 },
      legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10, textStyle: { color: k.muted } },
      tooltip: { ...darkTip(k), trigger: "axis", confine: true },
      xAxis: { type: "category", data: months, axisLabel: { hideOverlap: true } },
      yAxis: [
        { type: "value", minInterval: 1, splitNumber: 4, name: t("extras.trends.legal.courtAxis"), nameLocation: "end", ...axisName },
        { type: "value", minInterval: 1, splitNumber: 4, name: t("extras.trends.legal.aiidAxis"), nameLocation: "end", ...axisName, alignTicks: true, splitLine: { show: false } },
      ],
      series: [
        { type: "bar", name: t("extras.trends.legal.court"), data: s.court, yAxisIndex: 0, barWidth: "62%", itemStyle: labsBar(k.series[2]), emphasis: labsGlow(k.series[2]), ...reveal(0) },
        // Last-bar callout on its own top-layer series so neither the bars nor the AIID line can cover it.
        {
          type: "scatter",
          data: s.court.map((v, i) => (i === n - 1 ? v : null)),
          yAxisIndex: 0,
          symbolSize: 0,
          silent: true,
          tooltip: { show: false },
          z: 10,
          // Scatter draws at 0.8 opacity by default, which would fade the label; keep the normal text colour at full strength.
          itemStyle: { opacity: 1 },
          label: { ...lastLabel(n, n ? soFar(String(s.court[n - 1])) : "", k), color: k.text, opacity: 1, backgroundColor: k.panel, padding: [2, 4], borderRadius: 3 },
        },
        {
          type: "line",
          name: t("extras.trends.legal.aiid"),
          data: s.aiid,
          yAxisIndex: 1,
          smooth: 0.25,
          lineStyle: { color: k.series[3], width: 2 },
          symbol: "none",
          itemStyle: { color: k.series[3] },
          areaStyle: labsArea(k.series[3]),
          // A line reveals as one stroke: with any animationDelay its clip never finishes and the line stays hidden.
          ...lineReveal,
        },
        // Glowing dot on the last labelled month, on its own series: ECharts' line entrance never finishes when a line
        // with symbols ends in nulls, so the line itself draws no symbols.
        {
          type: "scatter",
          data: s.aiid.map((v, i) => (i === lastAiid ? v : null)),
          yAxisIndex: 1,
          silent: true,
          tooltip: { show: false },
          z: 5,
          ...endDot(lastAiid + 1, k.series[3]),
          ...reveal(3),
        },
      ],
    };
  };
}
