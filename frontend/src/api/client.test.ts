// Client tests: error envelope parsing, GET retry with backoff on network/5xx, no retry for POST or 4xx.
import { afterEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";
import { ApiError, apiRequest, buildUrl, parseError } from "./client";

/** JSON response helper. */
const json = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("parseError", () => {
  it("reads the error envelope", () => {
    const e = parseError(404, { error: { code: "not_found", message: "incident not found", request_id: "rid-1", details: { id: 9 } } }, "hdr");
    expect(e).toMatchObject({ code: "not_found", message: "incident not found", status: 404, requestId: "rid-1", details: { id: 9 } });
  });
  it("falls back to the header request id and FastAPI detail", () => {
    const e = parseError(422, { detail: [{ loc: ["body"] }] }, "hdr-2");
    expect(e.code).toBe("validation_error");
    expect(e.requestId).toBe("hdr-2");
  });
  it("keeps the parsed body of a non-envelope error (e.g. /ready 503)", () => {
    const body = { status: "degraded", checks: { mysql: "ok", neo4j: "error" } };
    const e = parseError(503, body, "h");
    expect(e.body).toEqual(body);
    expect(e.details).toEqual(body);
    expect(e.transient).toBe(true);
  });
  it("handles a non-JSON body", () => {
    const e = parseError(502, null, null);
    expect(e).toMatchObject({ code: "http_502", status: 502, requestId: null });
    expect(e.transient).toBe(true);
  });
});

describe("apiRequest", () => {
  it("retries GET on 5xx then succeeds, sending X-Request-ID", async () => {
    vi.useFakeTimers();
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(json(503, { error: { code: "unavailable", message: "down" } }))
      .mockResolvedValueOnce(json(200, { status: "ok", version: "0.2.0" }));
    vi.stubGlobal("fetch", fetchMock);
    const p = apiRequest("/health", { schema: z.object({ status: z.string(), version: z.string() }) });
    await vi.runAllTimersAsync();
    await expect(p).resolves.toEqual({ status: "ok", version: "0.2.0" });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const headers = fetchMock.mock.calls[0][1].headers as Record<string, string>;
    expect(headers["X-Request-ID"]).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("maps network failure to status 0 after exhausting retries", async () => {
    vi.useFakeTimers();
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);
    const p = apiRequest("/health", { retries: 2 });
    const settled = p.catch((e: unknown) => e);
    await vi.runAllTimersAsync();
    const err = await settled;
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).code).toBe("network");
    expect((err as ApiError).status).toBe(0);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("never retries POST or 4xx", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json(500, { error: { code: "boom", message: "x", request_id: "r" } }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(apiRequest("/assessments", { method: "POST", body: {} })).rejects.toMatchObject({ code: "boom", requestId: "r" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    fetchMock.mockResolvedValue(json(404, { error: { code: "not_found", message: "nope" } }));
    await expect(apiRequest("/incidents/1")).rejects.toMatchObject({ status: 404 });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("rejects responses that do not match the schema", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(200, { status: 1 })));
    await expect(apiRequest("/health", { schema: z.object({ status: z.string() }) })).rejects.toMatchObject({ code: "invalid_response" });
  });

  it("drops empty query values and encodes the rest", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json(200, {}));
    vi.stubGlobal("fetch", fetchMock);
    await apiRequest("/incidents", { query: { query: "a&b c", cursor: undefined, organization: "" } });
    expect(fetchMock.mock.calls[0][0]).toBe("http://127.0.0.1:8000/api/v1/incidents?query=a%26b+c");
  });
});

describe("serverMessage", () => {
  it("prefers the server's words over a status code", async () => {
    const { serverMessage } = await import("./client");
    expect(serverMessage({ message: "Neo4j is down" })).toBe("Neo4j is down");
    expect(serverMessage({ status: "degraded", checks: {} })).toBe("The server reports: degraded.");
    expect(serverMessage("Bad gateway")).toBe("Bad gateway");
    expect(serverMessage(null)).toBeNull();
    expect(parseError(503, null, null).message).not.toMatch(/status 503/);
  });
});

describe("buildUrl with repeated parameters", () => {
  it("repeats array values and drops empty arrays and blanks", () => {
    const url = new URL(buildUrl("/disclosures", { vendor: ["openai", "meta"], kind: [], query: "", limit: 5 }));
    expect(url.pathname).toBe("/api/v1/disclosures");
    expect(url.searchParams.getAll("vendor")).toEqual(["openai", "meta"]);
    expect(url.searchParams.has("kind")).toBe(false);
    expect(url.searchParams.has("query")).toBe(false);
    expect(url.searchParams.get("limit")).toBe("5");
  });
});
