// ECharts option builders for the Trends/Model/Company charts. Each returns `(k: VizTokens) => option`, so colors come
// from the host's viz direction (A instrument on dark glass, B editorial on light). Also the cross-hover payloads.
import type { ChartInput } from "../../components";
import { DOMAINS } from "../../design/tokens";
import { t } from "../../i18n";
import { esc, num, pct } from "../../lib/risk";
import { alpha, areaFill, barFill, glow, stagger, type VizTokens } from "../../lib/viz/theme";
import type { CoverageRow, YearMatrix } from "./data";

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
export const heatDomain = (p: EventParams) => Number((p.value as number[] | undefined)?.[1] ?? -1) + 1;

/** Axis label for a year, marking the partial year. */
const yearLabel = (y: number, partial: number | null) => (y === partial ? t("trends.partialMark", { year: y }) : String(y));

const MODEL_OPACITY = 0.45;
const grid = { left: 4, right: 12, top: 16, bottom: 4, containLabel: true };

/** Axis tooltip: header with total, then colored rows largest first (non-zero, text escaped, helper series skipped). */
function axisTip(k: VizTokens, unit = "", total = true) {
  return (ps: unknown) => {
    const list = (Array.isArray(ps) ? ps : [ps]) as { seriesName?: string; value?: unknown; color?: unknown; axisValueLabel?: string }[];
    const rows = list.filter((p) => Number(p.value) > 0 && !String(p.seriesName).startsWith("_")).sort((a, b) => Number(b.value) - Number(a.value));
    const sum = rows.reduce((s, p) => s + Number(p.value), 0);
    const dot = (c: unknown) => `<i style="display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:6px;background:${typeof c === "string" ? c : k.accent}"></i>`;
    const line = (l: string, r: string, muted = false) =>
      `<div style="display:flex;justify-content:space-between;gap:16px${muted ? `;color:${k.muted};margin-bottom:4px` : ""}"><span>${l}</span><b style="font-family:${k.mono};font-weight:600;color:${k.text}">${r}</b></div>`;
    return [
      line(esc(list[0]?.axisValueLabel ?? ""), total ? num(sum) + unit : "", true),
      ...rows.map((p) => line(dot(p.color) + esc(p.seriesName), num(Number(p.value)) + unit)),
    ].join("");
  };
}

/** Diagonal stripes for the incomplete year. */
const hatch = (k: VizTokens) => ({ symbol: "rect", symbolSize: 1, dashArrayX: [1, 0], dashArrayY: [2, 3], rotation: -Math.PI / 4, color: alpha(k.hatch, 0.6) });

/** Incidents per year: stacked bars per risk type (model lighter, unlabeled neutral, partial year striped), peak and
 * "so far" callouts above the bars. */
