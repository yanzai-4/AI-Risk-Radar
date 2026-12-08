// ECharts option builders for /labs/usage. Each returns `(k: VizTokens) => option`; vendor colors are fixed.
import type { ChartInput } from "../../components";
import { t } from "../../i18n";
import type { VizTokens } from "../../lib/viz/theme";
import { LABS_GRID, darkTip, endDot, labsArea, labsBar, labsGlow, lastLabel, pct1, reveal, simpleTip } from "../labs/chart";
import { vendorColor, vendorName, type Vendor } from "../labs/vendors";
import type { ActivityView, CountryMetric, CountryRow, anthropicAutomation, googleAutomation, openaiDoing, workShareSeries } from "./data";

/** Legend/series label of a vendor in the activity chart: OpenAI and Microsoft are US-only; Anthropic names its dataset (Claude.ai or API). */
export function activityVendorLabel(v: Vendor, dataset?: string): string {
  if (v === "openai") return t("usage.activities.openaiLabel");
  if (v === "microsoft") return t("usage.activities.microsoftLabel");
  if (v === "anthropic" && (dataset === "claude_ai" || dataset === "1p_api"))
    return t("usage.activities.datasetLabel", { vendor: vendorName(v), dataset: t(`usage.automation.source.${dataset}`) });
  return vendorName(v);
}

/** 0-100% value axis with even 25-point ticks (no crowded 90%/100% at the top). */
const PCT_AXIS = { type: "value", min: 0, max: 100, interval: 25, axisLabel: { formatter: "{value}%" } } as const;

/** Horizontal category axis shared by the bar charts: long labels truncated, top row first. */
const catAxis = (labels: string[], narrow: boolean) => ({
  type: "category",
  inverse: true,
  data: labels,
  axisLabel: { width: narrow ? 120 : 220, overflow: "truncate", interval: 0 },
});

/** Activity groups: grouped bars of share (%) or a dot plot of rank (1 at the left), one color per vendor. */
export function activityOption(v: ActivityView, mode: "share" | "rank", narrow: boolean): ChartInput {
  return (k: VizTokens) => ({
    // Phones: one legend item per line (long scoped labels would wrap into the plot), with the grid starting below them.
    grid: { ...LABS_GRID, top: narrow ? 12 + 20 * v.vendors.length : 32 },
    legend: { top: 0, left: 0, orient: narrow ? "vertical" : "horizontal", itemGap: narrow ? 6 : 10, itemWidth: 10, itemHeight: 10, icon: "roundRect", textStyle: { color: k.muted } },
    tooltip: {
      ...darkTip(k),
      trigger: "axis",
      confine: true,
      axisPointer: { type: "shadow" },
      valueFormatter: (x: number) => (mode === "share" ? pct1(x) : `#${x}`),
    },
    yAxis: catAxis(v.rows.map((r) => r.title), narrow),
    xAxis:
      mode === "share"
        ? { type: "value", name: t("usage.activities.axisShare"), nameLocation: "middle", nameGap: 24, axisLabel: { formatter: "{value}%" } }
        : { type: "value", min: 1, inverse: false, minInterval: 1, name: t("usage.activities.axisRank"), nameLocation: "middle", nameGap: 24 },
    series: v.vendors.map((vendor, i) => {
      const color = vendorColor(k, vendor);
      const data = v.rows.map((r) => {
        const cell = r.byVendor[vendor];
        if (!cell) return null;
        return mode === "share" ? Math.round(cell.share * 1000) / 10 : cell.rank;
      });
      return mode === "share"
        ? { type: "bar", name: activityVendorLabel(vendor, v.periods[vendor]?.dataset), data, barMaxWidth: 10, itemStyle: labsBar(color, true), emphasis: labsGlow(color), ...reveal(i) }
        : { type: "scatter", name: activityVendorLabel(vendor, v.periods[vendor]?.dataset), data, symbolSize: 9, itemStyle: { color, borderColor: k.gap, borderWidth: 1 }, emphasis: labsGlow(color), ...reveal(i) };
    }),
  });
}

/** Anthropic automation vs. augmentation per release: 100%-scale stacked bars of classified conversations. Short axis labels on phones. */
export function anthropicAutomationOption(rows: ReturnType<typeof anthropicAutomation>, narrow: boolean): ChartInput {
  return (k) => {
    const src = (r: (typeof rows)[number]) => t(`usage.automation.source.${r.source}`);
    const labels = rows.map((r) =>
      narrow ? `${t(`usage.automation.sourceShort.${r.source}`)}\n${r.month.replace(" ", "\n")}` : `${src(r)}\n${r.month}`,
    );
    // Only the top segment of each stack gets the rounded data end.
    const bar = (i: number, name: string, color: string, data: number[], opacity = 1) => ({
      type: "bar",
      stack: "a",
      name,
      data,
      barWidth: "56%",
      itemStyle: { ...labsBar(color), ...(i === 0 ? { borderRadius: [0, 0, 0, 0] } : {}), opacity, borderColor: k.gap, borderWidth: 0.5 },
      emphasis: labsGlow(color),
      ...reveal(i),
    });
    const color = vendorColor(k, "anthropic");
    return {
      grid: { ...LABS_GRID, top: 32 },
      legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10, icon: "roundRect", textStyle: { color: k.muted } },
      tooltip: {
        ...darkTip(k),
        trigger: "axis",
        confine: true,
        formatter: simpleTip(k, (p) => {
          const r = rows[p.dataIndex as number];
          return {
            title: t("usage.automation.barTitle", { source: src(r), release: r.release, from: r.start, to: r.end }),
            rows: [
              [t("usage.automation.automation"), pct1(r.automation)],
              [t("usage.automation.augmentation"), pct1(r.augmentation)],
            ],
          };
        }),
      },
      xAxis: { type: "category", data: labels, axisLabel: { interval: 0, lineHeight: 14 } },
      yAxis: PCT_AXIS,
      series: [
        bar(0, t("usage.automation.automation"), color, rows.map((r) => r.automation)),
        bar(1, t("usage.automation.augmentation"), color, rows.map((r) => r.augmentation), 0.45),
      ],
    };
  };
}

