// Full-bleed dark stage hero for the labs pages plus its parts: side panel, toggle chip and NumberFlow stat strip.
import NumberFlow, { type Format } from "@number-flow/react";
import { createContext, useContext, useEffect, useState, type CSSProperties, type JSX, type ReactNode, type RefObject } from "react";
import { reduced } from "../../fx";
import { useSeen } from "./Gauges";
import { t } from "../../i18n";
import "./labs-stage.css";

/** Heading level of the enclosing LabsStage (panels sit one level below it). */
const StageLevel = createContext<1 | 2>(2);

/** Full-bleed dark stage hero for labs pages: heading + lead top-left, effect host, optional side panel, chip row, stat strip. */
export function LabsStage(props: {
  title: string;
  level?: 1 | 2;
  lead?: ReactNode;
  label: string;
  host: RefObject<HTMLDivElement | null>;
  height?: { desktop: number; phone: number };
  panel?: ReactNode;
  chips?: ReactNode;
  stats?: ReactNode;
  footnote?: ReactNode;
  overlay?: ReactNode;
}): JSX.Element {
  const { title, level = 2, lead, label, host, height = { desktop: 560, phone: 440 }, panel, chips, stats, footnote, overlay } = props;
  const Heading = level === 1 ? "h1" : "h2";
  const vars = { "--labs-stage-h": `${height.desktop}px`, "--labs-stage-h-phone": `${height.phone}px` } as CSSProperties;
  return (
    <StageLevel.Provider value={level}>
    <section className="fx-stage labs-stage" style={vars}>
      <div className="labs-stage-inner">
        <div className="at-trends-head labs-stage-head">
          <Heading className="ts-title">{title}</Heading>
          {lead && <p className="ts-body-sm">{lead}</p>}
        </div>
        {chips && (
          <div className="at-legend labs-stage-chips" role="group" aria-label={t("labs.stage.chips")}>
            {chips}
          </div>
        )}
        <div className={`labs-stage-body${panel ? " has-panel" : ""}`}>
          <div className="labs-stage-fx">
            <div ref={host} className="labs-stage-host" role="group" aria-label={label} tabIndex={0} />
            {overlay && <div className="labs-stage-overlay">{overlay}</div>}
          </div>
          {panel}
        </div>
        {stats}
        {footnote && <p className="ts-caption labs-stage-foot">{footnote}</p>}
      </div>
    </section>
    </StageLevel.Provider>
  );
}

/** Dark side panel matching the results-page stage panel (.at-sp look). */
export function StagePanel({ title, children }: { title: string; children: ReactNode }): JSX.Element {
  const Heading = useContext(StageLevel) === 1 ? "h2" : "h3";
  return (
    <aside className="at-sp labs-stage-panel">
      <Heading className="ts-label labs-stage-panel-title">{title}</Heading>
      {children}
    </aside>
  );
}

/** Toggle chip on a stage: glowing dot + label, aria-pressed when active. */
export function StageChip(props: {
  label: string;
  dot?: string;
  pressed?: boolean;
  onClick?: () => void;
  onHover?: (on: boolean) => void;
}): JSX.Element {
  const { label, dot, pressed, onClick, onHover } = props;
  return (
    <button
      type="button"
      className="at-lchip mo-press labs-stage-chip"
      aria-pressed={pressed}
      onClick={onClick}
      onPointerEnter={onHover && (() => onHover(true))}
      onPointerLeave={onHover && (() => onHover(false))}
      onFocus={onHover && (() => onHover(true))}
      onBlur={onHover && (() => onHover(false))}
    >
      {dot && <span className="at-ldot" style={{ ["--d" as string]: dot }} />}
      {label}
    </button>
  );
}

/** NumberFlow that starts at 0 and rolls to `value` once it enters the viewport (shows the value at once under reduced motion). */
export function RollIn({ value, format }: { value: number; format?: Format }): JSX.Element {
  const still = reduced(document.documentElement);
  const [ref, seen] = useSeen<HTMLSpanElement>();
  const [shown, setShown] = useState(() => (still ? value : 0));
  useEffect(() => {
    if (!seen) return;
    const id = window.setTimeout(() => setShown(value), 0);
    return () => window.clearTimeout(id);
  }, [value, seen]);
  return (
    <span ref={ref}>
      <NumberFlow value={shown} locales="en-US" format={format} animated={!still} respectMotionPreference />
    </span>
  );
}

/** Bottom strip of stage stats; each value rolls in with NumberFlow (static under reduced motion). */
export function StageStats({ items }: { items: { label: string; value: number | undefined; format?: Format }[] }): JSX.Element {
  return (
    <dl className="labs-stage-stats" aria-label={t("labs.stage.stats")}>
      {items.map((it) => (
        <div key={it.label} className="labs-stage-stat">
          <dt className="ts-caption">{it.label}</dt>
          <dd>
            {it.value == null ? (
              <span className="labs-stage-none">{t("labs.stage.none")}</span>
            ) : (
              <RollIn value={it.value} format={it.format} />
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}
