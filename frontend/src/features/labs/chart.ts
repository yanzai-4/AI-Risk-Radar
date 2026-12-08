// Shared bits for the AI labs and extras charts: narrow-screen check, grid, a last-point callout that stays inside the
// plot (right-aligned), and a plain tooltip.
import { esc } from "../../lib/risk";
import { alpha, stagger, vGradient, type VizTokens } from "../../lib/viz/theme";

/** True on phone-width screens (read once per render; charts rebuild on navigation). */
export const isNarrow = (): boolean => typeof matchMedia !== "undefined" && matchMedia("(max-width: 640px)").matches;

/** Default grid: labels inside the box, room on top for callouts. */
export const LABS_GRID = { left: 4, right: 12, top: 28, bottom: 4, containLabel: true } as const;

/** Format a 0-100 number as a percent with at most one decimal. */
export const pct1 = (x: number): string => `${Math.round(x * 10) / 10}%`;

/** Series label config that shows `text` on the last of `n` points only, right-aligned above it (never past the plot's right edge). */
export function lastLabel(n: number, text: string, k: VizTokens) {
  return {
    show: true,
    position: "top" as const,
    align: "right" as const,
    distance: 6,
    fontSize: 11,
    fontFamily: k.mono,
    color: k.text,
    formatter: (p: { dataIndex: number }) => (n > 0 && p.dataIndex === n - 1 ? text : ""),
  };
}

/** Item tooltip: escaped title line, then `fmt(params)` rows (already escaped by the caller). */
export function simpleTip(k: VizTokens, fmt: (p: Record<string, unknown>) => { title: string; rows: [string, string][] }) {
  return (raw: unknown) => {
    const p = (Array.isArray(raw) ? raw[0] : raw) as Record<string, unknown>;
    const { title, rows } = fmt(p);
    const line = (l: string, r: string) =>
      `<div style="display:flex;justify-content:space-between;gap:16px"><span>${esc(l)}</span><b style="font-family:${k.mono};font-weight:600">${esc(r)}</b></div>`;
    return `<div style="color:${k.muted};margin-bottom:4px">${esc(title)}</div>${rows.map(([l, r]) => line(l, r)).join("")}`;
  };
}

/** True when the user (system setting or a `data-motion="reduced"` ancestor of the root) asked for less motion. */
const reducedMotion = (): boolean =>
  (typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches) ||
  (typeof document !== "undefined" && document.querySelector('[data-motion="reduced"]') !== null);

/** Read one CSS custom property from the document root (empty outside a browser). */
const rootVar = (name: string): string =>
  typeof document === "undefined" ? "" : getComputedStyle(document.documentElement).getPropertyValue(name).trim();

/** Gradient bar fill + rounded data end for light cards and stages (top/right = full color, base = 40% alpha). */
export function labsBar(color: string, horizontal = false): { color: object; borderRadius: number[] } {
  if (!horizontal) return { color: vGradient(color, alpha(color, 0.4)), borderRadius: [3, 3, 0, 0] };
  return {
    color: { type: "linear", x: 1, y: 0, x2: 0, y2: 0, colorStops: [{ offset: 0, color }, { offset: 1, color: alpha(color, 0.4) }] },
    borderRadius: [0, 3, 3, 0],
  };
}

/** Emphasis glow for bars/points: series focus plus a soft colored shadow. */
export function labsGlow(color: string): { focus: "series"; itemStyle: { shadowBlur: number; shadowColor: string } } {
  return { focus: "series", itemStyle: { shadowBlur: 12, shadowColor: alpha(color, 0.6) } };
}

/** Area under a line: 18% alpha at the line fading to 0. */
export function labsArea(color: string): { color: object } {
  return { color: vGradient(alpha(color, 0.18), alpha(color, 0)) };
}

/** Line series props that draw only the last point, as a glowing dot. */
export function endDot(n: number, color: string): Record<string, unknown> {
  return {
    showSymbol: true,
    symbol: "circle",
    symbolSize: (_v: unknown, p: { dataIndex: number }) => (n > 0 && p.dataIndex === n - 1 ? 8 : 0),
    itemStyle: { color, shadowBlur: 10, shadowColor: alpha(color, 0.8) },
  };
}

/** Dark translucent tooltip matching the stage .fx-tip (reads --c-stage-* on the document root). */
export function darkTip(k: VizTokens): Record<string, unknown> {
  const bg = rootVar("--c-stage-2");
  return {
    backgroundColor: `color-mix(in oklab, ${bg} 92%, transparent)`,
    borderColor: rootVar("--c-stage-line"),
    borderWidth: 1,
    textStyle: { color: rootVar("--c-stage-text"), fontFamily: k.font, fontSize: 12 },
    extraCssText: "backdrop-filter:blur(8px);border-radius:8px",
  };
}

/** One-time entrance: 600 ms cubicOut, series i starts 30·i ms later, items 8 ms apart (off under reduced motion). */
export function reveal(i = 0): Record<string, unknown> {
  if (reducedMotion()) return { animation: false };
  const base = stagger(8, 600);
  return { ...base, animationDelay: (j: number) => i * 30 + base.animationDelay(j) };
}
