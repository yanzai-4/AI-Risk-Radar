import { describe, expect, it } from "vitest";
import { arcPath, unit } from "./gaugeGeometry";

describe("arcPath", () => {
  it("draws a clockwise half circle from 12 to 6 o'clock", () => {
    expect(arcPath(50, 50, 40, 0, Math.PI)).toBe("M 50 10 A 40 40 0 0 1 50 90");
  });

  it("sets the large-arc flag past half a turn", () => {
    expect(arcPath(50, 50, 40, 0, Math.PI * 1.5).split(" ")[7]).toBe("1");
    expect(arcPath(50, 50, 40, 0, Math.PI / 2).split(" ")[7]).toBe("0");
  });
});

describe("unit", () => {
  it("clamps into [0, 1] and maps NaN to 0", () => {
    expect(unit(Number.NaN)).toBe(0);
    expect(unit(1.7)).toBe(1);
    expect(unit(-2)).toBe(0);
    expect(unit(0.25)).toBe(0.25);
  });
});
