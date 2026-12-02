// Status (/status): live /ready checks as cards (icon + word), versions, last check time, refresh + auto-refresh 15 s.
import { Bot, CircleCheck, CircleHelp, Database, Network, OctagonAlert, RotateCw, Search, TriangleAlert, type LucideIcon } from "lucide-react";
import { useEffect, useRef } from "react";
import { useOverview, useReady } from "../../api/queries";
import { ApiError } from "../../api/client";
import { useHealthStatus } from "../../app/health";
import { notifyError } from "../../app/toast";
import { Button, Page, Skeleton } from "../../components";
import { t } from "../../i18n";
import { date } from "../../lib/risk";
import { overall, PARTS, readChecks, type Part, type PartState } from "./status";
import "./status.css";

const REFRESH_MS = 15_000;

const PART_ICON: Record<Part, LucideIcon> = { mysql: Database, qdrant: Search, neo4j: Network, llm: Bot };
const STATE_ICON: Record<PartState, LucideIcon> = { ok: CircleCheck, degraded: TriangleAlert, down: OctagonAlert, unknown: CircleHelp };
const OVERALL_ICON = { ok: CircleCheck, degraded: TriangleAlert, down: OctagonAlert, api: OctagonAlert } as const;

const timeFmt = new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", second: "2-digit" });

/** Status word with icon; caution for degraded, the reserved critical color for down. */
function StatePill({ state }: { state: PartState }) {
  const Icon = STATE_ICON[state];
  return (
    <span className={`status-pill is-${state}`}>
      <Icon className="ic" aria-hidden="true" />
      {t(`status.${state}`)}
    </span>
  );
}

/** Status page. */
export default function StatusPage() {
  const ready = useReady({ refetchInterval: REFRESH_MS });
  const overview = useOverview();
  const { apiVersion } = useHealthStatus();
  const { refetch, isError, error, isFetching, isPending, dataUpdatedAt, errorUpdatedAt } = ready;

  // Toast once when checks start failing (not on every auto-refresh).
  const wasError = useRef(false);
  useEffect(() => {
    if (isError && !wasError.current) notifyError(error, () => void refetch());
    wasError.current = isError;
  }, [isError, error, refetch]);

  const err = isError ? error : null;
  const parts = readChecks(ready.data?.checks, err);
  const apiDown = !!err && !(err instanceof ApiError && err.status === 503);
  const state = isPending ? null : overall(parts, apiDown);
  const checkedAt = Math.max(dataUpdatedAt, errorUpdatedAt);
  const OverallIcon = state ? OVERALL_ICON[state] : null;

  const versions: { k: string; v: string | null | undefined; mono?: boolean }[] = [
    { k: "status.apiVersion", v: apiVersion },
    { k: "status.webVersion", v: __APP_VERSION__ },
    { k: "status.modelVersion", v: ready.data?.active_model_version ?? overview.data?.model_version, mono: true },
    { k: "status.dataVersion", v: ready.data?.data_version ?? overview.data?.data_version, mono: true },
    { k: "status.snapshot", v: overview.data?.snapshot_date ? date(overview.data.snapshot_date) : undefined },
  ];

  return (
    <Page
      title={t("status.title")}
      lead={t("status.lead")}
      actions={
        <div className="status-actions">
          <span className="ts-caption" aria-live="polite">
            {isFetching ? t("status.checking") : checkedAt ? t("status.checked", { time: timeFmt.format(checkedAt) }) : ""}
          </span>
          <Button icon={RotateCw} size="sm" onClick={() => void refetch()} disabled={isFetching}>
            {t("status.refresh")}
          </Button>
        </div>
      }
    >
      <div className={`status-overall is-${state ?? "loading"}`} role="status">
        {state && OverallIcon ? (
          <>
            <OverallIcon className="ic" aria-hidden="true" />
            <span className="ts-subheading">{t(`status.overall.${state}`)}</span>
          </>
        ) : (
          <Skeleton width="14em" height="1.4em" />
        )}
        <span className="ts-caption status-auto">{t("status.auto")}</span>
      </div>

      <ul className="status-grid">
        {PARTS.map((p, k) => {
          const Icon = PART_ICON[p];
          const c = parts[p];
          return (
            <li key={p} className={`status-card is-${isPending ? "loading" : c.state}`} style={{ ["--i" as string]: k }}>
              <div className="status-card-head">
                <span className="status-icon"><Icon className="ic" aria-hidden="true" /></span>
                <h2 className="ts-subheading">{t(`status.part.${p}`)}</h2>
                {isPending ? <Skeleton width="4em" height="1.4em" /> : <StatePill state={c.state} />}
              </div>
              <dl className="status-notes">
                <dt className="ts-caption">{t("status.does")}</dt>
                <dd className="ts-body-sm">{t(`status.part.${p}.does`)}</dd>
                <dt className="ts-caption">{t("status.ifDown")}</dt>
                <dd className="ts-body-sm">{t(`status.part.${p}.down`)}</dd>
              </dl>
              {c.code && <p className="ts-caption status-code">{t("status.detail", { code: c.code })}</p>}
            </li>
          );
        })}
      </ul>

      <section className="status-versions" aria-labelledby="status-versions">
        <h2 id="status-versions" className="ts-subheading">{t("status.versions")}</h2>
        <dl>
          {versions.map((v) => (
            <div key={v.k} className="status-version">
              <dt className="ts-caption">{t(v.k)}</dt>
              <dd className={v.mono ? "status-mono" : "ts-body"} translate={v.mono ? "no" : undefined}>{v.v ?? (isPending || overview.isPending ? <Skeleton width="6em" /> : "—")}</dd>
            </div>
          ))}
        </dl>
      </section>
    </Page>
  );
}
