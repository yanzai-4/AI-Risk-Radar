import { describe, expect, it } from "vitest";
import { causalMatrix, legalVsAiid } from "./trends";

describe("causalMatrix", () => {
  it("builds period x label counts in the fixed label order, ignoring bad rows", () => {
    const m = causalMatrix(
      [
        { period: "2021", value: "Human", incidents: 2 },
        { period: "2020", value: "AI", incidents: 3 },
        { period: "2021", value: "AI", incidents: 4 },
        { period: "2021", value: "Other", incidents: 1 },
        { period: 2021, value: null, incidents: "x" },
      ],
      "entity",
    );
    expect(m.periods).toEqual(["2020", "2021"]);
    expect(m.values).toEqual(["AI", "Human", "Other"]);
    expect(m.counts).toEqual([[3, 4], [0, 2], [0, 1]]);
    expect(m.total).toBe(10);
  });

  it("is empty without rows", () => {
    expect(causalMatrix(undefined, "intent")).toEqual({ periods: [], values: [], counts: [], total: 0 });
  });
});

describe("legalVsAiid", () => {
  it("aligns months over the court range, filling gaps with zero and counting people labels only", () => {
    const s = legalVsAiid(
      [
        { month: "2025-01", total: 3, by_party: {}, by_category: {} },
        { month: "2025-03", total: 7, by_party: {}, by_category: {} },
      ],
      [
        { period: "2024-12", risk_domain: "3. Misinformation", label_source: "human", count: 9 },
        { period: "2025-02", risk_domain: "3. Misinformation", label_source: "human", count: 2 },
        { period: "2025-02", risk_domain: "3. Misinformation", label_source: "model", count: 5 },
      ],
    );
    expect(s).toEqual({ months: ["2025-01", "2025-02", "2025-03"], court: [3, 0, 7], aiid: [0, 2, 0] });
  });

  it("is empty without court data", () => {
    expect(legalVsAiid([], [])).toEqual({ months: [], court: [], aiid: [] });
  });
});
