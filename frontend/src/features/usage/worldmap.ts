// Pure shaping of usage-geography measures for the worlddots stage: per-country values, quantile bins, top list.
import type { UsageGeographyFile } from "../../data/labsSchemas";

type Country = UsageGeographyFile["data"]["countries"][number];

/** Country measure the world map can color by. */
export type WorldMeasure = "ms" | "anthropic" | "google" | "openai";

/** Map stage order of the measures (chip row). */
export const WORLD_MEASURES: readonly WorldMeasure[] = ["ms", "anthropic", "google", "openai"];

/**
 * Value per country for one measure (null = not published). Microsoft reads `period` (default: the country's last
 * listed period); OpenAI ranks from the latest quarter only become a score 1 - (rank - 1) / (n - 1), older ones null.
 */
export function measureValues(countries: readonly Country[], measure: WorldMeasure, period?: string): Map<string, number | null> {
  const out = new Map<string, number | null>();
  if (measure === "openai") {
    const latest = countries.reduce((q, c) => (c.openai_rank && c.openai_rank.quarter > q ? c.openai_rank.quarter : q), "");
    const n = countries.filter((c) => c.openai_rank?.quarter === latest).length;
    for (const c of countries) {
      const r = c.openai_rank;
      out.set(c.iso2, r && r.quarter === latest ? (n > 1 ? Math.max(0, 1 - (r.rank - 1) / (n - 1)) : 1) : null);
    }
    return out;
  }
  for (const c of countries) {
    if (measure === "anthropic") out.set(c.iso2, c.anthropic_usage_index ?? null);
    else if (measure === "google") out.set(c.iso2, c.google?.work_share_pct ?? null);
    else {
      const d = c.ms_diffusion;
      out.set(c.iso2, d ? ((period ? d[period] : Object.values(d).at(-1)) ?? null) : null);
    }
  }
  return out;
}

/** Quantile bin 0..k-1 of each value (share of values <= it) and whether it is in the top 10%; null stays null. */
export function quantileBins(values: ReadonlyMap<string, number | null>, k: number): Map<string, { bin: number | null; top: boolean }> {
  const sorted = [...values.values()].filter((v): v is number => v != null).sort((a, b) => a - b);
  const n = sorted.length;
  /** Index of the first sorted value > v (= count of values <= v). */
  const upper = (v: number) => {
    let lo = 0;
    let hi = n;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (sorted[mid] <= v) lo = mid + 1;
      else hi = mid;
    }
    return lo;
  };
  const out = new Map<string, { bin: number | null; top: boolean }>();
  for (const [iso, v] of values) {
    if (v == null) {
      out.set(iso, { bin: null, top: false });
      continue;
    }
    const le = upper(v);
    out.set(iso, { bin: Math.min(k - 1, Math.max(0, Math.ceil((le / n) * k) - 1)), top: n - le < Math.max(1, Math.ceil(n * 0.1)) });
  }
  return out;
}

/** The `n` countries with the highest value, largest first, ties by ISO code; nulls skipped. */
export function topCountries(values: ReadonlyMap<string, number | null>, n: number): [string, number][] {
  return [...values.entries()]
    .filter((e): e is [string, number] => e[1] != null)
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, n);
}
