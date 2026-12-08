// Incident page extras: MIT Tracker severity, OECD AIM link, MIT causal labels, GMF failures, CSET harm fields.
import type { IncidentDetail } from "../../api/schemas";
import { t } from "../../i18n";

const CAUSAL_VALUES = ["AI", "Human", "Intentional", "Unintentional", "Pre-deployment", "Post-deployment", "Other"];

/** Highest harm severity (1-5) from the MIT AI Incident Tracker, or null. */
export function mitSeverity(ratings: IncidentDetail["ratings"]): number | null {
  return ratings?.find((r) => r.source === "mit_tracker")?.highest_severity ?? null;
}

/** URL of the same incident in the OECD AI Incidents Monitor, or null. */
export function oecdLink(links: IncidentDetail["links"]): string | null {
  return links?.find((l) => l.source === "oecd_aim")?.url ?? null;
}

/** Causal labels that are set, in entity/intent/timing order. */
export function causalRows(c: IncidentDetail["causal"]): { dim: "entity" | "intent" | "timing"; value: string }[] {
  if (!c) return [];
  return (["entity", "intent", "timing"] as const).flatMap((dim) => (c[dim] ? [{ dim, value: c[dim] as string }] : []));
}

/** Display text of a causal label (unknown values shown as-is). */
export const causalLabel = (value: string): string => (CAUSAL_VALUES.includes(value) ? t(`extras.causal.value.${value}`) : value);

/** Trimmed, de-duplicated, non-empty values. */
const clean = (xs: readonly string[] | undefined) => [...new Set((xs ?? []).map((x) => x.trim()).filter(Boolean))];

/** Known and possible GMF failure types, or null when both are empty. */
export function gmfFailures(g: IncidentDetail["gmf"]): { known: string[]; potential: string[] } | null {
  if (!g) return null;
  const known = clean(g.known_failures);
  const potential = clean(g.potential_failures);
  return known.length || potential.length ? { known, potential } : null;
}

const CSET_FIELDS = [
  ["harmLevel", "ai_harm_level"],
  ["harmDomain", "harm_domain"],
  ["tangible", "tangible_harm"],
  ["criticalServices", "impact_on_critical_services"],
  ["minor", "involving_minor"],
] as const;

/** Filled CSET harm fields (raw CSET values). */
export function csetRows(c: IncidentDetail["cset"]): { key: (typeof CSET_FIELDS)[number][0]; value: string }[] {
  if (!c) return [];
  return CSET_FIELDS.flatMap(([key, field]) => {
    const v = c[field];
    return typeof v === "string" && v.trim() ? [{ key, value: v.trim() }] : [];
  });
}

/** Five severity cells, the first `level` filled; the level is rounded and clamped to 1-5 (NaN counts as 1). */
export function severityCells(level: number): boolean[] {
  const n = Number.isFinite(level) ? Math.min(5, Math.max(1, Math.round(level))) : 1;
  return Array.from({ length: 5 }, (_, i) => i < n);
}
