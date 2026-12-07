// Results (route /checks/:id): the star map landed on this check with a guided tour driven from the left panel,
// a sticky action bar, then one light section per rail stage (similar incidents, top risks, summary and links,
// flow and fixes). Check again re-runs the same description and marks the rows that changed.
import { useQueryClient } from "@tanstack/react-query";
import { Download, Link2, MessageSquareText, Pencil, RefreshCw, RotateCw, ScanSearch, SearchX, SquarePlus, type LucideIcon } from "lucide-react";
import { startTransition, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router";
import { ApiError } from "../../api/client";
import { qk, useAssessment, useAssessmentReport, useCreateAssessment, useIncidentMap, useRelatedMany } from "../../api/queries";
import type { AssessmentResult, IncidentMap } from "../../api/schemas";
import { useChat } from "../../app/chat";
import { useRailControl } from "../../app/rail";
import { transitionSettled } from "../../app/transition";
import { notify, notifyError } from "../../app/toast";
import { Button, EmptyState, IconButton, Note, PhasedProgress, ProgressBar, safeHref, Skeleton } from "../../components";
import { MOTION, STAGES, type Stage } from "../../design/tokens";
import { reduced, setIncidentMap, useEffectFx } from "../../fx";
import { flowBurst } from "../../fx/burst";
import { t } from "../../i18n";
import { echarts } from "../../lib/echarts";
import { date, rankedRisks, similar } from "../../lib/risk";
import { setLastCheck, useRecentChecks } from "../../lib/storage";
import { createLinker, fxCall, type Linker } from "../../features/assessment/linker";
import { changedDomains, copyText, downloadText, placeOnMap, prevIdFrom, reportFilename, strongLinks, type RelatedMap } from "../../features/assessment/logic";
import { FIELD_WORKING, useInView, WorkingConsole } from "../../features/assessment/parts";
import { Checklist, Evidence, Fixes, LinkList, RiskList, SimilarList, StagePanel, Timeline, type NowStop } from "../../features/assessment/sections";
import { CausesSection, ContextSections } from "../../features/extras/ResultsExtras";
import { AttributionNote } from "../../features/labs/SourceNote";
import { onIdle } from "../../lib/idle";
import "./results.css";

const PHASES = STAGES.slice(0, 5).map((id, k) => ({ id, label: t(`fx.reasoning.s${k + 1}`) }));
const templateToastShown = new Set<string>();

/** Results page: loads the check by id; 404 shows a not-found state with a way to start a new check. */
export default function ResultsPage() {
  const { id = "" } = useParams();
  const q = useAssessment(id);
  const navigate = useNavigate();
  useEffect(() => {
    document.title = `${t("results.title")} · ${t("app.name")}`;
  }, []);
  const notFound = q.error instanceof ApiError && q.error.status === 404;
  useEffect(() => {
    if (q.error && !notFound) notifyError(q.error, () => q.refetch());
  }, [q.error, notFound, q]);

  if (q.data) return <ResultsView a={q.data} />;
  if (notFound)
    return (
      <div className="rr-page">
        <EmptyState
          icon={SearchX}
          title={t("results.notFound.title")}
          body={t("results.notFound.body")}
          action={<Button variant="primary" icon={ScanSearch} onClick={() => navigate("/")}>{t("results.new")}</Button>}
        />
      </div>
    );
  if (q.error)
    return (
      <div className="rr-page">
        <EmptyState
          title={t("common.loadFailed")}
          body={t("common.loadFailedBody")}
          action={<Button icon={RotateCw} onClick={() => q.refetch()}>{t("common.retry")}</Button>}
        />
      </div>
    );
  return (
    <>
      <section className="fx-stage at-res-stage results-loading" aria-busy="true">
        <div className="results-loading-in">
          <ProgressBar label={t("results.loading")} />
        </div>
      </section>
      <div className="at-wrap results-skeleton">
        <Skeleton height="1.4rem" width="40%" />
        <Skeleton height="8rem" />
        <Skeleton height="8rem" />
      </div>
    </>
  );
}

/** One check action (shared by the horizontal bar and the docked sidebar). */
interface CheckAction { key: string; icon: LucideIcon; label: string; onClick: () => void; variant?: "primary" | "quiet"; busy?: boolean }

/** The check actions as small buttons, in order; `compact` renders icon-only buttons with tooltips (the dock). */
function ActionButtons({ actions, compact = false }: { actions: CheckAction[]; compact?: boolean }) {
  if (compact)
    return actions.map((x) => (
      <IconButton key={x.key} size="sm" variant={x.variant ?? "secondary"} icon={x.icon} label={x.label} onClick={x.onClick} disabled={x.busy} aria-busy={x.busy || undefined} />
    ));
  return actions.map((x) => (
    <Button key={x.key} size="sm" variant={x.variant} icon={x.icon} onClick={x.onClick} disabled={x.busy} aria-busy={x.busy || undefined}>
      {x.label}
    </Button>
  ));
}

/** Whether the router state says the check already landed (skip the fly-in). */
function landedFrom(state: unknown): boolean {
  return !!state && typeof state === "object" && "landed" in state && state.landed === true;
}

/** The loaded check. Stays mounted across Check again (the id in the URL is replaced). */
function ResultsView({ a }: { a: AssessmentResult }) {
  useEffect(() => {
    setLastCheck(a.assessment_id);
  }, [a.assessment_id]);
  const navigate = useNavigate();
  const location = useLocation();
  const chat = useChat();
  const recent = useRecentChecks();
  const rerun = useCreateAssessment();
  const report = useAssessmentReport(a.assessment_id, false);
  const [first] = useState(a);
  const [landed] = useState(() => landedFrom(location.state));
  const qc = useQueryClient();
  const [prev, setPrev] = useState<AssessmentResult | null>(() => {
    const id = prevIdFrom(location.state);
    return id && id !== a.assessment_id ? (qc.getQueryData<AssessmentResult>(qk.assessment(id)) ?? null) : null;
  });
  const [now, setNow] = useState<NowStop | null>(null);
  const [active, setActive] = useState<Stage>("act");
  // Past the hero on wide screens, the action bar folds into a right-side sidebar (the rail stays in the header).
  const [docked, setDocked] = useState(false);
  const [pastHero, setPastHero] = useState(false);
  useEffect(() => {
    const stage = root.current?.querySelector(".at-res-stage");
    if (!stage) return;
    const wide = matchMedia("(min-width: 1280px)");
    let past = false;
    const apply = () => {
      const on = wide.matches && past;
      setDocked(on);
      document.documentElement.classList.toggle("actions-docked", on);
    };
    // Docks once the hero has scrolled under the header (no per-scroll work).
    const io = new IntersectionObserver(([e]) => {
      past = !e.isIntersecting && e.boundingClientRect.top < 0;
      setPastHero(past);
      apply();
    }, { rootMargin: "-140px 0px 0px 0px" });
    io.observe(stage);
    wide.addEventListener("change", apply);
    return () => {
      io.disconnect();
      wide.removeEventListener("change", apply);
      document.documentElement.classList.remove("actions-docked");
    };
  }, []);
  const [elapsed, setElapsed] = useState(0);
  const started = useRef(0);

  const root = useRef<HTMLDivElement>(null);
  const galaxyHost = useRef<HTMLDivElement>(null);
  const fieldHost = useRef<HTMLDivElement>(null);
  const radarHost = useRef<HTMLDivElement>(null);
  const graphHost = useRef<HTMLDivElement>(null);
  const flowHost = useRef<HTMLDivElement>(null);
  const timelineHost = useRef<HTMLDivElement>(null);
  const linkerRef = useRef<Linker | null>(null);

  const risks = useMemo(() => rankedRisks(a), [a]);
  const matches = useMemo(() => similar(a), [a]);
  const changed = useMemo(() => changedDomains(prev, a), [prev, a]);
  const openIncident = useCallback((id: number) => navigate(`/library/incidents/${id}`), [navigate]);

  // Star map: one map object with this check placed on it; Check again adds the new check and glides to it.
  const mapQ = useIncidentMap();
  useEffect(() => {
    if (mapQ.data) setIncidentMap(mapQ.data);
  }, [mapQ.data]);
  // Mount the star map after the landing transition (its setup is heavy and would stall the morph), except when the
  // check was just built on the Assess stage: then it must be there from the first frame, identical and landed.
  const [settled, setSettled] = useState(false);
  useEffect(() => {
    let live = true;
    void transitionSettled().then(() => {
      if (!live) return;
      setSettled(true);
      // Arriving from a check: data streams down out of the stage into the sections as they expand in.
      const r = root.current?.querySelector(".at-res-stage")?.getBoundingClientRect();
      if (r && landed) flowBurst([new DOMRect(r.left + r.width * 0.1, r.bottom - 200, r.width * 0.8, 180)], [new DOMRect(r.left + r.width * 0.08, r.bottom + 24, r.width * 0.84, 360)]);
    });
    return () => {
      live = false;
    };
  }, [landed]);
  // Heavy stages (charts, effects) start after the landing transition and on idle; the text sections render at once,
  // so the page has its final height from the first frame.
  const [heavy, setHeavy] = useState(false);
  useEffect(() => {
    if (!settled) return;
    return onIdle(() => startTransition(() => setHeavy(true)), 400);
  }, [settled]);
  const placed = useMemo(() => {
    if (!mapQ.data || (!settled && !landed)) return null;
    const map: IncidentMap = { ...mapQ.data, checks: [] };
    return { map, k: placeOnMap(map, first) };
  }, [mapQ.data, first, settled, landed]);
  const galaxyOpts = useMemo(
    () =>
      placed && {
        map: placed.map,
        check: placed.k,
        flyIn: !landed,
        landed,
        mode: "focus",
        labels: true,
        fit: "cover",
        padding: matchMedia("(min-width: 901px)").matches ? { left: 452 } : undefined,
        interactive: false,
        autopilot: true,
        onPick: openIncident,
        onHover: (id: number | null) => linkerRef.current?.graphName(id == null ? null : `i${id}`),
        onStop: (stop: NowStop["stop"], k: number, total: number) => setNow({ stop, k, total }),
      },
    [placed, landed, openIncident],
  );
  const galaxy = useEffectFx("galaxy", galaxyHost, galaxyOpts, [placed]);
  const top = risks[0]?.score ?? 0.2;
  // Arriving from Assess the contour field continues at the working intensity, then settles to this check's level.
  const [fieldI, setFieldI] = useState(landed || prev ? top : FIELD_WORKING);
  useEffect(() => {
    const id = window.setTimeout(() => setFieldI(top), MOTION.page);
    return () => window.clearTimeout(id);
  }, [top]);
  useEffectFx("field", fieldHost, useMemo(() => ({ kind: "contour", dense: true, intensity: fieldI }), [fieldI]));
  useEffect(() => {
    if (!placed) return;
    const k = placeOnMap(placed.map, a);
    if (k != null) fxCall(galaxy.current, "update", { check: k });
  }, [a, placed, galaxy]);

  const linker = () => (linkerRef.current ??= createLinker({ root, galaxy, radar, graphHost, timelineHost, tourScope: ".at-sp" }));

  // Heavy stages mount when scrolled near.
  const radarSeen = useInView(radarHost, undefined, heavy);
  const graphSeen = useInView(graphHost, undefined, heavy);
  const flowSeen = useInView(flowHost, undefined, heavy);
  const radar = useEffectFx(
    "radar",
    radarHost,
    useMemo(
      () =>
        radarSeen
          ? {
              risks,
              similar: matches,
              onPick: openIncident,
              onDomain: (i: number) => linkerRef.current?.lightDomain(i),
              onHover: (i: number | null) => linkerRef.current?.lightDomain(i || (linkerRef.current?.pinned ?? 0), "radar"),
            }
          : null,
      [radarSeen, risks, matches, openIncident],
    ),
  );
  const matchIds = useMemo(() => matches.slice(0, 8).map((m) => m.incident_id), [matches]);
  const relQ = useRelatedMany(matchIds, 6);
  const relStamp = relQ.map((r) => r.dataUpdatedAt).join(",");
  const rel = useMemo(() => {
    const related: RelatedMap = {};
    for (const r of relQ) if (r.data) related[r.data.incident_id] = r.data.items;
    return { related, pending: relQ.some((r) => r.isPending), error: relQ.find((r) => r.error)?.error ?? null, retry: () => relQ.forEach((r) => r.error && r.refetch()) };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- recompute when any answer changes
  }, [relStamp]);
  const hubs = useMemo(() => strongLinks(matchIds, rel.related), [matchIds, rel.related]);
  useEffectFx("graph", graphHost, useMemo(() => (graphSeen ? { assessment: a, related: rel.related, onPick: openIncident } : null), [graphSeen, a, rel.related, openIncident]));
  useEffectFx(
    "flow",
    flowHost,
    useMemo(
      () =>
        flowSeen
          ? {
              assessment: a,
              onDomain: (i: number) => {
                linkerRef.current?.lightDomain(i);
                jump("score");
              },
              onFix: (m: { source_url?: string | null }) => {
                const href = safeHref(m.source_url);
                if (href) window.open(href, "_blank", "noopener,noreferrer");
              },
            }
          : null,
      // eslint-disable-next-line react-hooks/exhaustive-deps -- jump only reads the DOM
      [flowSeen, a],
    ),
  );

  // Graph hover lights the incident's list row and timeline dot (the chart appears once the effect loads).
  useEffect(() => {
    if (!graphSeen) return;
    let raf = 0;
    let tries = 0;
    let off = () => {};
    const attach = () => {
      const find = () => {
        const node = graphHost.current?.firstElementChild;
        const chart = node instanceof HTMLElement ? echarts.getInstanceByDom(node) : undefined;
        if (!chart) {
          if (tries++ < 120) raf = requestAnimationFrame(find);
          return;
        }
        const over = (e: { dataType?: string; name?: string }) => {
          if (e.dataType === "node" && e.name && /^i\d+$/.test(e.name)) linkerRef.current?.lightIncident(Number(e.name.slice(1)), false, false);
        };
        const out = () => root.current?.querySelectorAll("[data-inc].is-lit").forEach((n) => n.classList.remove("is-lit"));
        chart.on("mouseover", over);
        chart.on("mouseout", out);
        off = () => {
          chart.off("mouseover", over);
          chart.off("mouseout", out);
        };
      };
      find();
    };
    attach();
    return () => {
      cancelAnimationFrame(raf);
      off();
    };
  }, [graphSeen]);

  // Basic summary: say so once per check.
  useEffect(() => {
    if (a.mode === "llm" || templateToastShown.has(a.assessment_id)) return;
    templateToastShown.add(a.assessment_id);
    notify("caution", t("results.mode.template"), {
      body: t(a.notice === "ai_limit" ? "results.busy.body" : "results.template.body"),
      id: `template-${a.assessment_id}`,
    });
  }, [a.assessment_id, a.mode, a.notice]);

  // Rail: jump links and scroll spy.
  const jump = useCallback((stage: Stage) => {
    const behavior: ScrollBehavior = reduced() ? "auto" : "smooth";
    if (stage === "describe") return window.scrollTo({ top: 0, behavior });
    const sec = root.current?.querySelector(`[data-sec="${stage}"]`);
    if (!sec) return;
    const head = document.querySelector(".at-head")?.getBoundingClientRect().bottom ?? 0;
    const bar = root.current?.querySelector<HTMLElement>(".at-actions")?.offsetHeight ?? 0;
    const y = sec.getBoundingClientRect().top + window.scrollY - head - bar - 8;
    window.scrollTo({ top: stage === "embed" ? Math.max(y, 120) : y, behavior });
  }, []);
  useEffect(() => {
    let raf = 0;
    const mark = () => {
      raf = 0;
      const secs = root.current?.querySelectorAll<HTMLElement>("[data-sec]") ?? [];
      const head = document.querySelector(".at-head")?.getBoundingClientRect().bottom ?? 0;
      const line = Math.max(head + 120, window.innerHeight * 0.45);
      let s = (window.scrollY < 60 ? "act" : "embed") as Stage;
      if (s !== "act") for (const sec of secs) if (sec.getBoundingClientRect().top <= line) s = sec.dataset.sec as Stage;
      setActive(s);
    };
    const onScroll = () => {
      if (!raf) raf = requestAnimationFrame(mark);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    raf = requestAnimationFrame(mark);
    return () => {
      window.removeEventListener("scroll", onScroll);
      cancelAnimationFrame(raf);
    };
  }, []);
  useRailControl({ active: rerun.isPending ? rerun.phase : active, playing: rerun.isPending, onJump: jump });

  // Check again.
  useEffect(() => {
    if (!rerun.isPending) return;
    started.current = performance.now();
    const id = window.setInterval(() => setElapsed(performance.now() - started.current), 200);
    return () => window.clearInterval(id);
  }, [rerun.isPending]);
  const again = () => {
    if (rerun.isPending) return;
    setElapsed(0);
    jump("describe");
    const old = a;
    rerun.mutate(
      { description: old.request.description },
      {
        onSuccess: (b) => {
          recent.add({ id: b.assessment_id, headline: (b.summary?.headline || old.request.description).slice(0, 300), createdAt: b.created_at.slice(0, 40) });
          setPrev(old);
          navigate(`/checks/${b.assessment_id}`, { replace: true });
          notify("success", t("results.rerunDone"));
        },
        onError: (err) => notifyError(err, again),
      },
    );
  };

  const exportReport = async () => {
    const r = await report.refetch();
    if (r.data != null) {
      downloadText(r.data, reportFilename(a.assessment_id));
      notify("success", t("results.exported"));
    } else if (r.error) notifyError(r.error, () => void exportReport());
  };
  const copyLink = async () => {
    const url = `${window.location.origin}/checks/${a.assessment_id}`;
    if (await copyText(url)) notify("success", t("results.copied"));
    else notify("caution", t("results.copyFailed"), { body: url });
  };

  const actions: CheckAction[] = [
    { key: "new", icon: SquarePlus, label: t("results.new"), onClick: () => navigate("/"), variant: "quiet" },
    { key: "edit", icon: Pencil, label: t("results.edit"), onClick: () => navigate("/", { state: { describe: a.request.description, prevId: a.assessment_id } }), variant: "quiet" },
    { key: "again", icon: RefreshCw, label: t("results.rerun"), onClick: again, busy: rerun.isPending },
    { key: "ask", icon: MessageSquareText, label: t("results.ask"), onClick: () => chat.open({ assessmentId: a.assessment_id }) },
    { key: "copy", icon: Link2, label: t("results.copy"), onClick: () => void copyLink() },
    { key: "export", icon: Download, label: report.isFetching ? t("results.exporting") : t("results.export"), onClick: () => void exportReport(), variant: "primary", busy: report.isFetching },
  ];
  const actionButtons = <ActionButtons actions={actions} />;

  const animKey = a.assessment_id;
  const delay = prev ? 0 : 150;
  const seqStart = prev ? 0 : landed ? 200 : 500;
  const topName = risks[0] ? t(`domain.${risks[0].i}.short`) : "";

  return (
    <>
    <nav className={`results-index${pastHero ? " is-on" : ""}`} aria-label={t("results.sections")} aria-hidden={!pastHero || undefined} inert={!pastHero}>
      <ol>
        {STAGES.map((s) => (
          <li key={s}>
            <button type="button" className={`results-index-step${s === active ? " is-current" : ""}`} aria-current={s === active ? "step" : undefined} onClick={() => jump(s)}>
              <span className="results-index-ring" aria-hidden="true" />
              {t(`atlas.stage.${s}`)}
            </button>
          </li>
        ))}
      </ol>
    </nav>
    <aside className={`results-dock${docked ? " is-on" : ""}`} aria-hidden={!docked || undefined} inert={!docked}>
      <div className="results-dock-actions" role="toolbar" aria-label={t("results.actions")}>
        <ActionButtons actions={actions} compact />
      </div>
    </aside>
    <div
      ref={root}
      className="results mo-sequence"
      style={{ ["--seq-start" as string]: `${seqStart}ms` }}
      onPointerOver={(e) => linker().onPointerOver(e)} onPointerOut={(e) => linker().onPointerOut(e)}>
      <section className="fx-stage at-res-stage at-galaxy-stage" data-sec="embed" aria-label={t("fx.galaxy.ariaCheck", { count: mapQ.data?.rows.length ?? 0, ids: matchIds.slice(0, 5).map((i) => `#${i}`).join(", ") })}>
        <div ref={fieldHost} className="at-layer at-field" />
        <div ref={galaxyHost} className="at-layer" />
        <StagePanel key={animKey} a={a} risks={risks} matches={matches} changed={changed} now={now} galaxy={galaxy} delay={delay} />
        {rerun.isPending && (
          <div className="at-working at-replay is-on results-replay">
            <WorkingConsole description={a.request.description} phase={rerun.phase} elapsedMs={elapsed} result={null} incidents={mapQ.data?.rows.length ?? 0} titles={[]} />
            <PhasedProgress phases={PHASES} current={rerun.phase} label={t("results.rerunning")} />
            {elapsed > 15_000 && <p className="ts-caption">{t("assess.working.slow")}</p>}
          </div>
        )}
        {mapQ.isPending && (
          <div className="results-map-state">
            <ProgressBar label={t("fx.map.loading")} detail={t("fx.map.loadingBody")} />
          </div>
        )}
        {mapQ.isError && (
          <div className="results-map-state">
            <p className="ts-caption">{t("fx.map.empty")}</p>
            <Button size="sm" icon={RotateCw} onClick={() => mapQ.refetch()}>{t("common.retry")}</Button>
          </div>
        )}
        <p className="ts-caption at-method">
          {t("results.approx")}
        </p>
      </section>

      <div className="at-actions" role="toolbar" aria-label={t("results.actions")}>
        <div className="at-wrap at-actions-in">
          <p className="ts-body-sm at-clamp at-desc" title={a.request.description}>{a.request.description}</p>
          {actionButtons}
        </div>
      </div>

      <section className="at-wrap at-sec" data-sec="search">
        <div className="at-sec-head">
          <h2 className="ts-heading">{t("results.similar")}</h2>
          <span className="ts-caption tabular">{t("results.snapshotFrom", { date: date(a.created_at) })}</span>
        </div>
        <div className="at-sim-grid" key={`sim-${animKey}`}>
          <SimilarList
            matches={matches}
            onOpen={openIncident}
            emptyAction={<Button size="sm" icon={Pencil} onClick={() => navigate("/", { state: { describe: a.request.description, prevId: a.assessment_id } })}>{t("results.edit")}</Button>}
          />
          <Timeline
            matches={matches}
            hostRef={timelineHost}
            ready={heavy}
            onHover={(id) => (id == null ? linkerRef.current?.graphName(null) : linkerRef.current?.lightIncident(id, true, false))}
            onOpen={openIncident}
          />
        </div>
      </section>

      <div className="at-wrap at-grid" data-sec="score">
        <section className="at-sec">
          <h2 className="ts-heading">{t("results.top")}</h2>
          <div key={`risks-${animKey}`}>
            <RiskList risks={risks} changed={changed} onOpen={openIncident} />
          </div>
        </section>
        <div ref={radarHost} className="fx-stage at-radar" role="img" aria-label={t("results.radar", { top: topName })} />
      </div>
      <CausesSection a={a} />

      <section className="at-wrap at-sec" data-sec="explain">
        <h2 className="ts-heading">{t("results.summary")}</h2>
        <div key={`ev-${animKey}`}>
          <Evidence a={a} onOpen={openIncident} />
        </div>
      </section>

      <section className="at-wrap at-sec at-graph-sec" data-sec="explain">
        <div className="at-graph-head">
          <h2 className="ts-heading">{t("atlas.graph")}</h2>
          <p className="ts-body-sm at-muted">{t("atlas.graph.body")}</p>
        </div>
        <div className="at-graph-grid">
          <div ref={graphHost} className="fx-stage at-graph" />
          <aside className="at-links">
            <p className="ts-subheading">{t("atlas.links")}</p>
            <p className="ts-caption at-muted">{t("atlas.links.body")}</p>
            {rel.pending ? (
              // Same rows as the loaded list (5 hubs), so the section keeps its height when the links arrive.
              <ol aria-busy="true" aria-label={t("results.links.loading")}>
                {Array.from({ length: 5 }, (_, k) => (
                  <li key={k} className="at-link">
                    <p className="ts-label"><Skeleton width="70%" height="2lh" /></p>
                    <p className="ts-caption"><Skeleton width="40%" height="1lh" /></p>
                    <span className="at-cites"><Skeleton width="10rem" height="22px" /></span>
                  </li>
                ))}
              </ol>
            ) : rel.error && !hubs.length ? (
              <div className="results-inline-error">
                <Note tone="critical">{t("common.loadFailed")}</Note>
                <Button size="sm" icon={RotateCw} onClick={rel.retry}>{t("common.retry")}</Button>
              </div>
            ) : hubs.length ? (
              <LinkList hubs={hubs} onOpen={openIncident} />
            ) : (
              <EmptyState title={t("results.links.empty")} body={t("results.links.emptyBody")} action={<Button size="sm" onClick={() => navigate("/library/incidents")}>{t("assess.latest.open")}</Button>} />
            )}
          </aside>
        </div>
      </section>

      <ContextSections a={a} />

      <section className="at-band" data-sec="act">
        <div className="at-wrap">
          <h2 className="ts-heading">{t("atlas.flow")}</h2>
          <p className="ts-body-sm at-band-muted">{t("atlas.flow.body")}</p>
        </div>
        <div className="at-wrap">
          <div ref={flowHost} className="fx-stage at-flow" />
        </div>
      </section>

      <section className="at-wrap at-sec" data-sec="act">
        <h2 className="ts-heading">{t("results.todo")}</h2>
        <div key={`fix-${animKey}`}>
          {Object.keys(a.mitigations ?? {}).length ? (
            <Fixes a={a} />
          ) : (
            <EmptyState title={t("results.fixes.empty")} body={t("results.fixes.emptyBody")} action={<Button size="sm" onClick={() => navigate("/library/fixes")}>{t("results.fixes.browse")}</Button>} />
          )}
        </div>
        <h3 className="ts-subheading results-checklist-head">{t("results.checklist")}</h3>
        <Checklist key={`chk-${animKey}`} a={a} />
        <p className="ts-caption at-muted">{a.mitigation_attribution || t("results.attribution")}</p>
      </section>
      {a.external_attribution?.length ? <div className="at-wrap"><AttributionNote lines={a.external_attribution} /></div> : null}
      <p className="at-wrap ts-caption at-disclaimer">
        <span>{t("results.disclaimer")}</span>
        <span className="results-id tabular">{t("results.id")}: {a.assessment_id}</span>
      </p>
    </div>
    </>
  );
}
