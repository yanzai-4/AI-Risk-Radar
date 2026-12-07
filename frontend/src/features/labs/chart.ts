// Shared bits for the AI labs and extras charts: narrow-screen check, grid, a last-point callout that stays inside the
// plot (right-aligned), and a plain tooltip.
import { esc } from "../../lib/risk";
import type { VizTokens } from "../../lib/viz/theme";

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
