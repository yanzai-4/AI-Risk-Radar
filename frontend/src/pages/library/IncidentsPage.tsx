// Incident library (/library/incidents): URL-synced filters, keyset results table with total, preview drawer.
import { FilterX, Search, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import type { IncidentFilters } from "../../api/queries";
import { useIncidents, useOrganizations } from "../../api/queries";
import type { IncidentSummary } from "../../api/schemas";
import { Button, DataTable, EmptyState, IconButton, Page, type Column } from "../../components";
import { isSlug, parsePositiveInt } from "../../app/params";
import { InlineError, LoadMore, OrgChips, RiskBadge } from "../../features/explore/Bits";
import { IncidentDrawer } from "../../features/explore/IncidentDrawer";
import { LibraryTabs } from "../../features/explore/LibraryTabs";
import { useDebounced, useDebouncedCallback, useErrorToast, useKeyset } from "../../features/explore/hooks";
import { cleanQuery, DOMAIN_LABELS, FIRST_YEAR, parseDomain, parseYear, slugName } from "../../features/explore/model";
import { t } from "../../i18n";
import { date } from "../../lib/risk";
import "./library.css";

const PAGE = 40;
const MAX_YEAR = new Date().getUTCFullYear();
const YEARS = Array.from({ length: MAX_YEAR - FIRST_YEAR + 1 }, (_, k) => MAX_YEAR - k);

/** Company filter: free text with organization suggestions; picking one sets the slug. */
function CompanyField({ slug, onPick }: { slug: string; onPick: (slug: string) => void }) {
  const [text, setText] = useState("");
  const prefix = useDebounced(text.trim(), 250);
  const q = useOrganizations(prefix, 8, prefix.length > 0);
  if (slug) {
    return (
      <span className="chip library-chip">
        <span>{slugName(slug)}</span>
        <IconButton icon={X} size="sm" label={t("library.filter.clearCompany")} onClick={() => onPick("")} />
      </span>
    );
  }
  return (
    <label className="library-field">
      <span className="ts-label">{t("library.filter.company")}</span>
      <input
        className="input"
        list="library-orgs"
        name="company"
        autoComplete="off"
        value={text}
        maxLength={80}
        placeholder={t("library.filter.companyPh")}
        onChange={(e) => {
          const v = e.target.value;
          const hit = q.data?.items.find((o) => o.display_name === v);
          if (hit) {
            onPick(hit.slug);
            setText("");
          } else setText(v);
        }}
      />
      <datalist id="library-orgs">
        {q.data?.items.map((o) => <option key={o.slug} value={o.display_name} />)}
      </datalist>
    </label>
  );
}

/** Incident library page. */
export default function IncidentsPage() {
  const [params, setParams] = useSearchParams();
  const query = cleanQuery(params.get("query"));
  const domain = parseDomain(params.get("domain"));
  const from = parseYear(params.get("from"), MAX_YEAR);
  const to = parseYear(params.get("to"), MAX_YEAR);
  const company = isSlug(params.get("company") ?? undefined) ? (params.get("company") as string) : "";
  const [text, setText] = useState(query);
  const open = parsePositiveInt(params.get("open") ?? undefined);

  /** Set or clear one URL filter (replace: filters are not history steps). */
  const setParam = (key: string, value: string | number | undefined) => {
    setParams(
      (p) => {
        const next = new URLSearchParams(p);
        if (value === undefined || value === "" || value === 0) next.delete(key);
        else next.set(key, String(value));
        return next;
      },
      { replace: true },
    );
  };
  const setOpen = (id: number | null) => setParam("open", id ?? undefined);
  const pushQuery = useDebouncedCallback((v: string) => setParam("query", cleanQuery(v)), 300);
  const filters: IncidentFilters = useMemo(
    () => ({
      query: query || undefined,
      risk_domain: domain ? DOMAIN_LABELS[domain] : undefined,
      year_from: from,
      year_to: to,
      organization: company || undefined,
      limit: PAGE,
    }),
    [query, domain, from, to, company],
  );
  const keyset = useKeyset<IncidentSummary>(JSON.stringify(filters));
  const q = useIncidents({ ...filters, cursor: keyset.cursor });
  useErrorToast(q.error, () => void q.refetch());
  useEffect(() => keyset.accept(q.data, q.isPlaceholderData), [q.data, q.isPlaceholderData, keyset]);

  const active = !!(query || domain || from || to || company);
  const clearAll = () => {
    setText("");
    pushQuery("");
    setParams(new URLSearchParams(), { replace: true });
  };

  const columns: Column<IncidentSummary>[] = [
    { id: "id", header: t("library.col.id"), cell: (r) => <span className="library-id">#{r.incident_id}</span>, sortValue: (r) => r.incident_id, numeric: true, width: "5.5em" },
    {
      id: "title",
      header: t("library.col.title"),
      cell: (r) => (
        <button type="button" className="explore-linkbtn library-title" onClick={(e) => { e.stopPropagation(); setOpen(r.incident_id); }}>
          {r.title}
        </button>
      ),
      sortValue: (r) => r.title,
    },
    { id: "date", header: t("library.col.date"), cell: (r) => <span className="tabular library-nowrap">{date(r.incident_date)}</span>, sortValue: (r) => r.incident_date, width: "8.5em" },
    { id: "risk", header: t("library.col.risk"), cell: (r) => <RiskBadge risk={r.risk} compact />, sortValue: (r) => r.risk?.domain, width: "15em" },
    { id: "deployers", header: t("library.col.deployers"), cell: (r) => <OrgChips slugs={r.deployers} max={2} label={t("library.col.deployers")} />, width: "17em" },
  ];

  return (
    <Page title={t("library.title")} lead={t("library.lead")}>
      <LibraryTabs />
      <div className="library-filters panel panel-pad" role="search" aria-label={t("library.filter.title")}>
        <label className="library-field library-field-grow">
          <span className="ts-label">{t("library.filter.keyword")}</span>
          <span className="search library-searchbox">
            <Search className="ic" aria-hidden="true" />
            <input className="input" type="search" name="query" autoComplete="off" value={text} maxLength={200} placeholder={t("library.filter.keywordPh")} onChange={(e) => { setText(e.target.value); pushQuery(e.target.value); }} />
          </span>
        </label>
        <label className="library-field">
          <span className="ts-label">{t("library.filter.risk")}</span>
          <select className="input" value={domain} onChange={(e) => setParam("domain", Number(e.target.value))}>
            <option value={0}>{t("library.filter.anyRisk")}</option>
            {[1, 2, 3, 4, 5, 6, 7].map((d) => <option key={d} value={d}>{t(`domain.${d}.short`)}</option>)}
          </select>
        </label>
        <label className="library-field">
          <span className="ts-label">{t("library.filter.from")}</span>
          <select className="input" value={from ?? ""} onChange={(e) => setParam("from", e.target.value)}>
            <option value="">{t("library.filter.anyYear")}</option>
            {YEARS.filter((y) => !to || y <= to).map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
        </label>
        <label className="library-field">
          <span className="ts-label">{t("library.filter.to")}</span>
          <select className="input" value={to ?? ""} onChange={(e) => setParam("to", e.target.value)}>
            <option value="">{t("library.filter.anyYear")}</option>
            {YEARS.filter((y) => !from || y >= from).map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
        </label>
        <CompanyField slug={company} onPick={(s) => setParam("company", s)} />
        {active && <Button variant="quiet" icon={FilterX} onClick={clearAll}>{t("library.filter.clear")}</Button>}
      </div>

      {q.isError && !keyset.items.length ? (
        <InlineError onRetry={() => void q.refetch()} />
      ) : (
        <div style={{ opacity: q.isPlaceholderData && keyset.cursor == null ? 0.6 : 1, transition: "opacity var(--m-base) var(--e-ui)" }}>
          <DataTable
            columns={columns}
            rows={keyset.ready || keyset.cursor != null ? keyset.items : undefined}
            loading={!keyset.ready && keyset.cursor == null}
            rowKey={(r) => r.incident_id}
            caption={t("library.caption")}
            onRowClick={(r) => setOpen(r.incident_id)}
            empty={
              <EmptyState
                icon={Search}
                title={t("library.empty")}
                body={t("library.emptyBody")}
                action={<Button icon={FilterX} onClick={clearAll}>{t("library.filter.clear")}</Button>}
              />
            }
          />
          {keyset.items.length > 0 && (
            <LoadMore
              shown={keyset.items.length}
              total={q.data?.total}
              hasMore={q.data?.next_cursor != null}
              loading={keyset.cursor != null && !keyset.ready}
              onMore={() => keyset.more(q.data?.next_cursor)}
            />
          )}
        </div>
      )}
      <IncidentDrawer id={open} onChange={setOpen} />
    </Page>
  );
}
