import { afterEach, describe, expect, it, vi } from "vitest";
import { darkTip, endDot, labsBar, lastLabel, pct1, reveal } from "./chart";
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

describe("labsBar", () => {
  it("fades a vertical bar top to bottom with a rounded top", () => {
    const b = labsBar("#0d7480") as { borderRadius: number[]; color: { y2: number; colorStops: { color: string }[] } };
    expect(b.borderRadius).toEqual([3, 3, 0, 0]);
    expect(b.color.y2).toBe(1);
    expect(b.color.colorStops[0].color).toBe("#0d7480");
    expect(b.color.colorStops.at(-1)?.color).toBe("rgba(13, 116, 128, 0.4)");
  });

  it("fades a horizontal bar right to left with a rounded right end", () => {
    const b = labsBar("#0d7480", true) as { borderRadius: number[]; color: { x: number; x2: number } };
    expect(b.borderRadius).toEqual([0, 3, 3, 0]);
    expect(b.color.x).toBe(1);
    expect(b.color.x2).toBe(0);
  });
});

describe("endDot", () => {
  it("draws only the last point", () => {
    const d = endDot(3, "#0d7480") as { symbolSize: (v: unknown, p: { dataIndex: number }) => number };
    expect(d.symbolSize(0, { dataIndex: 2 })).toBe(8);
    expect(d.symbolSize(0, { dataIndex: 0 })).toBe(0);
  });
});

describe("reveal", () => {
  const motion = () => vi.stubGlobal("matchMedia", () => ({ matches: true }));
  afterEach(() => vi.unstubAllGlobals());

  it("turns the entrance off under reduced motion", () => {
    motion();
    expect(reveal(2)).toEqual({ animation: false });
  });

  it("delays later series by 30 ms each", () => {
    const r = reveal(2) as { animationDelay: (i: number) => number };
    expect(r.animationDelay(0)).toBe(60);
  });

  it("gives line series a plain number so ECharts times end dots to the sweep", () => {
    expect(reveal(2, true).animationDelay).toBe(60);
  });
});

describe("endDot and darkTip", () => {
  it("never samples the last dot away", () => {
    expect(endDot(3, "#0d7480").showAllSymbol).toBe(true);
  });

  it("keeps the theme tooltip's tabular numbers and pop shadow", () => {
    const css = String(darkTip(k).extraCssText);
    expect(css).toContain("font-variant-numeric: tabular-nums");
    expect(css).toContain("var(--shadow-pop)");
    expect(css).toContain("backdrop-filter:blur(8px)");
  });
});
