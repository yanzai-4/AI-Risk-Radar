import { describe, expect, it } from "vitest";
import {
  activityView,
  broadRows,
  anthropicAutomation,
  countryRows,
  googleAutomation,
  occupationRows,
  openaiDoing,
  searchCountries,
  shade,
  topCountries,
  vendorCoverage,
  workShareSeries,
} from "./data";
import type { UsageActivitiesFile, UsageAutomationFile, UsageGeographyFile, UsageOccupationsFile, UsageWorkShareFile } from "../../data/labsSchemas";

const activities: UsageActivitiesFile["data"] = {
  gwa: [
    { code: "4.A.1.a.1", title: "Getting Information" },
    { code: "4.A.2.a.4", title: "Analyzing Data" },
    { code: "4.A.3.b.6", title: "Documenting Information" },
  ],
  series: [
    { vendor: "openai", dataset: "signals_iwa_us", release: "2026Q1", period_start: "2026-01-01", period_end: "2026-03-31", values: { "4.A.1.a.1": 0.2, "4.A.2.a.4": 0.8 } },
    { vendor: "openai", dataset: "signals_iwa_us", release: "2026Q2", period_start: "2026-04-01", period_end: "2026-06-30", values: { "4.A.1.a.1": 0.6, "4.A.2.a.4": 0.4 } },
    { vendor: "microsoft", dataset: "working_with_ai", release: "v1.1", period_start: "2024-01-01", period_end: "2024-09-30", values: { "4.A.1.a.1": 0.5, "4.A.3.b.6": 0.5 } },
  ],
};

describe("activityView", () => {
  it("uses each vendor's latest series and ranks groups within the vendor", () => {
    const v = activityView(activities, 2);
    expect(v.vendors).toEqual(["openai", "microsoft"]);
    expect(v.periods.openai?.release).toBe("2026Q2");
    expect(v.rows.map((r) => r.code)).toEqual(["4.A.1.a.1", "4.A.3.b.6"]);
    expect(v.rows[0].byVendor.openai).toEqual({ share: 0.6, rank: 1 });
    expect(v.rows[0].mean).toBeCloseTo(0.55);
    expect(v.all).toHaveLength(3);
    expect(v.all.find((r) => r.code === "4.A.2.a.4")?.byVendor.microsoft).toBeUndefined();
  });

  it("is empty when no vendor has activity data", () => {
    expect(activityView({ gwa: activities.gwa, series: [] }, 5)).toMatchObject({ vendors: [], rows: [] });
  });
});

describe("automation", () => {
  it("orders Anthropic releases by period end, Claude.ai before the API", () => {
    const rows: UsageAutomationFile["data"]["anthropic"] = [
      { release: "v6", source: "1p_api", period_start: "2026-04-01", period_end: "2026-04-30", automation_pct: 70, augmentation_pct: 25 },
      { release: "v4", source: "claude_ai", period_start: "2025-08-01", period_end: "2025-08-31", automation_pct: 40, augmentation_pct: 55 },
      { release: "v6", source: "claude_ai", period_start: "2026-04-01", period_end: "2026-04-30", automation_pct: 45, augmentation_pct: 52 },
    ];
    expect(anthropicAutomation(rows).map((r) => `${r.release} ${r.source}`)).toEqual(["v4 claude_ai", "v6 claude_ai", "v6 1p_api"]);
  });

  it("splits OpenAI 'doing' shares into work and non-work months (percent), gaps as null", () => {
    const d = openaiDoing([
      { month: "2026-02", work_related: true, asking: 0.4, doing: 0.5, expressing: 0.1 },
      { month: "2026-01", work_related: true, asking: 0.5, doing: 0.4, expressing: 0.1 },
      { month: "2026-01", work_related: false, asking: 0.6, doing: 0.25, expressing: 0.15 },
    ]);
    expect(d).toEqual({ months: ["2026-01", "2026-02"], work: [40, 50], nonWork: [25, null] });
  });

  it("keeps the top Google occupation groups by full automation", () => {
    const g = googleAutomation(
      [
        { soc_major: "15-0000", title: "Computer", full_automation_pct: 15.9, non_routine_cognitive_pct: 89 },
        { soc_major: "43-0000", title: "Office", full_automation_pct: 22.1, non_routine_cognitive_pct: null },
        { soc_major: "47-0000", title: "Construction", full_automation_pct: 3, non_routine_cognitive_pct: null },
      ],
      2,
    );
    expect(g).toEqual([{ title: "Office", pct: 22.1 }, { title: "Computer", pct: 15.9 }]);
  });
});

describe("workShareSeries", () => {
  it("converts OpenAI shares to percent and places Anthropic releases at period end", () => {
    const w: UsageWorkShareFile["data"] = {
      openai: [{ month: "2026-09", work_share: 0.322 }],
      anthropic: [{ release: "v6", period_start: "2026-04-01", period_end: "2026-04-30", work_pct: 45.2, personal_pct: null, coursework_pct: null }],
      google: { countries_reporting: 2, median_work_share_pct: null },
    };
    expect(workShareSeries(w)).toEqual({ openai: [["2026-09-01", 32.2]], anthropic: [["2026-04-30", 45.2, "Apr 2026"]] });
  });
});

