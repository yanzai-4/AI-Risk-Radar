// Small shared pieces of the Assess and Results pages: legend chips, in-view hook, typed text, count-up,
// and the reasoning console that follows the real assessment phases.
import NumberFlow from "@number-flow/react";
import { Check } from "lucide-react";
import { useEffect, useMemo, useState, type RefObject } from "react";
import type { AssessPhase } from "../../api/queries";
import type { AssessmentResult } from "../../api/schemas";
import { DOMAINS, STAGES } from "../../design/tokens";
import { reduced } from "../../fx";
import { t } from "../../i18n";
import { num, pct, rankedRisks, similar } from "../../lib/risk";
import "./parts.css";

/** Contour field intensity at rest and while a check runs; Results starts at the working level so the field continues. */
export const FIELD_REST = 0.2;
export const FIELD_WORKING = 0.6;

/** True once `ref` has scrolled near the viewport (heavy stages mount only then); `mounted` false = element not rendered yet. */
export function useInView(ref: RefObject<Element | null>, margin = "200px", mounted = true): boolean {
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!mounted || !el || seen) return;
    const io = new IntersectionObserver(([e]) => e.isIntersecting && setSeen(true), { rootMargin: margin });
    io.observe(el);
    return () => io.disconnect();
  }, [ref, margin, seen, mounted]);
  return seen;
}

