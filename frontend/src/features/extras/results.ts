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

type Part = { value: string; share: number };

/** Ring arcs (fractions of the circumference) for ordered parts: one gap after each arc, a single part fills the ring. */
export function ringArcs(parts: Part[], gap: number): (Part & { start: number; length: number })[] {
  if (parts.length === 1) return [{ ...parts[0], start: 0, length: 1 }];
  const total = parts.reduce((s, p) => s + p.share, 0);
  const room = 1 - parts.length * gap;
  let at = 0;
  return parts.map((p) => {
    const length = (p.share / total) * room;
    const arc = { ...p, start: at, length };
    at += length + gap;
    return arc;
  });
}

/** Short verdict for a dimension's ordered parts: "always/all", "mostly" or "mixed"; null for unknown leaders. */
export function causalVerdict(dim: "entity" | "intent" | "timing", parts: Part[]): string | null {
  const top = parts[0];
  if (!top) return null;
  if (top.share < 0.6) return t("extras.causal.verdict.mixed");
  if (top.value === "Other" || !ORDER[dim].includes(top.value)) return null;
  return t(`extras.causal.verdict.${top.share >= 0.999 ? "all" : "mostly"}.${top.value}`);
}

/** Round to at most `d` decimals. */
const round = (x: number, d: number) => Math.round(x * 10 ** d) / 10 ** d;

/** Known metrics in display order (shares of use first). */
const METRIC_NAMES = ["pct", "share_user", "share_of_work_messages", "automation_pct", "augmentation_pct", "completion_user", "impact_scope_user", "ai_autonomy_mean"];
const DATASET_NAMES = ["signals_iwa_us", "claude_ai", "1p_api", "copilot_conversations"];

/** Display name of a metric (raw id for unknown metrics). */
const metricName = (id: string): string => (METRIC_NAMES.includes(id) ? t(`extras.metric.name.${id}`) : id);

/** Display name of a vendor dataset (raw id for unknown datasets). */
const datasetName = (id: string): string => (DATASET_NAMES.includes(id) ? t(`extras.dataset.${id}`) : id);

/** Display position of a metric (unknown metrics last). */
const metricRank = (id: string): number => {
  const i = METRIC_NAMES.indexOf(id);
  return i < 0 ? METRIC_NAMES.length : i;
};

/** Display text of one vendor metric: its name, then the value formatted by unit. */
export function formatMetric(m: VendorMetric): string {
  const value = m.unit === "share" ? `${round(m.value * 100, 1)}%` : m.unit === "pct" ? `${round(m.value, 1)}%` : String(round(m.value, 2));
  return `${metricName(m.metric)} ${value}`;
}

/** One vendor dataset's latest metrics, with the dataset's display label. */
export interface VendorMetricGroup {
  vendor: string;
  dataset: string;
  label: string;
  items: VendorMetric[];
}

/** Latest period per (vendor, dataset, metric), grouped per vendor dataset in vendor order; Anthropic's API dataset is dropped when Claude.ai is present. */
export function metricsByVendor(metrics: readonly VendorMetric[]): VendorMetricGroup[] {
  const latest = new Map<string, VendorMetric>();
  for (const m of metrics) {
    const key = `${m.vendor}\u0000${m.dataset}\u0000${m.metric}`;
    const cur = latest.get(key);
    if (!cur || m.period_end > cur.period_end || (m.period_end === cur.period_end && m.release > cur.release)) latest.set(key, m);
  }
  const hasClaudeAi = [...latest.values()].some((m) => m.vendor === "anthropic" && m.dataset === "claude_ai");
  const groups = new Map<string, VendorMetricGroup>();
  for (const m of latest.values()) {
    if (hasClaudeAi && m.vendor === "anthropic" && m.dataset === "1p_api") continue;
    const key = `${m.vendor}\u0000${m.dataset}`;
    const g = groups.get(key) ?? { vendor: m.vendor, dataset: m.dataset, label: datasetName(m.dataset), items: [] };
    g.items.push(m);
    g.items.sort((a, b) => metricRank(a.metric) - metricRank(b.metric) || a.metric.localeCompare(b.metric));
    groups.set(key, g);
  }
  const pos = (v: string) => {
    const i = (VENDORS as readonly string[]).indexOf(v);
    return i < 0 ? VENDORS.length : i;
  };
  return [...groups.values()].sort((a, b) => pos(a.vendor) - pos(b.vendor) || a.vendor.localeCompare(b.vendor) || a.dataset.localeCompare(b.dataset));
}

/** Mini visuals of one vendor dataset: share of use in percent, automation/augmentation split, 0-1 arcs, 1-5 autonomy dots. */
export interface VendorVisuals {
  share?: { metric: string; pct: number };
  split?: { automation: number; augmentation: number };
  arcs?: { metric: string; value: number }[];
  dots?: { metric: string; value: number };
}

const SHARE_METRICS = ["pct", "share_user", "share_of_work_messages"];
const ARC_METRICS = ["completion_user", "impact_scope_user"];

/** Sort one dataset's metrics into mini visuals by metric id and unit (unknown metrics are left to the text line). */
export function vendorVisuals(items: readonly VendorMetric[]): VendorVisuals {
  const out: VendorVisuals = {};
  const get = (id: string) => items.find((m) => m.metric === id);
  const share = SHARE_METRICS.map(get).find((m) => m != null);
  if (share) out.share = { metric: share.metric, pct: share.unit === "share" ? share.value * 100 : share.value };
  const auto = get("automation_pct");
  const aug = get("augmentation_pct");
  if (auto && aug) out.split = { automation: auto.value, augmentation: aug.value };
  const arcs = ARC_METRICS.flatMap((id) => {
    const m = get(id);
    return m && m.unit === "share" ? [{ metric: id, value: m.value }] : [];
  });
  if (arcs.length) out.arcs = arcs;
  const autonomy = get("ai_autonomy_mean");
  if (autonomy) out.dots = { metric: autonomy.metric, value: autonomy.value };
  return out;
}
