// Chart theme + palette for the two viz directions. Colors come only from the `--v-*` tokens in design/viz.css,
// read on the chart host so the CSS scope (.viz-instrument / .viz-editorial) picks the direction.
import type { SeriesIndex } from "../../design/tokens";

/** Visual direction: A instrument (dark glass) or B editorial (light, annotated). */
export type VizDirection = "instrument" | "editorial";

/** CSS scope class of a direction. */
export const vizClass = (dir: VizDirection): string => `viz-${dir}`;

/** Resolved token palette for one chart host. */
export interface VizTokens {
  dir: VizDirection;
  series: Record<SeriesIndex | 0, string>;
  ramp: string[];
  panel: string;
  text: string;
  muted: string;
  grid: string;
  axis: string;
  accent: string;
  glow: string;
  gap: string;
  tip: string;
  tipLine: string;
  hatch: string;
  font: string;
  mono: string;
}

let probe: CanvasRenderingContext2D | null = null;

/** Resolve any CSS color (incl. color-mix) to #rrggbb or rgba() so ECharts and alpha() can use it. */
function solid(color: string): string {
  if (!color || /^#[0-9a-f]{6}$/i.test(color)) return color;
  probe ??= document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  if (!probe) return color;
  probe.clearRect(0, 0, 1, 1);
  probe.fillStyle = color;
  probe.fillRect(0, 0, 1, 1);
  const [r, g, b, a] = probe.getImageData(0, 0, 1, 1).data;
  if (a === 255) return `#${((1 << 24) | (r << 16) | (g << 8) | b).toString(16).slice(1)}`;
  return `rgba(${r}, ${g}, ${b}, ${(a / 255).toFixed(3)})`;
}

/** Read the `--v-*` tokens visible at `el` (direction comes from the nearest .viz-instrument ancestor, else editorial). */
export function readViz(el: Element): VizTokens {
  const cs = getComputedStyle(el);
  const raw = (name: string) => cs.getPropertyValue(`--${name}`).trim();
  const v = (name: string) => solid(raw(name));
  return {
    dir: el.closest(".viz-instrument") ? "instrument" : "editorial",
    series: { 0: v("v-none"), 1: v("v-1"), 2: v("v-2"), 3: v("v-3"), 4: v("v-4"), 5: v("v-5"), 6: v("v-6"), 7: v("v-7") },
    ramp: [0, 1, 2, 3, 4, 5].map((i) => v(`v-ramp-${i}`)),
    panel: v("v-panel"),
    text: v("v-text"),
    muted: v("v-muted"),
    grid: v("v-grid"),
    axis: v("v-axis"),
    accent: v("v-accent"),
    glow: v("v-glow"),
    gap: v("v-gap"),
    tip: v("v-tip"),
    tipLine: v("v-tip-line"),
    hatch: v("v-hatch"),
    font: raw("f-ui") || "system-ui",
    mono: raw("f-mono") || "monospace",
  };
}

/** ECharts theme object for a token set: quiet axes, hairline grid, tabular mono numbers, glass tooltip. */
export function vizTheme(k: VizTokens): Record<string, unknown> {
  const axis = {
    axisLine: { show: false, lineStyle: { color: k.axis } },
    axisTick: { show: false },
    axisLabel: { color: k.muted, fontSize: 11, fontFamily: k.mono },
    splitLine: { lineStyle: { color: k.grid, type: k.dir === "editorial" ? "solid" : [2, 4] } },
    nameTextStyle: { color: k.muted, fontSize: 11 },
  };
  return {
    color: ([1, 2, 3, 4, 5, 6, 7] as SeriesIndex[]).map((i) => k.series[i]),
    backgroundColor: "transparent",
    textStyle: { fontFamily: k.font, color: k.text },
    legend: { textStyle: { color: k.muted } },
    tooltip: {
      backgroundColor: k.tip,
      borderColor: k.tipLine,
      borderWidth: 1,
      padding: [8, 10],
      textStyle: { color: k.text, fontSize: 12, fontFamily: k.font },
      extraCssText: `border-radius: 8px; box-shadow: var(--shadow-pop); backdrop-filter: blur(8px); font-variant-numeric: tabular-nums;`,
    },
    categoryAxis: { ...axis, axisLine: { show: true, lineStyle: { color: k.axis } } },
    valueAxis: axis,
    timeAxis: axis,
  };
}

/** Add an alpha (0..1) to a #rrggbb color. */
export function alpha(hex: string, a: number): string {
  const h = hex.replace("#", "");
  if (h.length !== 6) return hex;
  const n = parseInt(h, 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
}

/** Vertical linear gradient (top → bottom) for ECharts fills. */
export function vGradient(top: string, bottom: string) {
  return { type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: top }, { offset: 1, color: bottom }] };
}

/** Area fill per direction: luminous fade on glass (A), soft fade to white (B). */
export function areaFill(k: VizTokens, color: string) {
  return k.dir === "instrument" ? vGradient(alpha(color, 0.55), alpha(color, 0.02)) : vGradient(alpha(color, 0.32), alpha(color, 0));
}

/** Bar fill per direction: bright top fading down (A), flat (B). */
export function barFill(k: VizTokens, color: string) {
  return k.dir === "instrument" ? vGradient(color, alpha(color, 0.45)) : color;
}

/** Glow shadow for hover/emphasis (A only). */
export function glow(k: VizTokens, color: string) {
  return k.dir === "instrument" ? { shadowBlur: 14, shadowColor: alpha(color, 0.75) } : {};
}

/** Staggered draw-in entrance for series/items. */
export const stagger = (step: number, duration = 800) => ({
  animationDuration: duration,
  animationEasing: "cubicOut" as const,
  animationDelay: (i: number) => i * step,
});
