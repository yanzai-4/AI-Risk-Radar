import { describe, expect, it } from "vitest";
import type { VendorMetric } from "../../api/schemas";
import { causalBars, causalVerdict, formatMetric, metricsByVendor, ringArcs } from "./results";

describe("causalBars", () => {
  it("orders shares largest first, ties in label order, and drops zero shares", () => {
    const bars = causalBars({ entity: { Other: 0.1, Human: 0.3, AI: 0.6 }, intent: { Unintentional: 1, Intentional: 0 }, timing: { Mystery: 0.5, "Post-deployment": 0.5 }, labelled: 12 });
    expect(bars[0]).toEqual({ dim: "entity", parts: [{ value: "AI", share: 0.6 }, { value: "Human", share: 0.3 }, { value: "Other", share: 0.1 }] });
    expect(bars[1].parts).toEqual([{ value: "Unintentional", share: 1 }]);
    expect(bars[2].parts.map((p) => p.value)).toEqual(["Post-deployment", "Mystery"]);
  });

  it("sorts by value whatever the key order of the stored object", () => {
    const bars = causalBars({ entity: { AI: 0.2, Human: 0.7, Other: 0.1 }, intent: {}, timing: {}, labelled: 3 });
    expect(bars[0].parts.map((p) => p.value)).toEqual(["Human", "AI", "Other"]);
    expect(bars[1].parts).toEqual([]);
  });
});

const metric = (over: Partial<VendorMetric>): VendorMetric =>
  ({ vendor: "openai", dataset: "d", release: "r", period_start: "2026-01-01", period_end: "2026-03-31", metric: "iwa_share", value: 0.0123, unit: "share", ...over }) as VendorMetric;

describe("metrics", () => {
  it("labels each metric by name and formats by unit", () => {
    expect(formatMetric(metric({ metric: "share_of_work_messages", unit: "share", value: 0.0123 }))).toBe("share of work messages 1.2%");
    expect(formatMetric(metric({ metric: "pct", unit: "pct", value: 44.16 }))).toBe("share of use 44.2%");
    expect(formatMetric(metric({ metric: "automation_pct", unit: "pct", value: 30 }))).toBe("automation 30%");
    expect(formatMetric(metric({ metric: "augmentation_pct", unit: "pct", value: 70 }))).toBe("augmentation 70%");
    expect(formatMetric(metric({ metric: "ai_autonomy_mean", unit: "score", value: 0.4567 }))).toBe("autonomy score 0.46");
    expect(formatMetric(metric({ metric: "odd_metric", unit: "index", value: 1.234 }))).toBe("odd_metric 1.23");
  });

  it("names Microsoft metrics (0-1 shares), and puts share of use first", () => {
    expect(formatMetric(metric({ metric: "completion_user", unit: "share", value: 0.5371 }))).toBe("completion rate 53.7%");
    expect(formatMetric(metric({ metric: "impact_scope_user", unit: "share", value: 0.601 }))).toBe("impact scope 60.1%");
    expect(formatMetric(metric({ metric: "share_user", unit: "share", value: 0.088 }))).toBe("share of use 8.8%");
    expect(formatMetric(metric({ metric: "ai_autonomy_mean", unit: "score", value: 2.531 }))).toBe("autonomy score 2.53");
    const g = metricsByVendor([
      metric({ vendor: "microsoft", metric: "completion_user" }),
      metric({ vendor: "microsoft", metric: "impact_scope_user" }),
      metric({ vendor: "microsoft", metric: "share_user" }),
    ]);
    expect(g[0].items.map((m) => m.metric)).toEqual(["share_user", "completion_user", "impact_scope_user"]);
  });

  it("keeps only the latest period per vendor, dataset and metric", () => {
    const g = metricsByVendor([
      metric({ period_end: "2025-12-31", value: 0.01 }),
      metric({ period_end: "2026-03-31", value: 0.02 }),
      metric({ period_end: "2025-09-30", value: 0.03 }),
    ]);
    expect(g).toHaveLength(1);
    expect(g[0].items.map((m) => m.value)).toEqual([0.02]);
  });

  it("prefers Claude.ai over the API for Anthropic and labels the datasets", () => {
    const g = metricsByVendor([
      metric({ vendor: "anthropic", dataset: "1p_api", metric: "pct" }),
      metric({ vendor: "anthropic", dataset: "claude_ai", metric: "pct" }),
      metric({ vendor: "anthropic", dataset: "claude_ai", metric: "automation_pct" }),
      metric({ vendor: "openai", dataset: "signals_iwa_us" }),
    ]);
    expect(g.map((x) => [x.vendor, x.label, x.items.length])).toEqual([
      ["openai", "US ChatGPT users", 1],
      ["anthropic", "Claude.ai", 2],
    ]);
  });

  it("keeps the API when it is Anthropic's only dataset, and groups vendors in vendor order", () => {
    const g = metricsByVendor([metric({ vendor: "microsoft", dataset: "copilot_conversations" }), metric({ vendor: "anthropic", dataset: "1p_api" })]);
    expect(g.map((x) => [x.vendor, x.label])).toEqual([["anthropic", "API"], ["microsoft", "US Bing Copilot users"]]);
  });
});

