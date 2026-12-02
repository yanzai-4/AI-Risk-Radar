// ECharts options for the Trends charts (token colors, escaped tooltip text, staggered entrances) and the
// highlight payloads that let one hovered risk type light up across every chart.
import type { ChartOption } from "../../components";
import { DOMAINS, readColor, type SeriesIndex } from "../../design/tokens";
import { t } from "../../i18n";
import { esc, num, pct } from "../../lib/risk";
import type { CoverageRow, TopRow, YearMatrix } from "./data";

/** Short display name of a risk type. */
export const short = (d: number): string => t(`domain.${d}.short`);
/** Series name of the model-labeled part of a risk type. */
export const modelName = (d: number): string => t("trends.modelSuffix", { name: short(d) });

/** Risk type number for a series/category name (people or model series); 0 when none. */
export function domainOfName(name: unknown): number {
  const s = String(name ?? "");
  return DOMAINS.find((d) => short(d) === s || modelName(d) === s) ?? 0;
}

/** Event param readers: risk type under the pointer for each chart kind (0 = none). */
type EventParams = Record<string, unknown>;
export const seriesDomain = (p: EventParams) => domainOfName(p.seriesName);
export const nameDomain = (p: EventParams) => domainOfName(p.name);
export const riverDomain = (p: EventParams) => domainOfName((p.data as unknown[] | undefined)?.[2] ?? p.name);
export const heatDomain = (p: EventParams) => Number((p.value as number[] | undefined)?.[1] ?? -1) + 1;

/** Axis label for a year, marking the partial year. */
const yearLabel = (y: number, partial: number | null) => (y === partial ? t("trends.partialMark", { year: y }) : String(y));

const MODEL_OPACITY = 0.45;
const blur = { itemStyle: { opacity: 0.18 } };
const grid = { left: 8, right: 16, top: 16, bottom: 8, containLabel: true };
const stagger = (step: number) => ({ animationDuration: 700, animationEasing: "cubicOut" as const, animationDelay: (i: number) => i * step });

/** Diagonal stripes for the incomplete year. */
function hatch() {
  return { symbol: "rect", symbolSize: 1, dashArrayX: [1, 0], dashArrayY: [2, 4], rotation: -Math.PI / 4, color: readColor("surface") };
}

/** Tooltip rows for an axis tooltip (non-zero values only, text escaped). */
type AxisParam = { marker?: string; seriesName?: string; value?: unknown; axisValueLabel?: string };
function axisTip(ps: AxisParam[] | AxisParam, unit = ""): string {
  const list = Array.isArray(ps) ? ps : [ps];
  const head = esc(list[0]?.axisValueLabel ?? "");
  const rows = list
    .filter((p) => Number(p.value) > 0)
    .map((p) => `${p.marker ?? ""}${esc(p.seriesName)}: ${num(Number(p.value))}${unit}`);
  return [head, ...rows].join("<br>");
}

/** Incidents per year: stacked bars per risk type (model labels lighter, unlabeled gray, partial year striped). */
export function perYearOption(m: YearMatrix, partial: number | null): ChartOption {
  const item = (v: number, k: number) => (m.years[k] === partial ? { value: v, itemStyle: { decal: hatch() } } : v);
  const any = (a: number[]) => a.some((v) => v > 0);
  const bar = { type: "bar", stack: "y", barMaxWidth: 28, emphasis: { focus: "series" }, blur };
  const series = [
    ...DOMAINS.filter((d) => any(m.human[d])).map((d) => ({ ...bar, name: short(d), data: m.human[d].map(item), itemStyle: { color: readColor(`series-${d}`) } })),
    ...DOMAINS.filter((d) => any(m.model[d])).map((d) => ({
      ...bar,
      name: modelName(d),
      data: m.model[d].map(item),
      itemStyle: { color: readColor(`series-${d}`), opacity: MODEL_OPACITY },
    })),
    ...(any(m.human[0]) ? [{ ...bar, name: t("trends.noLabel"), data: m.human[0].map(item), itemStyle: { color: readColor("border-strong") } }] : []),
  ];
  return {
    ...stagger(24),
    grid,
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, confine: true, formatter: (ps: AxisParam[]) => axisTip(ps) },
    xAxis: { type: "category", data: m.years.map((y) => yearLabel(y, partial)), axisTick: { show: false } },
    yAxis: { type: "value", minInterval: 1 },
    series,
  };
}

