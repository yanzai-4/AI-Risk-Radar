import { describe, expect, it } from "vitest";
import type { OrgBenchmarks } from "../../api/schemas";
import type { UsageAutomationFile, UsageGeographyFile, UsageWorkShareFile } from "../../data/labsSchemas";
import { computeScale, fmtiEntities, fmtiReportLinks, formatFlop, gradePosition, shapeBenchmarks, usageHighlights, vendorSourceIds, vendorTimeline } from "./benchmarks";

const r = (source: string, edition: string, metric: string, value_num: number | null, value_text: string | null = null, organization_key = "OpenAI", url: string | null = null) => ({ source, edition, metric, value_num, value_text, url, organization_key });

describe("shapeBenchmarks", () => {
  it("orders FMTI editions and takes domains and FLI from the latest edition", () => {
    const b = {
      slug: "openai",
      ratings: [
        r("fmti", "2025-12", "total", 35),
        r("fmti", "2023-10", "total", 48),
        r("fmti", "2025-12", "domain:Model", 40),
        r("fmti", "2023-10", "domain:Model", 60),
        r("fli_index", "2025-07", "overall_grade", null, "C"),
        r("fli_index", "2025-12", "overall_grade", null, "C+"),
        r("fli_index", "2025-12", "overall_score", 2.31),
        r("fli_index", "2025-12", "domain:Risk Assessment", null, "B-"),
      ],
      models: null,
      source_ids: [],
      attribution: [],
    } as OrgBenchmarks;
    const v = shapeBenchmarks(b);
    expect(v.fmti).toEqual([{ edition: "2023-10", rated: "OpenAI", total: 48, url: null }, { edition: "2025-12", rated: "OpenAI", total: 35, url: null }]);
    expect(fmtiEntities(v, b).map((e) => e.domains)).toEqual([[{ name: "Model", value: 40 }]]);
    expect(v.fmtiRated).toBe("OpenAI");
    expect(v.fli).toEqual({ edition: "2025-12", grade: "C+", score: 2.31, rated: "OpenAI", domains: [["Risk Assessment", "B-"]], url: null });
    expect(v.hasAny).toBe(true);
  });

  it("names the rated entity when a family member was rated", () => {
    const b = {
      slug: "google",
      ratings: [
        r("fmti", "2025-12", "total", 41, null, "Google"),
        r("fli_index", "2026-07", "overall_grade", null, "C-", "Google DeepMind"),
      ],
      models: null,
      source_ids: [],
      attribution: [],
    } as OrgBenchmarks;
    const v = shapeBenchmarks(b);
    expect(v.fmtiRated).toBe("Google");
    expect(v.fli?.rated).toBe("Google DeepMind");
  });

  it("never merges two rated entities of a family into one series or one domain list", () => {
    const b = {
      slug: "google",
      ratings: [
        r("fmti", "2023-10", "total", 40, null, "Google"),
        r("fmti", "2025-12", "total", 41, null, "Google"),
        r("fmti", "2025-12", "total", 38, null, "Google DeepMind"),
        r("fmti", "2025-12", "domain:Model", 44, null, "Google"),
        r("fmti", "2025-12", "domain:Model", 30, null, "Google DeepMind"),
        r("fli_index", "2026-07", "overall_grade", null, "C-", "Google DeepMind"),
        r("fli_index", "2026-07", "domain:Risk Assessment", null, "C", "Google DeepMind"),
        r("fli_index", "2026-07", "domain:Risk Assessment", null, "F", "Google"),
      ],
      models: null,
      source_ids: [],
      attribution: [],
    } as OrgBenchmarks;
    const v = shapeBenchmarks(b);
    expect(v.fmtiRated).toBeNull();
    expect(v.fmti).toEqual([
      { edition: "2023-10", rated: "Google", total: 40, url: null },
      { edition: "2025-12", rated: "Google", total: 41, url: null },
      { edition: "2025-12", rated: "Google DeepMind", total: 38, url: null },
    ]);
    expect(fmtiEntities(v, b).map((e) => [e.rated, e.domains])).toEqual([["Google", [{ name: "Model", value: 44 }]], ["Google DeepMind", [{ name: "Model", value: 30 }]]]);
    expect(v.fli).toEqual({ edition: "2026-07", grade: "C-", score: null, rated: "Google DeepMind", domains: [["Risk Assessment", "C"]], url: null });
  });

  it("reports no data when ratings are empty and models are null", () => {
    expect(shapeBenchmarks({ slug: "x", ratings: [], models: null, source_ids: [], attribution: [] } as OrgBenchmarks)).toEqual({ fmti: [], fmtiRated: null, fli: null, hasAny: false });
  });
});

