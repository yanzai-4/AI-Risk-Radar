// Chart panel for Trends/Model: title, info popover, chart or table view, states, and cross-chart risk-type hover.
import { BarChart3, Info, RotateCcw, Table2 } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Button, Chart, DataTable, EmptyState, IconButton, Popover, type ChartInput, type Column } from "../../components";
import { t } from "../../i18n";
import type { EChartsInstance } from "../../components/Chart";
import type { Highlight } from "./options";
import "./chartCard.css";

/** Small info icon that opens a popover with a caveat or explanation. */
export function InfoTip({ label = t("trends.info"), children }: { label?: string; children: ReactNode }) {
  return (
    <Popover label={label} trigger={<IconButton icon={Info} label={label} size="sm" tip={false} className="trends-info" />}>
      <div className="trends-pop ts-body-sm">{children}</div>
    </Popover>
  );
}

/** Props of a ChartCard. */
export interface ChartCardProps<R> {
  title: ReactNode;
  info?: ReactNode;
  actions?: ReactNode;
  option: ChartInput | null;
  label: string;
  /** One-line text summary of the data (shown under the chart, read by screen readers). */
  summary?: string;
  height?: number;
  loading?: boolean;
  error?: boolean;
  onRetry?: () => void;
  empty?: boolean;
  onReset?: () => void;
  columns: Column<R>[];
  rows: R[];
  rowKey: (row: R) => string | number;
  wide?: boolean;
  /** Risk type lit across charts (null = none). */
  hover?: number | null;
  /** Map a hovered risk type to this chart's highlight payloads. */
  highlight?: (d: number) => Highlight[];
  /** Read the risk type from an ECharts mouse event (0 = none). */
  domainOf?: (params: Record<string, unknown>) => number;
  onHover?: (d: number | null) => void;
  onItemClick?: (params: Record<string, unknown>) => void;
  footer?: ReactNode;
  /** Visual direction: "instrument" = dark glass panel (one headline chart per page); default editorial. */
  variant?: "instrument" | "editorial";
  /** Custom body (e.g. rank rows) shown instead of the ECharts chart. */
  body?: ReactNode;
}

/** Card with a chart (or its data as a table), loading/empty/error states and hover sync. */
export function ChartCard<R>(p: ChartCardProps<R>) {
  const [table, setTable] = useState(false);
  const [inst, setInst] = useState<EChartsInstance | null>(null);
  const { hover, highlight, domainOf, onHover, onItemClick, option } = p;

  const events = useMemo(() => {
    const ev: Record<string, (params: unknown) => void> = {};
    if (domainOf && onHover) {
      ev.mouseover = (params) => onHover(domainOf(params as Record<string, unknown>) || null);
      ev.globalout = () => onHover(null);
    }
    if (onItemClick) ev.click = (params) => onItemClick(params as Record<string, unknown>);
    return ev;
  }, [domainOf, onHover, onItemClick]);

  useEffect(() => {
    if (!inst || !highlight) return;
    inst.dispatchAction({ type: "downplay" });
    if (hover) for (const h of highlight(hover)) inst.dispatchAction({ type: "highlight", ...h });
  }, [inst, hover, highlight, option]);

  const reset = p.onReset && (
    <Button size="sm" icon={RotateCcw} onClick={p.onReset}>
      {t("trends.filter.resetAll")}
    </Button>
  );
  const empty = p.empty && !p.loading && !p.error;

  return (
    <section className={`trends-card ${p.variant === "instrument" ? "viz-instrument viz-panel" : "viz-editorial"}${p.wide ? " is-wide" : ""}`}>
      <div className="trends-card-head">
        <h2 className="ts-subheading">{p.title}</h2>
        {p.info && <InfoTip>{p.info}</InfoTip>}
        <span className="trends-card-actions">
          {p.actions}
          <IconButton
            icon={table ? BarChart3 : Table2}
            label={table ? t("trends.hideTable") : t("trends.showTable")}
            size="sm"
            aria-pressed={table}
            onClick={() => setTable((v) => !v)}
          />
        </span>
      </div>
      <div>
        {table && !p.error ? (
          <DataTable
            columns={p.columns}
            rows={p.loading ? undefined : p.rows}
            loading={p.loading}
            rowKey={p.rowKey}
            caption={p.label}
            maxHeight={`${p.height ?? 280}px`}
            empty={<EmptyState title={t("trends.empty")} body={t("trends.emptyBody")} action={reset} />}
          />
        ) : p.body && !empty && !p.loading && !p.error ? (
          p.body
        ) : empty ? (
          <div className="trends-empty" style={{ minHeight: p.height ?? 280 }}>
            <EmptyState title={t("trends.empty")} body={t("trends.emptyBody")} action={reset} />
          </div>
        ) : (
          <Chart option={option} label={p.summary ? `${p.label}. ${p.summary}` : p.label} height={p.height} loading={p.loading} error={p.error} onRetry={p.onRetry} onEvents={events} onReady={setInst} />
        )}
      </div>
      {p.summary && !p.loading && !p.error && !empty && <p className="ts-caption trends-summary">{p.summary}</p>}
      {p.footer}
    </section>
  );
}
