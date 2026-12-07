import { describe, expect, it } from "vitest";
import type { VendorMetric } from "../../api/schemas";
import { causalBars, formatMetric, metricsByVendor } from "./results";

describe("causalBars", () => {
  it("orders shares largest first, ties in label order, and drops zero shares", () => {
    const bars = causalBars({ entity: { Other: 0.1, Human: 0.3, AI: 0.6 }, intent: { Unintentional: 1, Intentional: 0 }, timing: { Mystery: 0.5, "Post-deployment": 0.5 }, labelled: 12 });
    expect(bars[0]).toEqual({ dim: "entity", parts: [{ value: "AI", share: 0.6 }, { value: "Human", share: 0.3 }, { value: "Other", share: 0.1 }] });
    expect(bars[1].parts).toEqual([{ value: "Unintentional", share: 1 }]);
    expect(bars[2].parts.map((p) => p.value)).toEqual(["Post-deployment", "Mystery"]);
  });

  it("sorts by value whatever the key order of the stored object", () => {
    const bars = causalBars({ entity: { AI: 0.2, Human: 0.7, Other: 0.1 }, intent: {}, timing: {}, labelled: 3 });
    expect(bars[0].parts.map((p) => p.value)).toEqual(["Human", "AI", "Other"]);
    expect(bars[1].parts).toEqual([]);
  });
});

const metric = (over: Partial<VendorMetric>): VendorMetric =>
  ({ vendor: "openai", dataset: "d", release: "r", period_start: "2026-01-01", period_end: "2026-03-31", metric: "iwa_share", value: 0.0123, unit: "share", ...over }) as VendorMetric;

describe("metrics", () => {
  it("formats each unit", () => {
    expect(formatMetric(metric({ unit: "share", value: 0.0123 }))).toBe("1.2% of use");
    expect(formatMetric(metric({ unit: "pct", value: 44.16 }))).toBe("44.2%");
    expect(formatMetric(metric({ unit: "score", value: 0.4567 }))).toBe("score 0.46");
    expect(formatMetric(metric({ unit: "index", value: 1.234 }))).toBe("index 1.23");
  });

  it("groups metrics by vendor in vendor order", () => {
    const g = metricsByVendor([metric({ vendor: "microsoft" }), metric({ vendor: "openai" }), metric({ vendor: "microsoft", metric: "x" })]);
    expect(g.map((x) => [x.vendor, x.items.length])).toEqual([["openai", 1], ["microsoft", 2]]);
  });
});
