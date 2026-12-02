// Footer corner badge: "Web x.y.z · API a.b.c" with the data snapshot date in a tooltip.
import { useOverview } from "../api/queries";
import { Tooltip } from "../components/Overlay";
import { t } from "../i18n";
import { date } from "../lib/risk";
import { useHealthStatus } from "./health";
import { badgeState } from "./healthMachine";

/** Web version injected at build time. */
export const WEB_VERSION: string = __APP_VERSION__;

/** Version badge (bottom-right corner). */
export function VersionBadge() {
  const health = useHealthStatus();
  const { apiVersion } = health;
  const overview = useOverview();
  const snap = overview.data?.snapshot_date;
  // Neutral "checking" until the first answer; red only once the monitor has confirmed the API is down.
  const state = badgeState(health);
  return (
    <Tooltip content={snap ? t("version.snapshot", { date: date(snap) }) : t("version.noSnapshot")} side="left">
      <span className={`rr-version is-${state}`} tabIndex={0} data-testid="version-badge" translate="no">
        <span className="rr-version-dot" aria-hidden="true" />
        {t("version.badge", { web: WEB_VERSION, api: state === "ok" ? (apiVersion ?? "") : t(state === "down" ? "version.apiUnknown" : "version.checking") })}
      </span>
    </Tooltip>
  );
}
