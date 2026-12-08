// Disclosure kind glyphs shared by the swarm, result cards and company timelines (SVG path and canvas forms).

/** A glyph shape. */
export type GlyphShape = "circle" | "diamond" | "triangle";

/** Disclosure kind -> glyph shape (same in swarm, result cards and company timelines). */
export const KIND_GLYPH: Readonly<Record<"threat_case" | "self_incident" | "notice", GlyphShape>> = Object.freeze({
  threat_case: "circle",
  self_incident: "diamond",
  notice: "triangle",
});

/** Corners of an upward triangle inscribed in the circle (x, y, r). */
function triangle(x: number, y: number, r: number): [number, number][] {
  return [0, 1, 2].map((i) => {
    const a = -Math.PI / 2 + (i * 2 * Math.PI) / 3;
    return [x + r * Math.cos(a), y + r * Math.sin(a)];
  });
}

/** SVG path `d` of a glyph of radius r centered at (x, y). */
export function glyphPath(shape: GlyphShape, x: number, y: number, r: number): string {
  if (shape === "diamond") return `M${x} ${y - r}L${x + r} ${y}L${x} ${y + r}L${x - r} ${y}Z`;
  if (shape === "triangle") {
    const [a, b, c] = triangle(x, y, r);
    return `M${a[0]} ${a[1]}L${b[0]} ${b[1]}L${c[0]} ${c[1]}Z`;
  }
  return `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0Z`;
}

/** Draw a glyph on a 2D canvas context (fill with the current fillStyle). */
export function drawGlyph(ctx: CanvasRenderingContext2D, shape: GlyphShape, x: number, y: number, r: number): void {
  ctx.beginPath();
  if (shape === "circle") ctx.arc(x, y, r, 0, Math.PI * 2);
  else {
    const pts: [number, number][] =
      shape === "diamond" ? [[x, y - r], [x + r, y], [x, y + r], [x - r, y]] : triangle(x, y, r);
    ctx.moveTo(pts[0][0], pts[0][1]);
    for (const [px, py] of pts.slice(1)) ctx.lineTo(px, py);
    ctx.closePath();
  }
  ctx.fill();
}
