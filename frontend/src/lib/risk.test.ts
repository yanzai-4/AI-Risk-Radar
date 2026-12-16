import { describe, expect, it } from "vitest";
import { MODEL_WEIGHT, SIMILAR_WEIGHT, scoreParts } from "./risk";

describe("scoreParts", () => {
  it("splits a score by the API weights", () => {
    const score = MODEL_WEIGHT * 0.4 + SIMILAR_WEIGHT * 0.2;
    const parts = scoreParts(score, 0.4, 0.2);
    expect(parts.model).toBeCloseTo(MODEL_WEIGHT * 0.4);
    expect(parts.similar).toBeCloseTo(SIMILAR_WEIGHT * 0.2);
  });

  it("gives the whole score to similar incidents when there is no model", () => {
    expect(scoreParts(0.3, null, 0.3)).toEqual({ model: 0, similar: 0.3 });
  });

  it("keeps the parts adding up to a score stored with other weights", () => {
    const parts = scoreParts(0.3, 0.4, 0.2);
    expect(parts.model + parts.similar).toBeCloseTo(0.3);
  });

  it("returns empty parts for a zero score", () => {
    expect(scoreParts(0, 0, 0)).toEqual({ model: 0, similar: 0 });
  });
});
