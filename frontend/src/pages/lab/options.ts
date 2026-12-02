// Viz lab option builders: each takes data and returns a token → option function, branching on the direction.
import { DOMAINS, type SeriesIndex } from "../../design/tokens";
import { t } from "../../i18n";
import { esc, num } from "../../lib/risk";
import { alpha, areaFill, barFill, glow, stagger, type VizTokens } from "../../lib/viz/theme";
import type { ChartOption as VizOption } from "../../components";

/** Year × risk-type counts (index 0 = no label), all label sources. */
export interface Matrix {
  years: number[];
  rows: number[][];
  totals: number[];
}

/** Short display name of a risk type (0 = unlabeled). */
export const short = (d: number): string => (d ? t(`domain.${d}.short`) : t("fx.stream.unlabeled"));

const grid = { left: 4, right: 12, top: 28, bottom: 4, containLabel: true };

/** Axis tooltip: header + colored rows (non-zero, largest first) + total. */
function axisTip(k: VizTokens) {
  return (ps: unknown) => {
    const list = (ps as { seriesName: string; value: unknown; color: unknown; axisValueLabel: string; seriesIndex: number }[]).filter(
      (p) => typeof p.value === "number" && p.value > 0 && !p.seriesName.startsWith("_"),
    );
    const total = list.reduce((s, p) => s + Number(p.value), 0);
    const dot = (c: string) => `<span style="display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:6px;background:${c}"></span>`;
    const rows = list
      .sort((a, b) => Number(b.value) - Number(a.value))
      .map((p) => `<div style="display:flex;gap:16px;justify-content:space-between"><span>${dot(k.series[(DOMAINS.find((d) => short(d) === p.seriesName) ?? 0) as SeriesIndex])}${esc(p.seriesName)}</span><b style="font-family:${k.mono}">${num(Number(p.value))}</b></div>`);
    const head = `<div style="display:flex;justify-content:space-between;gap:16px;margin-bottom:6px;color:${k.muted}"><span>${esc(list[0]?.axisValueLabel ?? "")}</span><b style="color:${k.text};font-family:${k.mono}">${num(total)}</b></div>`;
    return head + rows.join("");
  };
}

/** Incidents per year, stacked by risk type; partial year hatched; B annotates the peak and the partial year. */
export function perYear(m: Matrix, partial: number | null) {
  return (k: VizTokens): VizOption => {
    const order: number[] = [0, ...DOMAINS];
    const peakK = m.totals.indexOf(Math.max(...m.totals.filter((_, i) => m.years[i] !== partial)));
    const hatch = { symbol: "rect", symbolSize: 1, dashArrayX: [1, 0], dashArrayY: [2, 3], rotation: -Math.PI / 4, color: k.hatch };
    const series: Record<string, unknown>[] = order.map((d, si) => ({
      type: "bar",
      name: short(d),
      stack: "y",
      barWidth: "62%",
      data: m.rows[d].map((v, i) => (m.years[i] === partial ? { value: v, itemStyle: { decal: hatch } } : v)),
      itemStyle: {
        color: barFill(k, k.series[d as SeriesIndex]),
        borderColor: k.gap,
        borderWidth: k.dir === "editorial" ? 0.5 : 0,
        borderRadius: si === order.length - 1 ? [3, 3, 0, 0] : 0,
      },
      emphasis: { focus: "series", itemStyle: glow(k, k.series[d as SeriesIndex]) },
      blur: { itemStyle: { opacity: 0.15 } },
      ...stagger(30, 700),
    }));
    if (k.dir === "editorial") {
      series.push({
        type: "bar",
        name: "_total",
        stack: "y",
        silent: true,
        data: m.years.map(() => 0),
        label: {
          show: true,
          position: "top",
          distance: 6,
          fontFamily: k.mono,
          fontSize: 11,
          color: k.text,
          formatter: (p: { dataIndex: number }) => {
            const i = p.dataIndex;
            if (i === peakK) return `{b|Peak ${m.years[i]}}\n${num(m.totals[i])}`;
            if (m.years[i] === partial) return `{m|${m.years[i]} so far}\n${num(m.totals[i])}`;
            return "";
          },
          rich: { b: { fontWeight: 600, fontFamily: k.font, color: k.text, fontSize: 11 }, m: { fontFamily: k.font, color: k.muted, fontSize: 11 } },
        },
      });
    }
    return {
      grid: { ...grid, top: k.dir === "editorial" ? 44 : 16 },
      tooltip: {
        trigger: "axis",
        axisPointer: k.dir === "instrument" ? { type: "shadow", shadowStyle: { color: alpha("#ffffff", 0.05) } } : { type: "line", lineStyle: { color: k.axis, type: "dashed" } },
        formatter: axisTip(k),
      },
      xAxis: { type: "category", data: m.years.map(String), axisLabel: { interval: 1 } },
      yAxis: { type: "value", splitNumber: 4 },
      series,
    };
  };
}