describe("vendorVisuals", () => {
  it("maps the saved assessment's metrics to share, split, arcs and dots per vendor dataset", async () => {
    const { vendorVisuals } = await import("./results");
    const saved = (await import("./assessment-e5f76a05.fixture.json")).default;
    const groups = metricsByVendor(saved.metrics as VendorMetric[]);
    const v = Object.fromEntries(groups.map((g) => [g.vendor, vendorVisuals(g.items)]));
    // OpenAI: a 0-1 share shown as percent.
    expect(v.openai).toEqual({ share: { metric: "share_of_work_messages", pct: 0.082 } });
    // Anthropic (Claude.ai): pct share, automation/augmentation split, autonomy score on a 1-5 scale.
    expect(v.anthropic).toEqual({
      share: { metric: "pct", pct: 0.19 },
      split: { automation: 47.21, augmentation: 52.79 },
      dots: { metric: "ai_autonomy_mean", value: 2.53 },
    });
    // Microsoft: share of use, and completion / impact scope as 0-1 arcs.
    expect(v.microsoft.share).toEqual({ metric: "share_user", pct: expect.closeTo(0.199, 3) });
    expect(v.microsoft.arcs).toEqual([
      { metric: "completion_user", value: expect.closeTo(0.537, 3) },
      { metric: "impact_scope_user", value: expect.closeTo(0.601, 3) },
    ]);
  });

  it("returns an empty object for unknown metrics and skips a split with one side missing", async () => {
    const { vendorVisuals } = await import("./results");
    expect(vendorVisuals([metric({ metric: "mystery", unit: "score", value: 3 })])).toEqual({});
    expect(vendorVisuals([metric({ metric: "automation_pct", unit: "pct", value: 40 })])).toEqual({});
  });
});

describe("ringArcs", () => {
  it("covers the ring minus one gap per arc, largest first from 12 o'clock", () => {
    const arcs = ringArcs([{ value: "AI", share: 0.6 }, { value: "Human", share: 0.3 }, { value: "Other", share: 0.1 }], 0.02);
    expect(arcs.map((a) => a.value)).toEqual(["AI", "Human", "Other"]);
    expect(arcs[0].start).toBe(0);
    const total = arcs.reduce((s, a) => s + a.length, 0);
    expect(total).toBeCloseTo(1 - 3 * 0.02, 10);
    expect(arcs[0].length / arcs[1].length).toBeCloseTo(2, 10);
    expect(arcs[1].start).toBeCloseTo(arcs[0].length + 0.02, 10);
    expect(arcs[2].start + arcs[2].length + 0.02).toBeCloseTo(1, 10);
  });

  it("draws a single part as a full ring without a gap", () => {
    expect(ringArcs([{ value: "AI", share: 1 }], 0.02)).toEqual([{ value: "AI", share: 1, start: 0, length: 1 }]);
  });

  it("returns no arcs for no parts", () => {
    expect(ringArcs([], 0.02)).toEqual([]);
  });
});

describe("causalVerdict", () => {
  it("says always/all when one part has everything", () => {
    expect(causalVerdict("entity", [{ value: "AI", share: 1 }])).toBe("Always the AI itself");
    expect(causalVerdict("timing", [{ value: "Pre-deployment", share: 0.9995 }, { value: "Other", share: 0.0005 }])).toBe("All before release");
  });

  it("says mostly from 60%", () => {
    expect(causalVerdict("intent", [{ value: "Unintentional", share: 0.6 }, { value: "Intentional", share: 0.4 }])).toBe("Mostly by accident");
    expect(causalVerdict("entity", [{ value: "Human", share: 0.75 }, { value: "AI", share: 0.25 }])).toBe("Mostly a person");
  });

  it("says mixed below 60%", () => {
    expect(causalVerdict("intent", [{ value: "Intentional", share: 0.55 }, { value: "Unintentional", share: 0.45 }])).toBe("Mixed causes");
  });

  it("gives no verdict for unknown or Other leaders, or no parts", () => {
    expect(causalVerdict("entity", [{ value: "Mystery", share: 0.9 }])).toBeNull();
    expect(causalVerdict("entity", [{ value: "Other", share: 0.9 }])).toBeNull();
    expect(causalVerdict("entity", [])).toBeNull();
  });
});
