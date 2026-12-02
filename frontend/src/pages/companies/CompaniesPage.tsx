// Companies (/companies): prefix search for organizations plus top developer/deployer boards.
import { ArrowRight, Building2, Factory, Search, Store, X } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { useOrganizations, useTopOrganizations } from "../../api/queries";
import { Chip, EmptyState, IconButton, Page, Segmented, Skeleton } from "../../components";
import { InlineError } from "../../features/explore/Bits";
import { useDebounced, useErrorToast } from "../../features/explore/hooks";
import { topRows, type TopRow } from "../../features/explore/model";
import { t } from "../../i18n";
import { num } from "../../lib/risk";
import "./companies.css";

type BoardRole = "developer" | "deployer";

/** One leaderboard of organizations by incident count with inline meters. */
function Board({ role }: { role: BoardRole }) {
  const q = useTopOrganizations({ role, n: 15 });
  useErrorToast(q.error, () => void q.refetch());
  const rows = topRows(q.data);
  const max = rows[0]?.incidents ?? 1;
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
    <ol className="companies-board" aria-label={t(`companies.board.${role}`)} style={{ opacity: q.isPlaceholderData ? 0.6 : 1 }}>
      {rows.map((r, k) => (
        <li key={r.slug}>
          <Link className="companies-row mo-press" to={`/companies/${encodeURIComponent(r.slug)}`}>
            <span className="companies-rank ts-caption tabular">{k + 1}</span>
            <span className="companies-name ts-body-sm">{r.name}</span>
            <span className="companies-bar" aria-hidden="true">
              <span className="companies-bar-fill mo-grow-x" style={{ width: `${Math.max(2, (r.incidents / max) * 100)}%`, ["--i" as string]: k }} />
            </span>
            <span className="companies-count ts-data tabular">{num(r.incidents)}</span>
            <span className="sr-only">{t("companies.incidentsN", { n: num(r.incidents) })}</span>
          </Link>
        </li>
      ))}
    </ol>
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
            {suggestions.slice(0, 4).map((s) => <Chip key={s.slug} label={s.name} icon={Building2} onClick={() => onPick(s.name)} />)}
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
            <Building2 className="ic" aria-hidden="true" />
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
    setParams(next, { replace: true });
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
                  ? sugg.slice(0, 6).map((s) => <Chip key={s.slug} label={s.name} icon={Building2} onClick={() => navigate(`/companies/${encodeURIComponent(s.slug)}`)} />)
                  : Array.from({ length: 4 }, (_, k) => <Skeleton key={k} width="6rem" height="1.8rem" />)}
              </div>
            </div>
          )}
        </section>

        <section className="panel panel-pad companies-boards" aria-labelledby="companies-board-h">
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
