// Side drawer preview of one incident: summary, risk, reports, first report link, related incidents.
import { ArrowRight, Newspaper } from "lucide-react";
import { Link } from "react-router";
import { useIncident, useRelatedIncidents } from "../../api/queries";
import { Drawer, ExternalLink, Skeleton } from "../../components";
import { t } from "../../i18n";
import { date, num } from "../../lib/risk";
import { InlineError, OrgChips, RiskBadge } from "./Bits";

/** Drawer body for incident `id` (loads detail + 4 related incidents). */
function Preview({ id, onPick }: { id: number; onPick: (id: number) => void }) {
  const q = useIncident(id);
  const rel = useRelatedIncidents(id, 4);
  if (q.isPending) {
    return (
      <div className="explore-stack" aria-busy="true">
        <Skeleton height="1.4rem" width="80%" />
        <Skeleton height="4rem" />
        <Skeleton height="1rem" width="50%" />
      </div>
    );
  }
  if (q.isError) return <InlineError onRetry={() => void q.refetch()} />;
  const d = q.data;
  const first = d.reports[0];
  return (
    <div className="explore-stack">
      <p className="ts-subheading">{d.summary.title}</p>
      <div className="explore-row">
        <span className="ts-caption tabular">{date(d.summary.incident_date) || t("library.noDate")}</span>
        <RiskBadge risk={d.summary.risk} />
      </div>
      <p className="ts-body-sm explore-clamp">{d.description}</p>
      <div className="explore-stack-sm">
        <span className="ts-label">{t("library.col.deployers")}</span>
        <OrgChips slugs={d.summary.deployers} max={4} label={t("library.col.deployers")} />
      </div>
      <div className="explore-row">
        <Newspaper className="ic" aria-hidden="true" />
        <span className="ts-body-sm">{t("library.reportsCount", { n: num(d.reports.length) })}</span>
        {first && <ExternalLink href={first.url}>{first.source_domain ?? t("library.firstReport")}</ExternalLink>}
      </div>
      <div className="explore-stack-sm">
        <span className="ts-label">{t("library.related")}</span>
        {rel.isPending ? (
          <Skeleton height="3rem" />
        ) : rel.data?.items.length ? (
          <ul className="explore-list">
            {rel.data.items.map((r) => (
              <li key={r.incident_id}>
                <button type="button" className="explore-linkbtn" onClick={() => onPick(r.incident_id)}>
                  <span className="cite">#{r.incident_id}</span> <span className="ts-body-sm">{r.title}</span>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <span className="ts-caption ts-muted">{t("library.relatedNone")}</span>
        )}
      </div>
      <Link className="btn btn-primary btn-md mo-press" to={`/library/incidents/${id}`}>
        <span className="btn-label">{t("library.openFull")}</span>
        <ArrowRight className="ic" aria-hidden="true" />
      </Link>
    </div>
  );
}

/** Incident preview drawer; `id` null keeps it closed. */
export function IncidentDrawer({ id, onChange }: { id: number | null; onChange: (id: number | null) => void }) {
  return (
    <Drawer open={id != null} onOpenChange={(o) => !o && onChange(null)} title={id != null ? t("page.incident", { id }) : ""}>
      {id != null && <Preview key={id} id={id} onPick={onChange} />}
    </Drawer>
  );
}
