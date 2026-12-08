import { describe, expect, it } from "vitest";
import { equalEarth, fitBox } from "./geo";

describe("equalEarth", () => {
  it("maps the origin to the origin", () => {
    const [x, y] = equalEarth(0, 0);
    expect(x).toBeCloseTo(0, 12);
    expect(y).toBeCloseTo(0, 12);
  });

  it("is symmetric about the prime meridian and the equator", () => {
    for (const [lon, lat] of [[30, 40], [120, -50], [179, 89]]) {
      const [x, y] = equalEarth(lon, lat);
      expect(equalEarth(-lon, lat)[0]).toBeCloseTo(-x, 12);
      expect(equalEarth(lon, -lat)[1]).toBeCloseTo(-y, 12);
    }
  });

  it("puts the antimeridian on the equator at about 2.7066", () => {
    expect(Math.abs(equalEarth(180, 0)[0] - 2.7066)).toBeLessThan(1e-3);
  });

  it("grows |y| with |lat|", () => {
    let prev = -1;
    for (let lat = 0; lat <= 90; lat += 5) {
      const y = Math.abs(equalEarth(10, lat)[1]);
      expect(y).toBeGreaterThan(prev);
      prev = y;
    }
  });
});

describe("fitBox", () => {
  it("fits every corner of [-180,180] x [-60,90] inside the padded canvas", () => {
    for (const [w, h, pad] of [[1000, 500, 10], [358, 420, 8], [400, 900, 0]]) {
      const f = fitBox(w, h, pad);
      for (const [lon, lat] of [[-180, 90], [180, 90], [-180, -60], [180, -60], [-180, 0], [180, 0]]) {
        const [x, y] = f.project(lon, lat);
        expect(x).toBeGreaterThanOrEqual(pad - 1e-9);
        expect(x).toBeLessThanOrEqual(w - pad + 1e-9);
        expect(y).toBeGreaterThanOrEqual(pad - 1e-9);
        expect(y).toBeLessThanOrEqual(h - pad + 1e-9);
      }
    }
  });

  it("puts north at the top", () => {
    const f = fitBox(800, 400, 0);
    expect(f.project(0, 60)[1]).toBeLessThan(f.project(0, -30)[1]);
  });
});
