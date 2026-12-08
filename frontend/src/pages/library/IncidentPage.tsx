// Incident detail (/library/incidents/:id): risk label, description, entities, reports, related incidents, history.
import { ArrowLeft, Factory, History, Newspaper, Radar, Store, Users } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { ApiError } from "../../api/client";
import { useIncident, useIncidentHistory, useRelatedIncidents } from "../../api/queries";
import type { RelatedIncidents } from "../../api/schemas";
import { Button, Chart, EmptyState, ExternalLink, Page, Skeleton, type ChartOption } from "../../components";
import { readColor } from "../../design/tokens";
import { parsePositiveInt } from "../../app/params";
import { InlineError, NotFoundState, OrgChips, RiskBadge } from "../../features/explore/Bits";
import { useErrorToast } from "../../features/explore/hooks";
import { IncidentExtras, SeverityBadge } from "../../features/extras/IncidentExtras";
import { mitSeverity } from "../../features/extras/incident";
import { parseReason, type Reason } from "../../features/explore/model";
import { t } from "../../i18n";
import { date, esc, num } from "../../lib/risk";
import "./library.css";

const reasonText = (r: Reason) => t(`library.reason.${r.kind}`, { value: r.value });

/** Incident id of a clicked graph node (ECharts event params are untyped). */
function nodeId(p: unknown): number {
  if (!p || typeof p !== "object" || !("data" in p)) return 0;
  const data = p.data;
  if (!data || typeof data !== "object" || !("name" in data)) return 0;
  return Number(data.name) || 0;
}
/** Small radial graph: this incident in the middle, related incidents around it (edge width = link strength). */
export function relatedOption(id: number, rel: RelatedIncidents): ChartOption {
  const accent = readColor("accent");
  const muted = readColor("text-muted");
  const line = readColor("border-strong");
  const max = Math.max(...rel.items.map((r) => r.score), 1);
  const n = rel.items.length;
  return {
    tooltip: { formatter: (p: { data?: { title?: string } }) => esc(p.data?.title) },
    series: [
      {
        type: "graph",
        layout: "none",
        roam: false,
        label: { show: true, color: muted, fontSize: 11, position: "bottom" },
        data: [
          { name: String(id), title: t("library.thisIncident"), x: 0, y: 0, symbolSize: 22, itemStyle: { color: accent }, label: { formatter: `#${id}` } },
          ...rel.items.map((r, k) => ({
            name: String(r.incident_id),
            title: r.title,
            x: Math.cos((k / n) * Math.PI * 2) * 100,
            y: Math.sin((k / n) * Math.PI * 2) * 100,
            symbolSize: 10 + (r.score / max) * 8,
            itemStyle: { color: readColor("surface"), borderColor: accent, borderWidth: 2 },
            label: { formatter: `#${r.incident_id}` },
          })),
        ],
        links: rel.items.map((r) => ({ source: String(id), target: String(r.incident_id), lineStyle: { color: line, width: 1 + (r.score / max) * 2 } })),
      },
    ],
  };
}

