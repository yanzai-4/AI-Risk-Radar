// Incident page block "More about this incident": OECD AIM link, causal labels, GMF failures, CSET harm, sources.
import type { IncidentDetail } from "../../api/schemas";
import { ExternalLink, Tooltip } from "../../components";
import { t } from "../../i18n";
import { SourceNote } from "../labs/SourceNote";
import { causalLabel, causalRows, csetRows, gmfFailures, mitSeverity, oecdLink, severityCells } from "./incident";
import "./extras.css";

/** Neutral 5-cell severity meter (1-5) with a note that an LLM assigned it. */
export function SeverityBadge({ n }: { n: number }) {
  const cells = severityCells(n);
  const level = cells.filter(Boolean).length;
  return (
    <Tooltip content={t("extras.severity.tip")}>
      <span className="extras-sev" tabIndex={0} role="img" aria-label={t("extras.severity.aria", { n: level })}>
        <span className="extras-sev-k" aria-hidden="true">{t("extras.severity.label")}</span>
        <span className="extras-sev-cells" aria-hidden="true">
          {cells.map((on, i) => (
            <span key={i} className="extras-sev-cell" data-on={on || undefined} />
          ))}
        </span>
        <span className="extras-sev-v tabular" aria-hidden="true">{t("extras.severity.value", { n: level })}</span>
      </span>
    </Tooltip>
  );
}

/** Row of small uniform tags. */
function Tags({ items }: { items: string[] }) {
  return (
    <span className="extras-tags">
      {items.map((x) => (
        <span key={x} className="extras-tag">{x}</span>
      ))}
    </span>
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
      {oecd && (
        <span className="extras-tags">
          <span className="extras-tag extras-tag-link">
            <ExternalLink href={oecd}>{t("extras.oecd")}</ExternalLink>
          </span>
        </span>
      )}
      {causal.length > 0 && (
        <div className="explore-stack-sm">
          <span className="ts-label" title={t("extras.causes.tip")}>{t("extras.causes")}</span>
          <dl className="extras-dl">
            {causal.map((c) => (
              <div key={c.dim}>
                <dt className="ts-caption ts-muted">{t(`extras.causal.${c.dim}`)}</dt>
                <dd><span className="extras-tag">{causalLabel(c.value)}</span></dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      {gmf && (
        <div className="explore-stack-sm">
          <span className="ts-label">{t("extras.gmf")}</span>
          <dl className="extras-dl extras-dl-wide">
            {gmf.known.length > 0 && (
              <div>
                <dt className="ts-caption ts-muted">{t("extras.gmf.known")}</dt>
                <dd><Tags items={gmf.known} /></dd>
              </div>
            )}
            {gmf.potential.length > 0 && (
              <div>
                <dt className="ts-caption ts-muted">{t("extras.gmf.potential")}</dt>
                <dd><Tags items={gmf.potential} /></dd>
              </div>
            )}
          </dl>
        </div>
      )}
      {cset.length > 0 && (
        <div className="explore-stack-sm">
          <span className="ts-label">{t("extras.cset")}</span>
          <dl className="extras-dl">
            {cset.map((c) => (
              <div key={c.key}>
                <dt className="ts-caption ts-muted">{t(`extras.cset.${c.key}`)}</dt>
                <dd><span className="extras-tag">{c.value}</span></dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      <SourceNote ids={d.source_ids ?? []} />
    </section>
  );
}
