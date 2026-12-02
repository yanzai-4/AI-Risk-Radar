// Health monitor: polls /health (30 s healthy, 5 s failing); after 2 failures shows the banner and moves to
// /offline?from=<path>; on recovery toasts "Back online" and returns. Also tracks the browser's online flag.
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { OctagonAlert, WifiOff } from "lucide-react";
import { fetchers, qk } from "../api/queries";
import { t } from "../i18n";
import { initialHealth, nextHealth, pollDelay, type HealthState } from "./healthMachine";
import { safeReturnPath } from "./params";
import { notify } from "./toast";

/** Health as seen by the UI. */
export interface HealthInfo extends HealthState {
  browserOnline: boolean;
}

const Ctx = createContext<HealthInfo>({ ...initialHealth, browserOnline: true });

/** Current health (status, API version, browser online flag). */
export function useHealthStatus(): HealthInfo {
  return useContext(Ctx);
}

/** Track navigator.onLine. */
function useBrowserOnline(): boolean {
  const [online, setOnline] = useState(() => navigator.onLine);
  useEffect(() => {
    const up = () => setOnline(true);
    const down = () => setOnline(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    return () => {
      window.removeEventListener("online", up);
      window.removeEventListener("offline", down);
    };
  }, []);
  return online;
}

/** Runs the poll loop and provides health to the tree; must sit inside the router. */
export function HealthMonitor({ children }: { children: ReactNode }) {
  const [state, setState] = useState<HealthState>(initialHealth);
  const stateRef = useRef(state);
  const navigate = useNavigate();
  const location = useLocation();
  const locRef = useRef(location);
  useEffect(() => {
    locRef.current = location;
  }, [location]);
  const qc = useQueryClient();
  const browserOnline = useBrowserOnline();
  const kick = useRef<() => void>(() => {});

  useEffect(() => {
    let timer = 0;
    let ctrl: AbortController | null = null;
    let stopped = false;
    const poll = async () => {
      const c = new AbortController();
      ctrl = c;
      let result: { ok: true; version: string } | { ok: false };
      try {
        // Own request per poll: sharing the query cache let a poll await another poll's cancelled fetch
        // (StrictMode remount, kick) and count that cancellation as a server failure.
        const h = await fetchers.health(c.signal);
        qc.setQueryData(qk.health(), h);
        result = { ok: true, version: h.version };
      } catch {
        // A poll we aborted ourselves (kick/unmount) says nothing about the server.
        if (stopped || c.signal.aborted) return;
        result = { ok: false };
      }
      if (stopped) return;
      const { state: next, effect } = nextHealth(stateRef.current, result);
      stateRef.current = next;
      setState(next);
      const loc = locRef.current;
      if (effect === "wentDown" && loc.pathname !== "/offline") {
        navigate(`/offline?from=${encodeURIComponent(loc.pathname + loc.search + loc.hash)}`, { replace: false });
      } else if (effect === "recovered") {
        notify("success", t("toast.backOnline"), { id: "back-online" });
        if (loc.pathname === "/offline") {
          navigate(safeReturnPath(new URLSearchParams(loc.search).get("from")), { replace: true });
        }
        void qc.invalidateQueries({ predicate: (q) => q.state.status === "error" });
      }
      timer = window.setTimeout(poll, pollDelay(next));
    };
    kick.current = () => {
      window.clearTimeout(timer);
      ctrl?.abort();
      void poll();
    };
    void poll();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      ctrl?.abort();
    };
  }, [qc, navigate]);

  // Coming back online in the browser: check the server right away.
  const wasOnline = useRef(browserOnline);
  useEffect(() => {
    if (browserOnline && !wasOnline.current) kick.current();
    wasOnline.current = browserOnline;
  }, [browserOnline]);

  return <Ctx.Provider value={{ ...state, browserOnline }}>{children}</Ctx.Provider>;
}

/** Top banner while the server is unreachable or the browser is offline. */
export function OfflineBanner() {
  const { status, browserOnline } = useHealthStatus();
  if (!browserOnline)
    return (
      <div className="rr-banner" role="alert">
        <WifiOff className="ic" aria-hidden="true" />
        {t("banner.browserOffline")}
      </div>
    );
  if (status === "down")
    return (
      <div className="rr-banner" role="alert">
        <OctagonAlert className="ic" aria-hidden="true" />
        {t("banner.offline")}
      </div>
    );
  return null;
}