const geography: UsageGeographyFile["data"] = {
  ms_periods: ["H1 2025", "H2 2025"],
  countries: [
    { iso2: "CI", name: "Côte d'Ivoire", ms_diffusion: { "H1 2025": 5, "H2 2025": 7.5 }, google: null, anthropic_usage_index: 0.2, openai_rank: null },
    { iso2: "US", name: "United States", ms_diffusion: { "H2 2025": 28 }, google: { work_share_pct: 12, top_languages: [["English", 90]] }, anthropic_usage_index: 3.6, openai_rank: { quarter: "2026-04-01", rank: 1 } },
    { iso2: "FR", name: "France", ms_diffusion: null, google: { work_share_pct: null, top_languages: [["French", 80], ["English", 15]] }, anthropic_usage_index: null, openai_rank: null },
  ],
};

describe("countries", () => {
  it("takes the latest Microsoft period and flattens the vendor measures", () => {
    const { rows, msPeriod } = countryRows(geography);
    expect(msPeriod).toBe("H2 2025");
    expect(rows.find((r) => r.iso2 === "CI")).toMatchObject({ ms: 7.5, anthropic: 0.2, google: null, openai: null });
    expect(rows.find((r) => r.iso2 === "FR")).toMatchObject({ ms: null, google: null, languages: "French, English" });
  });

  it("searches names without accents or case, and exact ISO codes", () => {
    const { rows } = countryRows(geography);
    expect(searchCountries(rows, "cote").map((r) => r.iso2)).toEqual(["CI"]);
    expect(searchCountries(rows, "us").map((r) => r.iso2)).toEqual(["US"]);
    expect(searchCountries(rows, "  ")).toHaveLength(3);
    expect(searchCountries(rows, "zz")).toEqual([]);
  });

  it("ranks countries by one measure, skipping missing values", () => {
    const { rows } = countryRows(geography);
    expect(topCountries(rows, "ms", 20).map((r) => r.iso2)).toEqual(["US", "CI"]);
    expect(topCountries(rows, "google", 20).map((r) => r.iso2)).toEqual(["US"]);
    expect(topCountries(rows, "anthropic", 1).map((r) => r.iso2)).toEqual(["US"]);
  });
});

describe("occupations", () => {
  const occ: UsageOccupationsFile["data"] = {
    soc_major: [
      { code: "43-0000", title: "Office", google_non_negligible_pct: 50, anthropic_pct: 8, ms_applicability: 0.4, openai_archetype_employment: { Grow: 100, Risk: 300 } },
      { code: "15-0000", title: "Computer", google_non_negligible_pct: null, anthropic_pct: 30, ms_applicability: null, openai_archetype_employment: {} },
    ],
    google_broad_top: [],
    ms_top: [],
    openai_archetypes: [],
  };

  it("sorts groups by code and picks OpenAI's largest outlook", () => {
    const { rows, max } = occupationRows(occ);
    expect(rows.map((r) => r.code)).toEqual(["15-0000", "43-0000"]);
    expect(rows[1].openai).toEqual({ archetype: "Risk", share: 0.75 });
    expect(rows[0].openai).toBeNull();
    expect(max).toEqual({ google: 50, anthropic: 30, microsoft: 0.4 });
  });

  it("shades within a column only, missing values blank", () => {
    expect(shade(15, 30)).toBeCloseTo(0.5);
    expect(shade(null, 30)).toBe(0);
    expect(shade(5, 0)).toBe(0);
  });
});

describe("vendorCoverage", () => {
  it("reports each vendor's earliest and latest period across files, null when absent", () => {
    const cov = vendorCoverage(activities, undefined, undefined);
    expect(cov.find((c) => c.vendor === "openai")).toMatchObject({ vendor: "openai", start: "2026-01-01", end: "2026-06-30" });
    expect(cov.find((c) => c.vendor === "meta")).toMatchObject({ vendor: "meta", start: null, end: null });
  });
});

