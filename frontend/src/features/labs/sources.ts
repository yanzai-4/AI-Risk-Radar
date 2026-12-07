// Source registry helpers: category order for the Sources page and id lookups for attribution notes.
import type { SourceEntry } from "../../data/labsSchemas";

/** Registry categories in display order (knowledge/sources.py `Category`). */
export const SOURCE_CATEGORIES = [
  "incidents",
  "taxonomy",
  "mitigations",
  "incident_extras",
  "benchmarks",
  "security",
  "legal",
  "usage",
  "disclosures",
  "reference",
  "methods",
] as const;

/** Group entries by category in display order (unknown categories last), names sorted within a group. */
export function groupSources(entries: SourceEntry[]): { category: string; items: SourceEntry[] }[] {
  const order = (c: string) => {
    const i = (SOURCE_CATEGORIES as readonly string[]).indexOf(c);
    return i < 0 ? SOURCE_CATEGORIES.length : i;
  };
  const byCat = new Map<string, SourceEntry[]>();
  for (const e of entries) byCat.set(e.category, [...(byCat.get(e.category) ?? []), e]);
  return [...byCat.entries()]
    .sort(([a], [b]) => order(a) - order(b) || a.localeCompare(b))
    .map(([category, items]) => ({ category, items: [...items].sort((x, y) => x.name.localeCompare(y.name)) }));
}

/** Entries for `ids` in the given order; unknown ids are skipped. */
export function pickSources(entries: SourceEntry[] | undefined, ids: readonly string[]): SourceEntry[] {
  const byId = new Map((entries ?? []).map((e) => [e.id, e]));
  return ids.flatMap((id) => {
    const e = byId.get(id);
    return e ? [e] : [];
  });
}
