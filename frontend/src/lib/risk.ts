// Risk helpers shared by pages and effects (ported from the lab's LabCore): formatting, domains, levels.
import type { AssessmentResult, RiskLevel } from "../api/schemas";
import { t } from "../i18n";

export { t };

const nf = new Intl.NumberFormat("en-US");
const df = new Intl.DateTimeFormat("en-US", { year: "numeric", month: "short", day: "2-digit", timeZone: "UTC" });

/** Escape text for the effects' escaped markup strings (React code never needs this). */
export function esc(value: unknown): string {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c] ?? c,
  );
}

/** Format an integer with US grouping. */
export const num = (n: number): string => nf.format(n);
/** Format a 0..1 share as a whole percent number (no sign). */
export const pct = (x: number): number => Math.round(x * 100);
/** Format an ISO date (or datetime) as "Aug 01, 2016" (fixed width: zero-padded day; pair with .tabular). */
export const date = (iso: string | null | undefined): string =>
  iso ? df.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`)) : "";

/** Return the MIT domain number (1-7) from a label such as "1. Discrimination and Toxicity"; 0 if none. */
export function domainIndex(label: string | null | undefined): number {
  const m = /^(\d)\./.exec(label || "");
  return m ? Number(m[1]) : 0;
}

/** Weights of a risk score (same as the API: 0.85 x model probability + 0.15 x similar-incident share). */
export const MODEL_WEIGHT = 0.85;
export const SIMILAR_WEIGHT = 0.15;

/** Split a score into its model part and its similar-incident part; the two always add up to the score. */
export function scoreParts(score: number, probability: number | null | undefined, share: number): { model: number; similar: number } {
  const model = MODEL_WEIGHT * (probability ?? 0);
  const similar = (probability == null ? 1 : SIMILAR_WEIGHT) * share;
  const total = model + similar;
  return total > 0 ? { model: (score * model) / total, similar: (score * similar) / total } : { model: 0, similar: 0 };
}

/** Map a ranked-risk score to a level (same thresholds as the API: >= 0.25 high, >= 0.12 elevated). */
export function level(score: number): RiskLevel {
  if (score >= 0.25) return "high";
  if (score >= 0.12) return "elevated";
  return "low";
}

/** Ranked risks with domain index, rank and level (API level when present, else computed). */
export function rankedRisks(assessment: AssessmentResult) {
  return assessment.ranked_risks.map((r, k) => ({
    ...r,
    level: r.level ?? level(r.score),
    i: domainIndex(r.domain),
    rank: k + 1,
  }));
}

/** Similar incidents flattened (incident fields + score + MIT Tracker severity + domain index). */
export function similar(assessment: AssessmentResult) {
  return assessment.similar_incidents.map((s) => ({
    ...s.incident,
    score: s.score,
    severity: s.severity ?? null,
    i: domainIndex(s.incident.risk?.domain),
  }));
}

/** Mitigations grouped by ranked domain, in ranked order. */
export function mitigations(assessment: AssessmentResult) {
  const byDomain = assessment.mitigations ?? {};
  return rankedRisks(assessment)
    .filter((r) => byDomain[r.domain])
    .map((r) => ({ ...r, items: byDomain[r.domain] }));
}
