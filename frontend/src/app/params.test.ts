// Route guard tests: int/slug/uuid validation, return-path sanitizing, router loaders throw 404.
import { describe, expect, it } from "vitest";
import { isSlug, isUuid, parsePositiveInt, safeReturnPath } from "./params";
import { guard } from "./router";

describe("param guards", () => {
  it.each([["37", 37], ["1", 1]])("accepts int %s", (raw, n) => expect(parsePositiveInt(raw)).toBe(n));
  it.each(["0", "037", "-1", "3.0", "1e3", "abc", "", "9999999999", " 3"])("rejects int %j", (raw) => expect(parsePositiveInt(raw)).toBeNull());
  it("validates slugs", () => {
    expect(isSlug("openai")).toBe(true);
    expect(isSlug("openai-users")).toBe(true);
    for (const bad of ["OpenAI", "a--b", "-a", "a-", "a/b", "a b", "%2e%2e", "x".repeat(129)]) expect(isSlug(bad)).toBe(false);
  });
  it("validates uuids", () => {
    expect(isUuid("e0e6f6f4-beec-4bb0-bd49-e3ff076fd4f8")).toBe(true);
    expect(isUuid("e0e6f6f4beec4bb0bd49e3ff076fd4f8")).toBe(false);
    expect(isUuid("../etc")).toBe(false);
  });
  it("sanitizes return paths", () => {
    expect(safeReturnPath("/trends?x=1")).toBe("/trends?x=1");
    for (const bad of [null, "", "//evil.com", "https://evil.com", "/\\evil.com", "/\t/evil.com", "/\n/evil.com", "/\\/evil.com", "/offline?from=/"])
      expect(safeReturnPath(bad)).toBe("/");
  });
  it("route loaders throw a 404 response for bad params", () => {
    const load = guard("id", "int");
    const args = (id: string) => ({ params: { id }, request: new Request("http://x/"), context: {} }) as unknown as Parameters<typeof load>[0];
    expect(load(args("12"))).toBeNull();
    try {
      load(args("abc"));
      expect.unreachable();
    } catch (e) {
      expect((e as Response).status).toBe(404);
    }
  });
});
