import { describe, expect, it } from "vitest";
import { causalLabel, causalRows, csetRows, gmfFailures, mitSeverity, oecdLink } from "./incident";

describe("incident extras", () => {
  it("reads the MIT Tracker severity and ignores other raters", () => {
    expect(mitSeverity([{ source: "other", highest_severity: 5 }, { source: "mit_tracker", highest_severity: 3 }] as never)).toBe(3);
    expect(mitSeverity([{ source: "mit_tracker", highest_severity: null }] as never)).toBeNull();
    expect(mitSeverity(undefined)).toBeNull();
  });

  it("finds the OECD AIM link", () => {
    expect(oecdLink([{ source: "oecd_aim", url: "https://oecd.ai/en/incidents/1", external_id: "1" }] as never)).toBe("https://oecd.ai/en/incidents/1");
    expect(oecdLink([])).toBeNull();
  });

  it("lists causal labels that are set", () => {
    expect(causalRows({ entity: "AI", intent: null, timing: "Post-deployment" })).toEqual([
      { dim: "entity", value: "AI" },
      { dim: "timing", value: "Post-deployment" },
    ]);
    expect(causalRows(null)).toEqual([]);
    expect(causalLabel("Post-deployment")).toBe("After release");
    expect(causalLabel("Something new")).toBe("Something new");
  });

  it("dedupes GMF failures and returns null when there are none", () => {
    expect(gmfFailures({ known_failures: ["Bias", " Bias", ""], potential_failures: ["Drift"] } as never)).toEqual({ known: ["Bias"], potential: ["Drift"] });
    expect(gmfFailures({ known_failures: [], potential_failures: [] } as never)).toBeNull();
    expect(gmfFailures(null)).toBeNull();
  });

  it("shows only filled CSET fields", () => {
    expect(csetRows({ ai_harm_level: "AI tangible harm event", harm_domain: "yes", tangible_harm: null, involving_minor: "no" } as never)).toEqual([
      { key: "harmLevel", value: "AI tangible harm event" },
      { key: "harmDomain", value: "yes" },
      { key: "minor", value: "no" },
    ]);
  });
});

describe("severityCells", () => {
  it("fills the first `level` of 5 cells and clamps out-of-range levels", async () => {
    const { severityCells } = await import("./incident");
    expect(severityCells(3)).toEqual([true, true, true, false, false]);
    expect(severityCells(0)).toEqual([true, false, false, false, false]);
    expect(severityCells(9)).toEqual([true, true, true, true, true]);
    expect(severityCells(2.6)).toEqual([true, true, true, false, false]);
    expect(severityCells(Number.NaN)).toEqual([true, false, false, false, false]);
  });
});
