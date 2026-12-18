// Dev-only viz lab (/lab/viz): the same real data rendered in two chart directions, A instrument and B editorial,
// toggled with a segmented control (?d=a|b). Lab copy is dev-only and stays inline.
import { useMemo, type CSSProperties } from "react";
import { useSearchParams } from "react-router";
import { FILTER_NAV } from "../../app/params";
import { useActiveModel, useIncidents, useOrgTimeline, useTopOrganizations, useTrend } from "../../api/queries";
import { DOMAINS } from "../../design/tokens";
import { t } from "../../i18n";
import { MODEL_WEIGHT, SIMILAR_WEIGHT, domainIndex, num, pct } from "../../lib/risk";
import { vizClass, type VizDirection } from "../../lib/viz/theme";
import { Chart, Segmented } from "../../components";
import { partialYear, topRows, trendRows } from "../../features/trends/data";
import { confusion, heat, overTime, perYear, short, type Matrix } from "./options";
import "./lab.css";

const FROM = 2012;

/** Color + stagger custom properties for a row. */
const rowVars = (d: number, i: number) => ({ "--d": `var(--v-${d || "none"})`, "--i": i }) as CSSProperties;

/** Friendly method name (raw id when unknown). */
const methodName = (id: string): string => {
  const text = t(`model.cand.${id}`);
  return text === `model.cand.${id}` ? id : text;
};

/** Card with title, optional note and body. */
function Card({ title, note, children, wide }: { title: string; note?: string; children: React.ReactNode; wide?: boolean }) {
  return (
    <section className={`vl-card${wide ? " is-wide" : ""}`}>
      <header className="vl-card-head">
        <h2 className="vl-title">{title}</h2>
        {note && <p className="vl-note">{note}</p>}
      </header>
      {children}
    </section>
  );
}

