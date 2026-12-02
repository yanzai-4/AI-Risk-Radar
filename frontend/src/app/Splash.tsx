// First-load splash: real progress over fonts, server health and the overview prefetch; hides once all settle.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { fetchers, qk } from "../api/queries";
import { ProgressBar } from "../components/Feedback";
import { Mark } from "../components/Mark";
import { t, type TextKey } from "../i18n";

const TASKS: TextKey[] = ["splash.fonts", "splash.health", "splash.data"];
/** Hide the splash after this long even if a task hangs (the app handles slow data itself). */
const MAX_SPLASH_MS = 8_000;

/** Full-screen first-load screen; unmounts itself after fading out. */
export function Splash() {
  const qc = useQueryClient();
  const [done, setDone] = useState<boolean[]>([false, false, false]);
  const [gone, setGone] = useState(false);
  const finished = done.every(Boolean);

  useEffect(() => {
    const mark = (k: number) => () => setDone((d) => d.map((v, j) => v || j === k));
    const work = [
      document.fonts?.ready ?? Promise.resolve(),
      qc.fetchQuery({ queryKey: qk.health(), queryFn: ({ signal }) => fetchers.health(signal) }),
      qc.prefetchQuery({ queryKey: qk.overview(), queryFn: ({ signal }) => fetchers.overview(signal) }),
    ];
    work.forEach((p, k) => void Promise.resolve(p).then(mark(k), mark(k)));
    const cap = window.setTimeout(() => setDone([true, true, true]), MAX_SPLASH_MS);
    return () => window.clearTimeout(cap);
  }, [qc]);

  useEffect(() => {
    if (!finished) return;
    const id = window.setTimeout(() => setGone(true), 260);
    return () => window.clearTimeout(id);
  }, [finished]);

  if (gone) return null;
  const k = done.findIndex((v) => !v);
  return (
    <div className={`rr-splash${finished ? " is-done" : ""}`} aria-hidden={finished} aria-busy={!finished}>
      <div className="rr-splash-in">
        <span className="rr-splash-mark">
          <Mark size={56} />
        </span>
        <p className="ts-subheading" translate="no">{t("app.name")}</p>
        <ProgressBar value={done.filter(Boolean).length / TASKS.length} label={t(k < 0 ? "splash.ready" : TASKS[k])} />
      </div>
    </div>
  );
}
