// Status and loading UI: EmptyState, Note, Skeleton, ProgressBar (determinate, indeterminate, phased).
import { CircleCheck, Info, OctagonAlert, Radar, TriangleAlert, type LucideIcon } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";
import type { Tone } from "../design/tokens";

/** Empty state: icon, title, optional body and one next-step action. Every list, table and chart needs one. */
export function EmptyState({ icon: Icon = Radar, title, body, action }: { icon?: LucideIcon; title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="empty">
      <Icon className="ic empty-icon" aria-hidden="true" />
      <p className="ts-subheading">{title}</p>
      {body && <p className="ts-body-sm ts-muted">{body}</p>}
      {action}
    </div>
  );
}

const NOTE_ICON: Record<Tone, LucideIcon> = { info: Info, success: CircleCheck, caution: TriangleAlert, critical: OctagonAlert };

/** Inline status note with icon; `critical` uses the reserved warning color. */
export function Note({ tone, children }: { tone: Tone; children: ReactNode }) {
  const Icon = NOTE_ICON[tone];
  return (
    <p className={`note note-${tone}`} role={tone === "critical" ? "alert" : undefined}>
      <Icon className="ic" aria-hidden="true" />
      <span>{children}</span>
    </p>
  );
}

/** Skeleton placeholder line/block (shimmer; static under reduced motion). */
export function Skeleton({ width = "100%", height = "0.9em", style }: { width?: string | number; height?: string | number; style?: CSSProperties }) {
  return <span className="mo-skeleton" aria-hidden="true" style={{ display: "block", width, height, ...style }} />;
}

/** Progress bar with a text label; omit `value` for indeterminate. `value` is 0..1. */
export function ProgressBar({ value, label, detail }: { value?: number; label: string; detail?: string }) {
  const known = value != null;
  return (
    <div className="rr-progress">
      <div className="rr-progress-row">
        <span className="ts-label">{label}</span>
        {(detail || known) && <span className="ts-caption tabular">{detail ?? `${Math.round((value ?? 0) * 100)}%`}</span>}
      </div>
      <div
        className={`rr-progress-track${known ? "" : " is-indeterminate"}`}
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={known ? Math.round((value ?? 0) * 100) : undefined}
      >
        <span className="rr-progress-fill" style={known ? { transform: `scaleX(${Math.max(0, Math.min(1, value ?? 0))})` } : undefined} />
      </div>
    </div>
  );
}

/** Phased progress: one segment per phase, current phase label underneath; `complete` fills every segment. */
export function PhasedProgress({ phases, current, label, complete = false }: { phases: { id: string; label: string }[]; current: string; label: string; complete?: boolean }) {
  const k = complete ? phases.length : Math.max(0, phases.findIndex((p) => p.id === current));
  return (
    <div className="rr-progress" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={phases.length} aria-valuenow={Math.min(k + 1, phases.length)} aria-valuetext={complete ? label : phases[k]?.label}>
      <div className="rr-phases">
        {phases.map((p, j) => (
          <span key={p.id} className={`rr-phase${j < k ? " is-done" : j === k ? " is-current" : ""}`} />
        ))}
      </div>
      <div className="rr-progress-row">
        <span className="ts-label" aria-live="polite">{complete ? label : phases[k]?.label}</span>
        <span className="ts-caption tabular">
          {Math.min(k + 1, phases.length)} / {phases.length}
        </span>
      </div>
    </div>
  );
}