/** Incident detail page. */
export default function IncidentPage() {
  const id = parsePositiveInt(useParams().id) ?? 0;
  const navigate = useNavigate();
  const q = useIncident(id);
  const rel = useRelatedIncidents(id, 6);
  const hist = useIncidentHistory(id);
  const notFound = q.error instanceof ApiError && q.error.status === 404;
  useErrorToast(notFound ? null : q.error, () => void q.refetch());
  const graph = useMemo(() => (rel.data?.items.length ? relatedOption(id, rel.data) : null), [id, rel.data]);
  const [allReports, setAllReports] = useState(false);

  if (notFound) {
    return (
      <Page title={t("library.notFound")}>
        <NotFoundState title={t("library.notFound")} body={t("library.notFoundBody", { id })} to="/library/incidents" toLabel={t("library.back")} />
      </Page>
    );
  }
  const d = q.data;
  const back = (
    <Link to="/library/incidents" className="explore-row ts-body-sm">
      <ArrowLeft className="ic" aria-hidden="true" />
      {t("library.back")}
    </Link>
  );

  return (
    <Page
      title={d ? d.summary.title : t("page.incident", { id })}
      lead={back}
      actions={
        d && (
          <Button variant="primary" icon={Radar} onClick={() => navigate(`/?describe=${encodeURIComponent(d.summary.title.slice(0, 4000))}`)}>
            {t("library.checkLike")}
          </Button>
        )
      }
    >
      {q.isError && !d ? (
        <InlineError onRetry={() => void q.refetch()} />
      ) : !d ? (
        <div className="explore-stack" aria-busy="true">
          <Skeleton width="40%" />
          <Skeleton height="6rem" />
          <Skeleton height="10rem" />
        </div>
      ) : (
        <div className="library-detail">
          <div className="library-main explore-stack">
            <div className="explore-row">
              <span className="cite">#{id}</span>
              <span className="ts-body-sm tabular">{date(d.summary.incident_date) || t("library.noDate")}</span>
              <RiskBadge risk={d.summary.risk} />
              {mitSeverity(d.ratings) != null && <SeverityBadge n={mitSeverity(d.ratings) as number} />}
            </div>
            <p className="ts-read">{d.description}</p>
            {d.canonical_incident_id != null && d.canonical_incident_id !== id && (
              <Link className="ts-body-sm" to={`/library/incidents/${d.canonical_incident_id}`}>{t("library.canonical", { id: d.canonical_incident_id })}</Link>
            )}
            <IncidentExtras d={d} />

            <section className="explore-stack-sm" aria-labelledby="library-reports-h">
              <h2 id="library-reports-h" className="ts-subheading explore-row">
                <Newspaper className="ic" aria-hidden="true" />
                {t("library.reports", { n: num(d.reports.length) })}
              </h2>
              {d.reports.length ? (
                <ul className="library-reports">
                  {(allReports ? d.reports : d.reports.slice(0, 6)).map((r) => (
                    <li key={r.report_number}>
                      <ExternalLink href={r.url}>{r.title || r.url}</ExternalLink>
                      <span className="ts-caption ts-muted tabular">
                        {[r.source_domain, date(r.date_published)].filter(Boolean).join(" · ")}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : null}
              {d.reports.length > 6 && (
                <Button variant="quiet" size="sm" aria-expanded={allReports} onClick={() => setAllReports(!allReports)}>
                  {allReports ? t("common.less") : t("library.reportsAll", { n: num(d.reports.length) })}
                </Button>
              )}
              {d.reports.length ? null : (
                <EmptyState title={t("library.reportsNone")} action={<Link className="btn btn-secondary btn-sm mo-press" to="/library/incidents"><span className="btn-label">{t("library.back")}</span></Link>} />
              )}
            </section>

            <section className="explore-stack-sm" aria-labelledby="library-rel-h">
              <h2 id="library-rel-h" className="ts-subheading">{t("library.related")}</h2>
              {rel.isError ? (
                <InlineError onRetry={() => void rel.refetch()} />
              ) : (
                <div className="library-related">
                  <Chart
                    option={graph}
                    height={240}
                    label={t("library.relatedAria", { n: rel.data?.items.length ?? 0 })}
                    loading={rel.isPending}
                    empty={!rel.isPending && !graph}
                    emptyAction={<Link className="btn btn-secondary btn-sm mo-press" to="/library/incidents"><span className="btn-label">{t("library.browse")}</span></Link>}
                    onEvents={{ click: (p) => { const n = nodeId(p); if (n && n !== id) navigate(`/library/incidents/${n}`); } }}
                  />
                  {rel.data && rel.data.items.length > 0 && (
                    <ul className="explore-list">
                      {rel.data.items.map((r) => (
                        <li key={r.incident_id}>
                          <Link className="library-rel" to={`/library/incidents/${r.incident_id}`}>
                            <span className="cite">#{r.incident_id}</span>
                            <span className="ts-body-sm">{r.title}</span>
                            <span className="ts-caption ts-muted library-reasons">
                              {(r.reasons ?? []).slice(0, 3).map(parseReason).map(reasonText).join(" · ")}
                            </span>
                          </Link>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
              {rel.data?.warnings?.length ? <p className="ts-caption ts-muted">{t("library.relatedPartial")}</p> : null}
            </section>

            <details className="library-history panel panel-pad">
              <summary className="ts-subheading explore-row">
                <History className="ic" aria-hidden="true" />
                {t("library.history")}
              </summary>
              {hist.isPending ? (
                <Skeleton height="3rem" />
              ) : hist.isError ? (
                <InlineError onRetry={() => void hist.refetch()} />
              ) : hist.data.items.length ? (
                <ol className="explore-list">
                  {hist.data.items.map((h, k) => (
                    <li key={k} className="ts-body-sm">
                      <span className="tabular">{date(h.created_at)}</span> · {t(`library.action.${h.action.toLowerCase()}`)} · {t("library.changed", { n: Object.keys(h.changes).length })}
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="ts-caption ts-muted">{t("library.historyNone")}</p>
              )}
            </details>
          </div>

          <aside className="library-side panel panel-pad explore-stack" aria-label={t("library.entities")}>
            <div className="explore-stack-sm">
              <span className="ts-label explore-row"><Store className="ic" aria-hidden="true" />{t("library.col.deployers")}</span>
              <OrgChips slugs={d.summary.deployers} label={t("library.col.deployers")} />
            </div>
            <div className="explore-stack-sm">
              <span className="ts-label explore-row"><Factory className="ic" aria-hidden="true" />{t("library.developers")}</span>
              <OrgChips slugs={d.developers} label={t("library.developers")} />
            </div>
            <div className="explore-stack-sm">
              <span className="ts-label explore-row"><Users className="ic" aria-hidden="true" />{t("library.harmed")}</span>
              <OrgChips slugs={d.harmed_parties} label={t("library.harmed")} />
            </div>
          </aside>
        </div>
      )}
    </Page>
  );
}
