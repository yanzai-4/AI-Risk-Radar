// Pure geometry for the small SVG gauges (Gauges.tsx); not named gauges.ts because that collides with Gauges.tsx on case-insensitive file systems.

/** Round to 3 decimals and drop trailing zeros, so paths stay short and stable. */
const n = (v: number): string => String(Math.round(v * 1000) / 1000 + 0);

/** SVG arc path from angle a0 to a1 (radians, 0 = 12 o'clock, clockwise) on a circle (cx, cy, r). */
export function arcPath(cx: number, cy: number, r: number, a0: number, a1: number): string {
  const pt = (a: number) => `${n(cx + r * Math.sin(a))} ${n(cy - r * Math.cos(a))}`;
  const large = a1 - a0 > Math.PI ? 1 : 0;
  return `M ${pt(a0)} A ${n(r)} ${n(r)} 0 ${large} 1 ${pt(a1)}`;
}

/** Clamp v into [0, 1] (NaN -> 0). */
export function unit(v: number): number {
  return Number.isNaN(v) ? 0 : Math.min(1, Math.max(0, v));
}