describe("rating links", () => {
  it("keeps each edition's report link", () => {
    const v = shapeBenchmarks({
      slug: "openai",
      ratings: [r("fmti", "2025-12", "total", 35, null, "OpenAI", "https://fmti.org"), r("fli_index", "2025-12", "overall_grade", null, "C", "OpenAI", "https://fli.org")],
      models: null,
      source_ids: [],
      attribution: [],
    } as OrgBenchmarks);
    expect(v.fmti[0].url).toBe("https://fmti.org");
    expect(v.fli?.url).toBe("https://fli.org");
  });
});

describe("formatFlop", () => {
  it("writes large compute as a power of ten", () => {
    expect(formatFlop(3.84e25)).toBe("3.8 × 10²⁵");
    expect(formatFlop(1e21)).toBe("1 × 10²¹");
  });
});

describe("usageHighlights", () => {
  const work: UsageWorkShareFile["data"] = {
    openai: [{ month: "2026-08", work_share: 0.3 }, { month: "2026-09", work_share: 0.322 }],
    anthropic: [{ release: "v6", period_start: "2026-04-01", period_end: "2026-04-30", work_pct: 45.2, personal_pct: null, coursework_pct: null }],
    google: { countries_reporting: 120, median_work_share_pct: 10.9 },
  };
  const auto = {
    anthropic: [
      { release: "v6", source: "1p_api", period_start: "2026-04-01", period_end: "2026-04-30", automation_pct: 70, augmentation_pct: 25 },
      { release: "v6", source: "claude_ai", period_start: "2026-04-01", period_end: "2026-04-30", automation_pct: 44.2, augmentation_pct: 52.8 },
    ],
    openai_ask_do_express: [],
    google_full_automation: [],
  } as UsageAutomationFile["data"];

  it("picks each vendor's latest published numbers", () => {
    expect(usageHighlights("openai", work, auto)).toEqual([{ key: "workShare", pct: 32.2, period: "2026-09" }]);
    expect(usageHighlights("anthropic", work, auto)).toEqual([
      { key: "workShare", pct: 45.2, period: "Apr 2026" },
      { key: "automation", pct: 44.2, period: "Apr 2026" },
    ]);
    expect(usageHighlights("google", work, auto)).toEqual([{ key: "medianWork", pct: 10.9, period: "" }]);
  });

  const geo = {
    ms_periods: ["H2 2025", "Q2 2026"],
    countries: [
      { iso2: "AA", name: "A", ms_diffusion: { "H2 2025": 10, "Q2 2026": 30 }, google: null, anthropic_usage_index: null, openai_rank: null },
      { iso2: "BB", name: "B", ms_diffusion: { "Q2 2026": 50 }, google: null, anthropic_usage_index: null, openai_rank: null },
      { iso2: "CC", name: "C", ms_diffusion: { "Q2 2026": 20 }, google: null, anthropic_usage_index: null, openai_rank: null },
      { iso2: "DD", name: "D", ms_diffusion: null, google: null, anthropic_usage_index: null, openai_rank: null },
    ],
  } as UsageGeographyFile["data"];

  it("gives Microsoft the median AI user share across countries in its latest period", () => {
    expect(usageHighlights("microsoft", work, auto, geo)).toEqual([{ key: "diffusion", pct: 30, period: "Q2 2026" }]);
    expect(usageHighlights("microsoft", work, auto, undefined)).toEqual([]);
  });

  it("returns nothing for vendors or files without data", () => {
    expect(usageHighlights("meta", work, auto, geo)).toEqual([]);
    expect(usageHighlights("openai", undefined, undefined)).toEqual([]);
  });
});

describe("vendorSourceIds", () => {
  it("lists only the sources behind what the vendor block shows", () => {
    expect(vendorSourceIds("google", true, true, true)).toEqual(["google_atlas", "safety_cards", "disclosures_google"]);
    expect(vendorSourceIds("meta", false, true, false)).toEqual(["safety_cards"]);
    expect(vendorSourceIds("openai", true, false, true)).toEqual(["openai_signals", "disclosures_openai"]);
    expect(vendorSourceIds("microsoft", true, false, false)).toEqual(["ms_ai_diffusion"]);
  });
});

