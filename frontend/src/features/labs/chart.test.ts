import { describe, expect, it } from "vitest";
import { lastLabel, pct1 } from "./chart";
import type { VizTokens } from "../../lib/viz/theme";

const k = { text: "#111111", muted: "#666666", mono: "monospace", font: "sans-serif" } as VizTokens;

describe("lastLabel", () => {
  it("labels only the last point, right-aligned so it stays inside the plot", () => {
    const fmt = lastLabel(3, "32%", k);
    expect(fmt.show).toBe(true);
    expect(fmt.align).toBe("right");
    expect(fmt.formatter({ dataIndex: 2 })).toBe("32%");
    expect(fmt.formatter({ dataIndex: 1 })).toBe("");
  });

  it("shows nothing for an empty series", () => {
    expect(lastLabel(0, "x", k).formatter({ dataIndex: 0 })).toBe("");
  });
});

describe("pct1", () => {
  it("formats a 0-100 number with at most one decimal", () => {
    expect(pct1(12.345)).toBe("12.3%");
    expect(pct1(40)).toBe("40%");
  });
});