describe("review fixes", () => {
  it("counts a vendor with undated occupation or country data as having data", () => {
    const occ: UsageOccupationsFile["data"] = {
      soc_major: [{ code: "15-0000", title: "Computer and Mathematical Occupations", google_non_negligible_pct: 40, anthropic_pct: null, ms_applicability: null, openai_archetype_employment: {} }],
      google_broad_top: [],
      ms_top: [],
      openai_archetypes: [],
    };
    const cov = vendorCoverage(activities, undefined, undefined, geography, occ);
    expect(cov.find((c) => c.vendor === "google")).toEqual({ vendor: "google", start: null, end: null, extra: null, hasData: true });
    expect(cov.find((c) => c.vendor === "meta")?.hasData).toBe(false);
    expect(cov.find((c) => c.vendor === "openai")?.hasData).toBe(true);
  });

  it("gives each Anthropic bar its period month so same-release bars differ", () => {
    const rows = anthropicAutomation([
      { release: "2026-06-26", source: "claude_ai", period_start: "2026-04-01", period_end: "2026-04-30", automation_pct: 45, augmentation_pct: 52 },
      { release: "2026-06-26", source: "claude_ai", period_start: "2026-05-01", period_end: "2026-05-31", automation_pct: 46, augmentation_pct: 51 },
    ]);
    expect(rows.map((r) => r.month)).toEqual(["Apr 2026", "May 2026"]);
    expect(new Set(rows.map((r) => r.key)).size).toBe(2);
  });

  it("labels Google broad occupations with their SOC major title, without 'Occupations'", () => {
    const occ: UsageOccupationsFile["data"] = {
      soc_major: [{ code: "15-0000", title: "Computer and Mathematical Occupations", google_non_negligible_pct: null, anthropic_pct: null, ms_applicability: null, openai_archetype_employment: {} }],
      google_broad_top: [{ soc_code: "15-1250", soc_major: "15-0000", share_pct: 7.07 }, { soc_code: "99-1000", soc_major: "99-0000", share_pct: 1 }],
      ms_top: [],
      openai_archetypes: [],
    };
    expect(broadRows(occ)).toEqual([
      { code: "15-1250", label: "15-1250 · Computer and Mathematical", share: 7.07 },
      { code: "99-1000", label: "99-1000", share: 1 },
    ]);
  });
});

describe("review round 2", () => {
  it("prefers Anthropic's Claude.ai dataset over the API when end date and release tie", () => {
    const a: UsageActivitiesFile["data"] = {
      gwa: activities.gwa,
      series: [
        { vendor: "anthropic", dataset: "1p_api", release: "r", period_start: "2026-05-01", period_end: "2026-05-31", values: { "4.A.1.a.1": 1 } },
        { vendor: "anthropic", dataset: "claude_ai", release: "r", period_start: "2026-05-01", period_end: "2026-05-31", values: { "4.A.2.a.4": 1 } },
        { vendor: "anthropic", dataset: "1p_api", release: "r", period_start: "2026-06-01", period_end: "2026-06-30", values: { "4.A.1.a.1": 1 } },
      ],
    };
    const v = activityView(a, 3);
    expect(v.periods.anthropic?.dataset).toBe("claude_ai");
    expect(v.all.find((r) => r.code === "4.A.2.a.4")?.byVendor.anthropic?.share).toBe(1);
  });

  it("keeps the quarter of each OpenAI country rank", () => {
    const { rows } = countryRows(geography);
    expect(rows.find((r) => r.iso2 === "US")?.openaiQuarter).toBe("Q2 2026");
    expect(rows.find((r) => r.iso2 === "FR")?.openaiQuarter).toBeNull();
  });
});

describe("review round 4", () => {
  it("sorts OpenAI ranks from older quarters after the latest quarter's ranks", () => {
    const g: UsageGeographyFile["data"] = {
      ms_periods: [],
      countries: [
        { iso2: "SC", name: "Seychelles", ms_diffusion: null, google: null, anthropic_usage_index: null, openai_rank: { quarter: "2025-04-01", rank: 1 } },
        { iso2: "AZ", name: "Azerbaijan", ms_diffusion: null, google: null, anthropic_usage_index: null, openai_rank: { quarter: "2026-07-01", rank: 1 } },
        { iso2: "FR", name: "France", ms_diffusion: null, google: null, anthropic_usage_index: null, openai_rank: { quarter: "2026-07-01", rank: 5 } },
        { iso2: "XX", name: "Nowhere", ms_diffusion: null, google: null, anthropic_usage_index: null, openai_rank: null },
      ],
    };
    const rows = countryRows(g).rows;
    expect([...rows].sort((a, b) => a.openaiSort - b.openaiSort).map((r) => r.iso2)).toEqual(["AZ", "FR", "SC", "XX"]);
  });

  it("uses real month ends, Microsoft diffusion periods and Google's registry version", () => {
    const w: UsageWorkShareFile["data"] = { openai: [{ month: "2026-02", work_share: 0.3 }], anthropic: [], google: { countries_reporting: 0, median_work_share_pct: null } };
    const cov = vendorCoverage(undefined, w, undefined, geography, undefined, { google_atlas: "v1.0 (April 2026)" });
    expect(cov.find((c) => c.vendor === "openai")).toMatchObject({ start: "2026-02-01", end: "2026-02-28" });
    expect(cov.find((c) => c.vendor === "microsoft")).toMatchObject({ hasData: true, extra: "H1 2025 to H2 2025" });
    expect(cov.find((c) => c.vendor === "google")).toMatchObject({ hasData: true, extra: "v1.0 (April 2026)" });
    expect(cov.find((c) => c.vendor === "meta")).toMatchObject({ hasData: false, extra: null });
  });
});
