// Company page blocks: "Ratings" (FMTI, FLI AI Safety Index, Epoch AI model stats; shown only with data) and
// "Vendor disclosures" for the five AI vendors (usage numbers, disclosed cases, latest safety document).
import { Link } from "react-router";
import { useDisclosureStats, useLabsFile, useOrgBenchmarks } from "../../api/queries";
import { ExternalLink, Skeleton } from "../../components";
import { t } from "../../i18n";
import { date, num } from "../../lib/risk";
import { RankRows } from "../../lib/viz/Rank";
import { InlineError } from "../explore/Bits";
import { pct1 } from "../labs/chart";
import { AttributionNote, SourceNote } from "../labs/SourceNote";
import { vendorName, vendorVar, type Vendor } from "../labs/vendors";
import { fmtiReportLinks, formatFlop, shapeBenchmarks, usageHighlights, vendorSourceIds } from "./benchmarks";
import { latestCards } from "./data";
import "../labs/labs.css";

/** External ratings of a company; renders nothing when no source rates it, an inline error with retry on failure. */
export function RatingsBlock({ slug, enabled }: { slug: string; enabled: boolean }) {
  const q = useOrgBenchmarks(slug, enabled);
  if (!enabled) return null;
  if (q.isError) {
    return (
      <section className="companies-section" aria-labelledby="companies-ratings-h">
        <h2 id="companies-ratings-h" className="ts-heading">{t("company.ratings.title")}</h2>
        <InlineError onRetry={() => void q.refetch()} />
      </section>
    );
  }
  if (q.isPending) return <Skeleton height="8rem" />;
  const v = shapeBenchmarks(q.data);
  const fmtiLinks = fmtiReportLinks(v.fmti, v.fmtiRated !== null);
  if (!v.hasAny) return null;
  const m = q.data.models;
  return (
    <section className="companies-section" aria-labelledby="companies-ratings-h">
      <h2 id="companies-ratings-h" className="ts-heading">{t("company.ratings.title")}</h2>
      <p className="ts-body-sm ts-muted">{t("company.ratings.caption")}</p>
      <div className="companies-ratings">
        {v.fmti.length > 0 && (
          <div className="panel panel-pad explore-stack-sm">
            <h3 className="ts-subheading">{t("company.fmti.title")}</h3>
            <p className="ts-caption ts-muted">{v.fmtiRated ? `${t("company.ratings.ratedAs", { name: v.fmtiRated })} · ${t("company.fmti.scale")}` : t("company.fmti.scale")}</p>
            <RankRows label={t("company.fmti.title")} items={v.fmti.map((r) => ({ key: `${r.edition}:${r.rated ?? ""}`, label: v.fmtiRated !== null || !r.rated ? r.edition : `${r.edition} · ${r.rated}`, value: r.total, display: num(r.total) }))} />
            {fmtiLinks.length > 0 && (
              <p className="ts-caption">
                {t(fmtiLinks.length === 1 ? "company.ratings.report" : "company.ratings.reports")}{" "}
                {fmtiLinks.map((l, i) => (
                  <span key={l.key}>
                    {i > 0 && " · "}
                    <ExternalLink href={l.url}>{l.label ?? t("company.fmti.report")}</ExternalLink>
                  </span>
                ))}
              </p>
            )}
            {v.fmtiDomains.length > 0 && (
              <>
                <p className="ts-label">{v.fmtiRated === null && v.fmti.at(-1)?.rated ? `${t("company.fmti.domains")} · ${v.fmti.at(-1)?.rated}` : t("company.fmti.domains")}</p>
                <RankRows label={t("company.fmti.domains")} items={v.fmtiDomains.map((d) => ({ key: d.name, label: d.name, value: d.value, display: `${num(d.value)}` }))} />
              </>
            )}
          </div>
        )}
        {v.fli && (
          <div className="panel panel-pad explore-stack-sm">
            <h3 className="ts-subheading">{t("company.fli.title")}</h3>
            <p className="companies-grade">{t("company.fli.grade", { grade: v.fli.grade })}</p>
            <p className="ts-caption ts-muted">
              {v.fli.url ? <ExternalLink href={v.fli.url}>{v.fli.edition}</ExternalLink> : v.fli.edition}
              {v.fli.score != null ? ` · ${t("company.fli.score", { score: v.fli.score })}` : ""}
            </p>
            {v.fli.rated && <p className="ts-caption ts-muted">{t("company.ratings.ratedAs", { name: v.fli.rated })}</p>}
            <dl className="companies-dl">
              {v.fli.domains.map(([name, grade]) => (
                <div key={name}>
                  <dt className="ts-caption">{name}</dt>
                  <dd className="ts-body-sm tabular">{grade}</dd>
                </div>
              ))}
            </dl>
          </div>
        )}
        {m && (
          <div className="panel panel-pad explore-stack-sm">
            <h3 className="ts-subheading">{t("company.epoch.title")}</h3>
            <dl className="companies-dl">
              <div><dt className="ts-caption">{t("company.epoch.notable")}</dt><dd className="ts-body-sm tabular">{num(m.notable_models)}</dd></div>
              <div><dt className="ts-caption">{t("company.epoch.frontier")}</dt><dd className="ts-body-sm tabular">{num(m.frontier_models)}</dd></div>
            </dl>
            {m.latest_model && <p className="ts-caption">{t("company.epoch.latest", { name: m.latest_model, date: date(m.latest_model_date) })}</p>}
            {m.max_training_compute_flop != null && <p className="ts-caption">{t("company.epoch.compute", { flop: formatFlop(m.max_training_compute_flop) })}</p>}
          </div>
        )}
      </div>
      <AttributionNote lines={q.data.attribution} />
    </section>
  );
}

