// Trends (/trends): dark stream hero over field ripples with the newest-incident ticker, KPIs, a URL-driven filter bar
// and six charts that share one hovered risk type.
import { Link2, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { useIncidents, useLabelCoverage, useOverview, useTopOrganizations, useTrend } from "../../api/queries";
import { notify, notifyError } from "../../app/toast";
import { Button, Chip, Kpi, Segmented, Tooltip, type Column } from "../../components";
import { DOMAINS, type SeriesIndex } from "../../design/tokens";
import { ChartCard, InfoTip } from "../../features/trends/ChartCard";
import {
  activeFilterCount,
  byDomain,
  coverageInRange,
  coverageRows,
  firstYear,
  lastYear,
  parseFilters,
  partialYear,
  topRows,
  trendRows,
  writeFilters,
  yearMatrix,
  type CoverageRow,
  type Role,
  type TopRow,
  type TrendFilters,
} from "../../features/trends/data";
import { coverageOption, heatDomain, heatHighlight, heatOption, multiplesOption, perYearOption, seriesDomain, seriesHighlight, short } from "../../features/trends/options";
import { useOrgSparks } from "../../features/trends/sparks";
import { RankRows } from "../../lib/viz/Rank";
import { useEffectFx } from "../../fx";
import { t } from "../../i18n";
import { date, domainIndex, num, pct } from "../../lib/risk";
import "./trends.css";

const FIELD_OPTS = { kind: "contour", intensity: 0.35, controls: false };

/** Toast once per failure of a query, with retry. */
function useErrorToast(q: { isError: boolean; error: unknown; refetch: () => unknown }) {
  const { isError, error, refetch } = q;
  useEffect(() => {
    if (isError) notifyError(error, () => void refetch());
  }, [isError, error, refetch]);
}

/** True once `ref` has scrolled into view (count-ups start then). */
function useSeen(ref: RefObject<HTMLElement | null>): boolean {
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || seen) return;
    const io = new IntersectionObserver(([e]) => e.isIntersecting && setSeen(true), { threshold: 0.3 });
    io.observe(el);
    return () => io.disconnect();
  }, [ref, seen]);
  return seen;
}

