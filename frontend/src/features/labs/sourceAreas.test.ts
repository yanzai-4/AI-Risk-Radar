import { describe, expect, it } from "vitest";
import type { SourcesFile } from "../../data/labsSchemas";
import committed from "../../../public/data/labs/sources.json";
import { AREAS, SOURCE_AREAS, filterSources, licenseKind, lineageLinks } from "./sourceAreas";

const registry = (committed as unknown as SourcesFile).data.sources;

describe("SOURCE_AREAS", () => {
  it("maps every registry source to at least one area", () => {
    const missing = registry.filter((s) => !(SOURCE_AREAS[s.id]?.length > 0)).map((s) => s.id);
    expect(missing).toEqual([]);
  });

  it("has no ids outside the registry", () => {
    const ids = new Set(registry.map((s) => s.id));
    expect(Object.keys(SOURCE_AREAS).filter((id) => !ids.has(id))).toEqual([]);
  });

  it("feeds every area from at least one source", () => {
    const fed = new Set(Object.values(SOURCE_AREAS).flat());
    expect(AREAS.filter((a) => !fed.has(a))).toEqual([]);
  });
});

describe("lineageLinks", () => {
  it("lists links in registry order, areas in AREAS order", () => {
    const links = lineageLinks([registry.find((s) => s.id === "charlotin")!, registry.find((s) => s.id === "aiid")!]);
    expect(links[0]).toEqual(["charlotin", "trends"]);
    expect(links.slice(1).map((l) => l[0])).toEqual(links.slice(1).map(() => "aiid"));
    const aiid = links.slice(1).map((l) => l[1]);
    expect(aiid).toEqual([...aiid].sort((a, b) => AREAS.indexOf(a) - AREAS.indexOf(b)));
  });

  it("skips sources that are not in the table", () => {
    expect(lineageLinks([{ ...registry[0], id: "unknown_new_source" }])).toEqual([]);
  });
});

describe("licenseKind", () => {
  it("classifies every committed licence text", () => {
    const got = Object.fromEntries(registry.map((s) => [s.id, licenseKind(s.license)]));
    expect(got).toEqual({
      aiid: "cc-by-sa",
      mit_risk_repository: "cc-by",
      mit_mitigations: "cc-by",
      gmf: "cc-by-sa",
      cset_harm: "cc-by-sa",
      aiid_oecd: "apache",
      oecd_aim: "cited",
      mit_tracker: "cc-by",
      charlotin: "cc-by",
      fmti: "cc-by",
      fli_index: "cited",
      epoch: "cc-by",
      mitre_atlas: "apache",
      onet: "cc-by",
      anthropic_aei: "cc-by",
      openai_signals: "cc-by",
      openai_jobs: "cc-by",
      google_atlas: "cc-by",
      ms_working_with_ai: "cc-by",
      ms_ai_diffusion: "mit",
      disclosures_openai: "vendor",
      disclosures_anthropic: "vendor",
      disclosures_google: "vendor",
      disclosures_microsoft: "vendor",
      disclosures_meta: "vendor",
      safety_cards: "vendor",
      intl_ai_safety_report: "cited",
      stanford_ai_index: "cited",
      aiid_editors: "cited",
      bge: "cited",
      tsne: "cited",
      sklearn: "cited",
      natural_earth: "public-domain",
    });
  });

  it("handles edge wording", () => {
    expect(licenseKind("CC BY-SA 3.0")).toBe("cc-by-sa");
    expect(licenseKind("Public domain")).toBe("public-domain");
    expect(licenseKind("")).toBe("cited");
  });
});

describe("filterSources", () => {
  it("keeps a category and matches name, provider or use case-insensitively", () => {
    expect(filterSources(registry, "usage", "").every((s) => s.category === "usage")).toBe(true);
    expect(filterSources(registry, null, "o*net").map((s) => s.id)).toEqual(["onet"]);
    expect(filterSources(registry, null, "COURT-DECISION").map((s) => s.id)).toEqual(["charlotin"]);
    expect(filterSources(registry, "benchmarks", "court")).toEqual([]);
  });

  it("returns everything for no category and a blank query", () => {
    expect(filterSources(registry, null, "   ")).toHaveLength(registry.length);
  });
});
