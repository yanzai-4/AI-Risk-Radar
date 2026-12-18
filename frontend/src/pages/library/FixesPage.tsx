// Fixes library (/library/fixes): mitigation cards with risk/actor/keyword filters, keyset load more, CC BY attribution.
import { ChevronDown, ChevronUp, FilterX, Search, Wrench } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { FILTER_NAV } from "../../app/params";
import type { MitigationFilters } from "../../api/queries";
import { useMitigations } from "../../api/queries";
import type { MitigationPage } from "../../api/schemas";
import { Button, EmptyState, ExternalLink, Page, Segmented, Skeleton } from "../../components";
import { InlineError, LoadMore } from "../../features/explore/Bits";
import { LibraryTabs } from "../../features/explore/LibraryTabs";
import { useDebouncedCallback, useErrorToast, useKeyset } from "../../features/explore/hooks";
import { ACTORS, cleanQuery, DOMAIN_LABELS, parseDomain } from "../../features/explore/model";
import { t } from "../../i18n";
import { domainIndex } from "../../lib/risk";
import "./library.css";

type Mitigation = MitigationPage["items"][number];
type ActorFilter = "all" | (typeof ACTORS)[number];
const PAGE = 24;

/** One mitigation card: name, risk, short definition with expand, actor, lifecycle, source. */
function FixCard({ m, i }: { m: Mitigation; i: number }) {
  const [open, setOpen] = useState(false);
  const d = domainIndex(m.risk_domain);
  const long = m.definition.length > 220;
  return (
    <article className="library-fix panel panel-pad mo-rise-in" style={{ ["--i" as string]: i % 12, ["--d" as string]: d ? `var(--c-series-${d})` : "var(--c-border)" }}>
      <h3 className="ts-subheading">{m.name}</h3>
      <div className="explore-row">
        {d > 0 && (
          <span className="explore-risk">
            <span className="explore-dot" aria-hidden="true" />
            <span className="ts-caption">{t(`domain.${d}.short`)}</span>
          </span>
        )}
        {m.actor && <span className="chip library-tag">{t("library.fix.actor", { actor: m.actor })}</span>}
        {m.lifecycle_stage && <span className="chip library-tag">{m.lifecycle_stage}</span>}
      </div>
      <p className={`ts-body-sm${open || !long ? "" : " library-fix-clamp"}`}>{m.definition}</p>
      <div className="explore-row library-fix-foot">
        {long && (
          <Button variant="quiet" size="sm" icon={open ? ChevronUp : ChevronDown} aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? t("common.less") : t("library.fix.more")}
          </Button>
        )}
        {m.source_url && (
          <span className="ts-caption library-src" title={m.source_reference ?? undefined}>
            <ExternalLink href={m.source_url}>{t("library.fix.source")}</ExternalLink>
          </span>
        )}
      </div>
    </article>
  );
}

/** Fixes library page. */
export default function FixesPage() {
  const [params, setParams] = useSearchParams();
  const query = cleanQuery(params.get("query"));
  const domain = parseDomain(params.get("domain"));
  const actorRaw = params.get("actor");
  const actor: ActorFilter = ACTORS.find((a) => a === actorRaw) ?? "all";
  const [text, setText] = useState(query);

  /** Set or clear one URL filter. */
  const setParam = (key: string, value: string | number) => {
    setParams(
      (p) => {
        const next = new URLSearchParams(p);
        if (!value || value === "all") next.delete(key);
        else next.set(key, String(value));
        return next;
      },
      FILTER_NAV,
    );
  };
  const pushQuery = useDebouncedCallback((v: string) => setParam("query", cleanQuery(v)), 300);

  const filters: MitigationFilters = useMemo(
    () => ({ query: query || undefined, risk_domain: domain ? DOMAIN_LABELS[domain] : undefined, actor: actor === "all" ? undefined : actor, limit: PAGE }),
    [query, domain, actor],
  );
  const keyset = useKeyset<Mitigation>(JSON.stringify(filters));
  const q = useMitigations({ ...filters, cursor: keyset.cursor });
  useErrorToast(q.error, () => void q.refetch());
  useEffect(() => keyset.accept(q.data, q.isPlaceholderData), [q.data, q.isPlaceholderData, keyset]);
  const active = !!(query || domain || actor !== "all");
  const clearAll = () => {
    setText("");
    pushQuery("");
    setParams(new URLSearchParams(), FILTER_NAV);
  };
  const firstLoad = !keyset.ready && keyset.cursor == null;

  return (
    <Page title={t("library.title")} lead={t("library.fix.lead")}>
      <LibraryTabs />
      <div className="library-filters panel panel-pad" role="search" aria-label={t("library.filter.title")}>
        <label className="library-field library-field-grow">
          <span className="ts-label">{t("library.filter.keyword")}</span>
          <span className="search library-searchbox">
            <Search className="ic" aria-hidden="true" />
            <input className="input" type="search" name="query" autoComplete="off" value={text} maxLength={200} placeholder={t("library.fix.keywordPh")} onChange={(e) => { setText(e.target.value); pushQuery(e.target.value); }} />
          </span>
        </label>
        <label className="library-field">
          <span className="ts-label">{t("library.filter.risk")}</span>
          <select className="input" value={domain} onChange={(e) => setParam("domain", Number(e.target.value))}>
            <option value={0}>{t("library.filter.anyRisk")}</option>
            {[1, 2, 3, 4, 5, 6, 7].map((d) => <option key={d} value={d}>{t(`domain.${d}.short`)}</option>)}
          </select>
        </label>
        <div className="library-field">
          <span className="ts-label" id="library-actor">{t("library.fix.actorLabel")}</span>
          <Segmented<ActorFilter>
            label={t("library.fix.actorLabel")}
            value={actor}
            onChange={(a) => setParam("actor", a)}
            options={[
              { value: "all", label: t("library.fix.anyActor") },
              { value: "Developer", label: t("library.fix.developer") },
              { value: "Deployer", label: t("library.fix.deployer") },
            ]}
          />
        </div>
        {active && <Button variant="quiet" icon={FilterX} onClick={clearAll}>{t("library.filter.clear")}</Button>}
      </div>

      {q.isError && !keyset.items.length ? (
        <InlineError onRetry={() => void q.refetch()} />
      ) : firstLoad ? (
        <div className="library-fixes" aria-busy="true">
          {Array.from({ length: 6 }, (_, k) => <Skeleton key={k} height="11rem" />)}
        </div>
      ) : keyset.items.length === 0 ? (
        <EmptyState icon={Wrench} title={t("library.fix.empty")} body={t("library.emptyBody")} action={<Button icon={FilterX} onClick={clearAll}>{t("library.filter.clear")}</Button>} />
      ) : (
        <>
          <div className="library-fixes" style={{ opacity: q.isPlaceholderData && keyset.cursor == null ? 0.6 : 1 }}>
            {keyset.items.map((m, k) => <FixCard key={m.mitigation_id} m={m} i={k} />)}
          </div>
          <LoadMore
            shown={keyset.items.length}
            hasMore={q.data?.next_cursor != null}
            loading={keyset.cursor != null && !keyset.ready}
            onMore={() => keyset.more(q.data?.next_cursor)}
          />
        </>
      )}
      {q.data?.attribution && <p className="ts-caption ts-muted library-attrib">{q.data.attribution}</p>}
    </Page>
  );
}
