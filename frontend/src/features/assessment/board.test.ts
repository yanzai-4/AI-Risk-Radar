import { describe, expect, it } from "vitest";
import { riskBoard, type TrendRow } from "./board";

const row = (period: string, d: number, count: number): TrendRow => ({ period, risk_domain: `${d}. Domain ${d}`, count });

describe("riskBoard", () => {
  it("builds 24 months ending the month before the snapshot, across a year boundary", () => {
    const b = riskBoard([], "2026-01-15");
    expect(b.months).toHaveLength(24);
    expect(b.months[0]).toBe("2024-01");
    expect(b.months[11]).toBe("2024-12");
    expect(b.months[12]).toBe("2025-01");
    expect(b.months[23]).toBe("2025-12");
  });

  it("without a snapshot date treats the newest period as the unfinished snapshot month", () => {
    const b = riskBoard([row("2025-12", 1, 3), row("2026-03", 2, 4)], null);
    expect(b.months[23]).toBe("2026-02");
    expect(b.currentTotal).toBe(3);
  });

  it("splits current and prior windows and zero-fills missing months", () => {
    const b = riskBoard([row("2026-10", 1, 5), row("2025-11", 1, 2), row("2025-10", 1, 7), row("2024-10", 1, 99)], "2026-11-23");
    const d1 = b.domains.find((d) => d.i === 1)!;
    expect(d1.current).toBe(7);
    expect(d1.prior).toBe(7);
    expect(d1.series).toHaveLength(12);
    expect(d1.series[0]).toBe(2);
    expect(d1.series[11]).toBe(5);
    expect(d1.series.slice(1, 11).every((v) => v === 0)).toBe(true);
    expect(b.totals[11]).toBe(7);
    expect(b.totals[23]).toBe(5);
    expect(b.currentTotal).toBe(7);
  });

  it("ranks by current count, ties by domain index, with shares of the current total", () => {
    const b = riskBoard([row("2026-10", 5, 4), row("2026-10", 2, 4), row("2026-09", 7, 8)], "2026-11-01");
    expect(b.domains.map((d) => d.i)).toEqual([7, 2, 5, 1, 3, 4, 6]);
    expect(b.domains[0].share).toBeCloseTo(0.5);
    expect(b.domains[1].share).toBeCloseTo(0.25);
    expect(b.domains[3].share).toBe(0);
  });

  it("reports percent change when prior >= 10, signed count below, flat when equal", () => {
    const b = riskBoard(
      [row("2026-10", 1, 37), row("2025-10", 1, 13), row("2026-10", 2, 10), row("2025-10", 2, 14), row("2026-10", 3, 5), row("2025-10", 3, 1), row("2026-10", 4, 3), row("2025-10", 4, 3)],
      "2026-11-23",
    );
    const by = (i: number) => b.domains.find((d) => d.i === i)!.change;
    expect(by(1)).toEqual({ dir: "up", mode: "pct", value: 185 });
    expect(by(2)).toEqual({ dir: "down", mode: "pct", value: 29 });
    expect(by(3)).toEqual({ dir: "up", mode: "count", value: 4 });
    expect(by(4)).toEqual({ dir: "flat", mode: "count", value: 0 });
  });

  it("ignores rows with unknown or unlabeled domains", () => {
    const b = riskBoard([row("2026-10", 1, 2), { period: "2026-10", risk_domain: "Unlabeled", count: 9 }, row("2026-10", 9, 4)], "2026-11-23");
    expect(b.currentTotal).toBe(2);
    expect(b.domains).toHaveLength(7);
  });
});