export function perYearOption(m: YearMatrix, partial: number | null): ChartInput {
  return (k) => {
    const any = (a: number[]) => a.some((v) => v > 0);
    const item = (v: number, i: number) => (m.years[i] === partial ? { value: v, itemStyle: { decal: hatch(k) } } : v);
    const bar = (color: string, extra: Record<string, unknown> = {}) => ({
      type: "bar",
      stack: "y",
      barWidth: "62%",
      itemStyle: { color: barFill(k, color), borderColor: k.gap, borderWidth: k.dir === "editorial" ? 0.5 : 0, ...extra },
      emphasis: { focus: "series", itemStyle: glow(k, color) },
      blur: { itemStyle: { opacity: 0.15 } },
      ...stagger(30, 700),
    });
    const narrow = matchMedia("(max-width: 640px)").matches;
    const peak = m.totals.reduce((b, n, i) => (m.years[i] !== partial && n > m.totals[b] ? i : b), 0);
    const series: Record<string, unknown>[] = [
      ...(any(m.human[0]) ? [{ ...bar(k.series[0]), name: t("trends.noLabel"), data: m.human[0].map(item) }] : []),
      ...DOMAINS.filter((d) => any(m.human[d])).map((d) => ({ ...bar(k.series[d]), name: short(d), data: m.human[d].map(item) })),
      ...DOMAINS.filter((d) => any(m.model[d])).map((d) => ({ ...bar(k.series[d], { opacity: MODEL_OPACITY }), name: modelName(d), data: m.model[d].map(item) })),
      {
        type: "bar",
        name: "_note",
        stack: "y",
        silent: true,
        data: m.years.map(() => 0),
        label: {
          show: true,
          position: "top",
          distance: 6,
          align: narrow && peak >= m.years.length - 2 ? "right" : "center",
          offset: narrow && peak >= m.years.length - 2 ? [8, 0] : [0, 0],
          lineHeight: 14,
          formatter: (p: { dataIndex: number }) => {
            const i = p.dataIndex;
            if (m.years.length > 2 && i === peak && m.totals[i] > 0) return `{h|${t("trends.note.peak", { year: m.years[i] })}}\n{n|${num(m.totals[i])}}`;
            if (m.years[i] === partial && !narrow) return `{m|${t("trends.note.soFar", { year: m.years[i] })}}\n{n|${num(m.totals[i])}}`;
            return "";
          },
          rich: {
            h: { fontWeight: 600, fontSize: 11, color: k.text, fontFamily: k.font },
            m: { fontSize: 11, color: k.muted, fontFamily: k.font },
            n: { fontSize: 11, color: k.dir === "instrument" ? k.accent : k.text, fontFamily: k.mono },
          },
        },
      },
    ];
    return {
      grid: { ...grid, top: 40 },
      tooltip: {
        trigger: "axis",
        confine: true,
        axisPointer: k.dir === "instrument" ? { type: "shadow", shadowStyle: { color: alpha(k.text, 0.06) } } : { type: "line", lineStyle: { color: k.axis, type: "dashed" } },
        formatter: axisTip(k),
      },
      xAxis: { type: "category", data: m.years.map((y) => yearLabel(y, partial)), axisLabel: { formatter: (v: string) => v.slice(0, 4) } },
      yAxis: { type: "value", minInterval: 1, splitNumber: 4 },
      series,
    };
  };
}

/** Risk types over time as small multiples: one panel per type on a shared scale, soft area, peak dot. */
export function multiplesOption(m: YearMatrix, narrow: boolean): ChartInput {
  return (k) => {
    const ds = DOMAINS.filter((d) => m.years.some((_, i) => m.human[d][i] + m.model[d][i] > 0));
    const vals = (d: number) => m.years.map((_, i) => m.human[d][i] + m.model[d][i]);
    const max = Math.max(1, ...ds.flatMap(vals));
    const cols = narrow ? 2 : 4;
    const rowsN = Math.ceil(ds.length / cols);
    const rowH = 100 / rowsN;
    const pos = (i: number) => ({
      left: `${(i % cols) * (100 / cols) + 1}%`,
      width: `${100 / cols - 4}%`,
      top: `${Math.floor(i / cols) * rowH + rowH * 0.36}%`,
      height: `${rowH * 0.5}%`,
    });
    const last = m.years.length - 1;
    return {
      tooltip: { trigger: "axis", confine: true, axisPointer: { type: "line", lineStyle: { color: k.axis, type: "dashed" } }, formatter: axisTip(k, "", false) },
      title: ds.map((d, i) => {
        const v = vals(d);
        return {
          left: pos(i).left,
          top: `${Math.floor(i / cols) * rowH + 1}%`,
          text: short(d),
          subtext: t("trends.note.panel", { total: num(v.reduce((s, n) => s + n, 0)), latest: num(v[last] ?? 0), year: m.years[last] }),
          textStyle: { fontSize: 12, fontWeight: 600, color: k.text, rich: {} },
          subtextStyle: { fontSize: 11, color: k.muted, fontFamily: k.mono },
          itemGap: 3,
        };
      }),
      grid: ds.map((_, i) => ({ ...pos(i), containLabel: false })),
      xAxis: ds.map((_, i) => ({
        type: "category",
        gridIndex: i,
        boundaryGap: false,
        data: m.years.map(String),
        axisLine: { show: true, lineStyle: { color: k.axis } },
        axisLabel: { show: false },
        axisPointer: { show: true, label: { show: false } },
      })),
      yAxis: ds.map((_, i) => ({ type: "value", gridIndex: i, max, splitNumber: 2, axisLabel: { show: false }, splitLine: { lineStyle: { color: k.grid } } })),
      series: ds.map((d, i) => {
        const v = vals(d);
        const peak = v.indexOf(Math.max(...v));
        return {
          type: "line",
          name: short(d),
          xAxisIndex: i,
          yAxisIndex: i,
          smooth: 0.3,
          symbol: "none",
          data: v,
          lineStyle: { width: 1.75, color: k.series[d] },
          itemStyle: { color: k.series[d] },
          areaStyle: { color: areaFill(k, k.series[d]) },
          emphasis: { focus: "series", lineStyle: { width: 2.5 } },
          blur: { lineStyle: { opacity: 0.25 }, areaStyle: { opacity: 0.15 } },
          markPoint: {
            symbol: "circle",
            symbolSize: 6,
            silent: true,
            itemStyle: { color: k.series[d], borderColor: k.gap, borderWidth: 1.5 },
            label: { show: true, position: "top", formatter: String(m.years[peak]), fontSize: 10, color: k.muted, fontFamily: k.mono },
            data: [{ coord: [peak, v[peak]] }],
          },
          ...stagger(80, 1000),
        };
      }),
    };
  };
}

