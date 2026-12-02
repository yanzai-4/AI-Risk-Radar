// Unit tests for the explore helpers: param parsing, timeline shaping, reasons, top rows.
import { describe, expect, it } from "vitest";
import { parseDomain, parseReason, parseYear, shapeTimeline, slugName, topRows } from "./model";

const analytics = (rows: Record<string, unknown>[]) => ({ columns: [], rows, total: rows.length });

describe("params", () => {
  it("accepts only domains 1-7", () => {
    expect(parseDomain("3")).toBe(3);
    expect(parseDomain("0")).toBe(0);
    expect(parseDomain("12")).toBe(0);
    expect(parseDomain(null)).toBe(0);
  });
  it("accepts only years in range", () => {
    expect(parseYear("2020", 2026)).toBe(2020);
    expect(parseYear("2030", 2026)).toBeUndefined();
    expect(parseYear("20x0", 2026)).toBeUndefined();
    expect(parseYear("1900", 2026)).toBeUndefined();
  });
});

describe("shapeTimeline", () => {
  const data = analytics([
    { incident_id: 1, year: 2020, risk_domain: "2. Privacy & Security", role: "developer" },
    { incident_id: 1, year: 2020, risk_domain: "2. Privacy & Security", role: "deployer" },
    { incident_id: 2, year: 2018, risk_domain: null, role: "deployer" },
    { incident_id: 3, year: null, risk_domain: "7. AI system safety", role: "developer" },
  ]);
  it("counts each incident once across roles", () => {
    const tl = shapeTimeline(data, "all");
    expect(tl.incidents).toBe(3);
    expect(tl.years).toEqual([2018, 2020]);
    expect(tl.counts[2]).toEqual([0, 1]);
    expect(tl.counts[0]).toEqual([1, 0]);
    expect(tl.totals[7]).toBe(1);
  });
  it("filters by role", () => {
    const tl = shapeTimeline(data, "deployer");
    expect([...tl.ids].sort()).toEqual([1, 2]);
  });
});

describe("parseReason", () => {
  it("names organizations and keeps subdomains", () => {
    expect(parseReason("deployer:amazon-web")).toEqual({ kind: "deployer", value: "Amazon web" });
    expect(parseReason("subdomain:1.1. Unfair")).toEqual({ kind: "subdomain", value: "1.1. Unfair" });
    expect(parseReason("weird")).toEqual({ kind: "other", value: "weird" });
  });
});

describe("topRows", () => {
  it("drops malformed rows and falls back to slug names", () => {
    const rows = topRows(analytics([{ organization_slug: "open-ai", incidents: 4 }, { organization_slug: 3, incidents: 1 }]));
    expect(rows).toEqual([{ slug: "open-ai", name: slugName("open-ai"), incidents: 4 }]);
  });
});
