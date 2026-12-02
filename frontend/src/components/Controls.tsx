// Small controls: Chip, Segmented, Tabs (Radix), Kbd, Badge, LevelBadge, Meter, SplitMeter, Cite.
import * as RTabs from "@radix-ui/react-tabs";
import { CircleAlert, CircleMinus, TriangleAlert, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import type { RiskLevel } from "../api/schemas";
import { t } from "../i18n";
import { level as levelOf, num, pct } from "../lib/risk";
import { Tooltip } from "./Overlay";

/** Pressable filter or suggestion chip (aria-pressed when `selected` is given). */
export function Chip({ label, icon: Icon, selected, onClick, title }: { label: string; icon?: LucideIcon; selected?: boolean; onClick?: () => void; title?: string }) {
  return (
    <button type="button" className="chip mo-press" aria-pressed={selected} onClick={onClick} title={title}>
      {Icon && <Icon className="ic" aria-hidden="true" />}
      <span>{label}</span>
    </button>
  );
}

/** Option of a Segmented control. */
export interface SegmentOption<V extends string> {
  value: V;
  label: string;
  icon?: LucideIcon;
}

/** Single-choice segmented control (radiogroup with arrow-key support). */
export function Segmented<V extends string>({ options, value, onChange, label }: { options: SegmentOption<V>[]; value: V; onChange: (v: V) => void; label: string }) {
  const move = (dir: number) => {
    const k = options.findIndex((o) => o.value === value);
    onChange(options[(k + dir + options.length) % options.length].value);
  };
  return (
    <div
      className="segmented"
      role="radiogroup"
      aria-label={label}
      onKeyDown={(e) => {
        if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); move(1); }
        if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); move(-1); }
      }}
    >
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" className="seg mo-press" aria-checked={o.value === value} tabIndex={o.value === value ? 0 : -1} onClick={() => onChange(o.value)}>
          {o.icon && <o.icon className="ic" aria-hidden="true" />}
          <span>{o.label}</span>
        </button>
      ))}
    </div>
  );
}

/** Tab item for Tabs. */
export interface TabItem {
  id: string;
  label: string;
  icon?: LucideIcon;
  count?: number;
  content: ReactNode;
}

/** Accessible tabs (Radix) with the lab's .tabs/.tab look. */
export function Tabs({ items, value, onChange, label }: { items: TabItem[]; value?: string; onChange?: (id: string) => void; label: string }) {
  return (
    <RTabs.Root value={value} defaultValue={value ? undefined : items[0]?.id} onValueChange={onChange}>
      <RTabs.List className="tabs" aria-label={label}>
        {items.map((it) => (
          <RTabs.Trigger key={it.id} value={it.id} className="tab">
            {it.icon && <it.icon className="ic" aria-hidden="true" />}
            <span>{it.label}</span>
            {it.count != null && <span className="tab-count tabular">{num(it.count)}</span>}
          </RTabs.Trigger>
        ))}
      </RTabs.List>
      {items.map((it) => (
        <RTabs.Content key={it.id} value={it.id}>
          {it.content}
        </RTabs.Content>
      ))}
    </RTabs.Root>
  );
}

/** Keyboard key hint. */
export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="kbd">{children}</kbd>;
}

/** Neutral or status badge (uses the .level shape; tone "high" is reserved for High risk). */
export function Badge({ children, tone = "low", icon: Icon }: { children: ReactNode; tone?: RiskLevel; icon?: LucideIcon }) {
  return (
    <span className={`level level-${tone}`}>
      {Icon && <Icon className="ic" aria-hidden="true" />}
      <span>{children}</span>
    </span>
  );
}

const LEVEL_ICON: Record<RiskLevel, LucideIcon> = { high: TriangleAlert, elevated: CircleAlert, low: CircleMinus };

/** Risk level badge with icon + word + tooltip; pass `level` (API) or `score` (computed). */
export function LevelBadge({ level, score }: { level?: RiskLevel; score?: number }) {
  const lv = level ?? levelOf(score ?? 0);
  const Icon = LEVEL_ICON[lv];
  return (
    <Tooltip content={t("results.level.tip")}>
      <span className={`level level-${lv}`} tabIndex={0}>
        <Icon className="ic" aria-hidden="true" />
        <span>{t(`results.level.${lv}`)}</span>
      </span>
    </Tooltip>
  );
}

/** Horizontal score meter (0..max) in the domain's series color. */
export function Meter({ value, max = 0.5, domain = 6, reveal = true, i = 0 }: { value: number; max?: number; domain?: number; reveal?: boolean; i?: number }) {
  const w = Math.max(2, Math.min(100, (value / max) * 100));
  return (
    <span className="meter" role="img" aria-label={`${pct(value)} out of 100`}>
      <span className={`meter-fill${reveal ? " mo-grow-x" : ""}`} style={{ width: `${w}%`, ["--i" as string]: i, ["--d" as string]: `var(--c-series-${domain || 6})` }} />
    </span>
  );
}

/** Two-part meter: model share (solid) + similar-incident share (lighter), each 0..max of half the score. */
export function SplitMeter({ model, similar, max = 0.5, domain = 6, label }: { model: number; similar: number; max?: number; domain?: number; label: string }) {
  const part = (v: number) => `${Math.max(0, Math.min(100, (v / max) * 100))}%`;
  const d = `var(--c-series-${domain || 6})`;
  return (
    <span className="meter rr-meter-split" role="img" aria-label={label}>
      <span className="meter-fill mo-grow-x" style={{ width: part(model), ["--d" as string]: d }} />
      <span className="meter-fill mo-grow-x" style={{ width: part(similar), ["--d" as string]: d, ["--i" as string]: 1 }} />
    </span>
  );
}

/** Citation chip pointing at an incident id. */
export function Cite({ id, onOpen }: { id: number; onOpen: (id: number) => void }) {
  return (
    <Tooltip content={t("common.details")}>
      <button type="button" className="cite mo-press" onClick={() => onOpen(id)}>
        #{id}
      </button>
    </Tooltip>
  );
}
