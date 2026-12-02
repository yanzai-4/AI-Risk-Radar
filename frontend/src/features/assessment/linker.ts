// Cross-linked hover: a risk type or an incident hovered anywhere lights up on every stage and list of the page.
// Rows carry data attributes (data-dom, data-inc, data-star, data-hub); one delegated listener drives the effects.
import type { PointerEvent as ReactPointerEvent, RefObject } from "react";
import type { FxInstance } from "../../fx";
import { echarts } from "../../lib/echarts";

/** One galaxy tour stop. */
export type TourStop = { type: "incident"; id: number } | { type: "check" } | { type: "domain"; domain: number };

/** Call effect method `name` when the live instance has it (effects type their extra methods as unknown). */
export function fxCall(inst: FxInstance | null | undefined, name: string, ...args: unknown[]): unknown {
  const fn = inst?.[name];
  return typeof fn === "function" ? fn.apply(inst, args) : undefined;
}

/** Live effect refs a page hands to the linker (any may be empty). */
export interface LinkTargets {
  root: RefObject<HTMLElement | null>;
  galaxy: RefObject<FxInstance | null>;
  radar?: RefObject<FxInstance | null>;
  graphHost?: RefObject<HTMLElement | null>;
  timelineHost?: RefObject<HTMLElement | null>;
  /** Hovering a risk row inside this selector also tours the map to it (Results left panel). */
  tourScope?: string;
}

/** Page-wide highlight controller returned by createLinker(). */
export interface Linker {
  lightDomain(i: number, from?: "radar"): void;
  lightIncident(id: number, toGraph: boolean, tour?: boolean): void;
  graphName(name: string | null): void;
  /** Toggle the pinned risk type; returns it (0 = none). */
  pin(i: number): number;
  readonly pinned: number;
  onPointerOver(e: ReactPointerEvent): void;
  onPointerOut(e: ReactPointerEvent): void;
}

/** Timeline point ids in series order (reads the ECharts option without trusting its shape). */
function timelineIds(option: unknown): number[] {
  if (!option || typeof option !== "object" || !("series" in option) || !Array.isArray(option.series)) return [];
  const data: unknown = option.series[0]?.data;
  if (!Array.isArray(data)) return [];
  return data.map((d: unknown) => (d && typeof d === "object" && "id" in d && typeof d.id === "number" ? d.id : -1));
}

/** ECharts instance on `el` (or on its first child, where the graph effect mounts its chart). */
function chartOf(el: HTMLElement | null | undefined, child = false) {
  const node = child ? el?.firstElementChild : el;
  return node instanceof HTMLElement ? echarts.getInstanceByDom(node) : undefined;
}

/** The linker for one page: light/clear domains and incidents, plus delegated pointer handlers. */
export function createLinker(tg: LinkTargets): Linker {
  let pinned = 0;
  const all = (sel: string) => tg.root.current?.querySelectorAll<HTMLElement>(sel) ?? [];

  function graphName(name: string | null) {
    const chart = chartOf(tg.graphHost?.current, true);
    chart?.dispatchAction({ type: "downplay", seriesIndex: 0 });
    if (name) chart?.dispatchAction({ type: "highlight", seriesIndex: 0, name });
    if (name == null) {
      all("[data-inc].is-lit").forEach((n) => n.classList.remove("is-lit"));
      chartOf(tg.timelineHost?.current)?.dispatchAction({ type: "downplay", seriesIndex: 0 });
    }
  }

  function lightDomain(i: number, from?: "radar") {
    fxCall(tg.galaxy.current, "setDomain", i);
    if (from !== "radar") fxCall(tg.radar?.current, "highlight", i || null);
    all("li[data-dom], .at-lchip, .at-fixgroup").forEach((n) => n.classList.toggle("is-dim", !!i && Number(n.dataset.dom) !== i));
  }

  function lightIncident(id: number, toGraph: boolean, tour = true) {
    const g = tg.galaxy.current;
    if (tour && typeof g?.tourTo === "function") fxCall(g, "tourTo", { type: "incident", id });
    else if (tour) fxCall(g, "focusIncident", id);
    if (toGraph) graphName(`i${id}`);
    const tl = chartOf(tg.timelineHost?.current);
    if (tl) {
      tl.dispatchAction({ type: "downplay", seriesIndex: 0 });
      const k = timelineIds(tl.getOption()).indexOf(id);
      if (k >= 0) tl.dispatchAction({ type: "highlight", seriesIndex: 0, dataIndex: k });
    }
    all("[data-inc]").forEach((n) => n.classList.toggle("is-lit", Number(n.dataset.inc) === id));
  }

  function hover(e: ReactPointerEvent, on: boolean) {
    if (!(e.target instanceof Element)) return;
    const related = e.relatedTarget instanceof Node ? e.relatedTarget : null;
    const inc = e.target.closest<HTMLElement>("[data-star]");
    if (inc) {
      if (inc.contains(related)) return;
      if (on) lightIncident(Number(inc.dataset.star), true, !tg.tourScope || !!inc.closest(tg.tourScope));
      else graphName(null);
      return;
    }
    const hub = e.target.closest<HTMLElement>("[data-hub]");
    if (hub && !hub.contains(related)) graphName(on ? (hub.dataset.hub ?? null) : null);
    const dom = e.target.closest<HTMLElement>("[data-dom]");
    if (!dom || (!on && dom.contains(related))) return;
    if (dom.getAttribute("aria-pressed") === "true") return;
    if (on && tg.tourScope && dom.closest(tg.tourScope)) fxCall(tg.galaxy.current, "tourTo", { type: "domain", domain: Number(dom.dataset.dom) });
    lightDomain(on ? Number(dom.dataset.dom) : pinned);
  }

  return {
    lightDomain,
    lightIncident,
    graphName,
    pin(i) {
      pinned = pinned === i ? 0 : i;
      lightDomain(pinned);
      if (pinned) fxCall(tg.galaxy.current, "tourTo", { type: "domain", domain: pinned });
      return pinned;
    },
    get pinned() {
      return pinned;
    },
    onPointerOver: (e) => hover(e, true),
    onPointerOut: (e) => hover(e, false),
  };
}
