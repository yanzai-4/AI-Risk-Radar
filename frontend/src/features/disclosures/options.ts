// ECharts option builders for /labs/disclosures: vendor x key bubble matrix and disclosure lags (the timeline is the swarm stage).
import type { ChartInput } from "../../components";
import type { DisclosureStats } from "../../api/schemas";
import { t } from "../../i18n";
import { domainIndex } from "../../lib/risk";
import { alpha } from "../../lib/viz/theme";
import { darkTip, LABS_GRID, labsGlow, reveal, simpleTip } from "../labs/chart";
import { isVendor, vendorColor, vendorName, VENDORS, type Vendor } from "../labs/vendors";
import { bubbleSize, type heatCells } from "./data";

/** Short label of a matrix key: MIT domain short name, else the vendor's own category. */
export const keyLabel = (key: string): string => {
  const d = domainIndex(key);
  return d ? t(`domain.${d}.short`) : key;
};

/** Vendor x key bubble matrix: bubble area proportional to the count, vendor color with a soft glow, count beside the bubble. */
export function bubbleOption(h: ReturnType<typeof heatCells>, labels: string[], narrow: boolean): ChartInput {
  const upright = !narrow && labels.length <= 7;
  return (k) => ({
    grid: { left: 4, right: 20, top: 8, bottom: 8, containLabel: true },
    tooltip: {
      ...darkTip(k),
      confine: true,
      formatter: simpleTip(k, (p) => {
        const v = p.value as [number, number, number];
        return { title: vendorName(h.vendors[v[1]]), rows: [[labels[v[0]], String(v[2])]] };
      }),
    },
    xAxis: {
      type: "category",
      data: labels,
      position: "top",
      boundaryGap: true,
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { show: true, interval: 0, lineStyle: { color: k.grid, type: "dashed" } },
      // Upright wrapped labels or vertical ones: both stay centred on their column (slanted labels drift).
      axisLabel: upright
        ? { interval: 0, width: 66, overflow: "break", lineHeight: 12, fontSize: 10, fontFamily: k.font, color: k.text }
        : { interval: 0, rotate: 90, width: 120, overflow: "truncate", verticalAlign: "middle", fontFamily: k.font, color: k.text },
    },
    yAxis: {
      type: "category",
      inverse: true,
      data: h.vendors.map(vendorName),
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { show: true, interval: 0, lineStyle: { color: k.grid, type: "dashed" } },
      axisLabel: { fontFamily: k.font, color: (_: unknown, i: number) => vendorColor(k, h.vendors[i] ?? "openai"), fontWeight: 600 },
    },
    series: h.vendors.map((v, i) => {
      const c = vendorColor(k, v);
      return {
        type: "scatter",
        name: vendorName(v),
        data: h.cells.filter((cell) => cell[1] === i),
        symbolSize: (val: number[]) => bubbleSize(val[2], h.max),
        itemStyle: {
          color: { type: "radial", x: 0.38, y: 0.35, r: 0.7, colorStops: [{ offset: 0, color: c }, { offset: 1, color: alpha(c, 0.55) }] },
          borderColor: alpha(c, 0.9),
          borderWidth: 1,
          shadowBlur: 8,
          shadowColor: alpha(c, 0.35),
        },
        emphasis: labsGlow(c),
        label: {
          show: !narrow || labels.length <= 7,
          position: "right",
          distance: 3,
          fontFamily: k.mono,
          fontSize: 10,
          color: k.text,
          formatter: (p: { value: number[] }) => String(p.value[2]),
        },
        ...reveal(i),
      };
    }),
  });
}

/** Disclosure lag per self-reported incident (days): glowing vendor diamonds over a translucent 25th-75th percentile band. */
export function lagOption(lags: DisclosureStats["lags"], band: [number, number] | null, median: number | null, narrow: boolean): ChartInput {
  return (k) => ({
    grid: { ...LABS_GRID, top: 16 },
    tooltip: {
      ...darkTip(k),
      trigger: "item",
      confine: true,
      formatter: simpleTip(k, (p) => {
        const d = p.data as { value: [string, number]; title: string; vendor: Vendor };
        return { title: `${vendorName(d.vendor)} · ${d.value[0]}`, rows: [[d.title, t("disc.lag.days", { n: d.value[1] })]] };
      }),
    },
    xAxis: { type: "time", splitNumber: narrow ? 2 : 4, minInterval: 31 * 864e5, axisLabel: { hideOverlap: true, formatter: "{MMM} {yyyy}", fontFamily: k.font, color: k.text } },
    yAxis: { type: "value", min: 0, name: t("disc.lag.axis"), nameLocation: "middle", nameGap: 36, splitNumber: 4 },
    series: VENDORS.map((v, i) => {
      const c = vendorColor(k, v);
      return {
        type: "scatter",
        name: vendorName(v),
        symbol: "diamond",
        symbolSize: 11,
        itemStyle: { color: c, borderColor: alpha(c, 0.9), borderWidth: 0.5, shadowBlur: 8, shadowColor: alpha(c, 0.45) },
        emphasis: labsGlow(c),
        data: lags.filter((l) => isVendor(l.vendor) && l.vendor === v).map((l) => ({ value: [l.published_date, l.lag_days], title: l.title, vendor: v })),
        ...reveal(i),
        // Phones move the band text into the chart summary; the label would sit on the diamonds.
        ...(i === 0 && band
          ? {
              markArea: {
                silent: true,
                itemStyle: { color: alpha(k.accent, 0.1) },
                label: {
                  show: !narrow,
                  position: "insideTopRight",
                  offset: [0, -18],
                  color: k.muted,
                  fontFamily: k.mono,
                  fontSize: 11,
                  formatter: t("disc.lag.band", { lo: Math.round(band[0]), hi: Math.round(band[1]), median: Math.round(median ?? 0) }),
                },
                data: [[{ yAxis: band[0] }, { yAxis: band[1] }]],
              },
            }
          : {}),
      };
    }),
  });
}
