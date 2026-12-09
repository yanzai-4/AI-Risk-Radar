import { describe, expect, it } from "vitest";
import { inlineCites, splitAction } from "./evidence";

describe("inlineCites", () => {
  it("turns a single cited id into a cite group", () => {
    const r = inlineCites("medical advice (1281) and more", [1281]);
    expect(r.segments).toEqual([
      { kind: "text", text: "medical advice " },
      { kind: "cite", ids: [1281] },
      { kind: "text", text: " and more" },
    ]);
    expect(r.rest).toEqual([]);
  });
  it("handles a multi-id group and several groups", () => {
    const r = inlineCites("a (1812, 1783) b (1374).", [1812, 1783, 1374]);
    expect(r.segments.filter((s) => s.kind === "cite")).toEqual([
      { kind: "cite", ids: [1812, 1783] },
      { kind: "cite", ids: [1374] },
    ]);
  });
  it("leaves non-cited numbers untouched", () => {
    const r = inlineCites("in (2024) and (1281, 9)", [1281]);
    expect(r.segments).toEqual([{ kind: "text", text: "in (2024) and (1281, 9)" }]);
    expect(r.rest).toEqual([1281]);
  });
  it("returns ids not mentioned inline as rest", () => {
    const r = inlineCites("x (5) y", [5, 6, 7]);
    expect(r.rest).toEqual([6, 7]);
  });
  it("passes text without parens through", () => {
    expect(inlineCites("plain text", [1])).toEqual({ segments: [{ kind: "text", text: "plain text" }], rest: [1] });
  });
});

describe("splitAction", () => {
  it("splits one ref", () => {
    expect(splitAction("Human Oversight (A1175_China_NTC2602024): Do X now.")).toEqual({
      refs: [{ name: "Human Oversight", id: "A1175_China_NTC2602024" }],
      body: "Do X now.",
    });
  });
  it("splits two refs joined by and", () => {
    expect(splitAction("Audit (A0877_Jones2024) and Red Team (A1139_China_NTC2602024): Do Y")).toEqual({
      refs: [
        { name: "Audit", id: "A0877_Jones2024" },
        { name: "Red Team", id: "A1139_China_NTC2602024" },
      ],
      body: "Do Y",
    });
  });
  it("handles the template form", () => {
    expect(splitAction("Content Filter (A0778_Hodes2025).")).toEqual({
      refs: [{ name: "Content Filter", id: "A0778_Hodes2025" }],
      body: "",
    });
  });
  it("keeps text with no prefix as body", () => {
    expect(splitAction("Log every output (daily).")).toEqual({ refs: [], body: "Log every output (daily)." });
  });
  it("keeps colons inside the body", () => {
    expect(splitAction("Audit (A0877_Jones2024): Note: check it")).toEqual({
      refs: [{ name: "Audit", id: "A0877_Jones2024" }],
      body: "Note: check it",
    });
  });
  it("keeps a sentence ending in a ref as body", () => {
    const text =
      "Audit shortlist and false-rejection rates across demographic groups using applications independently assessed against job criteria. Fix identified causes of material disparities and rerun the audit before launch (A1159_China_NTC2602024).";
    expect(splitAction(text)).toEqual({ refs: [], body: text });
  });
});