/** Risk types over time: A one stacked luminous area with end labels; B small multiples, one panel per type. */
export function overTime(m: Matrix) {
  return (k: VizTokens): VizOption => {
    if (k.dir === "instrument") {
      return {
        grid: { ...grid, right: 128, top: 16 },
        tooltip: { trigger: "axis", axisPointer: { type: "line", lineStyle: { color: alpha("#ffffff", 0.35) } }, formatter: axisTip(k) },
        xAxis: { type: "category", boundaryGap: false, data: m.years.map(String), axisLabel: { interval: 2 } },
        yAxis: { type: "value", splitNumber: 4 },
        series: DOMAINS.map((d) => ({
          type: "line",
          name: short(d),
          stack: "a",
          data: m.rows[d],
          smooth: 0.35,
          symbol: "none",
          lineStyle: { width: 1.5, color: k.series[d], ...glow(k, k.series[d]) },
          areaStyle: { color: areaFill(k, k.series[d]), opacity: 1 },
          endLabel: { show: true, formatter: "{a}", color: k.series[d], fontSize: 11, distance: 8 },
          labelLayout: { moveOverlap: "shiftY" },
          emphasis: { focus: "series" },
          blur: { areaStyle: { opacity: 0.1 }, lineStyle: { opacity: 0.2 } },
          ...stagger(80, 1200),
        })),
      };
    }
    const cols = 4;
    const max = Math.max(...DOMAINS.flatMap((d) => m.rows[d]));
    const pos = (i: number) => ({ left: `${(i % cols) * 25 + 1}%`, top: `${Math.floor(i / cols) * 50 + 13}%`, width: "21%", height: "30%" });
    return {
      tooltip: { trigger: "axis", axisPointer: { type: "line", lineStyle: { color: k.axis, type: "dashed" } } },
      title: DOMAINS.map((d, i) => {
        const p = pos(i);
        const last = m.rows[d].at(-1) ?? 0;
        const sum = m.rows[d].reduce((s, n) => s + n, 0);
        return {
          left: p.left,
          top: `${Math.floor(i / cols) * 50 + 1}%`,
          text: short(d),
          subtext: `${num(sum)} total · ${num(last)} latest`,
          textStyle: { fontSize: 12, fontWeight: 600, color: k.series[d] },
          subtextStyle: { fontSize: 11, color: k.muted, fontFamily: k.mono },
          itemGap: 2,
        };
      }),
      grid: DOMAINS.map((_, i) => ({ ...pos(i), containLabel: false })),
      xAxis: DOMAINS.map((_, i) => ({ type: "category", gridIndex: i, boundaryGap: false, data: m.years.map(String), axisLabel: { show: false }, axisLine: { lineStyle: { color: k.axis } } })),
      yAxis: DOMAINS.map((_, i) => ({ type: "value", gridIndex: i, max, splitNumber: 2, axisLabel: { show: i % cols === 0, fontSize: 10 } })),
      series: DOMAINS.map((d, i) => {
        const peak = m.rows[d].indexOf(Math.max(...m.rows[d]));
        return {
          type: "line",
          name: short(d),
          xAxisIndex: i,
          yAxisIndex: i,
          smooth: 0.3,
          symbol: "none",
          data: m.rows[d],
          lineStyle: { width: 1.75, color: k.series[d] },
          areaStyle: { color: areaFill(k, k.series[d]) },
          markPoint: {
            symbol: "circle",
            symbolSize: 5,
            itemStyle: { color: k.series[d], borderColor: k.gap, borderWidth: 1.5 },
            label: { show: true, position: "top", formatter: `${m.years[peak]}`, fontSize: 10, color: k.muted, fontFamily: k.mono },
            data: [{ coord: [peak, m.rows[d][peak]] }],
          },
          ...stagger(90, 1000),
        };
      }),
    };
  };
}

