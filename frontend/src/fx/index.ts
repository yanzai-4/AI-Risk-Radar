// Effect registry and the React hook that mounts, updates and destroys effects. Effects load on demand.
import { useEffect, useRef, type DependencyList, type RefObject } from "react";
import { mountFx, type FxDef, type FxInstance } from "./core";

export { getIncidentMap, reduced, setIncidentMap, type FxInstance } from "./core";
export { placeCheck } from "./galaxyData";

/** Lazy loaders for the twelve effects (each becomes its own chunk). */
const loaders = {
  galaxy: () => import("./galaxy.js").then((m) => m.galaxy as FxDef),
  radar: () => import("./radar.js").then((m) => m.radar as FxDef),
  flow: () => import("./flow.js").then((m) => m.flow as FxDef),
  reasoning: () => import("./reasoning.js").then((m) => m.reasoning as FxDef),
  stream: () => import("./stream.js").then((m) => m.stream as FxDef),
  graph: () => import("./graph.js").then((m) => m.graph as FxDef),
  field: () => import("./field.js").then((m) => m.field as FxDef),
  ticker: () => import("./ticker.js").then((m) => m.ticker as FxDef),
  backdrop: () => import("./backdrop").then((m) => m.backdrop),
  worlddots: () => import("./worlddots.js").then((m) => m.worlddots as FxDef),
  swarm: () => import("./swarm.js").then((m) => m.swarm as FxDef),
  lineage: () => import("./lineage.js").then((m) => m.lineage as FxDef),
} as const;

/** Name of an available effect. */
export type FxName = keyof typeof loaders;

/** Load an effect definition (for imperative use outside React). */
export const loadFx = (name: FxName): Promise<FxDef> => loaders[name]();

/**
 * Mount effect `name` on `ref.current` while `enabled`; remount when `deps` change, call instance.update(opts)
 * when only `opts` changes, destroy on unmount. Returns a ref to the live instance (null until loaded).
 * Pass `opts: null` to keep the effect unmounted (e.g. data still loading).
 */
export function useEffectFx(
  name: FxName,
  ref: RefObject<HTMLElement | null>,
  opts: Record<string, unknown> | null,
  deps: DependencyList = [],
): RefObject<FxInstance | null> {
  const inst = useRef<FxInstance | null>(null);
  const latest = useRef(opts);
  useEffect(() => {
    latest.current = opts;
  });
  const ready = opts != null;

  useEffect(() => {
    const el = ref.current;
    if (!el || !ready) return;
    let cancelled = false;
    loaders[name]().then((def) => {
      if (cancelled || !latest.current) return;
      inst.current = mountFx(def, el, latest.current);
    });
    return () => {
      cancelled = true;
      inst.current?.destroy?.();
      inst.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- remount only on name/ready/explicit deps
  }, [name, ready, ref, ...deps]);

  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    if (opts && inst.current?.update) inst.current.update(opts);
  }, [opts]);

  return inst;
}