/** Horizontal rank rows: swatch, name, animated bar, count, share. */
function RankBars({ rows }: { rows: { d: number; label: string; value: number }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  const total = rows.reduce((s, r) => s + r.value, 0) || 1;
  return (
    <ol className="vl-rank">
      {rows.map((r, i) => (
        <li key={r.label} className="vl-rank-row" style={rowVars(r.d, i)}>
          <span className="vl-swatch" />
          <span className="vl-rank-name">{r.label}</span>
          <span className="vl-track"><span className="vl-fill" style={{ width: `${(r.value / max) * 100}%` }} /></span>
          <span className="vl-num">{num(r.value)}</span>
          <span className="vl-share">{Math.round((r.value / total) * 100)}%</span>
        </li>
      ))}
    </ol>
  );
}

/** Per-year counts of distinct developer incidents for one organization. */
function useOrgSeries(slug: string, years: number[]): number[] | null {
  const q = useOrgTimeline(slug);
  return useMemo(() => {
    if (!q.data) return null;
    const seen = new Set<number>();
    const counts = years.map(() => 0);
    for (const r of q.data.rows as { incident_id: number; year: number; role: string }[]) {
      if (r.role !== "developer" || seen.has(r.incident_id)) continue;
      seen.add(r.incident_id);
      const k = r.year - years[0];
      if (k >= 0 && k < counts.length) counts[k]++;
    }
    return counts;
  }, [q.data, years]);
}

/** Inline sparkline (area + line + end dot), drawn in on mount. */
function Spark({ values }: { values: number[] | null }) {
  if (!values) return <span className="vl-spark is-loading" />;
  const w = 96;
  const h = 24;
  const max = Math.max(1, ...values);
  const pts = values.map((v, i) => [(i / (values.length - 1)) * w, h - 2 - (v / max) * (h - 4)] as const);
  const line = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join("");
  const last = pts[pts.length - 1];
  return (
    <svg className="vl-spark" viewBox={`0 0 ${w} ${h}`} width={w} height={h} aria-hidden>
      <path className="vl-spark-area" d={`${line}L${w},${h}L0,${h}Z`} />
      <path className="vl-spark-line" d={line} pathLength={1} />
      <circle className="vl-spark-dot" cx={last[0]} cy={last[1]} r={2} />
    </svg>
  );
}

/** One developer leaderboard row. */
function LeaderRow({ i, slug, name, value, max, years }: { i: number; slug: string; name: string; value: number; max: number; years: number[] }) {
  const series = useOrgSeries(slug, years);
  return (
    <li className="vl-lead-row" style={rowVars(2, i)}>
      <span className="vl-lead-rank">{String(i + 1).padStart(2, "0")}</span>
      <span className="vl-lead-name" title={name}>{name}</span>
      <span className="vl-track"><span className="vl-fill" style={{ width: `${(value / max) * 100}%` }} /></span>
      <span className="vl-num">{num(value)}</span>
      <Spark values={series} />
    </li>
  );
}

/** The lab page. */
export default function VizLabPage() {
  const [sp, setSp] = useSearchParams();
  const dir: VizDirection = sp.get("d") === "b" ? "editorial" : "instrument";
  const trend = useTrend({ include_predicted: true });
  const top = useTopOrganizations({ role: "developer", n: 8 });
  const model = useActiveModel();
  const incidents = useIncidents({ limit: 6 });

  const partial = partialYear(trend.data?.partial_period_end);
  const m = useMemo<Matrix | null>(() => {
    const rows = trendRows(trend.data?.rows);
    if (!rows.length) return null;
    const last = Math.max(...rows.map((r) => Number(r.period)));
    const years = Array.from({ length: last - FROM + 1 }, (_, i) => FROM + i);
    const grid = Array.from({ length: 8 }, () => years.map(() => 0));
    for (const r of rows) {
      const k = Number(r.period) - FROM;
      if (k >= 0 && k < years.length) grid[domainIndex(r.risk_domain)][k] += r.count;
    }
    return { years, rows: grid, totals: years.map((_, k) => grid.reduce((s, a) => s + a[k], 0)) };
  }, [trend.data]);

  const perYearB = useMemo(() => (m ? perYear(m, partial) : null), [m, partial]);
  const overTimeB = useMemo(() => (m ? overTime(m) : null), [m]);
  const heatB = useMemo(() => (m ? heat(m) : null), [m]);
  const confB = useMemo(() => (model.data ? confusion(model.data.confusion_labels, model.data.confusion_matrix) : null), [model.data]);

  const byRisk = useMemo(
    () => (m ? DOMAINS.map((d) => ({ d, label: short(d), value: m.rows[d].reduce((s, n) => s + n, 0) })).sort((a, b) => b.value - a.value) : []),
    [m],
  );
  const leaders = topRows(top.data?.rows);
  const leadMax = Math.max(1, ...leaders.map((r) => r.incidents));
  const years = m?.years ?? [];
  const methods = Object.entries(model.data?.candidates ?? {})
    .map(([id, s]): [string, number] => [id, s.macro_f1_mean])
    .sort((a, b) => b[1] - a[1]);

  return (
    <div className={`vl ${vizClass(dir)}`}>
      <header className="vl-head">
        <div>
          <p className="vl-eyebrow">Viz lab · dev only</p>
          <h1 className="vl-h1">{dir === "instrument" ? "A · Instrument" : "B · Editorial"}</h1>
        </div>
        <Segmented
          label="Direction"
          value={dir}
          onChange={(v) => setSp(v === "editorial" ? { d: "b" } : {}, FILTER_NAV)}
          options={[
            { value: "instrument", label: "A · Instrument" },
            { value: "editorial", label: "B · Editorial" },
          ]}
        />
      </header>

      <div className="vl-grid" key={dir}>
        <Card title={t("trends.perYear")} note={partial ? `${partial} is partial (hatched).` : undefined} wide>
          <Chart option={perYearB} height={320} label={t("trends.perYear")} />
        </Card>
        <Card title="Risk types over time" note={dir === "editorial" ? "Same scale in every panel. Dot marks the peak year." : "Stacked, all label sources."} wide>
          <Chart option={overTimeB} height={dir === "editorial" ? 340 : 320} label="Risk types over time" />
        </Card>
        <Card title="Year × risk type" wide>
          <Chart option={heatB} height={dir === "editorial" ? 300 : 264} label="Year by risk type heatmap" />
        </Card>
        <Card title={t("trends.byRisk")}>
          <RankBars rows={byRisk} />
        </Card>
        <Card title={t("trends.topDevelopers")} note={`Incidents · trend ${FROM}–${years.at(-1) ?? ""}`}>
          <ol className="vl-lead">
            {leaders.map((r, i) => (
              <LeaderRow key={r.organization_slug} i={i} slug={r.organization_slug} name={r.display_name} value={r.incidents} max={leadMax} years={years} />
            ))}
          </ol>
        </Card>
        <Card title={t("nav.library")} wide>
          <table className="vl-table">
            <tbody>
              {(incidents.data?.items ?? []).map((r, i) => {
                const d = domainIndex(r.risk?.domain);
                return (
                  <tr key={r.incident_id} style={rowVars(d, i)}>
                    <td className="vl-num vl-id">#{r.incident_id}</td>
                    <td className="vl-cell-title">{r.title}</td>
                    <td className="vl-num">{r.year}</td>
                    <td>
                      <span className={`vl-badge${r.risk?.source === "model" ? " is-model" : ""}`}>
                        <span className="vl-swatch" />
                        {short(d)}
                      </span>
                    </td>
                    <td className="vl-num vl-muted">{r.risk?.source === "model" && r.risk.confidence != null ? `${Math.round(r.risk.confidence * 100)}% model` : "people"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
        <Card title={t("model.candidates")} note="Macro F1, higher is better.">
          <ol className="vl-rank">
            {methods.map(([id, f1], i) => (
              <li key={id} className={`vl-rank-row is-method${id === model.data?.best_candidate ? " is-best" : ""}`} style={rowVars(2, i)}>
                <span className="vl-swatch" />
                <span className="vl-rank-name">{methodName(id)}</span>
                <span className="vl-track"><span className="vl-fill" style={{ width: `${f1 * 100}%` }} /></span>
                <span className="vl-num">{f1.toFixed(3)}</span>
                <span className="vl-share">{id === model.data?.best_candidate ? "best" : ""}</span>
              </li>
            ))}
          </ol>
          <h3 className="vl-subtitle">{t("model.formula")}</h3>
          <div className="vl-split" role="img" aria-label={t("model.formula.aria", { mw: pct(MODEL_WEIGHT), sw: pct(SIMILAR_WEIGHT) })}>
            <span className="vl-split-part is-a" style={{ flex: `${MODEL_WEIGHT} 0 0` }} title={t("model.formula.model")}><b>{pct(MODEL_WEIGHT)}%</b>{MODEL_WEIGHT >= 0.3 && t("model.formula.model")}</span>
            <span className="vl-split-part is-b" style={{ flex: `${SIMILAR_WEIGHT} 0 0` }} title={t("model.formula.similar")}><b>{pct(SIMILAR_WEIGHT)}%</b>{SIMILAR_WEIGHT >= 0.3 && t("model.formula.similar")}</span>
          </div>
        </Card>
        <Card title={t("model.confusion")} note="Color = share of the true row. Diagonal = right.">
          <Chart option={confB} height={340} label={t("model.confusion")} />
        </Card>
      </div>
    </div>
  );
}