/** Risk types over time as a themeRiver (people + model labels when on). */
export function riverOption(m: YearMatrix): ChartOption {
  const ds = DOMAINS.filter((d) => m.years.some((_, k) => m.human[d][k] + m.model[d][k] > 0));
  const data = ds.flatMap((d) => m.years.map((y, k) => [y, m.human[d][k] + m.model[d][k], short(d)]));
  return {
    animationDuration: 900,
    color: ds.map((d) => readColor(`series-${d}`)),
    tooltip: {
      trigger: "axis",
      confine: true,
      axisPointer: { type: "line", lineStyle: { color: readColor("border-strong") } },
      formatter: (ps: { value: [number, number, string]; marker: string }[]) =>
        [String(Math.round(ps[0]?.value[0] ?? 0)), ...ps.filter((p) => p.value[1]).map((p) => `${p.marker}${esc(p.value[2])}: ${num(p.value[1])}`)].join("<br>"),
    },
    singleAxis: {
      type: "value",
      min: m.years[0],
      max: m.years[m.years.length - 1],
      minInterval: 1,
      top: 8,
      bottom: 28,
      left: 16,
      right: 16,
      axisLabel: { formatter: (v: number) => String(v) },
      splitLine: { show: false },
    },
    series: [{ type: "themeRiver", data, label: { show: false }, emphasis: { focus: "self", label: { show: false } }, blur: { itemStyle: { opacity: 0.18 } } }],
  };
}

/** Year × risk type heatmap with counts (sequential surface → accent scale). */
export function heatOption(m: YearMatrix, partial: number | null): ChartOption {
  const cell = (d: number, k: number) => m.human[d][k] + m.model[d][k];
  const max = Math.max(1, ...DOMAINS.flatMap((d) => m.years.map((_, k) => cell(d, k))));
  const ink = readColor("accent-ink");
  const text = readColor("text");
  const data = DOMAINS.flatMap((d) =>
    m.years.map((_, k) => ({ value: [k, d - 1, cell(d, k)], label: { color: cell(d, k) > max * 0.5 ? ink : text } })),
  );
  return {
    ...stagger(4),
    grid: { left: 4, right: 8, top: 8, bottom: 8, containLabel: true },
    tooltip: {
      confine: true,
      formatter: (p: { value: [number, number, number] }) =>
        `${esc(short(p.value[1] + 1))} · ${esc(yearLabel(m.years[p.value[0]], partial))}: ${num(p.value[2])}`,
    },
    xAxis: { type: "category", data: m.years.map((y) => yearLabel(y, partial)), axisTick: { show: false }, splitArea: { show: false } },
    yAxis: { type: "category", inverse: true, data: DOMAINS.map(short), axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: text } },
    visualMap: { show: false, min: 0, max, inRange: { color: [readColor("surface-2"), readColor("accent")] } },
    series: [
      {
        type: "heatmap",
        data,
        label: { show: m.years.length <= 20, fontSize: 10, formatter: (p: { value: number[] }) => (p.value[2] ? String(p.value[2]) : "") },
        itemStyle: { borderColor: readColor("surface"), borderWidth: 2, borderRadius: 3 },
        emphasis: { itemStyle: { borderColor: text, borderWidth: 1 } },
        blur: { itemStyle: { opacity: 0.3 } },
      },
    ],
  };
}

