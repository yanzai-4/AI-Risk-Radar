import { afterEach, describe, expect, it } from "vitest";
import { chatStore, citationIds, citeId, linkCitations, phaseFor, starters } from "./chatLogic";

describe("linkCitations", () => {
  it("links cited ids in text", () => {
    expect(linkCitations("- **1281 — ChatGPT:** bad. See #545.", [1281, 545])).toBe("- **[#1281](cite:1281) — ChatGPT:** bad. See [#545](cite:545).");
  });
  it("skips uncited numbers, larger numbers, decimals, code and links", () => {
    const md = "In 12810 and 1281.5 cases, `1281` and [x](https://a.b/1281) stay; 2024 too.";
    expect(linkCitations(md, [1281])).toBe(md);
  });
  it("leaves text alone without citations", () => {
    expect(linkCitations("545 cases", [])).toBe("545 cases");
  });
});

describe("citationIds / citeId", () => {
  it("keeps unique positive integer ids", () => {
    expect(citationIds([3, "4", 3, "x", -1, 2.5, null])).toEqual([3, 4]);
  });
  it("parses only cite: hrefs", () => {
    expect(citeId("cite:12")).toBe(12);
    expect(citeId("https://x.y")).toBeNull();
    expect(citeId("cite:0")).toBeNull();
  });
});

describe("phaseFor", () => {
  it("moves plan → search → write", () => {
    expect([0, 2000, 9000].map(phaseFor)).toEqual(["plan", "search", "write"]);
  });
});

describe("starters", () => {
  it("prefers page context and always gives 3", () => {
    expect(starters({ hasCheck: true })[0]!.key).toBe("chat.starter.checkTop");
    expect(starters({ hasCheck: false, incidentId: 7 })[0]).toEqual({ key: "chat.starter.incident", vars: { id: 7 } });
    for (const c of [{ hasCheck: false }, { hasCheck: false, company: "openai" }]) expect(starters(c)).toHaveLength(3);
  });
});

describe("chatStore", () => {
  afterEach(() => sessionStorage.clear());
  it("round-trips and rejects bad data", () => {
    const sessionId = "1cf3a855-cf90-4440-9000-530e13a708e0";
    chatStore.write({ sessionId, assessmentId: null });
    expect(chatStore.read()).toEqual({ sessionId, assessmentId: null });
    for (const bad of ["..", "../../health", "a/b"]) {
      sessionStorage.setItem("rr:v1:chat", JSON.stringify({ sessionId: bad, assessmentId: null }));
      expect(chatStore.read()).toBeNull();
    }
    sessionStorage.setItem("rr:v1:chat", JSON.stringify({ sessionId: 5 }));
    expect(chatStore.read()).toBeNull();
    chatStore.clear();
    expect(sessionStorage.getItem("rr:v1:chat")).toBeNull();
  });
});
