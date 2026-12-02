// ECharts wrapper: viz token theme (A instrument inside .viz-instrument, else B editorial), SVG renderer, resize, lazy init when scrolled into view, loading/empty/error states.
import { echarts } from "../lib/echarts";
import { RotateCw } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { prefersReducedMotion } from "../design/tokens";
import { readViz, vizTheme, type VizTokens } from "../lib/viz/theme";
import { t } from "../i18n";
import { Button } from "./Button";
import { EmptyState, Skeleton } from "./Feedback";

/** ECharts option type re-exported for pages. */
export type ChartOption = echarts.EChartsCoreOption;
/** Live ECharts instance handed out by Chart onReady. */
export type EChartsInstance = echarts.ECharts;

/** Option, or a builder that receives the host's viz tokens (direction-aware colors). */
export type ChartInput = ChartOption | ((k: VizTokens) => ChartOption);

/** Chart with states: pass `loading`, `error` (+ `onRetry`) or `empty` (+ `emptyAction`); otherwise `option` renders. */
export function Chart({
  option,
  height = 280,
  label,
  loading = false,
  error = false,
  onRetry,
  empty = false,
  emptyAction,
  onEvents,
  onReady,
}: {
  option: ChartInput | null;
  height?: number | string;
  label: string;
  loading?: boolean;
  error?: boolean;
  onRetry?: () => void;
  empty?: boolean;
  emptyAction?: ReactNode;
  onEvents?: Record<string, (params: unknown) => void>;
  /** Called with the live ECharts instance after init (null on dispose), e.g. for cross-hover dispatchAction. */
  onReady?: (instance: EChartsInstance | null) => void;
}) {
  const readyCb = useRef(onReady);
  useEffect(() => {
    readyCb.current = onReady;
  });
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<EChartsInstance | null>(null);
  const tokens = useRef<VizTokens | null>(null);
  const [visible, setVisible] = useState(false);
  const ready = visible && !loading && !error && !empty && option != null;

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => e.isIntersecting && setVisible(true), { rootMargin: "200px" });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    const el = host.current;
    if (!ready || !el) return;
    tokens.current = readViz(el);
    const inst = echarts.init(el, vizTheme(tokens.current), { renderer: "svg" });
    chart.current = inst;
    const ro = new ResizeObserver(() => inst.resize());
    ro.observe(el);
    return () => {
      ro.disconnect();
      readyCb.current?.(null);
      inst.dispose();
      chart.current = null;
    };
  }, [ready]);

  useEffect(() => {
    const inst = chart.current;
    if (!inst || !option || !tokens.current) return;
    const built = typeof option === "function" ? option(tokens.current) : option;
    inst.setOption({ animation: !prefersReducedMotion(), ...built }, { notMerge: true });
  }, [option, ready]);

  // After the first option is set, hand the instance out (runs after the setOption effect above).
  useEffect(() => {
    if (ready && chart.current) readyCb.current?.(chart.current);
  }, [ready]);

  useEffect(() => {
    const inst = chart.current;
    if (!inst || !onEvents) return;
    for (const [name, fn] of Object.entries(onEvents)) inst.on(name, fn);
    return () => {
      for (const [name, fn] of Object.entries(onEvents)) inst.off(name, fn);
    };
  }, [onEvents, ready]);

  return (
    <div className="rr-chart" style={{ height }} role="img" aria-label={label}>
      <div ref={host} className="rr-chart-host" />
      {!ready && (
        <div className="rr-chart-state">
          {error ? (
            <EmptyState
              title={t("common.loadFailed")}
              body={t("common.loadFailedBody")}
              action={onRetry && <Button icon={RotateCw} size="sm" onClick={onRetry}>{t("common.retry")}</Button>}
            />
          ) : empty ? (
            <EmptyState title={t("common.noData")} body={t("common.noDataBody")} action={emptyAction} />
          ) : (
            <Skeleton width="100%" height="100%" style={{ position: "absolute", inset: 0 }} />
          )}
        </div>
      )}
    </div>
  );
}