/** Incidents by risk type: horizontal bars, largest first (model part lighter). */
export function byRiskOption(rows: { d: SeriesIndex; human: number; model: number }[]): ChartOption {
  const bar = { type: "bar", stack: "r", barMaxWidth: 22, emphasis: { focus: "self" }, blur };
  const hasModel = rows.some((r) => r.model > 0);
  return {
    ...stagger(60),
    grid,
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, confine: true, formatter: (ps: AxisParam[]) => axisTip(ps) },
    xAxis: { type: "value", minInterval: 1 },
    yAxis: { type: "category", inverse: true, data: rows.map((r) => short(r.d)), axisTick: { show: false } },
    series: [
      { ...bar, name: t("trends.col.people"), data: rows.map((r) => ({ value: r.human, itemStyle: { color: readColor(`series-${r.d}`) } })) },
      ...(hasModel
        ? [{ ...bar, name: t("trends.col.model"), data: rows.map((r) => ({ value: r.model, itemStyle: { color: readColor(`series-${r.d}`), opacity: MODEL_OPACITY } })) }]
        : []),
    ],
  };
}

/** Top companies: horizontal bars, most incidents first. */
export function topOption(rows: TopRow[]): ChartOption {
  return {
    ...stagger(50),
    grid,
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, confine: true, formatter: (ps: AxisParam[]) => axisTip(ps) },
    xAxis: { type: "value", minInterval: 1 },
    yAxis: {
      type: "category",
      inverse: true,
      data: rows.map((r) => r.display_name),
      axisTick: { show: false },
      axisLabel: { width: 170, overflow: "truncate" },
    },
    series: [
      {
        type: "bar",
        name: t("trends.col.count"),
        barMaxWidth: 20,
        cursor: "pointer",
        data: rows.map((r) => r.incidents),
        itemStyle: { color: readColor("accent"), borderRadius: [0, 3, 3, 0] },
        emphasis: { itemStyle: { color: readColor("accent-hover") } },
      },
    ],
  };
}

/** Label coverage: 100% stacked columns per year (people, model, none). */
export function coverageOption(rows: CoverageRow[], partial: number | null): ChartOption {
  const share = (n: number, r: CoverageRow) => (r.total ? pct(n / r.total) : 0);
  const accent = readColor("accent");
  const bar = { type: "bar", stack: "c", barMaxWidth: 28 };
  return {
    ...stagger(24),
    grid: { ...grid, top: 36 },
    legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10 },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, confine: true, formatter: (ps: AxisParam[]) => axisTip(ps, "%") },
    xAxis: { type: "category", data: rows.map((r) => yearLabel(r.year, partial)), axisTick: { show: false } },
    yAxis: { type: "value", max: 100, axisLabel: { formatter: "{value}%" } },
    series: [
      { ...bar, name: t("trends.col.people"), data: rows.map((r) => share(r.human_labeled, r)), itemStyle: { color: accent } },
      { ...bar, name: t("trends.col.model"), data: rows.map((r) => share(r.model_labeled, r)), itemStyle: { color: accent, opacity: MODEL_OPACITY } },
      { ...bar, name: t("trends.col.none"), data: rows.map((r) => share(r.unlabeled, r)), itemStyle: { color: readColor("border-strong") } },
    ],
  };
}

/** ECharts highlight payload (dispatchAction minus `type`). */
export type Highlight = Record<string, unknown>;

/** Highlight payloads for one risk type in the per-year bars. */
export const perYearHighlight = (d: number): Highlight[] => [{ seriesName: short(d) }, { seriesName: modelName(d) }];
/** Highlight payloads for one risk type in the heatmap (its whole row). */
export const heatHighlight = (years: number) => (d: number): Highlight[] => [
  { seriesIndex: 0, dataIndex: Array.from({ length: years }, (_, k) => (d - 1) * years + k) },
];
/** Highlight payloads for one risk type in the river. */
export const riverHighlight = (d: number): Highlight[] => [{ seriesIndex: 0, name: short(d) }];
/** Highlight payloads for one risk type in the by-risk bars (its row). */
export const byRiskHighlight = (order: SeriesIndex[]) => (d: number): Highlight[] => {
  const k = order.indexOf(d as SeriesIndex);
  return k < 0 ? [] : [{ seriesIndex: [0, 1], dataIndex: k }];
};
