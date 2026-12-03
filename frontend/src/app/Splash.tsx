// First-load splash: the radar mark alone shows real progress (fonts, server health, overview prefetch) by lighting
// its ring segments; a soft sweep runs while waiting. When ready the ring completes, pulses once and the mark glides
// into the header brand mark while the splash fades. Reduced motion: static mark, quick fade.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { fetchers, qk } from "../api/queries";
import { Mark } from "../components/Mark";
import { MOTION, prefersReducedMotion } from "../design/tokens";
import { t } from "../i18n";

const TASKS = 3;
const SEGMENTS = 7;
/** Hide the splash after this long even if a task hangs (the app handles slow data itself). */
const MAX_SPLASH_MS = 8_000;

/** Full-screen first-load screen; unmounts itself after the mark lands in the header. */
export function Splash() {
  const qc = useQueryClient();
  const [done, setDone] = useState<boolean[]>([false, false, false]);
  const [stage, setStage] = useState<"load" | "fly" | "gone">("load");
  const [fly, setFly] = useState<CSSProperties | undefined>(undefined);
  const mark = useRef<HTMLSpanElement>(null);
  const finished = done.every(Boolean);

  useEffect(() => {
    const markDone = (k: number) => () => setDone((d) => d.map((v, j) => v || j === k));
    const work = [
      document.fonts?.ready ?? Promise.resolve(),
      qc.fetchQuery({ queryKey: qk.health(), queryFn: ({ signal }) => fetchers.health(signal) }),
      qc.prefetchQuery({ queryKey: qk.overview(), queryFn: ({ signal }) => fetchers.overview(signal) }),
    ];
    work.forEach((p, k) => void Promise.resolve(p).then(markDone(k), markDone(k)));
    const cap = window.setTimeout(() => setDone([true, true, true]), MAX_SPLASH_MS);
    return () => window.clearTimeout(cap);
  }, [qc]);

  useEffect(() => {
    if (!finished) return;
    const still = prefersReducedMotion();
    const timers: number[] = [];
    const later = (ms: number, f: () => void) => timers.push(window.setTimeout(f, ms));
    // ring completes + pulse (derived below), then glide into the header mark (FLIP onto its rect) as the splash fades
    later(still ? 0 : MOTION.panel, () => {
      const from = mark.current?.getBoundingClientRect();
      const to = document.querySelector(".at-brand .at-mark")?.getBoundingClientRect();
      if (from && to && !still) {
        const s = to.width / from.width;
        setFly({ transform: `translate(${to.left + to.width / 2 - (from.left + from.width / 2)}px, ${to.top + to.height / 2 - (from.top + from.height / 2)}px) scale(${s})` });
      }
      setStage("fly");
    });
    later((still ? 0 : MOTION.panel) + (still ? MOTION.base : MOTION.page), () => setStage("gone"));
    return () => timers.forEach((id) => window.clearTimeout(id));
  }, [finished]);

  if (stage === "gone") return null;
  const filled = finished ? SEGMENTS : Math.round((done.filter(Boolean).length / TASKS) * SEGMENTS);
  return (
    <div className={`rr-splash is-${finished && stage === "load" ? "pulse" : stage}`} role="status" aria-busy={!finished}>
      <span className="sr-only">{t(finished ? "splash.ready" : "splash.label")}</span>
      <div className="rr-splash-in" aria-hidden="true">
        <span ref={mark} className="rr-splash-mark" style={fly}>
          <Mark size={64} filled={filled} />
        </span>
        <p className="ts-subheading rr-splash-name" translate="no">{t("app.name")}</p>
      </div>
    </div>
  );
}
