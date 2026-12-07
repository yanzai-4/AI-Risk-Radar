// Results page extras: causes of similar incidents, AI usage for this kind of work, MITRE ATLAS techniques and
// vendor-disclosed similar cases. All are context only: none of them feeds the risk score or the AI summary.
import { Link } from "react-router";
import type { AssessmentResult } from "../../api/schemas";
import { ExternalLink } from "../../components";
import { t } from "../../i18n";
import { date, pct } from "../../lib/risk";
import { isVendor, vendorName, vendorVar } from "../labs/vendors";
import { causalLabel } from "./incident";
import { causalBars, causalColor, formatMetric, metricsByVendor } from "./results";
import "../labs/labs.css";
import "./extras.css";

/** Vendor name (with color dot when it is one of the five vendors). */
function Vendor({ v }: { v: string }) {
  if (!isVendor(v)) return <span>{v}</span>;
  return (
    <span className="labs-vendor">
      <span className="labs-dot" style={{ ["--dot" as string]: vendorVar(v) }} aria-hidden="true" />
      {vendorName(v)}
    </span>
  );
}

/** "Causes of similar incidents": three 100% bars (who, on purpose, when), weighted by similarity. */
export function CausesSection({ a }: { a: AssessmentResult }) {
  const mix = a.causal_mix;
  if (!mix || !mix.labelled) return null;
  return (
    <section className="at-wrap at-sec" aria-labelledby="extras-causes-h">
      <h2 id="extras-causes-h" className="ts-heading">{t("extras.results.causes")}</h2>
      <p className="ts-body-sm at-muted">{t("extras.results.causesBody", { n: mix.labelled })}</p>
      <div className="extras-bars">
        {causalBars(mix).map((bar) => (
          <div key={bar.dim} className="extras-bar">
            <span className="ts-label">{t(`extras.causal.${bar.dim}`)}</span>
            <div className="extras-bar-track" role="img" aria-label={`${t(`extras.causal.${bar.dim}`)}: ${bar.parts.map((p) => `${causalLabel(p.value)} ${pct(p.share)}%`).join(", ")}`}>
              {bar.parts.map((p) => (
                <span key={p.value} className="extras-bar-seg" style={{ width: `${p.share * 100}%`, ["--seg" as string]: causalColor(bar.dim, p.value) }} />
              ))}
            </div>
            <span className="extras-bar-legend ts-caption">
              {bar.parts.map((p) => (
                <span key={p.value} className="labs-vendor">
                  <span className="labs-dot" style={{ ["--dot" as string]: causalColor(bar.dim, p.value) }} aria-hidden="true" />
                  {causalLabel(p.value)} <span className="tabular">{pct(p.share)}%</span>
                </span>
              ))}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}

/** Usage, ATLAS and vendor-case blocks; renders nothing when the assessment carries none of them. */
export function ContextSections({ a }: { a: AssessmentResult }) {
  const usage = a.usage_context;
  const atlas = a.atlas_techniques ?? [];
  const cases = a.vendor_disclosures ?? [];
  if (!usage?.activities.length && !atlas.length && !cases.length) return null;
  return (
    <section className="at-wrap at-sec" aria-label={t("extras.results.context")}>
      <div className="extras-blocks">
        {usage && usage.activities.length > 0 && (
          <div className="extras-card panel panel-pad">
            <h2 className="ts-heading">{t("extras.results.usage")}</h2>
            <p className="ts-body-sm at-muted">{t("extras.results.usageBody")}</p>
            <ul className="extras-list">
              {usage.activities.map((act) => (
                <li key={act.match.iwa_code}>
                  <span className="ts-body-sm">{act.match.title}</span>
                  <span className="ts-caption ts-muted">{act.match.gwa_title} · {pct(act.match.score)}%</span>
                  {metricsByVendor(act.metrics ?? []).map((g) => (
                    <span key={`${g.vendor}-${g.dataset}`} className="ts-caption">
                      <Vendor v={g.vendor} /> ({g.label}): {g.items.map(formatMetric).join(" · ")}
                    </span>
                  ))}
                </li>
              ))}
            </ul>
            {usage.occupations?.length ? (
              <p className="ts-caption">
                {t("extras.results.occupations")}: {usage.occupations.map((o) => o.title ?? o.soc_code).join(", ")}
              </p>
            ) : null}
            <Link className="ts-body-sm" to="/labs/usage">{t("extras.results.usageMore")}</Link>
          </div>
        )}
        {atlas.length > 0 && (
          <div className="extras-card panel panel-pad">
            <h2 className="ts-heading">{t("extras.results.atlas")}</h2>
            <p className="ts-body-sm at-muted">{t("extras.results.atlasBody")}</p>
            <ul className="extras-list">
              {atlas.map((tech) => (
                <li key={tech.atlas_id}>
                  <ExternalLink href={`https://atlas.mitre.org/techniques/${tech.atlas_id}`}>{`${tech.atlas_id} ${tech.name}`}</ExternalLink>
                  {tech.tactics && tech.tactics.length > 0 && <span className="ts-caption ts-muted">{tech.tactics.join(", ")}</span>}
                  {tech.mitigations && tech.mitigations.length > 0 && (
                    <span className="ts-caption">{t("extras.results.atlasMitigations")}: {tech.mitigations.map((m) => m.name).join(", ")}</span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}
        {cases.length > 0 && (
          <div className="extras-card panel panel-pad">
            <h2 className="ts-heading">{t("extras.results.vendor")}</h2>
            <p className="ts-body-sm at-muted"><span className="labs-self">{t("labs.selfReported")}</span> {t("extras.results.vendorBody")}</p>
            <ul className="extras-list">
              {cases.map(({ disclosure: d, score }) => (
                <li key={d.disclosure_id}>
                  <span className="ts-body-sm">{d.title}</span>
                  <span className="ts-caption ts-muted">
                    <Vendor v={d.vendor} /> · {date(d.published_date)} · {t("extras.results.vendorMatch", { pct: pct(score) })}
                  </span>
                  <ExternalLink href={d.case_url ?? d.report_url}>{`${d.report_title} (${d.page_ref})`}</ExternalLink>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </section>
  );
}
