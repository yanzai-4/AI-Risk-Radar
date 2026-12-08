// Sources (/sources): every cited data source from the static registry (works while the API is down). A dark lineage
// stage shows which areas of the site each source feeds; below it, filterable cards with license, purpose, citation
// and copy-BibTeX.
import { Copy, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { useLabsSources } from "../../api/queries";
import { notify } from "../../app/toast";
import { Button, Chip, DataTable, EmptyState, ExternalLink, Page, Skeleton, type Column } from "../../components";
import type { SourceEntry } from "../../data/labsSchemas";
import { copyText } from "../../features/assessment/logic";
import { InlineError } from "../../features/explore/Bits";
import { LabsStage, StagePanel, StageStats } from "../../features/labs/LabsStage";
import { LicenseBadge } from "../../features/labs/LicenseBadge";
import { AREAS, SOURCE_AREAS, filterSources, licenseKind, lineageLinks } from "../../features/labs/sourceAreas";
import { groupSources } from "../../features/labs/sources";
import { useEffectFx } from "../../fx";
import { t } from "../../i18n";
import { date, num } from "../../lib/risk";
import "./sources.css";

/** Copy `text` and confirm with a toast. */
async function copy(text: string) {
  const ok = await copyText(text);
  notify(ok ? "success" : "caution", ok ? t("sources.copied") : t("sources.copyFailed"));
}

/** Localised names of the areas a source feeds. */
const areaNames = (id: string) => (SOURCE_AREAS[id] ?? []).map((a) => t(`sources.area.${a}`)).join(", ");

/** One source card: name, provider, version, license, uses, citation and copy buttons. */
function SourceCard({ s, target, onHover }: { s: SourceEntry; target: boolean; onHover: (id: string | null) => void }) {
  return (
    <article id={s.id} className={`sources-item panel panel-pad${target ? " is-target" : ""}`} onPointerEnter={() => onHover(s.id)} onPointerLeave={() => onHover(null)}>
      <div className="sources-item-head">
        <h3 className="ts-subheading">{s.name}</h3>
        <LicenseBadge license={s.license} />
      </div>
      <p className="ts-caption ts-muted">
        {[t("sources.provider", { provider: s.provider }), t("sources.version", { version: s.version }), t("sources.retrieved", { date: date(s.retrieved) })].join(" · ")}
      </p>
      <dl className="sources-facts">
        <dt className="ts-label">{t("sources.license")}</dt>
        <dd className="ts-body-sm">{s.license_url ? <ExternalLink href={s.license_url}>{s.license}</ExternalLink> : s.license}</dd>
        <dt className="ts-label">{t("sources.usedFor")}</dt>
        <dd className="ts-body-sm">
          <ul className="sources-uses">{s.used_for.map((u) => <li key={u}>{u}</li>)}</ul>
        </dd>
        <dt className="ts-label">{t("sources.cite")}</dt>
        <dd className="ts-body-sm sources-cite">{s.citation}</dd>
        <dt className="ts-label">{t("sources.attribution")}</dt>
        <dd className="ts-body-sm">{s.attribution}</dd>
      </dl>
      <div className="sources-actions">
        <ExternalLink href={s.url}>{t("sources.open")}</ExternalLink>
        {s.bibtex ? (
          <Button size="sm" icon={Copy} onClick={() => void copy(s.bibtex ?? "")}>{t("sources.copyBibtex")}</Button>
        ) : (
          <Button size="sm" icon={Copy} onClick={() => void copy(s.citation)}>{t("sources.copyCitation")}</Button>
        )}
      </div>
    </article>
  );
}

/** Stage side panel: name, license badge + text and attribution of the source in focus. */
function SourcePanel({ s }: { s: SourceEntry | undefined }) {
  return (
    <StagePanel title={t("sources.stage.panel")}>
      <div className="sources-sp">
        {s ? (
          <>
            <p className="sources-sp-name">{s.name}</p>
            <p className="ts-caption sources-sp-muted">{t(`sources.cat.${s.category}`)} · {areaNames(s.id)}</p>
            <LicenseBadge license={s.license} />
            <p className="ts-caption sources-sp-muted">{s.license}</p>
            <p className="ts-body-sm">{s.attribution}</p>
          </>
        ) : (
          <p className="ts-body-sm sources-sp-muted">{t("sources.stage.pick")}</p>
        )}
      </div>
    </StagePanel>
  );
}

const TABLE_COLUMNS: Column<SourceEntry>[] = [
  { id: "name", header: t("sources.stage.colSource"), cell: (s) => s.name, sortValue: (s) => s.name },
  { id: "category", header: t("sources.stage.colCategory"), cell: (s) => t(`sources.cat.${s.category}`), sortValue: (s) => t(`sources.cat.${s.category}`) },
  { id: "areas", header: t("sources.stage.colAreas"), cell: (s) => areaNames(s.id) },
];

/** Sources page. */
export default function SourcesPage() {
  const q = useLabsSources();
  const { hash } = useLocation();
  const targetId = decodeURIComponent(hash.slice(1));
  const navigate = useNavigate();
  const entries = useMemo(() => q.data?.data.sources ?? [], [q.data]);
  const groups = useMemo(() => groupSources(entries), [entries]);
  const [category, setCategory] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [focusId, setFocusId] = useState<string | null>(null);
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (q.data && hash) document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView({ block: "start" });
  }, [q.data, hash]);

  const fxOpts = useMemo(() => {
    if (!groups.length) return null;
    const ordered = groups.flatMap((g) => g.items);
    return {
      groups: groups.map((g) => ({ id: g.category, label: t(`sources.cat.${g.category}`), sources: g.items.map((s) => ({ id: s.id, name: s.name })) })),
      areas: AREAS.map((a) => ({ id: a, label: t(`sources.area.${a}`) })),
      links: lineageLinks(ordered),
      onHover: (id: string | null) => id && setFocusId(id),
      onPick: (id: string) => {
        setCategory(null);
        setQuery("");
        void navigate({ hash: `#${id}` });
        requestAnimationFrame(() => {
          const card = document.getElementById(id);
          if (!card) return;
          card.tabIndex = -1;
          card.scrollIntoView({ block: "start" });
          card.focus({ preventScroll: true });
        });
      },
    };
  }, [groups, navigate]);
  const fx = useEffectFx("lineage", host, fxOpts);
  /** Light a source's bands on the stage while its card is hovered. */
  const hoverCard = (id: string | null) => (fx.current?.highlightSource as ((id: string | null) => void) | undefined)?.(id);

  const shown = filterSources(entries, category, query);
  const shownGroups = groupSources(shown);
  const focus = entries.find((s) => s.id === focusId);
  const loaded = entries.length > 0;

  return (
    <Page title={t("sources.title")}>
      <LabsStage
        title={t("sources.stage.title")}
        lead={
          <>
            {q.data ? `${t("sources.lead")} ${t("sources.count", { n: num(entries.length) })}.` : t("sources.lead")}{" "}
            <span className="sources-modified">{t("labs.modified")}</span>
          </>
        }
        label={t("sources.stage.label", { n: entries.length, groups: groups.length })}
        host={host}
        height={{ desktop: 860, phone: 640 }}
        panel={<SourcePanel s={focus} />}
        overlay={q.isError ? <InlineError onRetry={() => void q.refetch()} /> : q.isPending ? <span className="ts-body-sm">{t("sources.stage.loading")}</span> : undefined}
        stats={
          <StageStats
            items={[
              { label: t("sources.stage.sources"), value: loaded ? entries.length : undefined },
              { label: t("sources.stage.categories"), value: loaded ? groups.length : undefined },
              { label: t("sources.stage.licenses"), value: loaded ? new Set(entries.map((s) => licenseKind(s.license))).size : undefined },
            ]}
          />
        }
      />
      {q.isError ? null : q.isPending ? (
        <div className="sources-stack" aria-busy="true">
          <Skeleton height="8rem" />
          <Skeleton height="8rem" />
        </div>
      ) : (
        <div className="sources-stack">
          <details className="sources-table">
            <summary className="ts-body-sm">{t("sources.stage.table")}</summary>
            <DataTable columns={TABLE_COLUMNS} rows={groups.flatMap((g) => g.items)} rowKey={(s) => s.id} caption={t("sources.stage.tableCaption")} empty={null} />
          </details>
          <div className="sources-filter">
            <div className="sources-chips" role="group" aria-label={t("sources.filter.label")}>
              <Chip label={t("sources.filter.all")} selected={category == null} onClick={() => setCategory(null)} />
              {groups.map((g) => (
                <Chip key={g.category} label={t(`sources.cat.${g.category}`)} selected={category === g.category} onClick={() => setCategory((c) => (c === g.category ? null : g.category))} />
              ))}
            </div>
            <label className="sources-search">
              <span className="sr-only">{t("sources.filter.search")}</span>
              <span className="search">
                <Search className="ic" aria-hidden="true" />
                <input className="input" type="search" value={query} maxLength={200} placeholder={t("sources.filter.searchPh")} onChange={(e) => setQuery(e.target.value)} />
              </span>
            </label>
            <p className="ts-caption ts-muted sources-shown" aria-live="polite">{t("sources.filter.shown", { n: num(shown.length), total: num(entries.length) })}</p>
          </div>
          {shownGroups.length ? (
            shownGroups.map((g) => (
              <section key={g.category} aria-labelledby={`sources-${g.category}`} className="sources-group">
                <h2 id={`sources-${g.category}`} className="ts-heading">{t(`sources.cat.${g.category}`)}</h2>
                <div className="sources-grid">
                  {g.items.map((s) => <SourceCard key={s.id} s={s} target={s.id === targetId} onHover={hoverCard} />)}
                </div>
              </section>
            ))
          ) : (
            <EmptyState
              icon={Search}
              title={t("sources.filter.none")}
              body={t("sources.filter.noneBody")}
              action={<Button onClick={() => { setCategory(null); setQuery(""); }}>{t("sources.filter.reset")}</Button>}
            />
          )}
        </div>
      )}
    </Page>
  );
}