/** Trends page. */
export default function TrendsPage() {
  const navigate = useNavigate();
  const [sp, setSp] = useSearchParams();
  const f = useMemo(() => parseFilters(sp), [sp]);
  const setF = useCallback((patch: Partial<TrendFilters>) => setSp(writeFilters({ ...f, ...patch }), { replace: true }), [f, setSp]);
  const resetAll = useCallback(() => setSp(writeFilters({ ...parseFilters(new URLSearchParams()), role: f.role }), { replace: true }), [f.role, setSp]);

  useEffect(() => {
    document.title = `${t("trends.title")} · ${t("app.name")}`;
  }, []);

  const overview = useOverview();
  const trend = useTrend({ include_predicted: f.model });
  const coverage = useLabelCoverage();
  const latestIncidents = useIncidents({ limit: 20 });
  useErrorToast(trend);
  useErrorToast(coverage);

  const rows = useMemo(() => trendRows(trend.data?.rows), [trend.data]);
  const latest = lastYear(rows) ?? f.to ?? f.from;
  const earliest = firstYear(rows) ?? f.from;
  const partial = partialYear(trend.data?.partial_period_end);
  const m = useMemo(() => yearMatrix(rows, f, latest), [rows, f, latest]);
  const risk = useMemo(() => byDomain(m), [m]);
  const cov = useMemo(() => coverageInRange(coverageRows(coverage.data?.rows), f, latest), [coverage.data, f, latest]);

  // Full API label per risk type (the top-organizations filter takes the label, not the number).
  const fullLabel = useMemo(() => {
    const map = new Map<number, string>();
    for (const r of rows) if (domainIndex(r.risk_domain)) map.set(domainIndex(r.risk_domain), r.risk_domain);
    return map;
  }, [rows]);
  const top = useTopOrganizations({
    role: f.role,
    n: 10,
    year_from: f.from,
    year_to: f.to ?? undefined,
    risk_domain: f.risks.length === 1 ? fullLabel.get(f.risks[0]) : undefined,
    include_predicted: f.model,
  });
  useErrorToast(top);
  const topList = useMemo(() => topRows(top.data?.rows), [top.data]);
  const topSlugs = useMemo(() => topList.map((r) => r.organization_slug), [topList]);
  const narrow = useMemo(() => matchMedia("(max-width: 640px)").matches, []);

  // Cross-hover: one risk type lit across the stage and every chart; legend click pins it.
  const [hover, setHover] = useState<number | null>(null);
  const [pinned, setPinned] = useState<number | null>(null);
  const lit = hover ?? pinned;

  // Stage effects.
  const streamHost = useRef<HTMLDivElement>(null);
  const fieldHost = useRef<HTMLDivElement>(null);
  const tickerHost = useRef<HTMLDivElement>(null);
  const streamOpts = useMemo(() => {
    if (!trend.data) return null;
    const kept = rows.filter((r) => !f.risks.length || f.risks.includes(domainIndex(r.risk_domain) as SeriesIndex));
    // Phones show at most the last 8 years on the stage so the year columns stay readable.
    const to = f.to ?? latest;
    const fromYear = matchMedia("(max-width: 640px)").matches ? Math.max(f.from, to - 7) : undefined;
    return { trend: { rows: kept, partial_period_end: trend.data.partial_period_end ?? null }, from: f.from, to, fromYear };
  }, [trend.data, rows, f.risks, f.from, f.to, latest]);
  const stream = useEffectFx("stream", streamHost, streamOpts);
  const field = useEffectFx("field", fieldHost, FIELD_OPTS);
  const tickerOpts = useMemo(
    () => (latestIncidents.data?.items.length ? { items: latestIncidents.data.items, onStage: true, onPick: (id: number) => navigate(`/library/incidents/${id}`) } : null),
    [latestIncidents.data, navigate],
  );
  useEffectFx("ticker", tickerHost, tickerOpts);

  useEffect(() => {
    (stream.current?.highlightDomain as ((d: number | null) => void) | undefined)?.(lit);
  }, [lit, stream]);
  useEffect(() => {
    const el = streamHost.current;
    if (!el) return;
    const follow = (e: Event) => ((e as CustomEvent<{ paused: boolean }>).detail.paused ? field.current?.pause?.() : field.current?.resume?.());
    el.addEventListener("fx-pause", follow);
    return () => el.removeEventListener("fx-pause", follow);
  }, [field]);

  // KPIs count up from zero the first time they are seen.
  const kpiRow = useRef<HTMLDivElement>(null);
  const seen = useSeen(kpiRow);
  const kv = (n: number | undefined) => (n == null ? undefined : seen ? n : 0);
  const s = overview.data;

  const years = useMemo(() => {
    const list: number[] = [];
    for (let y = Math.min(earliest, f.from); y <= latest; y++) list.push(y);
    return list;
  }, [earliest, latest, f.from]);
  const toggleRisk = (d: SeriesIndex) => setF({ risks: f.risks.includes(d) ? f.risks.filter((x) => x !== d) : [...f.risks, d].sort((a, b) => a - b) });
  const active = activeFilterCount(f);
  const copyLink = () =>
    navigator.clipboard
      .writeText(location.href)
      .then(() => notify("success", t("trends.copied")))
      .catch((err: unknown) => notifyError(err));

  const loadingTrend = trend.isPending;
  const failedTrend = trend.isError && !trend.data;
  const retryTrend = () => void trend.refetch();
  const empty = m.total === 0;
  const hoverProps = { hover: lit, onHover: setHover };
  const ready = !loadingTrend && !failedTrend;
  const opts = useMemo(
    () => ({
      perYear: ready ? perYearOption(m, partial) : null,
      river: ready && m.years.length > 1 ? multiplesOption(m, narrow) : null,
      heat: ready ? heatOption(m, partial) : null,
      heatHi: heatHighlight(m.years.length),
    }),
    [ready, m, partial, narrow],
  );
  const sparks = useOrgSparks(topSlugs, m.years, f.role);
  const covOpt = useMemo(() => (cov.length ? coverageOption(cov, partial) : null), [cov, partial]);
  const to = f.to ?? latest;
  const peak = m.totals.reduce((best, n, k) => (n > m.totals[best] ? k : best), 0);
  const snapshot = date(s?.snapshot_date ?? trend.data?.partial_period_end);

  // Table columns (the accessible view of each chart).
  const yearCols: Column<{ year: number; total: number }>[] = [
    { id: "year", header: t("trends.col.year"), cell: (r) => r.year, sortValue: (r) => r.year },
    { id: "total", header: t("trends.col.count"), cell: (r) => num(r.total), sortValue: (r) => r.total, numeric: true },
  ];
  const yearTable = m.years.map((year, k) => ({ year, total: m.totals[k] }));
  const riskCols: Column<(typeof risk)[number]>[] = [
    { id: "risk", header: t("trends.col.risk"), cell: (r) => short(r.d), sortValue: (r) => short(r.d) },
    { id: "people", header: t("trends.col.people"), cell: (r) => num(r.human), sortValue: (r) => r.human, numeric: true },
    ...(f.model ? [{ id: "model", header: t("trends.col.model"), cell: (r: (typeof risk)[number]) => num(r.model), sortValue: (r: (typeof risk)[number]) => r.model, numeric: true }] : []),
    { id: "count", header: t("trends.col.count"), cell: (r) => num(r.count), sortValue: (r) => r.count, numeric: true },
  ];
  const heatRows = m.years.map((year, k) => ({ year, k }));
  const heatCols: Column<{ year: number; k: number }>[] = [
    { id: "year", header: t("trends.col.year"), cell: (r) => r.year, sortValue: (r) => r.year },
    ...DOMAINS.map((d) => ({
      id: `d${d}`,
      header: short(d),
      cell: (r: { k: number }) => num(m.human[d][r.k] + m.model[d][r.k]),
      sortValue: (r: { k: number }) => m.human[d][r.k] + m.model[d][r.k],
      numeric: true,
    })),
  ];
  const topCols: Column<TopRow>[] = [
    { id: "name", header: t("trends.col.company"), cell: (r) => <Link to={`/companies/${encodeURIComponent(r.organization_slug)}`}>{r.display_name}</Link>, sortValue: (r) => r.display_name },
    { id: "count", header: t("trends.col.count"), cell: (r) => num(r.incidents), sortValue: (r) => r.incidents, numeric: true },
  ];
  const share = (n: number, r: CoverageRow) => `${r.total ? pct(n / r.total) : 0}%`;
  const covCols: Column<CoverageRow>[] = [
    { id: "year", header: t("trends.col.year"), cell: (r) => r.year, sortValue: (r) => r.year },
    { id: "people", header: t("trends.col.people"), cell: (r) => share(r.human_labeled, r), sortValue: (r) => r.human_labeled / (r.total || 1), numeric: true },
    { id: "model", header: t("trends.col.model"), cell: (r) => share(r.model_labeled, r), sortValue: (r) => r.model_labeled / (r.total || 1), numeric: true },
    { id: "none", header: t("trends.col.none"), cell: (r) => share(r.unlabeled, r), sortValue: (r) => r.unlabeled / (r.total || 1), numeric: true },
  ];
  const covTotal = cov.reduce((a, r) => a + r.total, 0);
  const covHuman = cov.reduce((a, r) => a + r.human_labeled, 0);

  const datesInfo = <p>{t("trends.info.dates")}</p>;
  const partialInfo = partial != null && partial <= to && <p>{t("trends.info.partial", { date: snapshot, year: partial })}</p>;
  const modelInfo = <p>{t("trends.info.model")}</p>;
  const roleLabel = t(f.role === "deployer" ? "trends.role.deployer" : "trends.role.developer");

  return (
    <div className="trends-page">
      <section className="fx-stage at-trends-stage trends-stage">
        <div ref={fieldHost} className="at-layer at-field" />
        <div className="at-trends-head">
          <h1 className="ts-title">{t("trends.title")}</h1>
          <p className="ts-body-sm">{t("atlas.trends.lead")}</p>
        </div>
        <div ref={streamHost} className="at-stream" />
        <div className="at-legend" role="group" aria-label={t("atlas.legend")}>
          {DOMAINS.map((d) => (
            <Tooltip key={d} content={`${t(`domain.${d}.hint`)} ${t("trends.legend.tip")}`}>
              <button
                type="button"
                className="at-lchip mo-press"
                aria-pressed={pinned === d}
                style={{ opacity: lit && lit !== d ? 0.45 : 1 }}
                onPointerEnter={() => setHover(d)}
                onPointerLeave={() => setHover(null)}
                onFocus={() => setHover(d)}
                onBlur={() => setHover(null)}
                onClick={() => setPinned((p) => (p === d ? null : d))}
              >
                <span className="at-ldot" style={{ ["--d" as string]: `var(--c-stage-series-${d})` }} />
                {short(d)}
              </button>
            </Tooltip>
          ))}
        </div>
      </section>
      <div ref={tickerHost} className="at-stage-ticker fx-stage trends-ticker" />

      <div className="trends-wrap">
        <div ref={kpiRow} className="trends-kpis">
          <Kpi label={t("trends.kpi.incidents")} value={kv(s?.incidents)} />
          <Kpi label={t("trends.kpi.reports")} value={kv(s?.reports)} />
          <Kpi
            label={t("trends.kpi.labeled")}
            value={kv(s?.labeled_incidents)}
            hint={s && s.incidents ? t("trends.kpi.labeledTip", { pct: pct(s.labeled_incidents / s.incidents) }) : undefined}
          />
          <Kpi label={t("trends.kpi.mitigations")} value={kv(s?.mitigations)} />
        </div>

        <div className="trends-filters" role="group" aria-label={t("trends.filter.label")}>
          <div className="trends-years">
            <span className="ts-label">{t("trends.filter.years")}</span>
            <label className="trends-select">
              <span className="sr-only">{t("trends.filter.from")}</span>
              <select className="input" value={f.from} onChange={(e) => setF({ from: Number(e.target.value), to: f.to != null && f.to < Number(e.target.value) ? null : f.to })}>
                {years.filter((y) => y <= to).map((y) => (
                  <option key={y} value={y}>{y}</option>
                ))}
              </select>
            </label>
            <span aria-hidden="true">–</span>
            <label className="trends-select">
              <span className="sr-only">{t("trends.filter.to")}</span>
              <select className="input" value={to} onChange={(e) => setF({ to: Number(e.target.value) === latest ? null : Number(e.target.value) })}>
                {years.filter((y) => y >= f.from).map((y) => (
                  <option key={y} value={y}>{y === partial ? t("trends.partialMark", { year: y }) : y}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="trends-chips" role="group" aria-label={t("trends.filter.risks")}>
            <Chip label={t("trends.filter.all")} selected={f.risks.length === 0} onClick={() => setF({ risks: [] })} />
            {DOMAINS.map((d) => (
              <Chip key={d} label={short(d)} title={t(`domain.${d}.full`)} selected={f.risks.includes(d)} onClick={() => toggleRisk(d)} />
            ))}
          </div>
          <div className="trends-filter-end">
            <Tooltip content={t("trends.filter.modelTip")}>
              <span>
                <Chip label={t("trends.filter.model")} selected={f.model} onClick={() => setF({ model: !f.model })} />
              </span>
            </Tooltip>
            {active > 0 && (
              <Button size="sm" variant="quiet" icon={RotateCcw} onClick={resetAll}>
                {t("trends.filter.reset")}
              </Button>
            )}
            <Button size="sm" variant="quiet" icon={Link2} onClick={copyLink}>
              {t("trends.filter.share")}
            </Button>
          </div>
        </div>

        <div className="trends-grid">
          <ChartCard
            wide
            variant="instrument"
            title={t("trends.perYear")}
            info={<>{datesInfo}{partialInfo}{modelInfo}</>}
            option={opts.perYear}
            label={t("trends.perYear")}
            summary={empty ? undefined : t("trends.summary.perYear", { total: num(m.total), from: f.from, to, peak: m.years[peak], count: num(m.totals[peak]) })}
            height={300}
            loading={loadingTrend}
            error={failedTrend}
            onRetry={retryTrend}
            empty={empty}
            onReset={resetAll}
            columns={yearCols}
            rows={yearTable}
            rowKey={(r) => r.year}
            highlight={seriesHighlight}
            domainOf={seriesDomain}
            {...hoverProps}
          />
          <ChartCard
            wide
            title={t("trends.river")}
            info={datesInfo}
            option={opts.river}
            label={t("trends.river")}
            summary={t("trends.note.multiples")}
            height={narrow ? 520 : 340}
            loading={loadingTrend}
            error={failedTrend}
            onRetry={retryTrend}
            empty={empty || risk.length === 0 || m.years.length < 2}
            onReset={resetAll}
            columns={heatCols}
            rows={heatRows}
            rowKey={(r) => r.year}
            highlight={seriesHighlight}
            domainOf={seriesDomain}
            {...hoverProps}
          />
          <ChartCard
            wide
            title={t("trends.heat")}
            option={opts.heat}
            label={t("trends.heat")}
            height={320}
            loading={loadingTrend}
            error={failedTrend}
            onRetry={retryTrend}
            empty={empty || risk.length === 0}
            onReset={resetAll}
            columns={heatCols}
            rows={heatRows}
            rowKey={(r) => r.year}
            highlight={opts.heatHi}
            domainOf={heatDomain}
            {...hoverProps}
          />
          <ChartCard
            title={t("trends.byRisk")}
            info={modelInfo}
            option={null}
            body={<RankRows label={t("trends.byRisk")} lit={lit} onHover={setHover} items={risk.map((r) => ({ key: r.d, d: r.d, label: short(r.d), value: r.count, aside: `${m.total ? pct(r.count / m.total) : 0}%` }))} />}
            label={t("trends.byRisk")}
            summary={risk[0] ? t("trends.summary.byRisk", { name: short(risk[0].d), count: num(risk[0].count) }) : undefined}
            loading={loadingTrend}
            error={failedTrend}
            onRetry={retryTrend}
            empty={risk.length === 0}
            onReset={resetAll}
            columns={riskCols}
            rows={risk}
            rowKey={(r) => r.d}
          />
          <ChartCard
            title={t(f.role === "deployer" ? "trends.topDeployers" : "trends.topDevelopers")}
            info={<p>{t("trends.info.top")}</p>}
            actions={
              <Segmented<Role>
                label={t("trends.view.label")}
                value={f.role}
                onChange={(role) => setF({ role })}
                options={[
                  { value: "developer", label: t("trends.role.developer") },
                  { value: "deployer", label: t("trends.role.deployer") },
                ]}
              />
            }
            option={null}
            body={
              <RankRows
                ranked
                label={t(f.role === "deployer" ? "trends.topDeployers" : "trends.topDevelopers")}
                items={topList.map((r) => ({ key: r.organization_slug, label: r.display_name, value: r.incidents, spark: sparks.get(r.organization_slug) ?? null, href: `/companies/${encodeURIComponent(r.organization_slug)}` }))}
              />
            }
            label={t(f.role === "deployer" ? "trends.topDeployers" : "trends.topDevelopers")}
            summary={topList[0] ? t("trends.summary.top", { role: roleLabel.toLowerCase(), name: topList[0].display_name, count: num(topList[0].incidents) }) : undefined}
            height={320}
            loading={top.isPending}
            error={top.isError && !top.data}
            onRetry={() => void top.refetch()}
            empty={!top.isPending && topList.length === 0}
            onReset={resetAll}
            columns={topCols}
            rows={topList}
            rowKey={(r) => r.organization_slug}
          />
          <ChartCard
            title={t("trends.coverage")}
            info={<><p>{t("trends.info.coverage")}</p>{partialInfo}</>}
            option={covOpt}
            label={t("trends.coverage")}
            summary={covTotal ? t("trends.summary.coverage", { pct: pct(covHuman / covTotal) }) : undefined}
            height={320}
            loading={coverage.isPending}
            error={coverage.isError && !coverage.data}
            onRetry={() => void coverage.refetch()}
            empty={!coverage.isPending && cov.length === 0}
            onReset={resetAll}
            columns={covCols}
            rows={cov}
            rowKey={(r) => r.year}
          />
        </div>
        <p className="ts-caption trends-caveat">
          <InfoTip>{datesInfo}</InfoTip>
          <span>{t("trends.caveat.dates")}</span>
        </p>
      </div>
    </div>
  );
}
