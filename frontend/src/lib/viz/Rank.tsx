// Rank rows (swatch, name, bar, value, share, optional sparkline) and the inline sparkline. Colors come from `--d`
// (a risk series or the accent), so the rows follow the surrounding viz direction.
import type { CSSProperties, ReactNode } from "react";
import { Link } from "react-router";
import { num } from "../risk";

/** One rank row. `d` = risk type (1-7) for its series color, 0 = accent. */
export interface RankItem {
  key: string | number;
  label: string;
  value: number;
  /** Formatted value (default: grouped integer). */
  display?: string;
  d?: number;
  /** CSS color overriding the series color (e.g. a muted tone for non-highlighted rows). */
  color?: string;
  /** Text after the value (e.g. a share). */
  aside?: ReactNode;
  /** Values for the trailing sparkline (null = loading, undefined = none). */
  spark?: number[] | null;
  href?: string;
  title?: string;
}

/** Inline sparkline: soft area, line drawn in, end dot. */
export function Spark({ values, i = 0 }: { values: number[] | null; i?: number }) {
  if (!values) return <span className="viz-spark is-loading" aria-hidden="true" />;
  const w = 88;
  const h = 22;
  const max = Math.max(1, ...values);
  const step = values.length > 1 ? w / (values.length - 1) : w;
  const pts = values.map((v, k) => [k * step, h - 2 - (v / max) * (h - 4)] as const);
  const line = pts.map(([x, y], k) => `${k ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join("");
  const [lx, ly] = pts[pts.length - 1] ?? [0, h];
  return (
    <svg className="viz-spark" viewBox={`0 0 ${w} ${h}`} width={w} height={h} aria-hidden="true" style={{ ["--i" as string]: i }}>
      <path className="viz-spark-area" d={`${line}L${lx},${h}L0,${h}Z`} />
      <path className="viz-spark-line" d={line} pathLength={1} />
      <circle className="viz-spark-dot" cx={lx} cy={ly} r={2} />
    </svg>
  );
}

/** Ranked rows with animated bars; hover reports the row's risk type, `lit` dims the others. */
export function RankRows({
  items,
  label,
  ranked = false,
  lit = null,
  onHover,
  max,
}: {
  items: RankItem[];
  label: string;
  ranked?: boolean;
  lit?: number | null;
  onHover?: (d: number | null) => void;
  max?: number;
}) {
  const top = max ?? Math.max(1, ...items.map((r) => r.value));
  const spark = items.some((r) => r.spark !== undefined);
  const aside = items.some((r) => r.aside != null);
  const cols = [ranked ? "1.6rem" : "10px", "minmax(0, 1.3fr)", "minmax(48px, 1fr)", "3.5rem", aside ? "2.75rem" : "", spark ? "88px" : ""].join(" ");
  return (
    <ol className={`viz-rank${ranked ? " is-ranked" : ""}`} aria-label={label} style={{ ["--cols" as string]: cols }}>
      {items.map((r, i) => {
        const style = { "--i": i, "--d": r.color ?? (r.d ? `var(--c-series-${r.d})` : "var(--v-accent)") } as CSSProperties;
        const body = (
          <>
            {ranked ? <span className="viz-rank-n">{String(i + 1).padStart(2, "0")}</span> : <span className="viz-swatch" aria-hidden="true" />}
            <span className="viz-rank-name" title={r.title ?? r.label}>{r.label}</span>
            <span className="viz-track" aria-hidden="true"><span className="viz-fill" style={{ width: `${Math.max(1.5, (r.value / top) * 100)}%` }} /></span>
            <span className="viz-num">{r.display ?? num(r.value)}</span>
            {aside && <span className="viz-aside">{r.aside}</span>}
            {spark && <Spark values={r.spark ?? null} i={i} />}
          </>
        );
        const hover = onHover && r.d ? { onPointerEnter: () => onHover(r.d ?? null), onPointerLeave: () => onHover(null) } : {};
        return (
          <li key={r.key} className="viz-rank-row" style={style} data-dim={lit != null && r.d !== lit ? "" : undefined} {...hover}>
            {r.href ? <Link className="viz-rank-link" to={r.href}>{body}</Link> : <span className="viz-rank-link">{body}</span>}
          </li>
        );
      })}
    </ol>
  );
}
