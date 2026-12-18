// Companies (/companies): prefix search for organizations plus top developer/deployer boards.
import { ArrowRight, Factory, Search, Store, X } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { FILTER_NAV } from "../../app/params";
import { useOrganizations, useTopOrganizations } from "../../api/queries";
import { Chip, EmptyState, IconButton, Page, Segmented, Skeleton } from "../../components";
import { InlineError } from "../../features/explore/Bits";
import { useDebounced, useErrorToast } from "../../features/explore/hooks";
import { topRows, type TopRow } from "../../features/explore/model";
import { t } from "../../i18n";
import { pct } from "../../lib/risk";
import { RankRows } from "../../lib/viz/Rank";
import { useOrgSparks } from "../../features/trends/sparks";
import "./companies.css";

type BoardRole = "developer" | "deployer";

const SPARK_FROM = 2012;
/** Years shown in the leaderboard sparklines (2012 to this year). */
const SPARK_YEARS = Array.from({ length: new Date().getUTCFullYear() - SPARK_FROM + 1 }, (_, i) => SPARK_FROM + i);

/** One leaderboard of organizations by incident count with inline meters. */
function Board({ role }: { role: BoardRole }) {
  const q = useTopOrganizations({ role, n: 15 });
  useErrorToast(q.error, () => void q.refetch());
  const rows = topRows(q.data);
  const slugs = useMemo(() => rows.map((r) => r.slug), [rows]);
  const sparks = useOrgSparks(slugs, SPARK_YEARS, role);
  const total = rows.reduce((s, r) => s + r.incidents, 0) || 1;
  if (q.isPending) {
    return (
      <div className="companies-board" aria-busy="true">
        {Array.from({ length: 8 }, (_, k) => <Skeleton key={k} height="2.2rem" />)}
      </div>
    );
  }
  if (q.isError) return <InlineError onRetry={() => void q.refetch()} />;
  if (!rows.length) return <EmptyState title={t("companies.board.empty")} body={t("common.noDataBody")} />;
  return (
    <div style={{ opacity: q.isPlaceholderData ? 0.6 : 1 }}>
      <RankRows
        ranked
        label={t(`companies.board.${role}`)}
        items={rows.map((r) => ({
          key: r.slug,
          label: r.name,
          value: r.incidents,
          aside: `${pct(r.incidents / total)}%`,
          spark: sparks.get(r.slug) ?? null,
          href: `/companies/${encodeURIComponent(r.slug)}`,
        }))}
      />
    </div>
  );
}

/** Search results for a prefix (or an empty state with suggestions). */
function Results({ prefix, suggestions, onPick }: { prefix: string; suggestions: TopRow[]; onPick: (q: string) => void }) {
  const q = useOrganizations(prefix, 12, prefix.length > 0);
  useErrorToast(q.error, () => void q.refetch());
  if (q.isPending) return <div className="explore-stack-sm" aria-busy="true">{Array.from({ length: 4 }, (_, k) => <Skeleton key={k} height="2rem" />)}</div>;
  if (q.isError) return <InlineError onRetry={() => void q.refetch()} />;
  if (!q.data.items.length) {
    return (
      <EmptyState
        icon={Search}
        title={t("companies.search.none", { q: prefix })}
        body={t("companies.search.noneBody")}
        action={
          <div className="explore-row" style={{ justifyContent: "center" }}>
            {suggestions.slice(0, 4).map((s) => <Chip key={s.slug} label={s.name} onClick={() => onPick(s.name)} />)}
          </div>
        }
      />
    );
  }
  return (
    <ul className="companies-results" aria-label={t("companies.search.results")} aria-live="polite">
      {q.data.items.map((o) => (
        <li key={o.slug}>
          <Link className="companies-result mo-press" to={`/companies/${encodeURIComponent(o.slug)}`}>
            <span className="ts-body-sm">{o.display_name}</span>
            <ArrowRight className="ic companies-go" aria-hidden="true" />
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** Companies page. */
export default function CompaniesPage() {
  const [params, setParams] = useSearchParams();
  const [text, setText] = useState(() => (params.get("q") ?? "").slice(0, 80));
  const [role, setRole] = useState<BoardRole>(params.get("role") === "deployer" ? "deployer" : "developer");
  const prefix = useDebounced(text.trim(), 250);
  const navigate = useNavigate();
  const sugg = topRows(useTopOrganizations({ role: "developer", n: 15 }).data);

  /** Keep the search text and role in the URL (replace, no history spam). */
  const sync = (q: string, r: BoardRole) => {
    const next = new URLSearchParams();
    if (q.trim()) next.set("q", q.trim());
    if (r !== "developer") next.set("role", r);
    setParams(next, FILTER_NAV);
  };

  return (
    <Page title={t("page.companies")} lead={t("companies.lead")}>
      <div className="companies-grid">
        <section className="panel panel-pad companies-search" aria-labelledby="companies-search-h">
          <h2 id="companies-search-h" className="ts-subheading">{t("companies.search.title")}</h2>
          <form
            className="search companies-searchbox"
            role="search"
            onSubmit={(e) => e.preventDefault()}
          >
            <Search className="ic" aria-hidden="true" />
            <input
              className="input"
              type="search"
              name="company"
              autoComplete="off"
              value={text}
              maxLength={80}
              placeholder={t("companies.search.placeholder")}
              aria-label={t("companies.search.title")}
              onChange={(e) => {
                setText(e.target.value);
                sync(e.target.value, role);
              }}
            />
            {text && <IconButton icon={X} size="sm" label={t("companies.search.clear")} onClick={() => { setText(""); sync("", role); }} />}
          </form>
          {prefix ? (
            <Results prefix={prefix} suggestions={sugg} onPick={(q) => { setText(q); sync(q, role); }} />
          ) : (
            <div className="explore-stack-sm">
              <span className="ts-caption ts-muted">{t("companies.search.try")}</span>
              <div className="explore-row">
                {sugg.length
                  ? sugg.slice(0, 6).map((s) => <Chip key={s.slug} label={s.name} onClick={() => navigate(`/companies/${encodeURIComponent(s.slug)}`)} />)
                  : Array.from({ length: 4 }, (_, k) => <Skeleton key={k} width="6rem" height="1.8rem" />)}
              </div>
            </div>
          )}
        </section>

        <section className="panel panel-pad companies-boards viz-instrument viz-panel" aria-labelledby="companies-board-h">
          <div className="companies-boardhead">
            <h2 id="companies-board-h" className="ts-subheading">{t(`companies.board.${role}`)}</h2>
            <Segmented<BoardRole>
              label={t("companies.board.role")}
              value={role}
              onChange={(r) => { setRole(r); sync(text, r); }}
              options={[
                { value: "developer", label: t("companies.role.developer"), icon: Factory },
                { value: "deployer", label: t("companies.role.deployer"), icon: Store },
              ]}
            />
          </div>
          <p className="ts-caption ts-muted">{t(`companies.board.${role}Hint`)}</p>
          <Board key={role} role={role} />
        </section>
      </div>
    </Page>
  );
}
