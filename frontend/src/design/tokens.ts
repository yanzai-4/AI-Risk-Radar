// Typed design tokens for JS (effects, charts, timers). CSS stays the source of truth: colors.css, motion.css.

/** Color roles defined in colors.css (`--c-*`). */
export type ColorRole =
  | "bg" | "surface" | "surface-2" | "surface-inverse" | "text" | "text-muted" | "text-inverse" | "border"
  | "border-strong" | "accent" | "accent-ink" | "accent-hover" | "accent-soft" | "accent-line" | "focus"
  | "info" | "info-soft" | "success" | "success-soft" | "success-text" | "caution" | "caution-soft" | "caution-text"
  | "critical" | "critical-soft" | "critical-text" | "critical-ink" | "hover" | "press" | "grid" | "skeleton"
  | "scrim" | "shell" | "shell-text" | "shell-muted" | "shadow"
  | `series-${SeriesIndex}`
  | "stage" | "stage-2" | "stage-text" | "stage-muted" | "stage-line" | "glow" | "stage-critical" | "stage-caution"
  | "stage-unlabeled" | "unlabeled" | `stage-series-${SeriesIndex}`;

/** One series per MIT risk domain (1-7). */
export type SeriesIndex = 1 | 2 | 3 | 4 | 5 | 6 | 7;
/** MIT risk domain numbers in display order. */
export const DOMAINS: readonly SeriesIndex[] = [1, 2, 3, 4, 5, 6, 7];

/** Status tones shared by notes, toasts and banners; `critical` is the one reserved warning color. */
export type Tone = "info" | "success" | "caution" | "critical";

/** Pipeline stages shown on the rail, in order. */
export const STAGES = ["describe", "embed", "search", "score", "explain", "act"] as const;
export type Stage = (typeof STAGES)[number];

/** CSS custom property name for a color role. */
export const cssVar = (role: ColorRole): string => `--c-${role}`;

/** Resolve a color role to its computed value on `el` (default: the document root). */
export function readColor(role: ColorRole, el: Element = document.documentElement): string {
  return getComputedStyle(el).getPropertyValue(cssVar(role)).trim();
}

/** Motion durations in ms (mirror motion.css `--m-*`). */
export const MOTION = {
  press: 90,
  fast: 120,
  base: 180,
  panel: 320,
  move: 360,
  page: 520,
  pageOut: 200,
  beat: 450,
  reveal: 600,
  count: 900,
  toast: 4500,
} as const;

/** Easing curves (mirror motion.css `--e-*`) as cubic-bezier arrays for motion/JS animations. */
export const EASE = {
  out: [0.16, 1, 0.3, 1],
  ui: [0.2, 0.8, 0.2, 1],
  move: [0.65, 0, 0.35, 1],
  in: [0.4, 0, 1, 1],
} as const;

/** True when the user asked for reduced motion. */
export function prefersReducedMotion(): boolean {
  return typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;
}
