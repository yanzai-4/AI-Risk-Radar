// Sources (/sources): every cited data source from the static registry (works while the API is down), grouped by
// category, with license, purpose, citation and copy-BibTeX.
import { Copy } from "lucide-react";
import { useEffect } from "react";
import { useLocation } from "react-router";
import { useLabsSources } from "../../api/queries";
import { notify } from "../../app/toast";
import { Button, ExternalLink, Page, Skeleton } from "../../components";
import type { SourceEntry } from "../../data/labsSchemas";
import { copyText } from "../../features/assessment/logic";
import { InlineError } from "../../features/explore/Bits";
import { groupSources } from "../../features/labs/sources";
import { t } from "../../i18n";
import { date, num } from "../../lib/risk";
import "./sources.css";

/** Copy `text` and confirm with a toast. */
async function copy(text: string) {
  const ok = await copyText(text);
  notify(ok ? "success" : "caution", ok ? t("sources.copied") : t("sources.copyFailed"));
}

/** One source card: name, provider, version, license, uses, citation and copy buttons. */
function SourceCard({ s }: { s: SourceEntry }) {
  return (
    <article id={s.id} className="sources-item panel panel-pad">
      <h3 className="ts-subheading">{s.name}</h3>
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

/** Sources page. */
export default function SourcesPage() {
  const q = useLabsSources();
  const { hash } = useLocation();
  const entries = q.data?.data.sources ?? [];
  useEffect(() => {
    if (q.data && hash) document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView({ block: "start" });
  }, [q.data, hash]);

  return (
    <Page title={t("sources.title")} lead={q.data ? `${t("sources.lead")} ${t("sources.count", { n: num(entries.length) })}` : t("sources.lead")}>
      <p className="ts-body-sm sources-modified">{t("labs.modified")}</p>
      {q.isError ? (
        <InlineError onRetry={() => void q.refetch()} />
      ) : q.isPending ? (
        <div className="sources-stack" aria-busy="true">
          <Skeleton height="8rem" />
          <Skeleton height="8rem" />
        </div>
      ) : (
        <div className="sources-stack">
          {groupSources(entries).map((g) => (
            <section key={g.category} aria-labelledby={`sources-${g.category}`} className="sources-group">
              <h2 id={`sources-${g.category}`} className="ts-heading">{t(`sources.cat.${g.category}`)}</h2>
              <div className="sources-grid">
                {g.items.map((s) => <SourceCard key={s.id} s={s} />)}
              </div>
            </section>
          ))}
        </div>
      )}
    </Page>
  );
}
