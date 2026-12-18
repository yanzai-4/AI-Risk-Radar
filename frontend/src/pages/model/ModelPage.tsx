// Model (/model): the risk model in plain words, the active model card, method scores, confusion matrix,
// per-risk-type metrics, the score formula as an animated split bar, data limits and dataset attribution.
import {
  Boxes,
  CalendarClock,
  ChevronDown,
  Home,
  Hourglass,
  Languages,
  RotateCw,
  ShieldQuestion,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useMemo } from "react";
import { Link, useNavigate } from "react-router";
import { useActiveModel, useLabsSources, useOverview } from "../../api/queries";
import { ApiError } from "../../api/client";
import { notifyError } from "../../app/toast";
import { Button, DataTable, EmptyState, ExternalLink, Meter, Page, Skeleton, type Column } from "../../components";
import { ChartCard, InfoTip } from "../../features/trends/ChartCard";
import { confusionOption } from "../../features/trends/options";
import { RankRows } from "../../lib/viz/Rank";
import { t } from "../../i18n";
import { MODEL_WEIGHT, SIMILAR_WEIGHT, date, domainIndex, num, pct } from "../../lib/risk";
import "./model.css";

/** Smallest share of a score whose bar segment still has room for its name. */
const NAMED_PART = 0.3;

/** Friendly name of a training method (raw id when unknown). */
const methodName = (id: string): string => {
  const key = `model.cand.${id}`;
  const text = t(key);
  return text === key ? id : text;
};

/** Technical description of a training method (empty when unknown). */
const methodTech = (id: string): string => {
  const key = `model.tech.${id}`;
  const text = t(key);
  return text === key ? "" : `${text} ${t("model.tech.tfidf")}`;
};

/** Short risk type name from an API label ("3. Misinformation" → "Misinformation"). */
const shortLabel = (label: string): string => {
  const d = domainIndex(label);
  return d ? t(`domain.${d}.short`) : label;
};

/** One method score row: a trained candidate (with its spread over folds) or a no-model baseline. */
interface Cand {
  id: string;
  name: string;
  f1: number;
  /** Macro-F1 on the 0-100 scale, with its spread over the CV folds for trained candidates. */
  score: string;
  acc: number;
  best: boolean;
  baseline: boolean;
}

/** Score on the page's 0-100 scale with one decimal (spreads are a few points). */
const points = (x: number): string => (x * 100).toFixed(1);

/** One per-class metric row. */
interface ClassRow {
  label: string;
  d: number;
  precision: number;
  recall: number;
  f1: number;
  support: number;
}

const LIMITS: { id: string; icon: LucideIcon }[] = [
  { id: "dates", icon: CalendarClock },
  { id: "english", icon: Languages },
  { id: "partial", icon: Hourglass },
  { id: "proof", icon: ShieldQuestion },
];

/** Registry categories whose sources feed the risk check (the rest are listed on /sources). */
const MODEL_CATEGORIES = ["incidents", "taxonomy", "mitigations", "incident_extras"];

