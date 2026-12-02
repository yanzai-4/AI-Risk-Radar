// Name batcher tests: one batch call per tick, 404 falls back to per-slug lookups.
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "./client";
import { createNameBatcher } from "./queries";

describe("createNameBatcher", () => {
  it("batches slugs from the same tick into one request", async () => {
    const request = vi.fn().mockResolvedValue({ names: { xai: "xAI", openai: "OpenAI" } });
    const b = createNameBatcher(request as never);
    const [x, o, u] = await Promise.all([b.load("xai"), b.load("openai"), b.load("nobody")]);
    expect([x, o, u]).toEqual(["xAI", "OpenAI", null]);
    expect(request).toHaveBeenCalledTimes(1);
    expect(request.mock.calls[0][0]).toBe("/organizations/names?slug=xai&slug=openai&slug=nobody");
  });

  it("falls back to per-slug lookups when the batch endpoint is missing", async () => {
    const request = vi.fn(async (path: string) => {
      if (path.startsWith("/organizations/names")) throw new ApiError({ code: "not_found", message: "x", status: 404 });
      if (path === "/organizations/xai") return { organization: { slug: "xai", display_name: "xAI" } };
      throw new ApiError({ code: "not_found", message: "x", status: 404 });
    });
    const b = createNameBatcher(request as never);
    expect(await Promise.all([b.load("xai"), b.load("ghost")])).toEqual(["xAI", null]);
    await b.load("xai");
    expect(request.mock.calls.filter((c) => String(c[0]).startsWith("/organizations/names"))).toHaveLength(1);
  });
});
