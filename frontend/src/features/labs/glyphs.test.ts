import { describe, expect, it } from "vitest";
import { glyphPath, KIND_GLYPH } from "./glyphs";

describe("glyphPath", () => {
  it("draws a diamond with its corners on the axes", () => {
    expect(glyphPath("diamond", 10, 10, 4)).toBe("M10 6L14 10L10 14L6 10Z");
  });

  it("puts every triangle corner on the circle of radius r", () => {
    const nums = glyphPath("triangle", 10, 20, 5).match(/-?[\d.]+(e-?\d+)?/g)!.map(Number);
    expect(nums).toHaveLength(6);
    for (let i = 0; i < 6; i += 2) expect(Math.abs(Math.hypot(nums[i] - 10, nums[i + 1] - 20) - 5)).toBeLessThan(1e-9);
  });

  it("draws a circle as two arcs", () => {
    expect(glyphPath("circle", 10, 10, 4)).toBe("M6 10a4 4 0 1 0 8 0a4 4 0 1 0 -8 0Z");
  });
});

describe("KIND_GLYPH", () => {
  it("maps notices to triangles", () => {
    expect(KIND_GLYPH.notice).toBe("triangle");
  });
});
