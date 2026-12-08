import { describe, expect, it } from "vitest";
import tacticsFile from "../../../public/data/labs/atlas-tactics.json";
import type { AtlasTechniqueRef } from "../../api/schemas";
import { atlasChain } from "./atlasChain";
import saved from "./assessment-e5f76a05.fixture.json";

const tactics = tacticsFile.data.tactics;
const techniques = saved.atlas_techniques as AtlasTechniqueRef[];

describe("atlasChain", () => {
  it("returns the 16 tactics in matrix order with the saved assessment's techniques under them", () => {
    const { steps, unmatched } = atlasChain(tactics, techniques);
    expect(steps.map((s) => s.id)).toEqual(tactics.map((x) => x.id));
    const by = (name: string) => steps.find((s) => s.name === name);
    expect(by("Persistence")).toMatchObject({ count: 1, techniques: ["AML.T0080.001"] });
    expect(by("Collection")).toMatchObject({ count: 1, techniques: ["AML.T0085"] });
    expect(by("Defense Evasion")?.count).toBe(1);
    expect(by("AI Attack Adaptation")?.count).toBe(1);
    expect(by("Impact")).toMatchObject({ count: 0, techniques: [] });
    expect(unmatched).toEqual([]);
  });

  it("puts a technique under every tactic it lists and keeps unknown tactic names in unmatched", () => {
    const two = [
      { atlas_id: "AML.T0001", name: "A", tactics: ["Persistence", "Collection"] },
      { atlas_id: "AML.T0002", name: "B", tactics: ["Persistence", "Time Travel"] },
      { atlas_id: "AML.T0003", name: "C", tactics: [] },
    ] as unknown as AtlasTechniqueRef[];
    const { steps, unmatched } = atlasChain(tactics, two);
    expect(steps.find((s) => s.name === "Persistence")).toMatchObject({ count: 2, techniques: ["AML.T0001", "AML.T0002"] });
    expect(steps.find((s) => s.name === "Collection")?.count).toBe(1);
    expect(unmatched).toEqual([{ technique: "AML.T0002", tactic: "Time Travel" }]);
  });

  it("returns empty steps without tactics", () => {
    expect(atlasChain([], techniques).steps).toEqual([]);
  });
});
