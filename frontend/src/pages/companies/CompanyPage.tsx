// Company profile (/companies/:slug): header with role counts, star map of its incidents, timeline, risk mix, recent list.
import { ArrowLeft, Factory, MessageCircle, ShieldAlert, Store, Users } from "lucide-react";
import { useMemo } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { FILTER_NAV } from "../../app/params";
import { ApiError } from "../../api/client";
import { useOrganization, useOrgTimeline } from "../../api/queries";
import { Button, Chart, EmptyState, Kpi, Page, Segmented, Skeleton, type ChartInput } from "../../components";
import { alpha, barFill, glow, stagger } from "../../lib/viz/theme";
import { RankRows } from "../../lib/viz/Rank";
import { useChat } from "../../app/chat";
import { CompanyMap } from "../../features/explore/CompanyMap";
import { InlineError, NotFoundState, RiskBadge } from "../../features/explore/Bits";
import { useErrorToast } from "../../features/explore/hooks";
import { shapeTimeline, type Role, type Timeline } from "../../features/explore/model";
import { RatingsBlock, VendorBlock } from "../../features/disclosures/CompanyBlocks";
import { isVendor } from "../../features/labs/vendors";
import { t } from "../../i18n";
import { date, num, pct } from "../../lib/risk";
import "./companies.css";

type RoleFilter = Role | "all";
const DOMAIN_ORDER = [1, 2, 3, 4, 5, 6, 7, 0] as const;
const domainName = (d: number) => (d ? t(`domain.${d}.short`) : t("companies.unlabeled"));

/** Incidents per year, one luminous stack segment per risk type (built from the panel's viz tokens). */
function timelineOption(tl: Timeline): ChartInput {
  return (k) => ({
    grid: { left: 4, right: 8, top: 16, bottom: 4, containLabel: true },
    tooltip: { trigger: "axis", confine: true, axisPointer: { type: "shadow", shadowStyle: { color: alpha(k.text, 0.06) } } },
    xAxis: { type: "category", data: tl.years.map(String) },
    yAxis: { type: "value", minInterval: 1, splitNumber: 3 },
    series: DOMAIN_ORDER.filter((d) => tl.totals[d] > 0).map((d) => ({
      name: domainName(d),
      type: "bar",
      stack: "all",
      barMaxWidth: 28,
      itemStyle: { color: barFill(k, k.series[d]) },
      emphasis: { focus: "series", itemStyle: glow(k, k.series[d]) },
      blur: { itemStyle: { opacity: 0.15 } },
      data: tl.counts[d],
      ...stagger(30, 700),
    })),
  });
}