/** OpenAI "doing" share per month: work and non-work lines, last point labeled (right-aligned). */
export function openaiDoingOption(d: ReturnType<typeof openaiDoing>): ChartInput {
  return (k) => {
    const color = vendorColor(k, "openai");
    const lastOf = (xs: (number | null)[]) => [...xs].reverse().find((x) => x != null);
    const line = (i: number, name: string, data: (number | null)[], dashed: boolean) => ({
      type: "line",
      name,
      data,
      connectNulls: false,
      ...endDot(data.length, color),
      lineStyle: { color, width: 2, type: dashed ? "dashed" : "solid" },
      ...(dashed ? {} : { areaStyle: labsArea(color) }),
      label: lastLabel(data.length, lastOf(data) != null ? pct1(lastOf(data) ?? 0) : "", k),
      ...reveal(i, true),
    });
    return {
      grid: { ...LABS_GRID, top: 36 },
      legend: { top: 0, left: 0, itemWidth: 14, itemHeight: 2, textStyle: { color: k.muted } },
      tooltip: { ...darkTip(k), trigger: "axis", confine: true, valueFormatter: (x: number | null) => (x == null ? "—" : pct1(x)) },
      xAxis: { type: "category", data: d.months, boundaryGap: false },
      yAxis: PCT_AXIS,
      series: [line(0, t("usage.automation.work"), d.work, false), line(1, t("usage.automation.nonWork"), d.nonWork, true)],
    };
  };
}

/** Horizontal bars with a value label right of each bar; the axis leaves 18% headroom so labels stay inside. */
function hbar(k: VizTokens, labels: string[], values: number[], color: string, fmt: (x: number) => string, narrow: boolean) {
  const max = Math.max(0, ...values);
  return {
    // Phones: a fixed right margin for the value labels (the 18% headroom is too few pixels on a ~166px plot).
    grid: { ...LABS_GRID, top: 8, right: narrow ? 44 : LABS_GRID.right },
    tooltip: { ...darkTip(k), trigger: "axis", confine: true, axisPointer: { type: "shadow" }, valueFormatter: (x: number) => fmt(x) },
    yAxis: catAxis(labels, narrow),
    xAxis: { type: "value", max: max > 0 ? max * 1.18 : 1, axisLabel: { show: false }, splitLine: { show: false } },
    series: [
      {
        type: "bar",
        data: values,
        barMaxWidth: 14,
        itemStyle: labsBar(color, true),
        emphasis: labsGlow(color),
        label: { show: true, position: "right", distance: 4, fontSize: 11, fontFamily: k.mono, color: k.text, formatter: (p: { value: number }) => fmt(p.value) },
        ...reveal(),
      },
    ],
  };
}

/** Google full-automation share by occupation group. */
export function googleAutomationOption(rows: ReturnType<typeof googleAutomation>, narrow: boolean): ChartInput {
  return (k) => hbar(k, rows.map((r) => r.title), rows.map((r) => r.pct), vendorColor(k, "google"), pct1, narrow);
}

/** Work share over time: OpenAI monthly line and Anthropic release points on one time axis. */
export function workShareOption(s: ReturnType<typeof workShareSeries>): ChartInput {
  return (k) => {
    const o = vendorColor(k, "openai");
    const a = vendorColor(k, "anthropic");
    return {
      grid: { ...LABS_GRID, top: 36 },
      legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10, textStyle: { color: k.muted } },
      tooltip: {
        ...darkTip(k),
        trigger: "item",
        confine: true,
        formatter: simpleTip(k, (p) => {
          const v = p.value as [string, number, string?];
          return { title: `${p.seriesName as string} · ${v[2] ?? v[0].slice(0, 7)}`, rows: [[t("usage.col.workShare"), pct1(v[1])]] };
        }),
      },
      xAxis: { type: "time" },
      yAxis: PCT_AXIS,
      series: [
        { type: "line", name: t("usage.workShare.openai"), data: s.openai, ...endDot(s.openai.length, o), lineStyle: { color: o, width: 2 }, areaStyle: labsArea(o), label: lastLabel(s.openai.length, s.openai.length ? pct1(s.openai[s.openai.length - 1][1]) : "", k), ...reveal(0, true) },
        { type: "scatter", name: t("usage.workShare.anthropic"), data: s.anthropic, symbolSize: 10, itemStyle: { color: a, borderColor: k.gap, borderWidth: 1 }, emphasis: labsGlow(a), ...reveal(1) },
      ],
    };
  };
}

/** Value text of a country measure. */
export const countryValue = (metric: CountryMetric, x: number): string => (metric === "anthropic" ? `${Math.round(x * 100) / 100}×` : pct1(x));

/** Top countries by one measure as horizontal bars (color of the vendor behind the measure). */
export function countriesOption(rows: CountryRow[], metric: CountryMetric, narrow: boolean): ChartInput {
  const vendor: Vendor = metric === "ms" ? "microsoft" : metric;
  return (k) => hbar(k, rows.map((r) => r.name), rows.map((r) => r[metric] ?? 0), vendorColor(k, vendor), (x) => countryValue(metric, x), narrow);
}
