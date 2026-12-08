// Incident page block "More about this incident": OECD AIM link, causal labels, GMF failures, CSET harm, sources.
import { Gauge } from "lucide-react";
import type { IncidentDetail } from "../../api/schemas";
import { ExternalLink, Tooltip } from "../../components";
import { t } from "../../i18n";
import { SourceNote } from "../labs/SourceNote";
import { causalLabel, causalRows, csetRows, gmfFailures, mitSeverity, oecdLink } from "./incident";
import "./extras.css";

/** Neutral severity badge (1-5) with a note that an LLM assigned it. */
export function SeverityBadge({ n }: { n: number }) {
  return (
    <Tooltip content={t("extras.severity.tip")}>
      <span className="extras-sev" tabIndex={0}>
        <Gauge className="ic" aria-hidden="true" />
        {t("extras.severity", { n })}
      </span>
    </Tooltip>
  );
}

/** Extra context from external sources; renders nothing when the incident has none. */
export function IncidentExtras({ d }: { d: IncidentDetail }) {
  const oecd = oecdLink(d.links);
  const causal = causalRows(d.causal);
  const gmf = gmfFailures(d.gmf);
  const cset = csetRows(d.cset);
  if (!oecd && !causal.length && !gmf && !cset.length) return mitSeverity(d.ratings) != null ? <SourceNote ids={d.source_ids ?? []} /> : null;
  return (
    <section className="explore-stack-sm extras-incident panel panel-pad" aria-labelledby="extras-more-h">
      <h2 id="extras-more-h" className="ts-subheading">{t("extras.more")}</h2>
      {oecd && <ExternalLink href={oecd}>{t("extras.oecd")}</ExternalLink>}
      {causal.length > 0 && (
        <div className="explore-stack-sm">
          <span className="ts-label" title={t("extras.causes.tip")}>{t("extras.causes")}</span>
          <dl className="extras-dl">
            {causal.map((c) => (
              <div key={c.dim}>
                <dt className="ts-caption ts-muted">{t(`extras.causal.${c.dim}`)}</dt>
                <dd className="ts-body-sm">{causalLabel(c.value)}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      {gmf && (
        <div className="explore-stack-sm">
          <span className="ts-label">{t("extras.gmf")}</span>
          {gmf.known.length > 0 && <p className="ts-body-sm"><span className="ts-muted">{t("extras.gmf.known")}:</span> {gmf.known.join(", ")}</p>}
          {gmf.potential.length > 0 && <p className="ts-body-sm"><span className="ts-muted">{t("extras.gmf.potential")}:</span> {gmf.potential.join(", ")}</p>}
        </div>
      )}
      {cset.length > 0 && (
        <div className="explore-stack-sm">
          <span className="ts-label">{t("extras.cset")}</span>
          <dl className="extras-dl">
            {cset.map((c) => (
              <div key={c.key}>
                <dt className="ts-caption ts-muted">{t(`extras.cset.${c.key}`)}</dt>
                <dd className="ts-body-sm">{c.value}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      <SourceNote ids={d.source_ids ?? []} />
    </section>
  );
}