describe("fmtiReportLinks", () => {
  const row = (edition: string, url: string | null, rated: string | null = "OpenAI") => ({ edition, rated, total: 1, url });
  it("collapses editions that share one report URL into a single link", () => {
    expect(fmtiReportLinks([row("2023-10", "https://x.org"), row("2025-12", "https://x.org")], true)).toEqual([{ key: "https://x.org", label: null, url: "https://x.org" }]);
  });
  it("keeps one link per edition when URLs differ, naming the entity when several are rated", () => {
    expect(fmtiReportLinks([row("2023-10", "https://a.org"), row("2025-12", "https://b.org", "Google DeepMind"), row("2024-05", null)], false)).toEqual([
      { key: "2023-10:OpenAI", label: "2023-10 · OpenAI", url: "https://a.org" },
      { key: "2025-12:Google DeepMind", label: "2025-12 · Google DeepMind", url: "https://b.org" },
    ]);
    expect(fmtiReportLinks([row("2023-10", null)], true)).toEqual([]);
  });
});

describe("gradePosition", () => {
  it("spaces 13 letter grades evenly from F (0) to A+ (1)", () => {
    expect(gradePosition("A+")).toBe(1);
    expect(gradePosition("F")).toBe(0);
    expect(gradePosition("C")).toBeCloseTo(5 / 12);
    expect(gradePosition(" b- ")).toBeCloseTo(7 / 12);
  });
  it("returns null for unknown grades", () => {
    expect(gradePosition("E")).toBeNull();
    expect(gradePosition("")).toBeNull();
    expect(gradePosition("A++")).toBeNull();
  });
});

describe("computeScale", () => {
  it("places compute on a 1e20..1e27 log scale", () => {
    expect(computeScale(1e20)).toBe(0);
    expect(computeScale(1e27)).toBe(1);
    expect(computeScale(5e25)).toBeCloseTo((Math.log10(5e25) - 20) / 7);
  });
  it("clamps out-of-range values and rejects missing or non-positive ones", () => {
    expect(computeScale(1e15)).toBe(0);
    expect(computeScale(1e30)).toBe(1);
    expect(computeScale(null)).toBeNull();
    expect(computeScale(0)).toBeNull();
    expect(computeScale(-5)).toBeNull();
  });
});

describe("vendorTimeline", () => {
  const c = (kind: string, published_date: string, title = kind) => ({ kind, published_date, title });
  it("buckets cases by month from the first case to the last, empty months included", () => {
    const out = vendorTimeline([c("notice", "2025-03-09", "n"), c("threat_case", "2025-01-20", "a"), c("self_incident", "2025-01-02", "b")], new Date("2026-01-01"));
    expect(out.map((m) => m.month)).toEqual(["2025-01", "2025-02", "2025-03"]);
    expect(out[0].items).toEqual([{ shape: "diamond", title: "b" }, { shape: "circle", title: "a" }]);
    expect(out[1].items).toEqual([]);
    expect(out[2].items).toEqual([{ shape: "triangle", title: "n" }]);
  });
  it("crosses year ends, clamps dates after now and skips bad dates", () => {
    const out = vendorTimeline([c("notice", "2024-12-31"), c("notice", "2027-05-01", "late"), c("notice", "bad")], new Date("2025-01-15T00:00:00Z"));
    expect(out.map((m) => m.month)).toEqual(["2024-12", "2025-01"]);
    expect(out[1].items.map((i) => i.title)).toEqual(["late"]);
  });
  it("returns nothing without cases and falls back to a circle for unknown kinds", () => {
    expect(vendorTimeline([], new Date())).toEqual([]);
    expect(vendorTimeline([c("other", "2025-02-01")], new Date("2026-01-01"))[0].items[0].shape).toBe("circle");
  });
});

describe("fmtiEntities", () => {
  it("groups FMTI editions per rated entity with that entity's latest domains", () => {
    const b = {
      slug: "google",
      ratings: [
        r("fmti", "2023-10", "total", 40, null, "Google"),
        r("fmti", "2025-12", "total", 41, null, "Google"),
        r("fmti", "2024-05", "total", 38, null, "Google DeepMind"),
        r("fmti", "2025-12", "domain:Model", 44, null, "Google"),
        r("fmti", "2023-10", "domain:Model", 10, null, "Google"),
        r("fmti", "2024-05", "domain:Model", 30, null, "Google DeepMind"),
      ],
      models: null,
      source_ids: [],
      attribution: [],
    } as OrgBenchmarks;
    const g = fmtiEntities(shapeBenchmarks(b), b);
    expect(g.map((e) => [e.rated, e.rows.map((x) => x.total), e.domains])).toEqual([
      ["Google", [40, 41], [{ name: "Model", value: 44 }]],
      ["Google DeepMind", [38], [{ name: "Model", value: 30 }]],
    ]);
  });
});
