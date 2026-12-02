// View transitions: route changes (router patch) and in-page morphs (Check → working). CSS lives in design/motion.css.
import { flushSync } from "react-dom";
import type { DataRouter, RouterNavigateOptions, To } from "react-router";

let running: Promise<void> = Promise.resolve();
if (typeof document !== "undefined" && "startViewTransition" in document) {
  const start = document.startViewTransition.bind(document);
  document.startViewTransition = ((arg: Parameters<typeof start>[0]) => {
    const vt = start(arg);
    running = vt.finished.catch(() => undefined);
    return vt;
  }) as typeof document.startViewTransition;
}

/** Resolves once the current view transition (if any) has finished; heavy effect setup waits for it. */
export const transitionSettled = (): Promise<void> => running;

/** True when the browser has the View Transitions API. */
export const canViewTransition = (): boolean => typeof document !== "undefined" && "startViewTransition" in document;

/** Run a React state `update` as an in-page view transition (named parts morph, page crossfades); plain update otherwise. */
export function morph(update: () => void): void {
  if (!canViewTransition()) return update();
  const root = document.documentElement;
  root.classList.add("vt-local");
  const vt = document.startViewTransition(() => flushSync(update));
  void vt.finished.finally(() => root.classList.remove("vt-local"));
}

/** Pathname a navigation target resolves to (null for history steps). */
function targetPath(to: To | number | null): string | null {
  if (typeof to === "number" || to == null) return null;
  const path = typeof to === "string" ? to : to.pathname;
  return path ? new URL(path, window.location.href).pathname : window.location.pathname;
}

/** Make every navigation that changes the path a view transition (query-only changes such as filters stay instant). */
export function withViewTransitions(router: DataRouter): DataRouter {
  if (!canViewTransition()) return router;
  const navigate = router.navigate.bind(router);
  /** Router navigate that adds `viewTransition` when the path changes. */
  function patched(to: number): Promise<void>;
  function patched(to: To | null, opts?: RouterNavigateOptions): Promise<void>;
  function patched(to: To | number | null, opts?: RouterNavigateOptions): Promise<void> {
    if (typeof to === "number") return navigate(to);
    const path = targetPath(to);
    const change = path != null && path !== window.location.pathname;
    return navigate(to, change ? { viewTransition: true, ...opts } : opts);
  }
  router.navigate = patched;
  return router;
}
