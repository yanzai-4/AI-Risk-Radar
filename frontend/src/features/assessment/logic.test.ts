import { describe, expect, it } from "vitest";
import type { AssessmentResult, IncidentMap } from "../../api/schemas";
import { changedDomains, descriptionProblem, hubName, newestIncidents, placeOnMap, prevIdFrom, reportFilename, strongLinks } from "./logic";

const check = (scores: Record<string, number>) =>
  ({
    ranked_risks: Object.entries(scores).map(([domain, score]) => ({ domain, score, classifier_probability: score, neighbour_share: score })),
  }) as unknown as AssessmentResult;

describe("descriptionProblem", () => {
  it("rejects blank and over-long text", () => {
    expect(descriptionProblem("   \n")).toBe("empty");
    expect(descriptionProblem("x".repeat(4001))).toBe("long");
    expect(descriptionProblem("x".repeat(4000))).toBeNull();
  });
});

describe("newestIncidents", () => {
  it("sorts by incident date, undated last", () => {
    const out = newestIncidents([
      { incident_id: 1, incident_date: "2020-01-01" },
      { incident_id: 2, incident_date: null },
      { incident_id: 3, incident_date: "2024-05-01" },
    ]);
    expect(out.map((x) => x.incident_id)).toEqual([3, 1, 2]);
  });
});

describe("strongLinks", () => {
  it("merges reasons across matches and ranks by incident count", () => {
    const links = strongLinks([10, 20], {
      10: [
        { incident_id: 11, title: "a", score: 1, reasons: ["deployer:acme", "subdomain:1.1 Unfair discrimination"] },
        { incident_id: 12, title: "b", score: 1, reasons: ["deployer:acme"] },
      ],
      20: [{ incident_id: 21, title: "c", score: 1, reasons: ["deployer:acme", "bad-reason"] }],
    });
    expect(links[0]).toMatchObject({ type: "deployer", value: "acme" });
    expect(links[0].ids.sort()).toEqual([10, 11, 12, 20, 21]);
    expect(links[1].ids.sort()).toEqual([10, 11]);
    expect(links).toHaveLength(2);
  });

  it("names hubs in plain words", () => {
    expect(hubName({ type: "subdomain", value: "1.1 Unfair discrimination" })).toBe("Unfair discrimination");
    expect(hubName({ type: "developer", value: "open-ai" })).toBe("Open Ai");
  });
});

describe("changedDomains", () => {
  it("marks domains whose whole-percent score moved or is new", () => {
    const prev = check({ "1. A": 0.3, "2. B": 0.1 });
    const next = check({ "1. A": 0.302, "2. B": 0.2, "3. C": 0.05 });
    expect([...changedDomains(prev, next)].sort()).toEqual([2, 3]);
    expect(changedDomains(null, next).size).toBe(0);
  });
});

it("builds the report file name from the first 8 id chars", () => {
  expect(reportFilename("0123456789abcdef")).toBe("risk-check-01234567.md");
});

describe("placeOnMap", () => {
  const map = () => ({ method: "tsne", columns: [], rows: [[1, 0, 0, 1, 2020, "a"], [2, 1, 1, 2, 2021, "b"]] }) as unknown as IncidentMap;
  const a = (id: string, ids: [number, number][]) =>
    ({ assessment_id: id, similar_incidents: ids.map(([incident_id, score]) => ({ incident: { incident_id }, score })) }) as unknown as AssessmentResult;

  it("places a check at the score-weighted mean and reuses its index", () => {
    const m = map();
    expect(placeOnMap(m, a("x", [[1, 0.25], [2, 0.75]]))).toBe(0);
    expect(m.checks?.[0]).toMatchObject({ x: 0.75, y: 0.75, neighbours: [1, 2] });
    expect(placeOnMap(m, a("x", [[1, 1]]))).toBe(0);
    expect(placeOnMap(m, a("y", [[2, 1]]))).toBe(1);
  });

  it("returns null when no match is on the map", () => {
    expect(placeOnMap(map(), a("z", [[99, 1]]))).toBeNull();
  });
});

it("reads only a valid previous check id from router state", () => {
  expect(prevIdFrom({ prevId: "aad2e752-1f90-42f1-b89e-6ef6dea72b05" })).toBe("aad2e752-1f90-42f1-b89e-6ef6dea72b05");
  expect(prevIdFrom({ prevId: "../x" })).toBeNull();
  expect(prevIdFrom(null)).toBeNull();
});
