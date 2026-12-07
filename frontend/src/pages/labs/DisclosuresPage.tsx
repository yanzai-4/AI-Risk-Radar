// AI labs: what the vendors disclosed (/labs/disclosures). Timeline, vendor x category heatmap and disclosure lags
// from the API; safety documents from the static catalog; a case table whose filters live in the URL.
// Every case is labeled self-reported and never feeds the risk score.
import { FilterX, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useLocation, useSearchParams } from "react-router";
import { useAllDisclosures, useDisclosurePages, useDisclosureStats, useLabsFile } from "../../api/queries";
import type { DisclosureRef } from "../../api/schemas";
import { Button, Chip, DataTable, EmptyState, ExternalLink, Page, Segmented, Skeleton, type Column } from "../../components";
import { heatCells, domainKeys, latestCards, medianLag, mergeAttribution, parseDisclosureFilters, timelinePoints, toDisclosureQuery, topCategoryKeys, writeDisclosureFilters, KINDS, type DisclosureFilters } from "../../features/disclosures/data";
import { heatOption, keyLabel, lagOption, timelineOption } from "../../features/disclosures/options";
import { InlineError, LoadMore } from "../../features/explore/Bits";
import { useDebouncedCallback, useErrorToast } from "../../features/explore/hooks";
import { LabsTabs } from "../../features/labs/LabsTabs";
import { AttributionNote, SourceNote } from "../../features/labs/SourceNote";
import { isNarrow } from "../../features/labs/chart";
import { isVendor, vendorName, vendorVar, VENDORS, type Vendor } from "../../features/labs/vendors";
import { ChartCard } from "../../features/trends/ChartCard";
import { t } from "../../i18n";
import { date, num } from "../../lib/risk";
import "../../features/labs/labs.css";
import "./disclosures.css";

const PAGE = 25;
const CARDS = 12;

/** Vendor name with its color dot (unknown vendors render as plain text). */
function VendorTag({ vendor }: { vendor: string }) {
  if (!isVendor(vendor)) return <span>{vendor}</span>;
  return (
    <span className="labs-vendor">
      <span className="labs-dot" style={{ ["--dot" as string]: vendorVar(vendor) }} aria-hidden="true" />
      {vendorName(vendor)}
    </span>
  );
}

