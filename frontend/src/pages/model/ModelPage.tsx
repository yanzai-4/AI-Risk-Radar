// Model (/model): the risk model in plain words, the active model card, method scores, confusion matrix,
// per-risk-type metrics, the score formula as an animated split bar, data limits and dataset attribution.
import {
  BookOpen,
  Boxes,
  CalendarClock,
  ChevronDown,
  Database,
  FileText,
  Home,
  Hourglass,
  Languages,
  ShieldQuestion,
  Sparkles,
  Tags,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useMemo } from "react";
import { useNavigate } from "react-router";
import { useActiveModel, useOverview } from "../../api/queries";
import { ApiError } from "../../api/client";
import { notifyError } from "../../app/toast";
import { Badge, Button, DataTable, EmptyState, ExternalLink, Meter, Page, Skeleton, type ChartOption, type Column } from "../../components";
import { readColor } from "../../design/tokens";
import { ChartCard, InfoTip } from "../../features/trends/ChartCard";
import { t } from "../../i18n";
import { date, domainIndex, esc, num, pct } from "../../lib/risk";
import "./model.css";

/** Friendly name of a training method (raw id when unknown). */
const methodName = (id: string): string => {
  const key = `model.cand.${id}`;
  const text = t(key);
  return text === key ? id : text;
};

/** Short risk type name from an API label ("3. Misinformation" → "Misinformation"). */
const shortLabel = (label: string): string => {
  const d = domainIndex(label);
  return d ? t(`domain.${d}.short`) : label;
};

/** One method score row. */
interface Cand {
  id: string;
  f1: number;
  best: boolean;
}

/** One per-class metric row. */
interface ClassRow {
  label: string;
  d: number;
  precision: number;
  recall: number;
  f1: number;
  support: number;
}

/** Method scores as horizontal bars; the method in use is solid accent. */
function candidatesOption(rows: Cand[]): ChartOption {
  return {
    animationDuration: 800,
    animationEasing: "cubicOut",
    animationDelay: (i: number) => i * 90,
    grid: { left: 8, right: 40, top: 8, bottom: 8, containLabel: true },
    tooltip: { confine: true, formatter: (p: { name: string; value: number }) => `${esc(p.name)}: ${p.value}` },
    xAxis: { type: "value", min: 0, max: 100 },
    yAxis: { type: "category", inverse: true, data: rows.map((r) => methodName(r.id)), axisTick: { show: false } },
    series: [
      {
        type: "bar",
        barMaxWidth: 22,
        data: rows.map((r) => ({ value: pct(r.f1), itemStyle: { color: readColor("accent"), opacity: r.best ? 1 : 0.45, borderRadius: [0, 3, 3, 0] } })),
        label: { show: true, position: "right", color: readColor("text"), fontWeight: 600 },
      },
    ],
  };
}

/** Confusion matrix heatmap: rows = true type, columns = guess; diagonal is right. */
function confusionOption(labels: string[], matrix: number[][]): ChartOption {
  const names = labels.map(shortLabel);
  const max = Math.max(1, ...matrix.flat());
  const ink = readColor("accent-ink");
  const text = readColor("text");
  const data = matrix.flatMap((row, i) => row.map((n, j) => ({ value: [j, i, n], label: { color: n > max * 0.5 ? ink : text } })));
  return {
    animationDuration: 700,
    animationDelay: (i: number) => i * 6,
    grid: { left: 8, right: 8, top: 8, bottom: 8, containLabel: true },
    tooltip: {
      confine: true,
      formatter: (p: { value: [number, number, number] }) =>
        esc(t("model.confusion.cell", { truth: names[p.value[1]], guess: names[p.value[0]], n: num(p.value[2]) })),
    },
    xAxis: { type: "category", data: names, name: t("model.confusion.guess"), nameLocation: "middle", nameGap: 28, axisTick: { show: false }, axisLabel: { interval: 0, width: 90, overflow: "truncate" } },
    yAxis: { type: "category", inverse: true, data: names, name: t("model.confusion.true"), nameLocation: "start", axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: text } },
    visualMap: { show: false, min: 0, max, inRange: { color: [readColor("surface-2"), readColor("accent")] } },
    series: [
      {
        type: "heatmap",
        data,
        label: { show: true, fontSize: 11 },
        itemStyle: { borderColor: readColor("surface"), borderWidth: 2, borderRadius: 3 },
        emphasis: { itemStyle: { borderColor: text, borderWidth: 1 } },
      },
    ],
  };
}

const LIMITS: { id: string; icon: LucideIcon }[] = [
  { id: "dates", icon: CalendarClock },
  { id: "english", icon: Languages },
  { id: "partial", icon: Hourglass },
  { id: "proof", icon: ShieldQuestion },
];

const SOURCES: { id: string; href: string; icon: LucideIcon }[] = [
  { id: "aiid", href: "https://incidentdatabase.ai/", icon: Database },
  { id: "mit", href: "https://airisk.mit.edu/ai-risk-mitigations", icon: BookOpen },
  { id: "taxonomy", href: "https://airisk.mit.edu/", icon: Tags },
];

