// Disclosure kind glyph as a 12 px inline SVG, shared by the disclosures page and the results page vendor cards.
import type { JSX } from "react";
import { KIND_GLYPH, glyphPath } from "./glyphs";

/** Disclosure kind glyph (circle, diamond, triangle) in `color`; the triangle is nudged down to sit on the optical centre. */
export function KindGlyph({ kind, color = "currentColor", className }: { kind: string; color?: string; className?: string }): JSX.Element {
  const shape = KIND_GLYPH[kind as keyof typeof KIND_GLYPH] ?? "circle";
  return (
    <svg className={className} width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
      <path d={glyphPath(shape, 6, shape === "triangle" ? 6.8 : 6, shape === "circle" ? 4.5 : 5.5)} fill={color} />
    </svg>
  );
}
