// Thin top progress bar while a route (lazy chunk or loader) is loading.
import { useEffect, useState } from "react";
import { useNavigation } from "react-router";

/** Route-change progress bar: eases toward 90% while loading, completes and fades when done. */
export function RouteProgress() {
  const busy = useNavigation().state !== "idle";
  const [p, setP] = useState(0);
  useEffect(() => {
    if (busy) {
      const id = window.setInterval(() => setP((v) => Math.min(0.9, Math.max(0.15, v + (0.9 - v) * 0.15))), 100);
      return () => window.clearInterval(id);
    }
    const done = window.setTimeout(() => setP((v) => (v > 0 ? 1 : 0)), 0);
    const reset = window.setTimeout(() => setP(0), 300);
    return () => {
      window.clearTimeout(done);
      window.clearTimeout(reset);
    };
  }, [busy]);
  return (
    <div className="rr-route-progress" aria-hidden="true">
      <span style={{ transform: `scaleX(${p})`, opacity: p > 0 && p < 1 ? 1 : 0 }} />
    </div>
  );
}
