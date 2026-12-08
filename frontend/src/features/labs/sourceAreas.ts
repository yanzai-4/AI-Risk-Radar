// Where each registry source shows up in the product (the /sources lineage stage) and licence-text classification.
import type { SourceEntry } from "../../data/labsSchemas";

/** Product areas a source can feed, in stage order. */
export const AREAS = ["assess", "trends", "companies", "labs", "library", "chat"] as const;
/** One product area. */
export type Area = (typeof AREAS)[number];

const VENDOR_CASES: Area[] = ["assess", "companies", "labs"];
const USAGE: Area[] = ["assess", "labs"];

/** Source id -> areas it feeds (from its `used_for` and where the UI shows its data). New sources must be added here. */
export const SOURCE_AREAS: Readonly<Record<string, readonly Area[]>> = {
  aiid: ["assess", "trends", "library", "chat"],
  mit_risk_repository: ["assess", "trends", "library", "chat"],
  mit_mitigations: ["assess", "library", "chat"],
  gmf: ["library"],
  cset_harm: ["library"],
  aiid_oecd: ["library"],
  oecd_aim: ["library"],
  mit_tracker: ["assess", "library"],
  charlotin: ["trends"],
  fmti: ["companies"],
  fli_index: ["companies"],
  epoch: ["companies"],
  mitre_atlas: ["assess", "chat"],
  onet: USAGE,
  anthropic_aei: USAGE,
  openai_signals: USAGE,
  openai_jobs: ["labs"],
  google_atlas: USAGE,
  ms_working_with_ai: USAGE,
  ms_ai_diffusion: ["labs"],
  disclosures_openai: VENDOR_CASES,
  disclosures_anthropic: VENDOR_CASES,
  disclosures_google: VENDOR_CASES,
  disclosures_microsoft: VENDOR_CASES,
  disclosures_meta: VENDOR_CASES,
  safety_cards: ["companies"],
  intl_ai_safety_report: ["trends"],
  stanford_ai_index: ["trends"],
  aiid_editors: ["trends"],
  bge: ["assess", "library", "chat"],
  tsne: ["library"],
  sklearn: ["assess"],
  natural_earth: ["labs"],
};

/** [sourceId, area] pairs in the order of `sources`, areas in AREAS order; sources missing from the table are skipped. */
export function lineageLinks(sources: readonly Pick<SourceEntry, "id">[]): [string, Area][] {
  return sources.flatMap((s) => {
    const areas = SOURCE_AREAS[s.id] ?? [];
    return AREAS.filter((a) => areas.includes(a)).map((a): [string, Area] => [s.id, a]);
  });
}

/** Licence family shown on a badge. */
export type LicenseKind = "cc-by" | "cc-by-sa" | "apache" | "mit" | "public-domain" | "vendor" | "cited";

const LICENSE_PATTERNS: [LicenseKind, RegExp][] = [
  ["cc-by-sa", /CC BY-SA/],
  ["cc-by", /CC BY/],
  ["apache", /Apache/],
  ["mit", /\bMIT\b/],
  ["public-domain", /public domain/i],
  ["vendor", /Copyright|Links and facts only/i],
];

/** Classify a registry licence text by the licence it names first (no match = cited only). */
export function licenseKind(license: string): LicenseKind {
  let best: LicenseKind = "cited";
  let at = Infinity;
  for (const [kind, re] of LICENSE_PATTERNS) {
    const i = license.search(re);
    if (i >= 0 && i < at) [best, at] = [kind, i];
  }
  return best;
}

/** Sources in `category` (null = all) whose name, provider or uses contain `query` (case-insensitive, trimmed). */
export function filterSources<S extends Pick<SourceEntry, "category" | "name" | "provider" | "used_for">>(
  sources: readonly S[],
  category: string | null,
  query: string,
): S[] {
  const q = query.trim().toLowerCase();
  return sources.filter(
    (s) =>
      (category == null || s.category === category) &&
      (!q || [s.name, s.provider, ...s.used_for].some((v) => v.toLowerCase().includes(q))),
  );
}
