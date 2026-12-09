// Home "risk board": pure aggregation of the monthly trend into a 12-month hot list (current vs prior window).

/** One monthly trend row as returned by /analytics/trend. */
export type TrendRow = {
  period: string;
  risk_domain: string;
  count: number;
};

/** Change of a domain vs the prior window: percent when the prior count is >= 10, signed count otherwise. */
export interface BoardChange {
  dir: "up" | "down" | "flat";
  mode: "pct" | "count";
  value: number;
}

/** One hot-list row. */
export interface BoardDomain {
  i: number;
  current: number;
  prior: number;
  series: number[];
  share: number;
  change: BoardChange;
}

/** The whole board. */
export interface RiskBoard {
  months: string[];
  totals: number[];
  currentTotal: number;
  domains: BoardDomain[];
}

const DOMAINS = 7;
const PCT_MIN_PRIOR = 10;

/** Aggregates trend rows into 24 months ending the month before the snapshot month (without a snapshot date, the
 * newest period in the rows stands in for the snapshot month, so it is left out the same way), ranked by the last 12. */
export function riskBoard(rows: readonly Record<string, unknown>[], snapshotDate: string | null | undefined): RiskBoard {
  const at = (p: string) => Number(p.slice(0, 4)) * 12 + Number(p.slice(5, 7)) - 1;
  const newest = Math.max(...rows.map((r) => at(String(r.period))).filter((n) => n > 0));
  const end = (snapshotDate ? at(snapshotDate) : newest) - 1;
  const months = Array.from({ length: 24 }, (_, k) => {
    const n = end - 23 + k;
    return `${Math.floor(n / 12)}-${String((n % 12) + 1).padStart(2, "0")}`;
  });
  const slot = new Map(months.map((p, k) => [p, k]));
  const grid = Array.from({ length: DOMAINS }, () => new Array<number>(24).fill(0));
  const totals = new Array<number>(24).fill(0);
  for (const r of rows) {
    const k = slot.get(String(r.period));
    const d = Number(/^(\d+)\./.exec(String(r.risk_domain))?.[1]);
    if (k === undefined || !(d >= 1 && d <= DOMAINS)) continue;
    const n = Number(r.count) || 0;
    grid[d - 1][k] += n;
    totals[k] += n;
  }
  const currentTotal = totals.slice(12).reduce((a, b) => a + b, 0);
  const domains = grid.map((g, idx): BoardDomain => {
    const series = g.slice(12);
    const current = series.reduce((a, b) => a + b, 0);
    const prior = g.slice(0, 12).reduce((a, b) => a + b, 0);
    const diff = current - prior;
    const dir = diff > 0 ? "up" : diff < 0 ? "down" : "flat";
    const change: BoardChange =
      prior >= PCT_MIN_PRIOR && diff !== 0 ? { dir, mode: "pct", value: Math.round((Math.abs(diff) / prior) * 100) } : { dir, mode: "count", value: Math.abs(diff) };
    return { i: idx + 1, current, prior, series, share: currentTotal ? current / currentTotal : 0, change };
  });
  domains.sort((a, b) => b.current - a.current || a.i - b.i);
  return { months, totals, currentTotal, domains };
}