/** Year × risk type heatmap: square-root sequential ramp (small counts stay visible), values in cells, scale bar. */
export function heatOption(m: YearMatrix, partial: number | null): ChartInput {
  return (k) => {
    const cell = (d: number, i: number) => m.human[d][i] + m.model[d][i];
    const max = Math.max(1, ...DOMAINS.flatMap((d) => m.years.map((_, i) => cell(d, i))));
    const dark = k.dir === "instrument" ? k.text : k.ramp[0];
    const data = DOMAINS.flatMap((d) =>
      m.years.map((_, i) => ({ value: [i, d - 1, cell(d, i), Math.sqrt(cell(d, i))], label: { color: cell(d, i) > max * 0.3 ? dark : k.text } })),
    );
    return {
      grid: { left: 4, right: 8, top: 4, bottom: 40, containLabel: true },
      tooltip: {
        confine: true,
        formatter: (p: { value: number[] }) =>
          `<span style="color:${k.muted}">${esc(yearLabel(m.years[p.value[0]], partial))}</span><br>${esc(short(p.value[1] + 1))}: <b style="font-family:${k.mono}">${num(p.value[2])}</b>`,
      },
      xAxis: { type: "category", data: m.years.map((y) => yearLabel(y, partial)), axisLine: { show: false }, splitArea: { show: false }, axisLabel: { formatter: (v: string) => v.slice(0, 4) } },
      yAxis: { type: "category", inverse: true, data: DOMAINS.map(short), axisLine: { show: false }, axisLabel: { fontFamily: k.font, color: k.text } },
      visualMap: {
        min: 0,
        max: Math.sqrt(max),
        dimension: 3,
        orient: "horizontal",
        left: "center",
        bottom: 0,
        itemWidth: 10,
        itemHeight: 160,
        text: [num(max), "0"],
        textStyle: { color: k.muted, fontFamily: k.mono, fontSize: 10 },
        inRange: { color: k.ramp },
      },
      series: [
        {
          type: "heatmap",
          data,
          label: { show: m.years.length <= 20, fontSize: 10, fontFamily: k.mono, formatter: (p: { value: number[] }) => (p.value[2] >= max * 0.06 ? String(p.value[2]) : "") },
          itemStyle: { borderColor: k.gap, borderWidth: 2, borderRadius: 3 },
          emphasis: { itemStyle: { borderColor: k.text, borderWidth: 1.5 } },
          blur: { itemStyle: { opacity: 0.3 } },
          animationDuration: 600,
          animationDelay: (i: number) => (i % m.years.length) * 16 + Math.floor(i / m.years.length) * 40,
        },
      ],
    };
  };
}

