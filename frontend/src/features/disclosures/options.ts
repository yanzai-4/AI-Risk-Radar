// ECharts option builders for /labs/disclosures: timeline (shape = kind), vendor x key heatmap, disclosure lags.
import type { ChartInput } from "../../components";
import type { DisclosureStats } from "../../api/schemas";
import { t } from "../../i18n";
import { domainIndex } from "../../lib/risk";
import { LABS_GRID, simpleTip } from "../labs/chart";
import { isVendor, vendorColor, vendorName, VENDORS, type Vendor } from "../labs/vendors";
import type { heatCells, timelinePoints } from "./data";

/** Marker shape per disclosure kind. */
export const KIND_SYMBOL: Record<string, string> = { threat_case: "circle", self_incident: "diamond", notice: "triangle" };
const KIND_OFFSET: Record<string, number> = { threat_case: -0.2, self_incident: 0, notice: 0.2 };

/** Short label of a heatmap key: MIT domain short name, else the vendor's own category. */
export const keyLabel = (key: string): string => {
  const d = domainIndex(key);
  return d ? t(`domain.${d}.short`) : key;
};

/** Timeline: x = publish date, one row per vendor (color), marker shape = kind. */
export function timelineOption(points: ReturnType<typeof timelinePoints>, narrow: boolean): ChartInput {
  return (k) => ({
    grid: { ...LABS_GRID, top: 12, left: 8 },
    tooltip: {
      trigger: "item",
      confine: true,
      formatter: simpleTip(k, (p) => {
        const d = p.data as { value: [string, number]; title: string; kind: string; vendor: Vendor };
        return { title: `${vendorName(d.vendor)} · ${d.value[0]}`, rows: [[d.title, t(`disc.kind.${d.kind}`)]] };
      }),
    },
    xAxis: { type: "time", splitNumber: narrow ? 3 : 6 },
    yAxis: {
      type: "value",
      min: -0.6,
      max: VENDORS.length - 0.4,
      inverse: true,
      interval: 1,
      splitLine: { show: false },
      axisLabel: { formatter: (v: number) => (Number.isInteger(v) && VENDORS[v] ? vendorName(VENDORS[v]) : ""), fontFamily: k.font, color: k.text },
    },
    series: VENDORS.map((v, row) => ({
      type: "scatter",
      name: vendorName(v),
      symbolSize: narrow ? 7 : 9,
      itemStyle: { color: vendorColor(k, v), borderColor: k.gap, borderWidth: 0.5, opacity: 0.9 },
      emphasis: { focus: "series" },
      data: points
        .filter((p) => p.vendor === v)
        .map((p) => ({ value: [p.date, row + (KIND_OFFSET[p.kind] ?? 0)], symbol: KIND_SYMBOL[p.kind] ?? "circle", title: p.title, kind: p.kind, vendor: p.vendor })),
    })),
  });
}

/** Vendor x key heatmap on the sequential ramp; counts in cells when there is room. */
export function heatOption(h: ReturnType<typeof heatCells>, labels: string[], narrow: boolean): ChartInput {
  return (k) => ({
    grid: { left: 4, right: 8, top: 8, bottom: 8, containLabel: true },
    tooltip: {
      confine: true,
      formatter: simpleTip(k, (p) => {
        const v = p.value as [number, number, number];
        return { title: vendorName(h.vendors[v[1]]), rows: [[labels[v[0]], String(v[2])]] };
      }),
    },
    xAxis: { type: "category", data: labels, position: "top", axisLine: { show: false }, axisLabel: { interval: 0, rotate: narrow ? 50 : 30, width: 110, overflow: "truncate", fontFamily: k.font } },
    yAxis: { type: "category", inverse: true, data: h.vendors.map(vendorName), axisLine: { show: false }, axisLabel: { fontFamily: k.font, color: k.text } },
    visualMap: { show: false, min: 0, max: Math.max(1, h.max), inRange: { color: k.ramp } },
    series: [
      {
        type: "heatmap",
        data: h.cells,
        itemStyle: { borderColor: k.gap, borderWidth: 2, borderRadius: 3 },
        label: {
          show: !narrow || labels.length <= 7,
          fontFamily: k.mono,
          fontSize: 10,
          formatter: (p: { value: number[] }) => String(p.value[2]),
          color: k.text,
        },
        emphasis: { itemStyle: { borderColor: k.text, borderWidth: 1.5 } },
        animationDuration: 500,
      },
    ],
  });
}

/** Disclosure lag per self-reported incident (days), vendor colors, dashed median line labeled inside the plot. */
export function lagOption(lags: DisclosureStats["lags"], median: number | null): ChartInput {
  return (k) => ({
    grid: { ...LABS_GRID, top: 16 },
    tooltip: {
      trigger: "item",
      confine: true,
      formatter: simpleTip(k, (p) => {
        const d = p.data as { value: [string, number]; title: string; vendor: Vendor };
        return { title: `${vendorName(d.vendor)} · ${d.value[0]}`, rows: [[d.title, t("disc.lag.days", { n: d.value[1] })]] };
      }),
    },
    xAxis: { type: "time" },
    yAxis: { type: "value", min: 0, name: t("disc.lag.axis"), nameLocation: "middle", nameGap: 36, splitNumber: 4 },
    series: VENDORS.map((v, i) => ({
      type: "scatter",
      name: vendorName(v),
      symbol: "diamond",
      symbolSize: 10,
      itemStyle: { color: vendorColor(k, v), borderColor: k.gap, borderWidth: 0.5 },
      data: lags.filter((l) => isVendor(l.vendor) && l.vendor === v).map((l) => ({ value: [l.published_date, l.lag_days], title: l.title, vendor: v })),
      ...(i === 0 && median != null
        ? {
            markLine: {
              silent: true,
              symbol: "none",
              lineStyle: { color: k.muted, type: "dashed" },
              label: { position: "insideEndTop", color: k.muted, fontFamily: k.mono, fontSize: 11, formatter: t("disc.lag.median", { days: Math.round(median) }) },
              data: [{ yAxis: median }],
            },
          }
        : {}),
    })),
  });
}
