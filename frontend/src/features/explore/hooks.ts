// Small hooks for the explore pages: debounced values, keyset accumulation, error toasts.
import { useCallback, useEffect, useRef, useState } from "react";
import { notifyError } from "../../app/toast";

/** Return `value` after it stopped changing for `ms`. */
export function useDebounced<T>(value: T, ms = 250): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = window.setTimeout(() => setV(value), ms);
    return () => window.clearTimeout(id);
  }, [value, ms]);
  return v;
}

/** Stable callback that runs `fn` once calls stopped for `ms` (latest `fn` and args win; cancelled on unmount). */
export function useDebouncedCallback<A extends unknown[]>(fn: (...args: A) => void, ms = 300): (...args: A) => void {
  const latest = useRef(fn);
  useEffect(() => {
    latest.current = fn;
  });
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  return useCallback((...args: A) => {
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => latest.current(...args), ms);
  }, [ms]);
}

/** One keyset page as returned by the list endpoints. */
interface KeysetPage<T> {
  items: T[];
  next_cursor: number | null;
}

/**
 * Accumulate keyset pages: `cursor` is the page being shown; call `more()` to load the next one.
 * `resetKey` (the serialized filters) clears the list and goes back to the first page.
 */
export function useKeyset<T>(resetKey: string) {
  const [state, setState] = useState<{ key: string; cursor: number | undefined; items: T[]; loadedFor: number | null | undefined }>({
    key: resetKey,
    cursor: undefined,
    items: [],
    loadedFor: null,
  });
  const current = state.key === resetKey ? state : { key: resetKey, cursor: undefined, items: [] as T[], loadedFor: null };
  if (current !== state) setState(current);

  /** Feed the latest (non-placeholder) page for the current cursor. */
  const accept = (page: KeysetPage<T> | undefined, isPlaceholder: boolean) => {
    if (!page || isPlaceholder || current.loadedFor === current.cursor) return;
    setState({ ...current, items: current.cursor == null ? page.items : [...current.items, ...page.items], loadedFor: current.cursor });
  };
  const more = (next: number | null | undefined) => {
    if (next != null) setState({ ...current, cursor: next });
  };
  return { cursor: current.cursor, items: current.items, ready: current.loadedFor === current.cursor, accept, more };
}

/** Toast an error once per failure (`retry` re-runs the query). */
export function useErrorToast(error: unknown, retry: () => void) {
  const last = useRef<unknown>(null);
  useEffect(() => {
    if (error && error !== last.current) notifyError(error, retry);
    last.current = error;
  }, [error, retry]);
}