/** Model page. */
export default function ModelPage() {
  const navigate = useNavigate();
  const model = useActiveModel();
  const registry = useLabsSources();
  const sources = registry.data?.data.sources ?? [];
  const overview = useOverview();
  const notFound = model.error instanceof ApiError && model.error.status === 404;
  const { isError, error, refetch } = model;
  useEffect(() => {
    if (isError && !notFound) notifyError(error, () => void refetch());
  }, [isError, error, refetch, notFound]);

  const m = model.data;
  const cands = useMemo<Cand[]>(
    () => [
      ...Object.entries(m?.candidates ?? {})
        .map(([id, s]) => ({ id, name: methodName(id), f1: s.macro_f1_mean, score: `${points(s.macro_f1_mean)} ± ${points(s.macro_f1_std)}`, acc: s.accuracy_mean, best: id === m?.best_candidate, baseline: false }))
        .sort((a, b) => b.f1 - a.f1),
      ...Object.entries(m?.baselines ?? {})
        .map(([id, s]) => ({ id: `baseline-${id}`, name: t(`model.baseline.${id}`), f1: s.macro_f1, score: points(s.macro_f1), acc: s.accuracy, best: false, baseline: true }))
        .sort((a, b) => b.f1 - a.f1),
    ],
    [m],
  );
  const classes = useMemo<ClassRow[]>(
    () =>
      Object.entries(m?.per_class ?? {})
        .map(([label, v]) => ({ label, d: domainIndex(label), precision: v.precision ?? 0, recall: v.recall ?? 0, f1: v.f1 ?? 0, support: v.support ?? 0 }))
        .sort((a, b) => a.d - b.d),
    [m],
  );
  const confOpt = useMemo(() => (m?.confusion_matrix.length ? confusionOption(m.confusion_labels.map(shortLabel), m.confusion_matrix, matchMedia("(max-width: 640px)").matches) : null), [m]);
  const confTotal = m?.confusion_matrix.flat().reduce((a, n) => a + n, 0) ?? 0;
  const confRight = m?.confusion_matrix.reduce((a, row, i) => a + (row[i] ?? 0), 0) ?? 0;
  const trained = typeof (m as Record<string, unknown> | undefined)?.trained_at === "string" ? String((m as Record<string, unknown>).trained_at) : null;
  const snapshot = overview.data?.snapshot_date ?? null;
  const loading = model.isPending;
  const failed = model.isError && !notFound;
  const retry = () => void model.refetch();

  const candCols: Column<Cand>[] = [
    { id: "method", header: t("model.method"), cell: (r) => r.name, sortValue: (r) => r.name },
    { id: "score", header: t("model.score"), cell: (r) => r.score, sortValue: (r) => r.f1, numeric: true },
    { id: "accuracy", header: t("model.accuracy"), cell: (r) => `${pct(r.acc)}%`, sortValue: (r) => r.acc, numeric: true },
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
          {[1, 2, 3].map((n) => (
            <li key={n} className="model-step" style={{ ["--i" as string]: n - 1 }}>
              <span className="model-step-n tabular" aria-hidden="true">{n}</span>
              <span className="ts-body">{t(`model.what.${n}`)}</span>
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
            </div>
            <dl className="model-facts">
              {[
                { k: "model.version", v: m && <code className="model-code" translate="no">{m.model_version}</code> },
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
            {m && methodTech(m.best_candidate) && <p className="ts-caption model-tech">{methodTech(m.best_candidate)}</p>}
          </section>

          <div className="model-grid">
            <ChartCard
              title={t("model.candidates")}
              info={<p>{t("model.candidates.tip")}</p>}
              option={null}
              body={
                <RankRows
                  label={t("model.candidates")}
                  max={100}
                  items={cands.map((c) => ({
                    key: c.id,
                    label: c.name,
                    value: pct(c.f1),
                    display: c.score,
                    color: c.best ? undefined : "var(--v-muted)",
                    aside: c.best ? "✓" : c.baseline ? t("model.baseline.tag") : "",
                  }))}
                />
              }
              label={t("model.candidates")}
              summary={cands[0] ? t("model.candidates.summary", { name: cands[0].name, score: points(cands[0].f1), acc: pct(cands[0].acc) }) : undefined}
              height={300}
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
              <div className="model-split" role="img" aria-label={t("model.formula.aria", { mw: pct(MODEL_WEIGHT), sw: pct(SIMILAR_WEIGHT) })}>
                {/* The legend below names both parts; a part too narrow for its name shows the number only. */}
                <span className="model-split-part is-model" style={{ flexBasis: `calc(${pct(MODEL_WEIGHT)}% - 1.5px)` }}><b className="tabular">{pct(MODEL_WEIGHT)}%</b>{MODEL_WEIGHT >= NAMED_PART && <span>{t("model.formula.model")}</span>}</span>
                <span className="model-split-part is-similar" style={{ flexBasis: `calc(${pct(SIMILAR_WEIGHT)}% - 1.5px)` }}><b className="tabular">{pct(SIMILAR_WEIGHT)}%</b>{SIMILAR_WEIGHT >= NAMED_PART && <span>{t("model.formula.similar")}</span>}</span>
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
        {registry.isPending ? (
          <Skeleton height="4rem" />
        ) : registry.isError ? (
          <p className="ts-body-sm">
            {t("labs.loadFailed")}{" "}
            <Button size="sm" variant="quiet" icon={RotateCw} onClick={() => void registry.refetch()}>{t("common.retry")}</Button>
          </p>
        ) : (
          <ul className="model-sources">
            {sources
              .filter((s) => MODEL_CATEGORIES.includes(s.category))
              .map((s) => (
                <li key={s.id}>
                  <div>
                    <ExternalLink href={s.url}>{s.name}</ExternalLink>
                    <p className="ts-caption">{[s.provider, s.license].join(" · ")}</p>
                  </div>
                </li>
              ))}
          </ul>
        )}
        <Link className="ts-body-sm" to="/sources">{sources.length ? t("model.sourcesAll", { n: sources.length }) : t("footer.sources")}</Link>
        <p className="ts-caption">{t("model.cite")}</p>
      </section>
    </Page>
  );
}
