// Shared runtime for the animated effects (galaxy, radar, flow, reasoning, stream, graph, field, ticker).
// Ported from design/style-lab/lib/fx/core.js as an ES module: no window globals, no registry; effects are imported.
import { t } from "../i18n";
import type { IncidentMap } from "../api/schemas";

/** Instance returned by an effect's mount(); every method is optional. */
export interface FxInstance {
  update?: (opts: Record<string, unknown>) => void;
  pause?: () => void;
  resume?: () => void;
  destroy?: () => void;
  [extra: string]: unknown;
}

/** Animation loop handle returned by kit.loop(). */
export interface FxLoop {
  pause(): void;
  resume(): void;
  readonly paused: boolean;
  redraw(): void;
  stop(): void;
}

/** HiDPI canvas box returned by kit.canvas(). */
export interface FxCanvas {
  canvas: HTMLCanvasElement;
  ctx: CanvasRenderingContext2D | WebGLRenderingContext | null;
  width: number;
  height: number;
  dpr: number;
  resize(): void;
}

/** Toolkit handed to every effect's mount(). */
export interface FxKit {
  color(name: string, alpha?: number): string;
  rgb01(name: string): [number, number, number];
  font(size?: number, weight?: number): string;
  canvas(opts?: { webgl?: boolean }): FxCanvas;
  loop(draw: (t: number, dt: number) => void): FxLoop;
  pauseButton(target: FxLoop | { paused: boolean; pause(): void; resume(): void }): HTMLButtonElement;
  reduced(): boolean;
  rng(seed?: number): () => number;
}

/** Effect definition: mount(el, opts, kit) returns the live instance. */
export interface FxDef {
  mount(el: HTMLElement, opts: Record<string, unknown>, kit: FxKit): FxInstance | undefined | void;
}

/** Fallback data for effects whose callers pass nothing (the lab read window.DEMO_DATA here). */
export const EMPTY_DATA = Object.freeze({
  latest: [],
  trend: { rows: [], partial_period_end: null },
  assessments: [],
  related: [],
  rerun: null,
});

const mapRef: { current: IncidentMap | null } = { current: null };

/** Share the loaded incident map with effects that look up domains/titles by id (graph, reasoning). */
export function setIncidentMap(map: IncidentMap | null): void {
  mapRef.current = map;
}

/** The incident map last loaded by the app, or null. */
export function getIncidentMap(): IncidentMap | null {
  return mapRef.current;
}

let probeCtx: CanvasRenderingContext2D | null = null;
/** Lazily created 1x1 canvas used to normalize any CSS color to rgba. */
function probe(): CanvasRenderingContext2D | null {
  if (!probeCtx) probeCtx = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  return probeCtx;
}

/** True when motion should rest (OS setting or data-motion="reduced" on an ancestor). */
export function reduced(el?: Element | null): boolean {
  return (
    matchMedia("(prefers-reduced-motion: reduce)").matches || el?.closest?.('[data-motion="reduced"]') != null
  );
}

/** Resolve a CSS custom property (even color-mix) to an rgba() string usable by canvas and WebGL. */
export function color(el: HTMLElement, name: string, alpha = 1): string {
  const raw = getComputedStyle(el).getPropertyValue(name).trim();
  if (!raw) return `rgba(0,0,0,${alpha})`;
  const span = document.createElement("span");
  span.style.color = raw;
  el.appendChild(span);
  const resolved = getComputedStyle(span).color;
  span.remove();
  const p = probe();
  if (!p) return `rgba(0,0,0,${alpha})`;
  p.clearRect(0, 0, 1, 1);
  p.fillStyle = resolved;
  p.fillRect(0, 0, 1, 1);
  const [r, g, b, a] = p.getImageData(0, 0, 1, 1).data;
  return `rgba(${r},${g},${b},${((a / 255) * alpha).toFixed(3)})`;
}

