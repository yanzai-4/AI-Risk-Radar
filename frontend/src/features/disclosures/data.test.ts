import { describe, expect, it } from "vitest";
import type { DisclosureRef } from "../../api/schemas";
import type { SafetyCardEntry } from "../../data/labsSchemas";
import {
  domainKeys,
  heatCells,
  contrast,
  latestCards,
  rampColor,
  readableOn,
  medianLag,
  mergeAttribution,
  parseDisclosureFilters,
  timelinePoints,
  toDisclosureQuery,
  topCategoryKeys,
  writeDisclosureFilters,
} from "./data";

describe("filters in the URL", () => {
  it("round-trips non-default filters and drops defaults", () => {
    const f = parseDisclosureFilters(new URLSearchParams("vendor=meta,openai,meta&kind=self_incident&risk=4&q=%20phishing%20"));
    expect(f).toEqual({ vendors: ["openai", "meta"], kind: "self_incident", domain: 4, query: "phishing" });
    expect(writeDisclosureFilters(f).toString()).toBe("vendor=openai%2Cmeta&kind=self_incident&risk=4&q=phishing");
    expect(writeDisclosureFilters(parseDisclosureFilters(new URLSearchParams())).toString()).toBe("");
  });

  it("drops unknown vendors, kinds and domains", () => {
    const f = parseDisclosureFilters(new URLSearchParams("vendor=OpenAI,xai,google&kind=rumour&risk=9"));
    expect(f).toEqual({ vendors: ["google"], kind: null, domain: 0, query: "" });
  });

  it("caps the keyword at 200 characters", () => {
    expect(parseDisclosureFilters(new URLSearchParams(`q=${"a".repeat(300)}`)).query).toHaveLength(200);
  });

  it("builds the API query with full domain labels and repeated vendors", () => {
    expect(toDisclosureQuery({ vendors: ["openai", "meta"], kind: "threat_case", domain: 4, query: "" }, 25)).toEqual({
      vendor: ["openai", "meta"],
      kind: ["threat_case"],
      risk_domain: ["4. Malicious Actors & Misuse"],
      query: undefined,
      limit: 25,
    });
  });
});

const ref = (over: Partial<DisclosureRef>): DisclosureRef =>
  ({
    disclosure_id: "openai-2025-x",
    vendor: "openai",
    kind: "threat_case",
    title: "T",
    summary: "S.",
    mit_subdomain: "4.3. Fraud, scams, and targeted manipulation",
    mit_risk_domain: "4. Malicious Actors & Misuse",
    ai_role: "misused",
    published_date: "2025-06-01",
    report_title: "R",
    report_url: "https://example.org",
    page_ref: "p. 3",
    ...over,
  }) as DisclosureRef;

describe("charts", () => {
  it("keeps only known vendors on the timeline, oldest first", () => {
    const pts = timelinePoints([ref({ published_date: "2025-09-01", disclosure_id: "b" }), ref({ vendor: "xai" }), ref({ disclosure_id: "a" })]);
    expect(pts.map((p) => p.id)).toEqual(["a", "b"]);
  });

  it("builds vendor x key cells, skipping keys outside the axis", () => {
    const keys = domainKeys();
    expect(keys).toHaveLength(7);
    const h = heatCells(
      [
        { vendor: "openai", key: "4. Malicious Actors & Misuse", count: 5 },
        { vendor: "meta", key: "2. Privacy & Security", count: 2 },
        { vendor: "openai", key: "Not a domain", count: 9 },
      ],
      keys,
    );
    expect(h.cells).toContainEqual([3, 0, 5]);
    expect(h.cells).toContainEqual([1, 4, 2]);
    expect(h.cells).toHaveLength(2);
    expect(h.max).toBe(5);
  });

  it("orders vendor categories by total count", () => {
    expect(topCategoryKeys([
      { vendor: "openai", key: "Scams", count: 2 },
      { vendor: "anthropic", key: "Cyber", count: 3 },
      { vendor: "openai", key: "Cyber", count: 1 },
    ], 1)).toEqual(["Cyber"]);
  });

  it("finds the median lag (even count = mean of the middle two), null when empty", () => {
    const lag = (lag_days: number) => ({ disclosure_id: "x", vendor: "openai", title: "t", incident_date: "2025-01-01", published_date: "2025-02-01", lag_days });
    expect(medianLag([lag(30), lag(10), lag(20)])).toBe(20);
    expect(medianLag([lag(10), lag(20)])).toBe(15);
    expect(medianLag([])).toBeNull();
  });

  it("orders safety cards by vendor, newest first", () => {
    const card = (vendor: SafetyCardEntry["vendor"], published_date: string): SafetyCardEntry => ({ vendor, model: "m", card_type: "system_card", published_date, url: "https://x.org", framework: null, levels: [], notes: null });
    const out = latestCards([card("meta", "2026-01-01"), card("openai", "2025-01-01"), card("openai", "2026-03-01")]);
    expect(out.map((c) => `${c.vendor} ${c.published_date}`)).toEqual(["openai 2026-03-01", "openai 2025-01-01", "meta 2026-01-01"]);
  });
});

describe("heatmap cell labels", () => {
  it("picks the ramp step for a count", () => {
    const ramp = ["#000001", "#000002", "#000003"];
    expect(rampColor(ramp, 0, 10)).toBe("#000001");
    expect(rampColor(ramp, 5, 10)).toBe("#000002");
    expect(rampColor(ramp, 10, 10)).toBe("#000003");
    expect(rampColor(ramp, 3, 0)).toBe("#000001");
  });

  it("chooses the label color with more contrast against the cell", () => {
    expect(readableOn("#0b2530", "#10202a", "#ffffff")).toBe("#ffffff");
    expect(readableOn("#e8f4f6", "#10202a", "#ffffff")).toBe("#10202a");
  });

  it("measures WCAG contrast", () => {
    expect(contrast("#000000", "#ffffff")).toBeCloseTo(21, 5);
    expect(contrast("#777777", "#777777")).toBeCloseTo(1, 5);
  });
});

describe("mergeAttribution", () => {
  it("joins lines of every loaded page without duplicates, in first-seen order", () => {
    expect(mergeAttribution([{ attribution: ["a", "b"] }, { attribution: ["b", "c"] }, { attribution: [] }])).toEqual(["a", "b", "c"]);
    expect(mergeAttribution([])).toEqual([]);
  });
});
