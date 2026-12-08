// Every committed labs file parses with its schema and agrees with sources.json; fetchLabsFile validates.
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../api/client";
import { fetchLabsFile, LABS_FILES, type LabsFileName, labsFileUrl } from "./labsSchemas";

const committed = import.meta.glob("../../public/data/labs/*.json", { eager: true, import: "default" }) as Record<
  string,
  unknown
>;

/** Return the committed JSON of one labs file. */
function load(name: LabsFileName): unknown {
  const value = committed[`../../public/data/labs/${name}.json`];
  if (value === undefined) throw new Error(`missing ${name}.json`);
  return value;
}

const names = Object.keys(LABS_FILES) as LabsFileName[];

describe("committed labs files", () => {
  it("has exactly one file per schema", () => {
    expect(Object.keys(committed).map((k) => k.split("/").pop()).sort()).toEqual(names.map((n) => `${n}.json`).sort());
  });

  it.each(names)("%s parses with its schema", (name) => {
    const result = LABS_FILES[name].safeParse(load(name));
    expect(result.success, JSON.stringify(result.error?.issues.slice(0, 3))).toBe(true);
  });

  it("share one registry hash and only cite registered sources", () => {
    const sources = LABS_FILES.sources.parse(load("sources"));
    const ids = new Set(sources.data.sources.map((s) => s.id));
    for (const name of names) {
      const file = LABS_FILES[name].parse(load(name));
      expect(file.registry_sha256).toBe(sources.registry_sha256);
      for (const id of file.source_ids) expect(ids.has(id), `${name}: ${id}`).toBe(true);
    }
  });

  it("usage series values sum to 1", () => {
    const file = LABS_FILES["usage-activities"].parse(load("usage-activities"));
    for (const s of file.data.series) {
      const sum = Object.values(s.values).reduce((a, b) => a + b, 0);
      expect(Math.abs(sum - 1)).toBeLessThan(2e-3);
    }
  });

  it("world dots stay inside the grid and cover every usage country", () => {
    const { data } = LABS_FILES["world-dots"].parse(load("world-dots"));
    const cells = data.grid.cols * data.grid.rows;
    for (const ids of [...Object.values(data.countries), data.unassigned]) for (const c of ids) expect(c).toBeLessThan(cells);
    const geo = LABS_FILES["usage-geography"].parse(load("usage-geography"));
    for (const c of geo.data.countries) expect(c.iso2 in data.countries || c.iso2 in data.points, c.iso2).toBe(true);
  });

  it("atlas tactics are unique", () => {
    const { data } = LABS_FILES["atlas-tactics"].parse(load("atlas-tactics"));
    expect(new Set(data.tactics.map((x) => x.id)).size).toBe(16);
  });
});

describe("new labs schemas", () => {
  const envelope = { schema_version: 1, registry_sha256: "a".repeat(64), source_ids: ["x"], inputs: {} };
  const grid = { step: 1.5, lon0: -180, lat0: 90, cols: 240, rows: 100 };

  it("parses a small world-dots file and rejects bad codes and negative cells", () => {
    const ok = { ...envelope, data: { grid, countries: { DE: [1, 2] }, unassigned: [3], points: { GI: [-5.35, 36.14] } } };
    expect(LABS_FILES["world-dots"].safeParse(ok).success).toBe(true);
    expect(LABS_FILES["world-dots"].safeParse({ ...ok, data: { ...ok.data, countries: { de: [1] } } }).success).toBe(false);
    expect(LABS_FILES["world-dots"].safeParse({ ...ok, data: { ...ok.data, unassigned: [-1] } }).success).toBe(false);
  });

  it("needs exactly 16 well-formed atlas tactics", () => {
    const tactics = Array.from({ length: 16 }, (_, i) => ({ id: `AML.TA${String(i).padStart(4, "0")}`, name: `T${i}` }));
    const ok = { ...envelope, data: { release: "2026.09", tactics } };
    expect(LABS_FILES["atlas-tactics"].safeParse(ok).success).toBe(true);
    expect(LABS_FILES["atlas-tactics"].safeParse({ ...ok, data: { ...ok.data, tactics: tactics.slice(1) } }).success).toBe(false);
    const bad = [{ id: "TA0001", name: "x" }, ...tactics.slice(1)];
    expect(LABS_FILES["atlas-tactics"].safeParse({ ...ok, data: { ...ok.data, tactics: bad } }).success).toBe(false);
  });
});

describe("fetchLabsFile", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("adds the version and returns parsed data", async () => {
    const fetchMock = vi.fn(
      async (_input: RequestInfo | URL, _init?: RequestInit) =>
        new Response(JSON.stringify(load("safety-cards")), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const file = await fetchLabsFile("safety-cards", { version: "abc" });
    expect(fetchMock.mock.calls[0][0]).toBe(labsFileUrl("safety-cards", "abc"));
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/data\/labs\/safety-cards\.json\?v=abc$/);
    expect(file.schema_version).toBe(1);
  });

  it("rejects a wrong shape and a missing file", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ schema_version: 2 }), { status: 200 })));
    await expect(fetchLabsFile("sources")).rejects.toMatchObject({ code: "invalid_response" });
    vi.stubGlobal("fetch", vi.fn(async () => new Response("", { status: 404 })));
    await expect(fetchLabsFile("sources")).rejects.toBeInstanceOf(ApiError);
  });
});
