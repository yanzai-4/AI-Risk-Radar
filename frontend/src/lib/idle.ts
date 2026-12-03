// Browser-safe scheduling helpers: Safari (incl. iOS) lacks requestIdleCallback and older iOS lacks Promise.withResolvers.

/** Run `cb` when the browser is idle (or after `timeout` ms); returns a cancel function. Falls back to setTimeout. */
export function onIdle(cb: () => void, timeout = 1000): () => void {
  if (typeof window !== "undefined" && typeof window.requestIdleCallback === "function") {
    const id = window.requestIdleCallback(cb, { timeout });
    return () => window.cancelIdleCallback(id);
  }
  const id = setTimeout(cb, Math.min(timeout, 200));
  return () => clearTimeout(id);
}

/** A promise with its resolve/reject exposed (Promise.withResolvers without needing Safari 17.4+). */
export function deferred<T>(): { promise: Promise<T>; resolve: (value: T) => void; reject: (reason?: unknown) => void } {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}