/** Same as color() but returns [r, g, b] in 0..1 for shaders. */
export function rgb01(el: HTMLElement, name: string): [number, number, number] {
  const m = /rgba\((\d+),(\d+),(\d+)/.exec(color(el, name));
  return m ? [Number(m[1]) / 255, Number(m[2]) / 255, Number(m[3]) / 255] : [0, 0, 0];
}

/** Read the font family the element renders with (for canvas text). */
export function font(el: HTMLElement, size = 12, weight = 500): string {
  return `${weight} ${size}px ${getComputedStyle(el).fontFamily}`;
}

/** Create a HiDPI canvas filling `el`. */
export function canvas(el: HTMLElement, { webgl = false } = {}): FxCanvas {
  const c = document.createElement("canvas");
  c.className = "fx-canvas";
  el.appendChild(c);
  const ctx = webgl
    ? c.getContext("webgl", { premultipliedAlpha: false, antialias: true })
    : c.getContext("2d");
  const box: FxCanvas = {
    canvas: c,
    ctx,
    width: 0,
    height: 0,
    dpr: 1,
    resize() {
      const r = el.getBoundingClientRect();
      box.dpr = Math.min(window.devicePixelRatio || 1, 2);
      box.width = Math.max(1, r.width);
      box.height = Math.max(1, r.height);
      c.width = Math.round(box.width * box.dpr);
      c.height = Math.round(box.height * box.dpr);
      c.style.width = `${box.width}px`;
      c.style.height = `${box.height}px`;
      if (!webgl) (ctx as CanvasRenderingContext2D | null)?.setTransform(box.dpr, 0, 0, box.dpr, 0, 0);
    },
  };
  box.resize();
  return box;
}

/** Minimum ms between effect frames (~30 fps; 2 ms slack so 60 Hz displays draw every other frame). */
const FRAME_MS = 1000 / 30 - 2;

/**
 * Animation loop for `el`: calls draw(t, dt) every frame while the element is on screen, the tab is visible,
 * the user has not paused it and motion is allowed. Under reduced motion it draws one still frame.
 */
export function loop(el: HTMLElement, draw: (t: number, dt: number) => void): FxLoop {
  let raf = 0;
  let last = 0;
  let onScreen = true;
  let paused = false;
  const t0 = performance.now();
  const frame = (now: number) => {
    raf = 0;
    // ~30 fps cap: skip display frames that arrive before the budget (dt still spans the real gap).
    if (last && now - last < FRAME_MS) return schedule();
    const dt = Math.min(64, now - (last || now));
    last = now;
    draw((now - t0) / 1000, dt / 1000);
    schedule();
  };
  const schedule = () => {
    if (!raf && onScreen && !paused && !document.hidden && !reduced(el)) raf = requestAnimationFrame(frame);
  };
  const io = new IntersectionObserver(([e]) => {
    onScreen = e.isIntersecting;
    schedule();
  });
  io.observe(el);
  const vis = () => schedule();
  document.addEventListener("visibilitychange", vis);
  draw(0, 0);
  schedule();
  return {
    pause() {
      paused = true;
      if (raf) cancelAnimationFrame(raf);
      raf = 0;
    },
    resume() {
      paused = false;
      last = 0;
      schedule();
    },
    get paused() {
      return paused;
    },
    redraw() {
      draw((performance.now() - t0) / 1000, 0);
    },
    stop() {
      if (raf) cancelAnimationFrame(raf);
      io.disconnect();
      document.removeEventListener("visibilitychange", vis);
    },
  };
}

const SVG_NS = "http://www.w3.org/2000/svg";
/** Build a Lucide-style play or pause icon as DOM nodes (no markup strings). */
function playPauseIcon(play: boolean): SVGSVGElement {
  const svg = document.createElementNS(SVG_NS, "svg");
  for (const [k, v] of Object.entries({
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    "stroke-width": "2",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    class: "ic",
    "aria-hidden": "true",
  }))
    svg.setAttribute(k, v);
  const shapes = play
    ? [["polygon", { points: "6 3 20 12 6 21 6 3" }]]
    : [
        ["rect", { x: "14", y: "4", width: "4", height: "16", rx: "1" }],
        ["rect", { x: "6", y: "4", width: "4", height: "16", rx: "1" }],
      ];
  for (const [tag, attrs] of shapes as [string, Record<string, string>][]) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    svg.appendChild(node);
  }
  return svg;
}

/** Add the standard pause/play button to a continuously animated stage (bottom-right corner). */
export function pauseButton(
  el: HTMLElement,
  target: { paused: boolean; pause(): void; resume(): void },
): HTMLButtonElement {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "fx-pause";
  const set = () => {
    const p = target.paused;
    const label = t(p ? "fx.play" : "fx.pause");
    b.setAttribute("aria-label", label);
    b.title = label;
    b.replaceChildren(playPauseIcon(p));
  };
  b.addEventListener("click", () => {
    if (target.paused) target.resume();
    else target.pause();
    set();
    // Lets layered effects follow this control: el.addEventListener("fx-pause", (e) => e.detail.paused ...).
    el.dispatchEvent(new CustomEvent("fx-pause", { detail: { paused: target.paused } }));
  });
  set();
  if (reduced(el)) b.hidden = true;
  el.appendChild(b);
  return b;
}

/** Seeded pseudo-random generator so every load draws the same picture. */
export function rng(seed = 1): () => number {
  let s = seed >>> 0 || 1;
  return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296;
}

/** Toolkit bound to one element. */
export function kit(el: HTMLElement): FxKit {
  return {
    color: (n, a) => color(el, n, a),
    rgb01: (n) => rgb01(el, n),
    font: (s, w) => font(el, s, w),
    canvas: (o) => canvas(el, o),
    loop: (d) => loop(el, d),
    pauseButton: (target) => pauseButton(el, target),
    reduced: () => reduced(el),
    rng,
  };
}

/** Mount effect `def` on `el` with `opts`; returns the instance (never null). */
export function mountFx(def: FxDef, el: HTMLElement, opts: Record<string, unknown> = {}): FxInstance {
  return def.mount(el, opts, kit(el)) || {};
}