/** Vendor block for the five AI vendors: usage numbers, disclosed case count, latest safety document. */
export function VendorBlock({ vendor }: { vendor: Vendor }) {
  const work = useLabsFile("usage-work-share");
  const auto = useLabsFile("usage-automation");
  const geo = useLabsFile("usage-geography", { enabled: vendor === "microsoft" });
  const cards = useLabsFile("safety-cards");
  const stats = useDisclosureStats();
  const highlights = usageHighlights(vendor, work.data?.data, auto.data?.data, geo.data?.data);
  const card = latestCards(cards.data?.data.cards ?? []).find((c) => c.vendor === vendor);
  const cases = stats.data ? (stats.data.totals[vendor] ?? 0) : null;
  return (
    <section className="companies-section" aria-labelledby="companies-vendor-h">
      <h2 id="companies-vendor-h" className="ts-heading explore-row">
        <span className="labs-dot" style={{ ["--dot" as string]: vendorVar(vendor) }} aria-hidden="true" />
        {t("company.vendor.title")}
      </h2>
      <div className="companies-ratings">
        <div className="panel panel-pad explore-stack-sm">
          <h3 className="ts-subheading">{t("company.vendor.usage")}</h3>
          {work.isPending || auto.isPending || (vendor === "microsoft" && geo.isPending) ? (
            <Skeleton height="3rem" />
          ) : highlights.length ? (
            <ul className="companies-list">
              {highlights.map((h) => (
                <li key={h.key} className="ts-body-sm">
                  {h.key === "medianWork" ? t("company.vendor.medianWork", { pct: pct1(h.pct) }) : t(`company.vendor.${h.key}`, { pct: pct1(h.pct), period: h.period })}
                </li>
              ))}
            </ul>
          ) : (
            <p className="ts-body-sm ts-muted">{t("company.vendor.noUsage")}</p>
          )}
          {highlights.length > 0 && <Link className="ts-body-sm" to="/labs/usage">{t("company.vendor.usageLink")}</Link>}
        </div>
        <div className="panel panel-pad explore-stack-sm">
          {stats.isError ? (
            <InlineError onRetry={() => void stats.refetch()} />
          ) : cases == null ? (
            <Skeleton height="1.5rem" />
          ) : (
            <h3 className="ts-subheading">{t("company.vendor.cases", { n: num(cases) })}</h3>
          )}
          <p className="ts-caption"><span className="labs-self">{t("labs.selfReported")}</span></p>
          <Link className="ts-body-sm" to={`/labs/disclosures?vendor=${vendor}#cases`}>{t("company.vendor.casesLink")}</Link>
        </div>
        <div className="panel panel-pad explore-stack-sm">
          <h3 className="ts-subheading">{t("company.vendor.latestCard")}</h3>
          {card ? (
            <>
              <ExternalLink href={card.url}>{card.model}</ExternalLink>
              <p className="ts-caption ts-muted">{t(`disc.cardType.${card.card_type}`)} · {date(card.published_date)}</p>
              {card.levels.length > 0 && <p className="ts-caption">{t("disc.cards.levels")}: {card.levels.join(", ")}</p>}
            </>
          ) : (
            <p className="ts-body-sm ts-muted">{cards.isPending ? "" : t("company.vendor.noCard")}</p>
          )}
        </div>
      </div>
      <SourceNote ids={vendorSourceIds(vendor, highlights.length > 0, !!card, (cases ?? 0) > 0)} />
      <p className="ts-caption labs-note">{vendorName(vendor)} · {t("disc.caveat")}</p>
    </section>
  );
}
