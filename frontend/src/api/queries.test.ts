// Query helper tests: slug fallback names.
import { describe, expect, it } from "vitest";
import { slugToName } from "./queries";

describe("slugToName", () => {
  it("title-cases hyphenated slugs", () => {
    expect(slugToName("openai-users")).toBe("Openai Users");
    expect(slugToName("xai")).toBe("Xai");
    expect(slugToName("a--b")).toBe("A B");
  });
});
