// Shared pieces of the explore pages: risk badge, organization chips, inline error, not-found state, load-more bar.
import { Bot, Home, RotateCw, SearchX, UserCheck } from "lucide-react";
import { Link } from "react-router";
import type { IncidentSummary } from "../../api/schemas";
import { Button, EmptyState, ProgressBar, Tooltip } from "../../components";
import { t } from "../../i18n";
import { domainIndex, num, pct } from "../../lib/risk";
import { useEntityNames } from "../../api/queries";
import "./explore.css";

/** Risk type with its series dot plus a human/model label badge (model shows confidence). */
export function RiskBadge({ risk, compact = false }: { risk: IncidentSummary["risk"]; compact?: boolean }) {
  if (!risk) return <span className="ts-caption ts-muted">{t("library.risk.none")}</span>;
  const d = domainIndex(risk.domain);
  const human = risk.source === "human";
  const name = d ? t(`domain.${d}.short`) : risk.domain;
  const tip = human ? t("library.risk.humanTip") : t("library.risk.modelTip", { pct: pct(risk.confidence ?? 0) });
  return (
    <span className={`explore-risk${compact ? " is-compact" : ""}`}>
      <span className="explore-dot" style={{ ["--d" as string]: d ? `var(--c-series-${d})` : "var(--c-unlabeled)" }} aria-hidden="true" />
      <Tooltip content={tip}>
        <span className="explore-src ts-caption" tabIndex={0} data-src={human ? "human" : "model"}>
          {human ? <UserCheck className="ic" aria-hidden="true" /> : <Bot className="ic" aria-hidden="true" />}
          {!compact && <span>{human ? t("library.risk.human") : t("library.risk.model", { pct: pct(risk.confidence ?? 0) })}</span>}
          {compact && <span className="sr-only">{tip}</span>}
        </span>
      </Tooltip>
      <span className="ts-body-sm explore-risk-name" title={name}>{name}</span>
    </span>
  );
}

/** Organization chips linking to company pages (first `max`, then "+N"). */
export function OrgChips({ slugs, max = 99, label }: { slugs: string[] | undefined; max?: number; label: string }) {
  const shown = (slugs ?? []).slice(0, max);
  const name = useEntityNames(shown);
  if (!slugs?.length) return <span className="ts-caption ts-muted">{t("library.none")}</span>;
  return (
    <ul className="explore-orgs" aria-label={label}>
      {shown.map((s) => (
        <li key={s}>
          <Link className="chip mo-press explore-org" to={`/companies/${encodeURIComponent(s)}`} onClick={(e) => e.stopPropagation()}>
            <span title={name(s)}>{name(s)}</span>
          </Link>
        </li>
      ))}
      {slugs.length > max && <li className="ts-caption ts-muted">{t("library.moreOrgs", { n: slugs.length - max })}</li>}
    </ul>
  );
}

/** Inline error block with a retry button (paired with a toast). */
export function InlineError({ onRetry }: { onRetry: () => void }) {
  return (
    <EmptyState
      title={t("common.loadFailed")}
      body={t("common.loadFailedBody")}
      action={<Button icon={RotateCw} size="sm" onClick={onRetry}>{t("common.retry")}</Button>}
    />
  );
}

/** Not-found state for a missing company or incident, with a way back. */
export function NotFoundState({ title, body, to, toLabel }: { title: string; body: string; to: string; toLabel: string }) {
  return (
    <div className="explore-notfound">
      <EmptyState
        icon={SearchX}
        title={title}
        body={body}
        action={
          <div className="explore-row">
            <Link className="btn btn-primary btn-md mo-press" to={to}>
              <span className="btn-label">{toLabel}</span>
            </Link>
            <Link className="btn btn-quiet btn-md mo-press" to="/">
              <Home className="ic" aria-hidden="true" />
              <span className="btn-label">{t("error.action.home")}</span>
            </Link>
          </div>
        }
      />
    </div>
  );
}

/** "Showing X of Y" plus a Load more button (keyset). */
export function LoadMore({ shown, total, hasMore, loading, onMore }: { shown: number; total?: number | null; hasMore: boolean; loading: boolean; onMore: () => void }) {
  return (
    <div className="explore-more">
      <span className="ts-caption tabular" aria-live="polite">
        {total != null ? t("library.showingOf", { n: num(shown), total: num(total) }) : t("library.showing", { n: num(shown) })}
      </span>
      {loading ? (
        <div style={{ width: 200 }}>
          <ProgressBar label={t("library.loadingMore")} />
        </div>
      ) : (
        hasMore && <Button onClick={onMore}>{t("library.loadMore")}</Button>
      )}
    </div>
  );
}
