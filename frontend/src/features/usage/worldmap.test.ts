import { describe, expect, it } from "vitest";
import type { UsageGeographyFile } from "../../data/labsSchemas";
import { measureValues, quantileBins, topCountries } from "./worldmap";

type Country = UsageGeographyFile["data"]["countries"][number];
const c = (iso2: string, extra: Partial<Country> = {}): Country =>
  ({ iso2, name: iso2, ms_diffusion: null, anthropic_usage_index: null, google: null, openai_rank: null, ...extra }) as Country;

const countries: Country[] = [
  c("AA", { ms_diffusion: { "H1 2025": 10, "H2 2025": 12 }, anthropic_usage_index: 1.5, google: { work_share_pct: 30, top_languages: [] }, openai_rank: { quarter: "2026-07-01", rank: 1 } }),
  c("BB", { ms_diffusion: { "H1 2025": 20 }, anthropic_usage_index: 0.5, openai_rank: { quarter: "2026-07-01", rank: 3 } }),
  c("CC", { openai_rank: { quarter: "2026-04-01", rank: 2 } }),
  c("DD", { openai_rank: { quarter: "2026-07-01", rank: 2 } }),
];

describe("measureValues", () => {
  it("reads Microsoft diffusion for the chosen period (missing = null)", () => {
    const v = measureValues(countries, "ms", "H2 2025");
    expect(v.get("AA")).toBe(12);
    expect(v.get("BB")).toBeNull();
    expect(v.get("CC")).toBeNull();
  });

  it("reads the Anthropic index and Google work share", () => {
    expect(measureValues(countries, "anthropic").get("BB")).toBe(0.5);
    expect(measureValues(countries, "google").get("AA")).toBe(30);
    expect(measureValues(countries, "google").get("BB")).toBeNull();
  });

  it("turns latest-quarter OpenAI ranks into a higher-is-better score and drops older quarters", () => {
    const v = measureValues(countries, "openai");
    expect(v.get("AA")).toBe(1);
    expect(v.get("DD")).toBe(0.5);
    expect(v.get("BB")).toBe(0);
    expect(v.get("CC")).toBeNull();
  });

  it("scores a lone latest-quarter rank as 1", () => {
    expect(measureValues([c("ZZ", { openai_rank: { quarter: "2026-07-01", rank: 7 } })], "openai").get("ZZ")).toBe(1);
  });
});

describe("quantileBins", () => {
  it("keeps nulls null and puts the maximum in the top bin", () => {
    const vals = new Map<string, number | null>(Array.from({ length: 20 }, (_, i) => [`C${i}`, i] as [string, number]));
    vals.set("NA", null);
    const b = quantileBins(vals, 6);
    expect(b.get("NA")).toEqual({ bin: null, top: false });
    expect(b.get("C19")).toEqual({ bin: 5, top: true });
    expect(b.get("C0")?.bin).toBe(0);
    expect([...b.values()].filter((x) => x.top).map((x) => x.bin)).toEqual([5, 5]);
    for (const x of b.values()) if (x.bin != null) expect(x.bin).toBeGreaterThanOrEqual(0);
  });

  it("puts identical values and a single value in the top bin", () => {
    expect(quantileBins(new Map([["A", 3], ["B", 3]]), 6).get("A")?.bin).toBe(5);
    expect(quantileBins(new Map([["A", 3]]), 6).get("A")).toEqual({ bin: 5, top: true });
  });

  it("is monotonic in the value", () => {
    const vals = new Map<string, number | null>([["A", 1], ["B", 5], ["C", 2], ["D", 9], ["E", 7], ["F", 3], ["G", 4]]);
    const b = quantileBins(vals, 6);
    const order = [...vals.entries()].sort((x, y) => (x[1] ?? 0) - (y[1] ?? 0)).map(([k]) => b.get(k)?.bin ?? -1);
    expect(order).toEqual([...order].sort((x, y) => x - y));
  });
});

describe("topCountries", () => {
  it("sorts by value, ties by ISO code, skips nulls and keeps n", () => {
    const vals = new Map<string, number | null>([["FR", 2], ["DE", 5], ["AT", 2], ["XX", null], ["BE", 1]]);
    expect(topCountries(vals, 3)).toEqual([["DE", 5], ["AT", 2], ["FR", 2]]);
  });
});