/** Year × risk-type heatmap on the sequential ramp; B prints values in cells and shows the scale. */
export function heat(m: Matrix) {
  return (k: VizTokens): VizOption => {
    const max = Math.max(1, ...DOMAINS.flatMap((d) => m.rows[d]));
    const data = DOMAINS.flatMap((d, y) => m.years.map((_, x) => ({ value: [x, y, m.rows[d][x], Math.sqrt(m.rows[d][x])], label: { color: m.rows[d][x] > max * 0.3 ? k.ramp[0] : k.text } })));
    const ed = k.dir === "editorial";
    return {
      grid: { ...grid, top: 8, bottom: ed ? 36 : 4 },
      tooltip: {
        formatter: (p: { value: number[] }) => `<span style="color:${k.muted}">${m.years[p.value[0]]}</span><br>${esc(short(p.value[1] + 1))}: <b style="font-family:${k.mono}">${num(p.value[2])}</b>`,
      },
      xAxis: { type: "category", data: m.years.map(String), axisLine: { show: false }, axisLabel: { interval: 1 }, splitArea: { show: false } },
      yAxis: { type: "category", inverse: true, data: DOMAINS.map(short), axisLine: { show: false }, axisLabel: { fontFamily: k.font, color: k.text } },
      visualMap: {
        min: 0,
        max: Math.sqrt(max),
        dimension: 3,
        calculable: false,
        show: ed,
        orient: "horizontal",
        left: "center",
        bottom: 0,
        itemWidth: 10,
        itemHeight: 160,
        text: [num(max), "0"],
        formatter: (v: number) => num(Math.round(v * v)),
        textStyle: { color: k.muted, fontFamily: k.mono, fontSize: 10 },
        inRange: { color: k.ramp },
      },
      series: [
        {
          type: "heatmap",
          data,
          itemStyle: { borderColor: k.gap, borderWidth: 2, borderRadius: 3 },
          label: { show: ed, fontSize: 9, fontFamily: k.mono, formatter: (p: { value: number[] }) => (p.value[2] >= max * 0.08 ? String(p.value[2]) : "") },
          emphasis: { itemStyle: { borderColor: ed ? k.text : k.glow, borderWidth: 1.5, ...glow(k, k.accent) } },
          animationDuration: 600,
          animationDelay: (i: number) => (i % m.years.length) * 18 + Math.floor(i / m.years.length) * 40,
        },
      ],
    };
  };
}

/** Confusion matrix: color = share of the true row (recall), text = count; diagonal outlined. */
export function confusion(labels: string[], matrix: number[][]) {
  return (k: VizTokens): VizOption => {
    const names = labels.map((l) => short(Number(l.slice(0, 1))));
    const data = matrix.flatMap((row, i) => {
      const sum = row.reduce((s, n) => s + n, 0) || 1;
      return row.map((n, j) => ({
        value: [j, i, n, n / sum],
        label: { color: n / sum > 0.5 ? k.ramp[0] : k.text },
        itemStyle: i === j ? { borderColor: k.dir === "instrument" ? k.glow : k.text, borderWidth: 1.5 } : undefined,
      }));
    });
    return {
      grid: { left: 4, right: 8, top: 8, bottom: 4, containLabel: true },
      tooltip: {
        formatter: (p: { value: number[] }) =>
          `True <b>${esc(names[p.value[1]])}</b><br>Guessed <b>${esc(names[p.value[0]])}</b><br><span style="font-family:${k.mono}">${num(p.value[2])} · ${Math.round(p.value[3] * 100)}%</span>`,
      },
      xAxis: { type: "category", data: names, position: "top", axisLine: { show: false }, axisLabel: { interval: 0, rotate: 30, fontFamily: k.font, fontSize: 10 } },
      yAxis: { type: "category", inverse: true, data: names, axisLine: { show: false }, axisLabel: { fontFamily: k.font, color: k.text } },
      visualMap: { show: false, dimension: 3, min: 0, max: 1, inRange: { color: k.ramp } },
      series: [
        {
          type: "heatmap",
          data,
          itemStyle: { borderColor: k.gap, borderWidth: 2, borderRadius: 4 },
          label: {
            show: true,
            fontFamily: k.mono,
            fontSize: 11,
            formatter: (p: { value: number[] }) => (p.value[2] ? String(p.value[2]) : ""),
          },
          emphasis: { itemStyle: glow(k, k.accent) },
          animationDuration: 500,
          animationDelay: (i: number) => (Math.floor(i / names.length) + (i % names.length)) * 35,
        },
      ],
    };
  };
}