/** Company profile page. */
export default function CompanyPage() {
  const slug = useParams().slug ?? "";
  const org = useOrganization(slug);
  const tl = useOrgTimeline(slug);
  const chat = useChat();
  const [params, setParams] = useSearchParams();
  const rawRole = params.get("role");
  const role: RoleFilter = rawRole === "developer" || rawRole === "deployer" || rawRole === "harmed" ? rawRole : "all";
  const setRole = (r: RoleFilter) => setParams(r === "all" ? {} : { role: r }, FILTER_NAV);
  const notFound = org.error instanceof ApiError && org.error.status === 404;
  useErrorToast(notFound ? null : org.error, () => void org.refetch());
  useErrorToast(tl.error, () => void tl.refetch());
  const shaped = useMemo(() => shapeTimeline(tl.data, role), [tl.data, role]);
  const option = useMemo(() => (shaped.years.length ? timelineOption(shaped) : null), [shaped]);

  if (notFound) {
    return (
      <Page title={t("companies.notFound")}>
        <NotFoundState title={t("companies.notFound")} body={t("companies.notFoundBody")} to="/companies" toLabel={t("companies.back")} />
      </Page>
    );
  }
  const name = org.data?.organization.display_name ?? "";
  const roles = org.data?.incidents_by_role ?? {};
  const mixTotal = shaped.incidents || 1;
  const mix = DOMAIN_ORDER.filter((d) => shaped.totals[d] > 0).sort((a, b) => shaped.totals[b] - shaped.totals[a]);
  const summary = mix.length
    ? t("companies.timeline.summary", { n: num(shaped.incidents), from: shaped.years[0] ?? "", to: shaped.years.at(-1) ?? "", top: domainName(mix[0]) })
    : t("common.noData");

  return (
    <Page
      title={org.data ? name : t("page.company")}
      lead={
        <Link to="/companies" className="explore-row ts-body-sm">
          <ArrowLeft className="ic" aria-hidden="true" />
          {t("companies.back")}
        </Link>
      }
      actions={
        org.data && (
          <Button variant="primary" icon={MessageCircle} onClick={() => chat.open({ prompt: t("companies.askPrompt", { name }) })}>
            {t("companies.ask")}
          </Button>
        )
      }
    >
      {org.isError ? (
        <InlineError onRetry={() => void org.refetch()} />
      ) : (
        <div className="companies-head">
          <Kpi label={t("companies.kpi.incidents")} value={org.data?.incident_count} />
          <div className="companies-chips" aria-label={t("companies.roles")}>
            {org.isPending ? (
              <Skeleton width="16rem" height="1.8rem" />
            ) : (
              <>
                <span className="chip" title={t("companies.role.developerTip")}><Factory className="ic" aria-hidden="true" />{t("companies.roleN.developer", { n: num(roles.developer ?? 0) })}</span>
                <span className="chip" title={t("companies.role.deployerTip")}><Store className="ic" aria-hidden="true" />{t("companies.roleN.deployer", { n: num(roles.deployer ?? 0) })}</span>
                <span className="chip" title={t("companies.role.harmedTip")}><Users className="ic" aria-hidden="true" />{t("companies.roleN.harmed", { n: num(roles.harmed ?? 0) })}</span>
              </>
            )}
          </div>
        </div>
      )}

      <div className="companies-stage">
        {tl.isError ? <InlineError onRetry={() => void tl.refetch()} /> : <CompanyMap ids={shaped.ids} name={name} />}
      </div>

      <section className="companies-section" aria-labelledby="companies-tl-h">
        <div className="companies-sechead">
          <h2 id="companies-tl-h" className="ts-heading">{t("companies.timeline.title")}</h2>
          <Segmented<RoleFilter>
            label={t("companies.timeline.role")}
            value={role}
            onChange={setRole}
            options={[
              { value: "all", label: t("companies.role.all") },
              { value: "developer", label: t("companies.role.developer"), icon: Factory },
              { value: "deployer", label: t("companies.role.deployer"), icon: Store },
              { value: "harmed", label: t("companies.role.harmed"), icon: Users },
            ]}
          />
        </div>
        <div className="companies-two">
          <div className="panel panel-pad explore-stack-sm viz-instrument viz-panel">
            <Chart
              option={option}
              label={summary}
              loading={tl.isPending}
              error={tl.isError}
              onRetry={() => void tl.refetch()}
              empty={!tl.isPending && !option}
              emptyAction={<Button size="sm" onClick={() => setRole("all")}>{t("companies.role.showAll")}</Button>}
            />
            <p className="ts-caption ts-muted">{summary}</p>
          </div>
          <div className="panel panel-pad explore-stack-sm">
            <h3 className="ts-subheading">{t("companies.mix.title")}</h3>
            {tl.isPending ? (
              <Skeleton height="10rem" />
            ) : mix.length ? (
              <RankRows
                label={t("companies.mix.title")}
                items={mix.map((d) => ({ key: d, d, color: d ? undefined : "var(--c-unlabeled)", label: domainName(d), value: shaped.totals[d], aside: `${pct(shaped.totals[d] / mixTotal)}%` }))}
              />
            ) : (
              <EmptyState icon={ShieldAlert} title={t("common.noData")} action={<Button size="sm" onClick={() => setRole("all")}>{t("companies.role.showAll")}</Button>} />
            )}
          </div>
        </div>
      </section>

      <RatingsBlock slug={slug} enabled={!!org.data} />
      {isVendor(slug) && org.data && <VendorBlock vendor={slug} />}

      <section className="companies-section" aria-labelledby="companies-recent-h">
        <h2 id="companies-recent-h" className="ts-heading">{t("companies.recent")}</h2>
        {org.isPending ? (
          <Skeleton height="12rem" />
        ) : org.data?.recent_incidents.length ? (
          <ul className="companies-recent panel panel-pad">
            {org.data.recent_incidents.map((i) => (
              <li key={i.incident_id}>
                <Link to={`/library/incidents/${i.incident_id}`}>
                  <span className="cite">#{i.incident_id}</span>
                  <span className="ts-body-sm">{i.title}</span>
                  <span className="explore-row">
                    <span className="ts-caption tabular">{date(i.incident_date)}</span>
                    <RiskBadge risk={i.risk} compact />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState
            title={t("companies.recentNone")}
            action={<Link className="btn btn-secondary btn-sm mo-press" to="/library/incidents"><span className="btn-label">{t("companies.browseAll")}</span></Link>}
          />
        )}
        {org.data && (
          <Link className="ts-body-sm" to={`/library/incidents?company=${encodeURIComponent(slug)}`}>
            {t("companies.seeAll", { n: num(org.data.incident_count) })}
          </Link>
        )}
      </section>
    </Page>
  );
}
