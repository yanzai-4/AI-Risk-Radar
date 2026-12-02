import { describe, expect, it } from "vitest";
import { activeFilterCount, byDomain, parseFilters, writeFilters, yearMatrix, type TrendRow } from "./data";

const rows: TrendRow[] = [
  { period: "2020", risk_domain: "1. Discrimination and Toxicity", label_source: "human", count: 3 },
  { period: "2020", risk_domain: "4. Malicious Actors & Misuse", label_source: "model", count: 2 },
  { period: "2021", risk_domain: "4. Malicious Actors & Misuse", label_source: "human", count: 5 },
  { period: "2021", risk_domain: "Unlabeled", label_source: "none", count: 4 },
  { period: "2011", risk_domain: "1. Discrimination and Toxicity", label_source: "human", count: 9 },
];

describe("filters in the URL", () => {
  it("round-trips non-default filters and drops defaults", () => {
    const f = parseFilters(new URLSearchParams("from=2018&to=2022&risk=4,1,4&model=1&role=deployer"));
    expect(f).toEqual({ from: 2018, to: 2022, risks: [1, 4], model: true, role: "deployer" });
    expect(writeFilters(f).toString()).toBe("from=2018&to=2022&risk=1%2C4&model=1&role=deployer");
    expect(writeFilters(parseFilters(new URLSearchParams())).toString()).toBe("");
  });

  it("rejects junk and swaps a reversed range", () => {
    const f = parseFilters(new URLSearchParams("from=2024&to=2019&risk=0,9,x,3&model=yes&role=boss"));
    expect(f).toEqual({ from: 2019, to: 2024, risks: [3], model: false, role: "developer" });
    expect(parseFilters(new URLSearchParams("from=99999")).from).toBe(2012);
    expect(activeFilterCount(f)).toBe(3);
  });
});

describe("yearMatrix", () => {
  const base = { from: 2020, to: null, risks: [], model: false, role: "developer" } as const;

  it("counts people labels and unlabeled, hides model labels unless asked", () => {
    const m = yearMatrix(rows, { ...base, risks: [] }, 2021);
    expect(m.years).toEqual([2020, 2021]);
    expect(m.totals).toEqual([3, 9]);
    expect(m.human[0]).toEqual([0, 4]);
    const withModel = yearMatrix(rows, { ...base, risks: [], model: true }, 2021);
    expect(withModel.model[4]).toEqual([2, 0]);
    expect(withModel.total).toBe(14);
  });

  it("keeps only selected risk types (and drops unlabeled)", () => {
    const m = yearMatrix(rows, { ...base, risks: [4], model: true }, 2021);
    expect(m.totals).toEqual([2, 5]);
    expect(byDomain(m)).toEqual([{ d: 4, human: 5, model: 2, count: 7 }]);
  });
});
