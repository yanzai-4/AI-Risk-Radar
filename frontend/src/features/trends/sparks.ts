// Per-company yearly counts for the leaderboard sparklines, from each company's timeline (cached per slug).
import { useQueries } from "@tanstack/react-query";
import { useMemo } from "react";
import { apiRequest } from "../../api/client";
import { qk } from "../../api/queries";
import * as S from "../../api/schemas";

type TimelineRow = { incident_id?: unknown; year?: unknown; role?: unknown };

/** Distinct incidents per year in `years` for one role, from timeline rows. */
export function yearCounts(rows: unknown[], years: number[], role: string): number[] {
  const seen = new Set<unknown>();
  const counts = years.map(() => 0);
  for (const r of rows as TimelineRow[]) {
    if (r.role !== role || seen.has(r.incident_id)) continue;
    seen.add(r.incident_id);
    const i = Number(r.year) - years[0];
    if (i >= 0 && i < counts.length) counts[i]++;
  }
  return counts;
}

/** Sparkline values per slug (null while loading or failed). Pass memoized `slugs` and `years`. */
export function useOrgSparks(slugs: string[], years: number[], role: string): Map<string, number[] | null> {
  const qs = useQueries({
    queries: slugs.map((slug) => ({
      queryKey: qk.orgTimeline(slug),
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        apiRequest(`/analytics/organizations/${encodeURIComponent(slug)}/timeline`, { schema: S.AnalyticsOutSchema, signal, callClass: "slow" }),
      staleTime: 30 * 60_000,
    })),
  });
  const stamp = qs.map((q) => q.dataUpdatedAt).join(",");
  return useMemo(
    () => new Map(slugs.map((s, i) => [s, qs[i]?.data && years.length > 1 ? yearCounts(qs[i].data.rows, years, role) : null])),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `stamp` tracks the query results
    [stamp, slugs, years, role],
  );
}
