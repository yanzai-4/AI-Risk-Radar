// Assess (route /): a still contour pattern behind the centered description card, examples, recent checks, the
// newest-incident ticker and headline counts. Submitting runs a real check with a phase-driven reasoning console,
// then opens its results.
import { CornerDownRight, History, RotateCw, ScanSearch, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { fetchers, qk, useCreateAssessment, useIncidentMap, useIncidents, useOverview } from "../../api/queries";
import type { AssessmentResult } from "../../api/schemas";
import { useRailControl } from "../../app/rail";
import { morph } from "../../app/transition";
import { notify, notifyError } from "../../app/toast";
import { Button, Chip, Dialog, EmptyState, Kbd, Kpi, Note, PhasedProgress, ProgressBar } from "../../components";
import { MOTION, prefersReducedMotion, STAGES } from "../../design/tokens";
import { useEffectFx } from "../../fx";
import { flowBurst } from "../../fx/burst";
import { t } from "../../i18n";
import { date, rankedRisks } from "../../lib/risk";
import { useRecentChecks } from "../../lib/storage";
import { descriptionProblem, MAX_DESCRIPTION, newestIncidents, placeOnMap } from "../../features/assessment/logic";
import { fxCall } from "../../features/assessment/linker";
import { FIELD_REST, FIELD_WORKING, WorkingConsole } from "../../features/assessment/parts";
import { prevIdFrom } from "../../features/assessment/logic";
import { onIdle } from "../../lib/idle";
import "./assess.css";

const EXAMPLES = ["hr", "triage", "school"] as const;
const PHASES = STAGES.slice(0, 5).map((id, k) => ({ id, label: t(`fx.reasoning.s${k + 1}`) }));
/** Waits longer than this show the calm "Still working" note. */
const SLOW_MS = 15_000;
/** Minimum time each reasoning phase stays on screen (reading, numbers, search, scoring, summary), so fast (cached)
 * answers stay readable; each is long enough for that step's inner animation and the map build to finish. */
const PHASE_MIN_MS = [900, 1100, 1600, 1600, 1400];
const PHASE_MIN_REDUCED_MS = 250;

/** Warm what Results needs on landing: the incident map, the Results chunk and the galaxy effect. */
function prefetchResults(qc: ReturnType<typeof useQueryClient>): void {
  void qc.prefetchQuery({ queryKey: qk.incidentMap(), queryFn: ({ signal }) => fetchers.incidentMap(signal), staleTime: Infinity });
  void import("../results/ResultsPage");
  void import("../../fx/galaxy.js");
}

/** Hero's lower band (where the stage hands data to and from the sections below). */
function heroBand(hero: HTMLElement | null): DOMRect[] {
  const r = hero?.getBoundingClientRect();
  return r ? [new DOMRect(r.left + r.width * 0.05, r.bottom - Math.min(220, r.height * 0.35), r.width * 0.9, Math.min(200, r.height * 0.3))] : [];
}

/** Where the lower half lands when it expands again (the band right under the hero). */
function belowHero(hero: HTMLElement | null): DOMRect[] {
  const r = hero?.getBoundingClientRect();
  return r ? [new DOMRect(r.left + r.width * 0.08, r.bottom + 24, r.width * 0.84, 360)] : [];
}

/** Starting text: router state (Edit description) or ?describe= (incident pages), capped at the limit. */
function initialText(state: unknown, param: string | null): string {
  const fromState = state && typeof state === "object" && "describe" in state && typeof state.describe === "string" ? state.describe : null;
  return (fromState ?? param ?? "").slice(0, MAX_DESCRIPTION);
}

/** Assess page. */
export default function AssessPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [params] = useSearchParams();
  const [text, setText] = useState(() => initialText(location.state, params.get("describe")));
  const [showError, setShowError] = useState(false);
  const [failed, setFailed] = useState(false);
  const [done, setDone] = useState<AssessmentResult | null>(null);
  const [engaged, setEngaged] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [confirmClear, setConfirmClear] = useState(false);
  const run = useCreateAssessment();
  const runToken = useRef(0);
  const started = useRef(0);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const root = useRef<HTMLDivElement>(null);
  const lower = useRef<HTMLDivElement>(null);
  const hero = useRef<HTMLElement>(null);
  const fieldHost = useRef<HTMLDivElement>(null);
  const tickerHost = useRef<HTMLDivElement>(null);

  const qc = useQueryClient();
  useEffect(() => onIdle(() => prefetchResults(qc), 2000), [qc]);
  const overview = useOverview();
  const latestQ = useIncidents({ limit: 60 });
  const recent = useRecentChecks();

  useEffect(() => {
    document.title = `${t("nav.assess")} · ${t("app.name")}`;
  }, []);

  const openIncident = useCallback((id: number) => navigate(`/library/incidents/${id}`), [navigate]);
  const field = useEffectFx("field", fieldHost, useMemo(() => ({ kind: "contour", dense: true, intensity: FIELD_REST }), []));
  const latest = useMemo(() => newestIncidents(latestQ.data?.items ?? [], 20), [latestQ.data]);
  useEffectFx("ticker", tickerHost, useMemo(() => (latest.length ? { items: latest, onStage: false, onPick: openIncident } : null), [latest, openIncident]), [latest]);
  
  const working = engaged || done != null;
  useEffect(() => {
    fxCall(field.current, "update", { intensity: working ? FIELD_WORKING : FIELD_REST });
  }, [working, field]);
  // Shown phase steps forward no faster than PHASE_MIN_MS per phase and never ahead of the real one; once the answer
  // is in, the remaining phases play out at that pace (slow answers add only the current phase's remainder).
  const still = prefersReducedMotion();
  const LAST = PHASES.length - 1;
  const [shownK, setShownK] = useState(0);
  const [answer, setAnswer] = useState<AssessmentResult | null>(null);
  const step = useRef({ k: 0, since: 0, real: 0, answer: null as AssessmentResult | null, token: 0 });
  const realK = run.phase === "act" ? LAST : Math.max(0, PHASES.findIndex((p) => p.id === run.phase));
  useEffect(() => {
    step.current.real = realK;
    step.current.answer = answer;
  }, [realK, answer]);
  const pacing = engaged && !done;
  useEffect(() => {
    if (!pacing) return;
    const id = window.setInterval(() => {
      const now = performance.now();
      const s = step.current;
      setElapsed(now - started.current);
      if (now - s.since < (still ? PHASE_MIN_REDUCED_MS : PHASE_MIN_MS[s.k])) return;
      if (s.k < (s.answer ? LAST : s.real)) {
        s.k++;
        s.since = now;
        setShownK(s.k);
      } else if (s.answer && s.k === LAST) {
        const a = s.answer;
        const token = s.token;
        setDone(a);
        window.setTimeout(() => {
          if (token === runToken.current) navigate(`/checks/${a.assessment_id}`, { state: { prevId: prevIdFrom(location.state), landed: true } });
        }, prefersReducedMotion() ? 150 : MOTION.beat);
      }
    }, 100);
    return () => window.clearInterval(id);
  }, [pacing, still, LAST, navigate, location.state]);
  const shown = PHASES[shownK].id;

  // Star map builds on the right in step with the phases, ending in the exact framing Results starts from.
  const mapQ = useIncidentMap();
  const galaxyHost = useRef<HTMLDivElement>(null);
  const gMap = useMemo(() => (mapQ.data ? { ...mapQ.data, checks: [] } : null), [mapQ.data]);
  // Pre-build the star map's heavy parts in idle slices while the user types, so mounting it on submit is cheap.
  useEffect(() => {
    if (!mapQ.data) return;
    let cancel = () => {};
    let live = true;
    void import("../../fx/galaxy.js").then((m) => {
      if (live) cancel = m.warmGalaxy(mapQ.data, (cb: () => void) => onIdle(cb, 2000));
    });
    return () => {
      live = false;
      cancel();
    };
  }, [mapQ.data]);
  const gCheck = useMemo(() => (gMap && answer ? placeOnMap(gMap, answer) : null), [gMap, answer]);
  // Scoring phase: the top 3 risk territories light up in their bar colors, brighter for higher scores.
  const glow = useMemo(() => {
    const top = answer ? rankedRisks(answer).slice(0, 3) : [];
    const max = top[0]?.score || 1;
    return top.length ? Object.fromEntries(top.map((r) => [r.i, r.score / max])) : null;
  }, [answer]);
  useEffectFx(
    "galaxy",
    galaxyHost,
    useMemo(
      () =>
        working && gMap
          ? {
              map: gMap,
              check: shownK >= 2 ? gCheck : null,
              build: done ? LAST : shownK,
              glow: shownK === 3 && !done ? glow : null,
              flyIn: false,
              mode: "focus",
              labels: true,
              fit: "cover",
              padding: matchMedia("(min-width: 901px)").matches ? { left: 452 } : undefined,
              interactive: false,
              autopilot: false,
            }
          : null,
      [working, gMap, gCheck, shownK, done, glow, LAST],
    ),
  );

  useRailControl({ active: done ? "act" : working ? shown : null, playing: working });

  const problem = descriptionProblem(text);
  const submit = () => {
    if (problem || working) {
      setShowError(!!problem);
      if (problem) textarea.current?.focus();
      return;
    }
    prefetchResults(qc);
    const description = text;
    const token = ++runToken.current;
    // eslint-disable-next-line react/purity -- submit runs from the form handler, not during render
    started.current = performance.now();
    step.current = { ...step.current, k: 0, since: started.current, answer: null, token };
    // The lower half's cards dissolve into dashes that stream up into the stage while it collapses.
    flowBurst([...(lower.current?.querySelectorAll(".assess-lower-in > section > *") ?? [])].map((n) => n.getBoundingClientRect()), heroBand(hero.current));
    morph(() => {
      setFailed(false);
      setElapsed(0);
      setShownK(0);
      setAnswer(null);
      setEngaged(true);
    });
    run.mutate(
      { description },
      {
        onSuccess: (a) => {
          if (token !== runToken.current) return;
          recent.add({ id: a.assessment_id, headline: (a.summary?.headline || description).slice(0, 300), createdAt: a.created_at.slice(0, 40) });
          setAnswer(a);
        },
        onError: (err) => {
          if (token !== runToken.current) return;
          morph(() => {
            setEngaged(false);
            setFailed(true);
          });
          flowBurst(heroBand(hero.current), belowHero(hero.current));
          notifyError(err, submit);
        },
      },
    );
  };
  const cancel = () => {
    runToken.current++;
    run.cancel();
    run.reset();
    morph(() => {
      setEngaged(false);
      setDone(null);
    });
    flowBurst(heroBand(hero.current), belowHero(hero.current));
    notify("info", t("assess.canceled"));
    textarea.current?.focus();
  };

  const fillExample = (k: (typeof EXAMPLES)[number]) => {
    setText(t(`assess.example.${k}.text`));
    setShowError(false);
    textarea.current?.focus();
  };

  const ov = overview.data;
  const showProblem = showError && problem;

  return (
    <div ref={root} className="assess">
      <section ref={hero} className={`fx-stage at-hero assess-hero${working ? " is-working" : ""}`}>
        <div ref={fieldHost} className="at-layer assess-field" />
        <div ref={galaxyHost} className="at-layer assess-galaxy" aria-hidden="true" />
        <div className="at-working assess-working">
          {working && (
            <>
              <WorkingConsole
                description={text}
                phase={done ? "act" : shown}
                elapsedMs={elapsed}
                result={done}
                preview={answer}
                incidents={ov?.incidents ?? 0}
                titles={[]}
              />
              <div className="assess-working-foot">
                <PhasedProgress
                  phases={PHASES}
                  current={shown}
                  complete={done != null}
                  label={t(done ? "assess.working.landing" : "assess.working.label")}
                />
                {!done && elapsed > SLOW_MS && <p className="ts-caption assess-slow">{t("assess.working.slow")}</p>}
                {!done && (
                  <Button size="sm" variant="quiet" icon={X} onClick={cancel}>
                    {t("assess.cancel")}
                  </Button>
                )}
              </div>
            </>
          )}
        </div>
        <div className="at-hero-center" aria-hidden={working || undefined}>
          <form
            className="at-card"
            onSubmit={(e) => {
              e.preventDefault();
              submit();
            }}
          >
            <h1 className="ts-title">{t("assess.title")}</h1>
            <div className={`field${showProblem ? " field-error" : ""}`}>
              <label className="ts-label sr-only" htmlFor="describe">{t("assess.field")}</label>
              <p id="describe-hint" className="ts-caption">{t("assess.hint")}</p>
              <textarea
                id="describe"
                name="description"
                autoComplete="off"
                aria-keyshortcuts="Control+Enter Meta+Enter"
                ref={textarea}
                className="input textarea"
                rows={8}
                maxLength={MAX_DESCRIPTION}
                placeholder={t("assess.placeholder")}
                value={text}
                disabled={working}
                aria-invalid={showProblem ? true : undefined}
                aria-describedby={`describe-hint describe-foot`}
                onChange={(e) => {
                  setText(e.target.value);
                  if (showError) setShowError(false);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
                    e.preventDefault();
                    submit();
                  }
                }}
              />
              <div className="field-foot" id="describe-foot">
                <span className="field-error-text ts-caption" role={showProblem ? "alert" : undefined}>
                  {showProblem ? t(`assess.error.${problem}`) : ""}
                </span>
                <span className="ts-caption tabular">{t("assess.counter", { count: text.length.toLocaleString("en-US") })}</span>
              </div>
            </div>
            <div className="at-row">
              <span className="ts-caption">{t("assess.examples")}</span>
              {EXAMPLES.map((k) => (
                <Chip key={k} label={t(`assess.example.${k}`)} icon={CornerDownRight} onClick={() => fillExample(k)} />
              ))}
            </div>
            {failed && !run.isPending && (
              <div className="assess-failed">
                <Note tone="critical">
                  {t("assess.failed")}. {t("assess.failed.body")}
                </Note>
                <Button size="sm" icon={RotateCw} onClick={submit}>{t("common.retry")}</Button>
              </div>
            )}
            <div className="at-row at-submit">
              <Button type="submit" variant="primary" size="lg" icon={ScanSearch} disabled={working}>
                {t("assess.submit")}
              </Button>
              <span className="ts-caption assess-shortcut" aria-hidden="true"><Kbd>{t("assess.key.ctrl")}</Kbd><Kbd>{t("assess.key.enter")}</Kbd> {t("assess.shortcut")}</span>
              {ov && <span className="ts-caption">{t("assess.basis", { incidents: ov.incidents.toLocaleString("en-US"), mitigations: ov.mitigations.toLocaleString("en-US") })}</span>}
            </div>
          </form>
        </div>
      </section>

      {/* Lower half collapses while a check runs (its data streams up into the stage) and expands back after. */}
      <div ref={lower} className={`assess-lower${working ? " is-collapsed" : ""}`} aria-hidden={working || undefined} inert={working}>
        <div className="assess-lower-in">
      <section className="at-wrap at-recents" aria-labelledby="recent-head">
        <div className="at-sec-head">
          <h2 className="ts-heading" id="recent-head">{t("nav.recent")}</h2>
          {recent.items.length > 0 && (
            <Button size="sm" variant="quiet" icon={Trash2} onClick={() => setConfirmClear(true)}>
              {t("assess.recent.clear")}
            </Button>
          )}
        </div>
        {recent.items.length ? (
          <>
            <div className="at-recent-row">
              {recent.items.slice(0, 8).map((r) => (
                <Link
                  key={r.id}
                  className="at-recent"
                  to={`/checks/${r.id}`}
                >
                  <span className="ts-label at-clamp" title={r.headline}>{r.headline}</span>
                  <span className="ts-caption tabular">{date(r.createdAt)}</span>
                </Link>
              ))}
            </div>
          </>
        ) : (
          <EmptyState
            icon={History}
            title={t("assess.recent.empty")}
            action={<Button size="sm" icon={CornerDownRight} onClick={() => fillExample("hr")}>{t("assess.examples")}</Button>}
          />
        )}
      </section>

      <section className="at-wrap assess-kpis" aria-label={t("assess.kpi.incidents")}>
        {overview.isError ? (
          <div className="assess-failed">
            <Note tone="critical">{t("common.loadFailed")}</Note>
            <Button size="sm" icon={RotateCw} onClick={() => overview.refetch()}>{t("common.retry")}</Button>
          </div>
        ) : (
          <>
            <Kpi label={t("assess.kpi.incidents")} value={ov?.incidents} />
            <Kpi label={t("assess.kpi.reports")} value={ov?.reports} />
            <Kpi label={t("assess.kpi.labeled")} value={ov?.labeled_incidents} />
            <Kpi label={t("assess.kpi.mitigations")} value={ov?.mitigations} hint={ov?.snapshot_date ? t("results.snapshot", { date: date(ov.snapshot_date) }) : undefined} />
          </>
        )}
      </section>

      <section className="at-wrap at-feed">
        <p className="ts-label">{t("atlas.latest")}</p>
        {latestQ.isPending ? (
          <ProgressBar label={t("common.loading")} />
        ) : latestQ.isError ? (
          <div className="assess-failed">
            <Note tone="critical">{t("common.loadFailed")}</Note>
            <Button size="sm" icon={RotateCw} onClick={() => latestQ.refetch()}>{t("common.retry")}</Button>
          </div>
        ) : latest.length ? (
          <div ref={tickerHost} className="at-ticker" />
        ) : (
          <EmptyState title={t("assess.latest.empty")} action={<Button size="sm" onClick={() => navigate("/library/incidents")}>{t("assess.latest.open")}</Button>} />
        )}
      </section>
        </div>
      </div>

      <Dialog
        open={confirmClear}
        onOpenChange={setConfirmClear}
        title={t("assess.recent.confirmTitle")}
        description={t("assess.recent.confirmBody")}
      >
        <div className="assess-dialog-actions">
          <Button onClick={() => setConfirmClear(false)}>{t("assess.recent.keep")}</Button>
          <Button
            variant="danger"
            icon={Trash2}
            onClick={() => {
              recent.clear();
              setConfirmClear(false);
            }}
          >
            {t("assess.recent.clear")}
          </Button>
        </div>
      </Dialog>
    </div>
  );
}
