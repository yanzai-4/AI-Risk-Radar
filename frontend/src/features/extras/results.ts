// Results page extras: causal mix bars and vendor usage metrics (descriptive context, never part of the score).
import type { CausalMix, VendorMetric } from "../../api/schemas";
import { t } from "../../i18n";
import { VENDORS } from "../labs/vendors";

const ORDER: Record<"entity" | "intent" | "timing", string[]> = {
  entity: ["AI", "Human", "Other"],
  intent: ["Intentional", "Unintentional", "Other"],
  timing: ["Pre-deployment", "Post-deployment", "Other"],
};

/** One 100% bar per causal dimension: largest share first (ties in label order), zero shares dropped. */
export function causalBars(mix: CausalMix) {
  return (["entity", "intent", "timing"] as const).map((dim) => {
    // Stored share objects lose key order (MySQL JSON), so order is always derived here.
    const rank = (v: string) => {
      const i = ORDER[dim].indexOf(v);
      return i < 0 ? ORDER[dim].length : i;
    };
    const parts = Object.entries(mix[dim])
      .filter(([, s]) => s > 0)
      .sort(([a, sa], [b, sb]) => sb - sa || rank(a) - rank(b) || a.localeCompare(b))
      .map(([value, share]) => ({ value, share }));
    return { dim, parts };
  });
}

const SEG_COLORS = ["var(--c-series-2)", "var(--c-series-3)", "var(--c-series-7)", "var(--c-text-muted)"];

/** Fixed colour of a causal label (teal, amber, slate by label order; muted for unknown labels). */
export function causalColor(dim: "entity" | "intent" | "timing", value: string): string {
  const i = ORDER[dim].indexOf(value);
  return SEG_COLORS[i < 0 ? SEG_COLORS.length - 1 : i];
}

/** Round to at most `d` decimals. */
const round = (x: number, d: number) => Math.round(x * 10 ** d) / 10 ** d;

/** Display text of one vendor metric by its unit. */
export function formatMetric(m: VendorMetric): string {
  if (m.unit === "share") return t("extras.metric.share", { value: round(m.value * 100, 1) });
  if (m.unit === "pct") return t("extras.metric.pct", { value: round(m.value, 1) });
  if (m.unit === "score") return t("extras.metric.score", { value: round(m.value, 2) });
  return t("extras.metric.index", { value: round(m.value, 2) });
}

/** Metrics grouped by vendor, in the fixed vendor order (unknown vendors last). */
export function metricsByVendor(metrics: VendorMetric[]): { vendor: string; items: VendorMetric[] }[] {
  const pos = (v: string) => {
    const i = (VENDORS as readonly string[]).indexOf(v);
    return i < 0 ? VENDORS.length : i;
  };
  const groups = new Map<string, VendorMetric[]>();
  for (const m of metrics) groups.set(m.vendor, [...(groups.get(m.vendor) ?? []), m]);
  return [...groups.entries()].sort(([a], [b]) => pos(a) - pos(b) || a.localeCompare(b)).map(([vendor, items]) => ({ vendor, items }));
}
