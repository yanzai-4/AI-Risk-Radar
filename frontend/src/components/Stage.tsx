// Stage: the dark .fx-stage frame hosting one effect, with caption and loading/empty overlays.
// Effects add their own pause button (kit.pauseButton) and respect reduced motion.
import { Map as MapIcon } from "lucide-react";
import { useEffect, useMemo, useRef, type ReactNode } from "react";
import { useIncidentMap } from "../api/queries";
import type { AssessmentResult, IncidentMap } from "../api/schemas";
import { placeCheck, setIncidentMap, useEffectFx, type FxName } from "../fx";
import { t } from "../i18n";
import { EmptyState, ProgressBar } from "./Feedback";

/** Dark stage frame running effect `fx` with `opts` (null = not ready: shows `overlay` or nothing). */
export function Stage({
  fx,
  opts,
  deps = [],
  height = 420,
  caption,
  label,
  overlay,
  children,
}: {
  fx: FxName;
  opts: Record<string, unknown> | null;
  deps?: unknown[];
  height?: number | string;
  caption?: ReactNode;
  label: string;
  overlay?: ReactNode;
  children?: ReactNode;
}) {
  const host = useRef<HTMLDivElement>(null);
  useEffectFx(fx, host, opts, deps);
  return (
    <figure className="rr-stage" style={{ margin: 0 }}>
      <div className="fx-stage" style={{ height }} role="group" aria-label={label}>
        <div ref={host} className="rr-stage-host" />
        {overlay && <div className="rr-stage-overlay">{overlay}</div>}
        {children}
      </div>
      {caption && <figcaption className="ts-caption rr-stage-caption">{caption}</figcaption>}
    </figure>
  );
}

/** Star map stage fed by GET /analytics/incident-map; optional `assessment` flies in. Empty state when unavailable. */
export function GalaxyStage({ assessment, height = 520, opts, caption }: { assessment?: AssessmentResult; height?: number | string; opts?: Record<string, unknown>; caption?: ReactNode }) {
  const map = useIncidentMap();
  useEffect(() => {
    if (map.data) setIncidentMap(map.data);
  }, [map.data]);
  const fxOpts = useMemo(() => {
    if (!map.data) return null;
    const placed: IncidentMap = assessment ? placeCheck(map.data, assessment) : map.data;
    return { map: placed, check: assessment && placed.checks?.length ? 0 : null, ...opts };
  }, [map.data, assessment, opts]);
  const overlay = map.isPending ? (
    <div style={{ width: "min(320px, 80%)" }}>
      <ProgressBar label={t("fx.map.loading")} detail={t("fx.map.loadingBody")} />
    </div>
  ) : map.isError ? (
    <EmptyState icon={MapIcon} title={t("fx.map.empty")} body={t("fx.map.emptyBody")} />
  ) : undefined;
  return (
    <Stage
      fx="galaxy"
      opts={fxOpts}
      deps={[map.data, assessment?.assessment_id]}
      height={height}
      label={t("fx.galaxy.aria", { count: map.data?.rows.length ?? 0 })}
      caption={map.data ? (caption ?? t("fx.galaxy.method")) : undefined}
      overlay={overlay}
    />
  );
}
