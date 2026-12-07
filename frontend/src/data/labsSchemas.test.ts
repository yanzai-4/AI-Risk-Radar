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
  it("has exactly the eight files", () => {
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
