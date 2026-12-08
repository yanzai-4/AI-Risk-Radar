import { describe, expect, it } from "vitest";
import { causalMatrix, leadingLabel, legalVsAiid } from "./trends";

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

  it("keeps only the year range and fills missing years with zero", () => {
    const m = causalMatrix(
      [
        { period: "1983", value: "AI", incidents: 1 },
        { period: "2019", value: "AI", incidents: 2 },
        { period: "2022", value: "Human", incidents: 5 },
        { period: "2030", value: "AI", incidents: 9 },
      ],
      "entity",
      { from: 2019, to: 2022 },
    );
    expect(m.periods).toEqual(["2019", "2020", "2021", "2022"]);
    expect(m.counts).toEqual([[2, 0, 0, 0], [0, 0, 0, 5]]);
    expect(m.total).toBe(7);
  });
});

describe("legalVsAiid", () => {
  it("aligns months over the court range, filling gaps with zero and counting people labels only", () => {
    const s = legalVsAiid(
      [
        { month: "2025-01", total: 3 },
        { month: "2025-03", total: 7 },
      ],
      [
        { period: "2024-12", risk_domain: "3. Misinformation", label_source: "human", count: 9 },
        { period: "2025-02", risk_domain: "3. Misinformation", label_source: "human", count: 2 },
        { period: "2025-02", risk_domain: "3. Misinformation", label_source: "model", count: 5 },
      ],
    );
    expect(s).toEqual({ months: ["2025-01", "2025-02", "2025-03"], court: [3, 0, 7], aiid: [0, 2, null], partial: false });
  });

  it("marks the last month partial when the data stops before that month ends", () => {
    const dec = [{ month: "2026-12", total: 14 }];
    expect(legalVsAiid(dec, [], "2026-12-04").partial).toBe(true);
    expect(legalVsAiid(dec, [], "2026-12-31").partial).toBe(false);
    expect(legalVsAiid([{ month: "2024-02", total: 1 }], [], "2024-02-29").partial).toBe(false);
    expect(legalVsAiid(dec, [], "2026-11-30").partial).toBe(false);
    expect(legalVsAiid(dec, []).partial).toBe(false);
  });

  it("is empty without court data", () => {
    expect(legalVsAiid([], [])).toEqual({ months: [], court: [], aiid: [], partial: false });
  });
});

describe("legalVsAiid AIID cut-off", () => {
  const months = ["2026-04", "2026-05", "2026-06", "2026-07"].map((month) => ({ month, total: 1 }));
  const row = (period: string, label_source: string, count: number) => ({ period, risk_domain: "3. Misinformation", label_source, count });

  it("leaves the AIID line empty after the last month with people labels", () => {
    const s = legalVsAiid(months, [row("2026-04", "human", 2), row("2026-05", "human", 1), row("2026-06", "model", 4)]);
    expect(s.aiid).toEqual([2, 1, null, null]);
  });

  it("also stops the AIID line after the trend's partial period end", () => {
    const s = legalVsAiid(months, [row("2026-04", "human", 2), row("2026-07", "human", 1)], null, "2026-05-20");
    expect(s.aiid).toEqual([2, 0, null, null]);
  });
});

describe("leadingLabel", () => {
  const m = { periods: ["2024", "2025", "2026"], values: ["AI", "Human"], counts: [[5, 1, 9], [2, 4, 0]], total: 21 };

  it("picks the top label of the last full year, skipping the partial year", () => {
    expect(leadingLabel(m, 2026)).toEqual({ year: "2025", value: "Human" });
    expect(leadingLabel(m, null)).toEqual({ year: "2026", value: "AI" });
  });

  it("returns null when that year has no labelled incidents", () => {
    expect(leadingLabel({ ...m, counts: [[5, 0, 9], [2, 0, 0]] }, 2026)).toBeNull();
    expect(leadingLabel({ periods: [], values: [], counts: [], total: 0 }, null)).toBeNull();
  });
});