/** Disclosures page. */
export default function DisclosuresPage() {
  const narrow = useMemo(() => isNarrow(), []);
  const { hash } = useLocation();
  const all = useAllDisclosures();
  const stats = useDisclosureStats();
  const cards = useLabsFile("safety-cards");

  // Filters <-> URL
  const [params, setParams] = useSearchParams();
  const f = parseDisclosureFilters(params);
  const setF = (patch: Partial<DisclosureFilters>) => setParams(writeDisclosureFilters({ ...f, ...patch }), { replace: true });
  const [text, setText] = useState(f.query);
  const pushQuery = useDebouncedCallback((q: string) => setParams((p) => writeDisclosureFilters({ ...parseDisclosureFilters(p), query: q.trim().slice(0, 200) }), { replace: true }), 300);
  const toggleVendor = (v: Vendor) => setF({ vendors: f.vendors.includes(v) ? f.vendors.filter((x) => x !== v) : VENDORS.filter((x) => x === v || f.vendors.includes(x)) });
  const active = f.vendors.length > 0 || !!f.kind || !!f.domain || !!f.query;
  const clear = () => {
    setText("");
    // Supersede a pending debounced keyword so it cannot restore the old query after the clear.
    pushQuery("");
    setParams(new URLSearchParams(), { replace: true });
  };
  const pages = useDisclosurePages(toDisclosureQuery(f, PAGE));
  const items = pages.data?.pages.flatMap((p) => p.items) ?? [];
  const first = pages.data?.pages[0];
  useErrorToast(all.error, () => void all.refetch());
  useErrorToast(stats.error, () => void stats.refetch());
  useErrorToast(cards.error, () => void cards.refetch());
  useErrorToast(pages.error, () => void (items.length ? pages.fetchNextPage() : pages.refetch()));

  useEffect(() => {
    if (hash === "#cases") document.getElementById("cases")?.scrollIntoView({ block: "start" });
  }, [hash]);

  // Charts
  const points = useMemo(() => timelinePoints(all.data?.items ?? []), [all.data]);
  const [heatMode, setHeatMode] = useState<"domain" | "category">("domain");
  const heat = useMemo(() => {
    if (!stats.data) return null;
    const keys = heatMode === "domain" ? domainKeys() : topCategoryKeys(stats.data.by_category, 12);
    return heatCells(heatMode === "domain" ? stats.data.by_domain : stats.data.by_category, keys);
  }, [stats.data, heatMode]);
  const median = stats.data ? medianLag(stats.data.lags) : null;
  const catalog = useMemo(() => latestCards(cards.data?.data.cards ?? []), [cards.data]);
  const [cardVendor, setCardVendor] = useState<Vendor | null>(null);
  const [allCards, setAllCards] = useState(false);
  const cardPool = useMemo(
    () => (cardVendor ? catalog.filter((c) => c.vendor === cardVendor) : [...catalog].sort((a, b) => b.published_date.localeCompare(a.published_date))),
    [catalog, cardVendor],
  );
  const shownCards = allCards ? cardPool : cardPool.slice(0, CARDS);

  const columns: Column<DisclosureRef>[] = [
    { id: "date", header: t("disc.col.date"), cell: (r) => <span className="tabular disc-nowrap">{date(r.published_date)}</span>, sortValue: (r) => r.published_date, width: "8.5em" },
    { id: "vendor", header: t("disc.col.vendor"), cell: (r) => <VendorTag vendor={r.vendor} />, sortValue: (r) => r.vendor, width: "8em" },
    {
      id: "title",
      header: t("disc.col.title"),
      cell: (r) => (
        <div className="disc-case">
          <span className="ts-body-sm">{r.title}</span>
          <span className="ts-caption ts-muted">{r.summary}</span>
        </div>
      ),
    },
    {
      id: "kind",
      header: t("disc.col.kind"),
      cell: (r) => (
        <span className="disc-case">
          <span>{t(`disc.kind.${r.kind}`)}</span>
          <span className="ts-caption ts-muted">
            {t(`disc.role.${r.ai_role}`)}
            {r.setting ? ` · ${t(`disc.setting.${r.setting}`)}` : ""}
          </span>
        </span>
      ),
      sortValue: (r) => r.kind,
      width: "10em",
    },
    { id: "risk", header: t("disc.col.risk"), cell: (r) => keyLabel(r.mit_risk_domain), sortValue: (r) => r.mit_risk_domain, width: "11em" },
    {
      id: "report",
      header: t("disc.col.report"),
      cell: (r) => (
        <span className="disc-case">
          <ExternalLink href={r.case_url ?? r.report_url}>{r.report_title}</ExternalLink>
          <span className="ts-caption ts-muted">{r.page_ref}</span>
        </span>
      ),
      width: "14em",
    },
  ];

  const attribution = useMemo(() => mergeAttribution([...(pages.data?.pages ?? []), ...(all.data ? [all.data] : [])]), [pages.data, all.data]);

  return (
    <Page title={t("labs.title")} lead={t("disc.lead")}>
      <LabsTabs />
      <p className="ts-body-sm disc-caveat"><span className="labs-self">{t("labs.selfReported")}</span> {t("disc.caveat")}</p>
      <div className="labs-stack">
        <section id="timeline" className="labs-section" aria-label={t("disc.timeline.title")}>
          <ChartCard
            wide
            variant="instrument"
            title={t("disc.timeline.title")}
            option={points.length ? timelineOption(points, narrow) : null}
            label={t("disc.timeline.title")}
            summary={points.length ? t("disc.timeline.summary", { n: num(points.length), from: date(points[0].date), to: date(points[points.length - 1].date) }) : undefined}
            height={narrow ? 300 : 280}
            loading={all.isPending}
            error={all.isError}
            onRetry={() => void all.refetch()}
            empty={!all.isPending && !points.length}
            columns={[
              { id: "d", header: t("disc.col.date"), cell: (r) => r.date },
              { id: "v", header: t("disc.col.vendor"), cell: (r) => vendorName(r.vendor) },
              { id: "k", header: t("disc.col.kind"), cell: (r) => t(`disc.kind.${r.kind}`) },
              { id: "t", header: t("disc.col.title"), cell: (r) => r.title },
            ]}
            rows={points}
            rowKey={(r) => r.id}
            footer={
              <>
                <p className="ts-caption disc-legend">
                  {KINDS.map((kind) => <span key={kind} className={`disc-shape disc-shape-${kind}`}>{t(`disc.kind.${kind}`)}</span>)}
                </p>
                <p className="ts-caption labs-note">{t("disc.timeline.caveat")}</p>
                <AttributionNote lines={all.data?.attribution ?? []} />
              </>
            }
          />
        </section>

        <div className="labs-grid">
          <section id="heat" className="labs-section" aria-label={t("disc.heat.title")}>
            <ChartCard
              title={t("disc.heat.title")}
              actions={
                <Segmented<"domain" | "category">
                  label={t("disc.heat.mode")}
                  value={heatMode}
                  onChange={setHeatMode}
                  options={[{ value: "domain", label: t("disc.heat.domain") }, { value: "category", label: t("disc.heat.category") }]}
                />
              }
              option={heat?.cells.length ? heatOption(heat, heat.keys.map(keyLabel), narrow) : null}
              label={t("disc.heat.title")}
              height={narrow ? 360 : 320}
              loading={stats.isPending}
              error={stats.isError}
              onRetry={() => void stats.refetch()}
              empty={!stats.isPending && !heat?.cells.length}
              columns={[
                { id: "v", header: t("disc.col.vendor"), cell: (r) => vendorName(heat?.vendors[r[1]] ?? "openai") },
                { id: "k", header: t("disc.col.risk"), cell: (r) => keyLabel(heat?.keys[r[0]] ?? "") },
                { id: "n", header: t("disc.col.count"), numeric: true, cell: (r) => num(r[2]) },
              ]}
              rows={heat?.cells ?? []}
              rowKey={(r) => `${r[0]}-${r[1]}`}
              footer={
                <>
                  <p className="ts-caption labs-note">{t("disc.heat.caveat")}</p>
                  <AttributionNote lines={stats.data?.attribution ?? []} />
                </>
              }
            />
          </section>
          <section id="lag" className="labs-section" aria-label={t("disc.lag.title")}>
            <ChartCard
              title={t("disc.lag.title")}
              option={stats.data?.lags.length ? lagOption(stats.data.lags, median, narrow) : null}
              label={t("disc.lag.title")}
              summary={median != null && stats.data ? t("disc.lag.summary", { days: Math.round(median), n: num(stats.data.lags.length) }) : undefined}
              height={320}
              loading={stats.isPending}
              error={stats.isError}
              onRetry={() => void stats.refetch()}
              empty={!stats.isPending && !stats.data?.lags.length}
              columns={[
                { id: "v", header: t("disc.col.vendor"), cell: (r) => <VendorTag vendor={r.vendor} /> },
                { id: "t", header: t("disc.col.title"), cell: (r) => r.title },
                { id: "d", header: t("disc.lag.axis"), numeric: true, cell: (r) => num(r.lag_days), sortValue: (r) => r.lag_days },
              ]}
              rows={stats.data?.lags ?? []}
              rowKey={(r) => r.disclosure_id}
              footer={
                <>
                  <p className="ts-caption labs-note">{t("disc.lag.caveat")}</p>
                  <AttributionNote lines={stats.data?.attribution ?? []} />
                </>
              }
            />
          </section>
        </div>

        <section id="cards" className="labs-section" aria-labelledby="cards-h">
          <header>
            <h2 id="cards-h" className="ts-heading">{t("disc.cards.title")}</h2>
            <p className="ts-body-sm ts-muted">{t("disc.cards.body")}</p>
          </header>
          {cards.isError ? (
            <InlineError onRetry={() => void cards.refetch()} />
          ) : cards.isPending ? (
            <Skeleton height="10rem" />
          ) : catalog.length ? (
            <>
              <div className="disc-chips" role="group" aria-label={t("disc.cards.vendor")}>
                <Chip label={t("disc.cards.allVendors")} selected={cardVendor === null} onClick={() => setCardVendor(null)} />
                {VENDORS.map((v) => (
                  <Chip key={v} label={vendorName(v)} selected={cardVendor === v} onClick={() => setCardVendor(v)} />
                ))}
              </div>
              <p className="ts-caption ts-muted" aria-live="polite">{t("disc.cards.count", { shown: num(shownCards.length), n: num(cardPool.length) })}</p>
            <ul className="disc-cards">
              {shownCards.map((c) => (
                <li key={`${c.vendor}-${c.model}-${c.published_date}-${c.card_type}`} className="panel panel-pad">
                  <div className="disc-card-head">
                    <VendorTag vendor={c.vendor} />
                    <span className="ts-caption tabular">{date(c.published_date)}</span>
                  </div>
                  <ExternalLink href={c.url}>{c.model}</ExternalLink>
                  <span className="ts-caption ts-muted">{t(`disc.cardType.${c.card_type}`)}{c.framework ? ` · ${t("disc.cards.framework")}: ${c.framework}` : ""}</span>
                  {c.levels.length > 0 && (
                    <p className="ts-caption">
                      {t("disc.cards.levels")}: {c.levels.join(", ")}
                    </p>
                  )}
                  {c.notes && <p className="ts-caption ts-muted">{c.notes}</p>}
                </li>
              ))}
            </ul>
              {cardPool.length > CARDS && (
                <Button variant="quiet" aria-expanded={allCards} onClick={() => setAllCards((x) => !x)}>
                  {allCards ? t("disc.cards.showLess", { n: CARDS }) : t("disc.cards.showAll", { n: num(cardPool.length) })}
                </Button>
              )}
            </>
          ) : (
            <EmptyState title={t("disc.cards.empty")} />
          )}
          <SourceNote ids={cards.data?.source_ids ?? []} />
        </section>

        <section id="cases" className="labs-section" aria-labelledby="cases-h">
          <header>
            <h2 id="cases-h" className="ts-heading">{t("disc.table.title")}</h2>
          </header>
          <div className="disc-filters panel panel-pad" role="search" aria-label={t("disc.filter.title")}>
            <div className="disc-field">
              <span className="ts-label">{t("disc.filter.vendor")}</span>
              <div className="disc-chips" role="group" aria-label={t("disc.filter.vendor")}>
                {VENDORS.map((v) => (
                  <Chip key={v} label={vendorName(v)} selected={f.vendors.includes(v)} onClick={() => toggleVendor(v)} />
                ))}
              </div>
            </div>
            <label className="disc-field">
              <span className="ts-label">{t("disc.filter.kind")}</span>
              <select className="input" value={f.kind ?? ""} onChange={(e) => setF({ kind: (e.target.value || null) as DisclosureFilters["kind"] })}>
                <option value="">{t("disc.filter.anyKind")}</option>
                {KINDS.map((k) => <option key={k} value={k}>{t(`disc.kind.${k}`)}</option>)}
              </select>
            </label>
            <label className="disc-field">
              <span className="ts-label">{t("disc.filter.risk")}</span>
              <select className="input" value={f.domain} onChange={(e) => setF({ domain: Number(e.target.value) })}>
                <option value={0}>{t("disc.filter.anyRisk")}</option>
                {[1, 2, 3, 4, 5, 6, 7].map((d) => <option key={d} value={d}>{t(`domain.${d}.short`)}</option>)}
              </select>
            </label>
            <label className="disc-field disc-field-grow">
              <span className="ts-label">{t("disc.filter.keyword")}</span>
              <span className="search">
                <Search className="ic" aria-hidden="true" />
                <input className="input" type="search" value={text} maxLength={200} placeholder={t("disc.filter.keywordPh")} onChange={(e) => { setText(e.target.value); pushQuery(e.target.value); }} />
              </span>
            </label>
            {active && <Button variant="quiet" icon={FilterX} onClick={clear}>{t("disc.filter.clear")}</Button>}
          </div>
          {pages.isError && !items.length ? (
            <InlineError onRetry={() => void pages.refetch()} />
          ) : (
            <div className="labs-scroll" style={{ opacity: pages.isPlaceholderData ? 0.6 : 1 }}>
              <DataTable
                columns={columns}
                rows={pages.isPending ? undefined : items}
                loading={pages.isPending}
                rowKey={(r) => r.disclosure_id}
                caption={t("disc.table.caption")}
                empty={<EmptyState icon={Search} title={t("disc.empty")} body={t("disc.emptyBody")} action={active ? <Button icon={FilterX} onClick={clear}>{t("disc.filter.clear")}</Button> : undefined} />}
              />
              {items.length > 0 && (
                <LoadMore shown={items.length} total={first?.total} hasMore={!!pages.hasNextPage} loading={pages.isFetchingNextPage} onMore={() => void pages.fetchNextPage()} />
              )}
              {pages.isError && items.length > 0 && <InlineError onRetry={() => void pages.fetchNextPage()} />}
            </div>
          )}
          <AttributionNote lines={attribution} />
        </section>
      </div>
    </Page>
  );
}