/** Label coverage: 100% stacked columns per year (people, model, none). */
export function coverageOption(rows: CoverageRow[], partial: number | null): ChartInput {
  return (k) => {
    const share = (n: number, r: CoverageRow) => (r.total ? pct(n / r.total) : 0);
    const bar = (name: string, color: string, data: number[], extra: Record<string, unknown> = {}) => ({
      type: "bar",
      stack: "c",
      barWidth: "62%",
      name,
      data,
      itemStyle: { color: barFill(k, color), borderColor: k.gap, borderWidth: 0.5, ...extra },
      emphasis: { focus: "series" },
      ...stagger(24, 700),
    });
    return {
      grid: { ...grid, top: 32 },
      legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10, icon: "roundRect", textStyle: { color: k.muted } },
      tooltip: { trigger: "axis", confine: true, axisPointer: { type: "line", lineStyle: { color: k.axis, type: "dashed" } }, formatter: axisTip(k, "%", false) },
      xAxis: { type: "category", data: rows.map((r) => yearLabel(r.year, partial)), axisLabel: { formatter: (v: string) => v.slice(0, 4) } },
      yAxis: { type: "value", max: 100, splitNumber: 4, axisLabel: { formatter: "{value}%" } },
      series: [
        bar(t("trends.col.people"), k.accent, rows.map((r) => share(r.human_labeled, r))),
        bar(t("trends.col.model"), k.accent, rows.map((r) => share(r.model_labeled, r)), { opacity: MODEL_OPACITY }),
        bar(t("trends.col.none"), k.series[0], rows.map((r) => share(r.unlabeled, r)), { borderRadius: [2, 2, 0, 0] }),
      ],
    };
  };
}

/** Confusion matrix: color = share of the true row (recall), count in the cell, diagonal outlined. */
export function confusionOption(names: string[], matrix: number[][], narrow: boolean): ChartInput {
  return (k) => {
    const data = matrix.flatMap((row, i) => {
      const sum = row.reduce((s, n) => s + n, 0) || 1;
      return row.map((n, j) => ({
        value: [j, i, n, n / sum],
        label: { color: n / sum > 0.45 ? k.ramp[0] : k.text },
        itemStyle: i === j ? { borderColor: k.text, borderWidth: 1.5 } : undefined,
      }));
    });
    return {
      grid: { left: 4, right: 8, top: 8, bottom: 4, containLabel: true },
      tooltip: {
        confine: true,
        formatter: (p: { value: number[] }) =>
          esc(t("model.confusion.cell", { truth: names[p.value[1]], guess: names[p.value[0]], n: num(p.value[2]) })) +
          `<br><span style="color:${k.muted};font-family:${k.mono}">${pct(p.value[3])}%</span>`,
      },
      xAxis: {
        type: "category",
        data: names,
        position: "top",
        name: t("model.confusion.guess"),
        nameLocation: "middle",
        nameGap: narrow ? 70 : 52,
        axisLine: { show: false },
        axisLabel: { interval: 0, rotate: 35, fontFamily: k.font, fontSize: 10, width: 100, overflow: "truncate" },
      },
      yAxis: { type: "category", inverse: true, data: names, axisLine: { show: false }, axisLabel: { fontFamily: k.font, color: k.text, width: narrow ? 80 : 130, overflow: "truncate" } },
      visualMap: { show: false, dimension: 3, min: 0, max: 1, inRange: { color: k.ramp } },
      series: [
        {
          type: "heatmap",
          data,
          itemStyle: { borderColor: k.gap, borderWidth: 2, borderRadius: 4 },
          label: { show: true, fontFamily: k.mono, fontSize: narrow ? 9 : 11, formatter: (p: { value: number[] }) => (p.value[2] ? String(p.value[2]) : "") },
          emphasis: { itemStyle: { borderColor: k.accent, borderWidth: 2 } },
          animationDuration: 500,
          animationDelay: (i: number) => (Math.floor(i / names.length) + (i % names.length)) * 35,
        },
      ],
    };
  };
}

/** ECharts highlight payload (dispatchAction minus `type`). */
export type Highlight = Record<string, unknown>;

/** Highlight payloads for one risk type in the per-year bars and the small multiples (by series name). */
export const seriesHighlight = (d: number): Highlight[] => [{ seriesName: short(d) }, { seriesName: modelName(d) }];
/** Highlight payloads for one risk type in the heatmap (its whole row). */
export const heatHighlight = (years: number) => (d: number): Highlight[] => [
  { seriesIndex: 0, dataIndex: Array.from({ length: years }, (_, i) => (d - 1) * years + i) },
];

