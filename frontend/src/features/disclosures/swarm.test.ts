import { describe, expect, it } from "vitest";
import { layoutSwarm, pileOf, type SwarmItem } from "./swarm";

const OPTS = { width: 1000, laneHeight: 80, r: 4, gap: 1, from: 0, to: 100 };

/** Deterministic pseudo-random items spread over `lanes` lanes with clustered times. */
function items(n: number, lanes = 5, seed = 3): SwarmItem[] {
  let s = seed;
  const rnd = () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296;
  return Array.from({ length: n }, (_, i) => ({ id: `d${i}`, t: Math.floor(rnd() * 20) * 5, lane: i % lanes }));
}

describe("layoutSwarm", () => {
  it("keeps every pair of placed points at least 2r + gap apart", () => {
    const out = layoutSwarm(items(285), OPTS).filter((p) => !p.overflow);
    const min = 2 * OPTS.r + OPTS.gap;
    for (let i = 0; i < out.length; i++)
      for (let j = i + 1; j < out.length; j++) expect(Math.hypot(out[i].x - out[j].x, out[i].y - out[j].y)).toBeGreaterThanOrEqual(min - 1e-9);
  });

  it("keeps each point within its lane", () => {
    const src = items(285);
    const lane = new Map(src.map((it) => [it.id, it.lane]));
    for (const p of layoutSwarm(src, OPTS)) {
      const center = (lane.get(p.id)! + 0.5) * OPTS.laneHeight;
      expect(Math.abs(p.y - center)).toBeLessThanOrEqual(OPTS.laneHeight / 2);
    }
  });

  it("maps time to x monotonically and clamps to the width", () => {
    const src = [
      { id: "a", t: -10, lane: 0 },
      { id: "b", t: 50, lane: 0 },
      { id: "c", t: 30, lane: 1 },
      { id: "d", t: 200, lane: 1 },
    ];
    const x = new Map(layoutSwarm(src, OPTS).map((p) => [p.id, p.x]));
    expect(x.get("a")).toBeLessThan(x.get("c")!);
    expect(x.get("c")).toBeLessThan(x.get("b")!);
    expect(x.get("b")).toBeLessThan(x.get("d")!);
    expect(x.get("a")).toBeGreaterThanOrEqual(0);
    expect(x.get("d")).toBeLessThanOrEqual(OPTS.width);
  });

  it("is deterministic and independent of input order", () => {
    const src = items(120);
    const a = layoutSwarm(src, OPTS);
    const b = layoutSwarm([...src].reverse(), OPTS);
    const byId = (ps: typeof a) => [...ps].sort((p, q) => p.id.localeCompare(q.id));
    expect(byId(b)).toEqual(byId(a));
    expect(layoutSwarm(src, OPTS)).toEqual(a);
  });

  it("piles points that do not fit onto the lane instead of spilling out, flagged overflow", () => {
    const src = Array.from({ length: 40 }, (_, i) => ({ id: `p${i}`, t: 50, lane: 2 }));
    const out = layoutSwarm(src, { ...OPTS, laneHeight: 40 });
    const over = out.filter((p) => p.overflow);
    expect(over.length).toBeGreaterThan(0);
    expect(out.filter((p) => !p.overflow).length).toBeGreaterThan(1);
    for (const p of out) expect(Math.abs(p.y - 2.5 * 40)).toBeLessThanOrEqual(20);
    // Piled points spread over the full column rather than one spot.
    expect(new Set(over.map((p) => p.y)).size).toBe(new Set(out.filter((p) => !p.overflow).map((p) => p.y)).size);
  });

  it("returns nothing for no items and a centered point for one", () => {
    expect(layoutSwarm([], OPTS)).toEqual([]);
    expect(layoutSwarm([{ id: "x", t: 50, lane: 1 }], OPTS)).toEqual([{ id: "x", x: 500, y: 120, overflow: false }]);
  });

  it("lays out 285 points fast", () => {
    const src = items(285);
    const t0 = performance.now();
    layoutSwarm(src, OPTS);
    expect(performance.now() - t0).toBeLessThan(200);
  });
});

describe("pileOf", () => {
  it("returns the whole same-lane same-time pile only when it overflowed, else just the case", () => {
    const pts = [
      { id: "b", t: 5, lane: 0, overflow: false },
      { id: "a", t: 5, lane: 0, overflow: true },
      { id: "c", t: 5, lane: 1, overflow: false },
      { id: "e", t: 5, lane: 1, overflow: false },
      { id: "d", t: 6, lane: 0, overflow: false },
    ];
    expect(pileOf(pts, "b")).toEqual(["a", "b"]);
    expect(pileOf(pts, "c")).toEqual(["c"]);
    expect(pileOf(pts, "d")).toEqual(["d"]);
    expect(pileOf(pts, "zz")).toEqual([]);
  });
});