/** Model page. */
export default function ModelPage() {
  const navigate = useNavigate();
  const model = useActiveModel();
  const overview = useOverview();
  const notFound = model.error instanceof ApiError && model.error.status === 404;
  const { isError, error, refetch } = model;
  useEffect(() => {
    if (isError && !notFound) notifyError(error, () => void refetch());
  }, [isError, error, refetch, notFound]);

  const m = model.data;
  const cands = useMemo<Cand[]>(
    () =>
      Object.entries(m?.candidates_macro_f1 ?? {})
        .map(([id, f1]) => ({ id, f1, best: id === m?.best_candidate }))
        .sort((a, b) => b.f1 - a.f1),
    [m],
  );
  const classes = useMemo<ClassRow[]>(
    () =>
      Object.entries(m?.per_class ?? {})
        .map(([label, v]) => ({ label, d: domainIndex(label), precision: v.precision ?? 0, recall: v.recall ?? 0, f1: v.f1 ?? 0, support: v.support ?? 0 }))
        .sort((a, b) => a.d - b.d),
    [m],
  );
  const candOpt = useMemo(() => (cands.length ? candidatesOption(cands) : null), [cands]);
  const confOpt = useMemo(() => (m?.confusion_matrix.length ? confusionOption(m.confusion_labels, m.confusion_matrix) : null), [m]);
  const confTotal = m?.confusion_matrix.flat().reduce((a, n) => a + n, 0) ?? 0;
  const confRight = m?.confusion_matrix.reduce((a, row, i) => a + (row[i] ?? 0), 0) ?? 0;
  const trained = typeof (m as Record<string, unknown> | undefined)?.trained_at === "string" ? String((m as Record<string, unknown>).trained_at) : null;
  const snapshot = overview.data?.snapshot_date ?? null;
  const loading = model.isPending;
  const failed = model.isError && !notFound;
  const retry = () => void model.refetch();

  const candCols: Column<Cand>[] = [
    { id: "method", header: t("model.method"), cell: (r) => methodName(r.id), sortValue: (r) => methodName(r.id) },
    { id: "score", header: t("model.score"), cell: (r) => pct(r.f1), sortValue: (r) => r.f1, numeric: true },
  ];
  const confRows = (m?.confusion_labels ?? []).map((label, i) => ({ label, i }));
  const confCols: Column<{ label: string; i: number }>[] = [
    { id: "truth", header: t("model.confusion.true"), cell: (r) => shortLabel(r.label) },
    ...(m?.confusion_labels ?? []).map((g, j) => ({
      id: `g${j}`,
      header: shortLabel(g),
      cell: (r: { i: number }) => num(m?.confusion_matrix[r.i]?.[j] ?? 0),
      numeric: true,
    })),
  ];
  const metric = (key: "precision" | "recall" | "f1") => ({
    id: key,
    header: t(`model.${key}`),
    cell: (r: ClassRow) => (
      <span className="model-metric">
        <Meter value={r[key]} max={1} domain={r.d} />
        <span className="tabular">{pct(r[key])}</span>
      </span>
    ),
    sortValue: (r: ClassRow) => r[key],
  });
  const classCols: Column<ClassRow>[] = [
    {
      id: "risk",
      header: t("trends.col.risk"),
      cell: (r) => (
        <span className="model-risk">
          <span className="model-dot" style={{ ["--d" as string]: `var(--c-series-${r.d || 6})` }} />
          {shortLabel(r.label)}
        </span>
      ),
      sortValue: (r) => r.d,
    },
    metric("precision"),
    metric("recall"),
    metric("f1"),
    { id: "support", header: t("model.support"), cell: (r) => num(r.support), sortValue: (r) => r.support, numeric: true },
  ];

  return (
    <Page title={t("model.title")} lead={t("model.lead")}>
      <section className="model-what" aria-labelledby="model-what">
        <h2 id="model-what" className="ts-subheading">{t("model.what.title")}</h2>
        <ol className="model-steps">
          {([FileText, Sparkles, Tags] as LucideIcon[]).map((Icon, k) => (
            <li key={k} className="model-step" style={{ ["--i" as string]: k }}>
              <span className="model-step-icon"><Icon className="ic" aria-hidden="true" /></span>
              <span className="ts-body">{t(`model.what.${k + 1}`)}</span>
            </li>
          ))}
        </ol>
      </section>

      {notFound ? (
        <EmptyState
          icon={Boxes}
          title={t("model.none")}
          body={t("model.noneBody")}
          action={<Button icon={Home} onClick={() => navigate("/")}>{t("model.home")}</Button>}
        />
      ) : (
        <>
          <section className="model-card" aria-labelledby="model-active">
            <div className="model-card-head">
              <h2 id="model-active" className="ts-subheading">{t("model.active")}</h2>
              {m && <Badge icon={Sparkles}>{t("model.best.tag")}</Badge>}
            </div>
            <dl className="model-facts">
              {[
                { k: "model.version", v: m && <code className="model-code">{m.model_version}</code> },
                { k: "model.best", v: m && methodName(m.best_candidate) },
                { k: "model.samples", v: m && t("model.samplesValue", { n: num(m.n_samples) }) },
                trained ? { k: "model.trained", v: date(trained) } : { k: "model.dataUpTo", v: snapshot ? date(snapshot) : overview.isPending ? undefined : "—" },
              ].map((f) => (
                <div key={f.k} className="model-fact">
                  <dt className="ts-caption">{t(f.k)}</dt>
                  <dd className="ts-body">{f.v ?? (loading || overview.isPending ? <Skeleton width="8em" /> : "—")}</dd>
                </div>
              ))}
            </dl>
          </section>

          <div className="model-grid">
            <ChartCard
              title={t("model.candidates")}
              info={<p>{t("model.candidates.tip")}</p>}
              option={candOpt}
              label={t("model.candidates")}
              summary={cands[0] ? `${methodName(cands[0].id)}: ${pct(cands[0].f1)}` : undefined}
              height={200}
              loading={loading}
              error={failed}
              onRetry={retry}
              empty={!loading && !failed && cands.length === 0}
              columns={candCols}
              rows={cands}
              rowKey={(r) => r.id}
            />
            <section className="model-formula" aria-labelledby="model-formula">
              <h2 id="model-formula" className="ts-subheading">{t("model.formula")}</h2>
              <p className="ts-body-sm ts-muted">{t("model.formula.lead")}</p>
              <div className="model-split" role="img" aria-label={t("model.formula.aria")}>
                <span className="model-split-part is-model"><span className="tabular">50%</span></span>
                <span className="model-split-part is-similar"><span className="tabular">50%</span></span>
              </div>
              <div className="model-split-legend">
                <div>
                  <span className="model-key is-model" />
                  <strong className="ts-label">{t("model.formula.model")}</strong>
                  <p className="ts-caption">{t("model.formula.modelBody")}</p>
                </div>
                <div>
                  <span className="model-key is-similar" />
                  <strong className="ts-label">{t("model.formula.similar")}</strong>
                  <p className="ts-caption">{t("model.formula.similarBody")}</p>
                </div>
              </div>
            </section>
            <ChartCard
              wide
              title={t("model.confusion")}
              info={<p>{t("model.confusion.tip")}</p>}
              option={confOpt}
              label={t("model.confusion")}
              summary={confTotal ? t("model.confusion.summary", { pct: pct(confRight / confTotal), n: num(confTotal) }) : undefined}
              height={420}
              loading={loading}
              error={failed}
              onRetry={retry}
              empty={!loading && !failed && !confOpt}
              columns={confCols}
              rows={confRows}
              rowKey={(r) => r.i}
            />
          </div>

          {(loading || classes.length > 0) && (
            <section className="model-card" aria-labelledby="model-class">
              <div className="model-card-head">
                <h2 id="model-class" className="ts-subheading">{t("model.perClass")}</h2>
                <InfoTip>
                  <p><strong>{t("model.precision")}</strong>: {t("model.precision.tip")}</p>
                  <p><strong>{t("model.recall")}</strong>: {t("model.recall.tip")}</p>
                  <p><strong>{t("model.f1")}</strong>: {t("model.f1.tip")}</p>
                </InfoTip>
              </div>
              <DataTable
                columns={classCols}
                rows={loading ? undefined : classes}
                loading={loading}
                rowKey={(r) => r.label}
                caption={t("model.perClass")}
                initialSort={{ id: "risk", dir: "asc" }}
                empty={<EmptyState title={t("common.noData")} />}
              />
              {m && m.dropped_labels.length > 0 && (
                <p className="ts-caption">{t("model.dropped", { names: m.dropped_labels.map(shortLabel).join(", ") })}</p>
              )}
            </section>
          )}
        </>
      )}

      <section className="model-card" aria-labelledby="model-limits">
        <h2 id="model-limits" className="ts-subheading">{t("model.limits")}</h2>
        <div className="model-limits">
          {LIMITS.map(({ id, icon: Icon }) => (
            <details key={id} className="model-limit">
              <summary>
                <Icon className="ic" aria-hidden="true" />
                <span className="ts-label">{t(`model.limit.${id}.title`)}</span>
                <ChevronDown className="ic model-chevron" aria-hidden="true" />
              </summary>
              <p className="ts-body-sm">{t(`model.limit.${id}.body`, { date: snapshot ? date(snapshot) : "—" })}</p>
            </details>
          ))}
        </div>
      </section>

      <section className="model-card" aria-labelledby="model-sources">
        <h2 id="model-sources" className="ts-subheading">{t("model.sources")}</h2>
        <ul className="model-sources">
          {SOURCES.map(({ id, href, icon: Icon }) => (
            <li key={id}>
              <Icon className="ic" aria-hidden="true" />
              <div>
                <ExternalLink href={href}>{t(`model.source.${id}`)}</ExternalLink>
                <p className="ts-caption">{t(`model.source.${id}Body`)}</p>
              </div>
            </li>
          ))}
        </ul>
        <p className="ts-caption">{t("model.cite")}</p>
      </section>
    </Page>
  );
}