/** Text that types in after `delay` ms at `cps` characters per second (whole text under reduced motion). */
export function useTyped(text: string, delay = 0, cps = 140): string {
  const [typed, setTyped] = useState({ text: "", n: 0 });
  const still = reduced();
  useEffect(() => {
    if (still) return;
    let raf = 0;
    const start = performance.now() + delay;
    const tick = (now: number) => {
      const k = Math.min(text.length, Math.max(0, Math.floor(((now - start) / 1000) * cps)));
      setTyped({ text, n: k });
      if (k < text.length) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [text, delay, cps, still]);
  if (still) return text;
  return typed.text === text ? text.slice(0, typed.n) : "";
}

/** Whole-number count-up from 0 to `value` after `delay` ms (NumberFlow; static under reduced motion). */
export function CountUp({ value, delay = 0, className }: { value: number; delay?: number; className?: string }) {
  const [shown, setShown] = useState(() => (reduced() ? value : 0));
  useEffect(() => {
    const id = window.setTimeout(() => setShown(value), reduced() ? 0 : delay);
    return () => window.clearTimeout(id);
  }, [value, delay]);
  return <NumberFlow className={className} value={shown} locales="en-US" respectMotionPreference />;
}

/** Split a description into short word tokens (what the console shows as "read"). */
export function tokenize(text: string): string[] {
  return text.toLowerCase().match(/[a-z0-9']+|[^\sa-z0-9']/g) ?? [];
}

const STEP_PHASES = STAGES.slice(0, 5);

/**
 * Reasoning console over the stage. Steps follow the real phase of the running check; when the answer is in,
 * each step shows what came back (matches, top risk, headline).
 */
export function WorkingConsole({
  description,
  phase,
  elapsedMs,
  result,
  preview = null,
  incidents,
  titles,
}: {
  description: string;
  phase: AssessPhase;
  elapsedMs: number;
  result: AssessmentResult | null;
  /** The answer when it is in but its phases are still playing (fills step details; `result` marks done). */
  preview?: AssessmentResult | null;
  incidents: number;
  titles: string[];
}) {
  const tokens = useMemo(() => tokenize(description), [description]);
  const k = result ? STEP_PHASES.length : Math.max(0, STEP_PHASES.indexOf(phase as (typeof STEP_PHASES)[number]));
  const [tick, setTick] = useState(0);
  const still = reduced();
  useEffect(() => {
    if (still || result) return;
    const id = window.setInterval(() => setTick((x) => x + 1), 110);
    return () => window.clearInterval(id);
  }, [still, result]);
  const data = result ?? preview;
  const top = data ? rankedRisks(data)[0] : undefined;
  const matches = data ? similar(data) : [];
  const typed = useTyped(k === 4 && data ? (data.summary?.headline ?? "") : "", 150, 80);
  const meta = [
    t("fx.reasoning.tokens", { count: tokens.length }),
    t("fx.reasoning.vectorDone"),
    data ? t("fx.reasoning.matches", { count: matches.length }) : t("fx.reasoning.scanned", { total: num(incidents) }),
    top ? t("fx.reasoning.top", { name: t(`domain.${top.i}.short`), score: pct(top.score) }) : "",
    data?.summary?.headline ?? "",
  ];
  const seconds = (elapsedMs / 1000).toFixed(1);

  /** Live body of the running step. */
  const body = (j: number) => {
    if (j === 0)
      return (
        <>
          <p className="assess-con-txt">{description.slice(0, 220)}{description.length > 220 ? "…" : ""}</p>
          <div className="assess-con-chips" aria-hidden="true">
            {tokens.slice(0, 18).map((w, i) => (
              <span key={i} className="assess-con-chip" style={{ ["--i" as string]: i }}>{w}</span>
            ))}
          </div>
          <p className="assess-con-cap tabular">{t("fx.reasoning.tokens", { count: tokens.length })}</p>
        </>
      );
    if (j === 1)
      return (
        <>
          <div className="assess-con-vec" aria-hidden="true">
            {Array.from({ length: 96 }, (_, i) => (
              <span key={i} style={{ ["--i" as string]: i % 24, ["--r" as string]: ((i * 37) % 11) / 10 }} />
            ))}
          </div>
          <p className="assess-con-cap">{t("fx.reasoning.vector")}</p>
        </>
      );
    if (j === 2) {
      const scanned = Math.round(Math.min(1, Math.max(0, (elapsedMs - 2600) / 2400)) * incidents);
      return (
        <>
          <p className="assess-con-big tabular">
            {num(still ? incidents : scanned)} <span className="assess-con-cap">{t("fx.reasoning.scanned", { total: num(incidents) })}</span>
          </p>
          <p className="assess-con-flick" aria-hidden="true">{titles.length ? titles[(tick * 7) % titles.length] : ""}</p>
        </>
      );
    }
    if (j === 3)
      return (
        <div className="assess-con-bars" aria-hidden="true">
          {DOMAINS.map((d) => (
            <span key={d} className="assess-con-bar" style={{ ["--d" as string]: `var(--c-stage-series-${d})`, ["--i" as string]: d }} />
          ))}
        </div>
      );
    return (
      <p className="assess-con-txt">
        {typed}
        <span className="assess-con-caret" aria-hidden="true" />
      </p>
    );
  };

  return (
    <div className="assess-con" aria-live="polite">
      <div className="assess-con-head">
        <span className="ts-label">{t(result ? "fx.reasoning.done" : "fx.reasoning.title")}</span>
        <span className="assess-con-time tabular">{t("assess.working.elapsed", { s: seconds })}</span>
      </div>
      <ol className="assess-con-list">
        {STEP_PHASES.map((s, j) => {
          const state = j < k ? "ok" : j === k ? "on" : "wait";
          return (
            <li key={s} className={`assess-con-step is-${state}`}>
              <div className="assess-con-row">
                <span className="assess-con-ico" aria-hidden="true">{state === "ok" ? <Check className="ic" /> : <i />}</span>
                <span className="assess-con-lbl">{t(`fx.reasoning.s${j + 1}`)}</span>
                {state === "ok" && <span className="assess-con-meta">{meta[j]}</span>}
              </div>
              {state === "on" && <div className="assess-con-body">{body(j)}</div>}
            </li>
          );
        })}
      </ol>
      {result && (
        <ul className="assess-con-matches">
          {matches.slice(0, 4).map((m) => (
            <li key={m.incident_id}>
              <span className="tabular assess-con-id">#{m.incident_id}</span>
              <span className="at-clamp">{m.title}</span>
              <span className="tabular">{t("fx.reasoning.match", { pct: pct(m.score) })}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
