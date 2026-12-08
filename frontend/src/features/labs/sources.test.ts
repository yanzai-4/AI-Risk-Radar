import { describe, expect, it } from "vitest";
import type { SourceEntry } from "../../data/labsSchemas";
import { groupSources, pickSources } from "./sources";

const entry = (id: string, category: string, name = id): SourceEntry => ({
  id,
  category,
  name,
  provider: "P",
  version: "1",
  retrieved: "2026-12-01",
  license: "CC BY 4.0",
  license_url: null,
  url: "https://example.org",
  citation: "c",
  bibtex: null,
  attribution: `${name} attribution`,
  used_for: ["x"],
});

describe("groupSources", () => {
  it("orders categories by the display order and names within a category", () => {
    const groups = groupSources([entry("b", "usage", "Beta"), entry("a", "incidents"), entry("c", "usage", "Alpha")]);
    expect(groups.map((g) => g.category)).toEqual(["incidents", "usage"]);
    expect(groups[1].items.map((s) => s.name)).toEqual(["Alpha", "Beta"]);
  });

  it("puts unknown categories last instead of dropping them", () => {
    const groups = groupSources([entry("z", "brand_new"), entry("a", "methods")]);
    expect(groups.map((g) => g.category)).toEqual(["methods", "brand_new"]);
  });
});

describe("pickSources", () => {
  it("keeps the requested order and skips unknown ids", () => {
    const all = [entry("a", "usage"), entry("b", "usage")];
    expect(pickSources(all, ["b", "nope", "a"]).map((s) => s.id)).toEqual(["b", "a"]);
    expect(pickSources(undefined, ["a"])).toEqual([]);
  });
});
