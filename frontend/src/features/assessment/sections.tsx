// Results page sections: stage panel, risk list, similar incidents + evidence timeline, summary, strongest links,
// fixes and checklist. Rows carry data-dom / data-inc / data-star / data-hub so the page linker can light them.
import { BookOpenText, Bot, FileText, ListChecks, UserRound } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type RefObject } from "react";
import type { z } from "zod";
import type { AssessmentResult, IncidentSummarySchema, RankedRiskSchema, RiskLevel } from "../../api/schemas";
import { Cite, EmptyState, ExternalLink, LevelBadge, Tooltip } from "../../components";
import { reduced } from "../../fx";
import { t } from "../../i18n";
import { echarts } from "../../lib/echarts";
import { MODEL_WEIGHT, SIMILAR_WEIGHT, domainIndex, mitigations, pct, scoreParts } from "../../lib/risk";
import { fxCall } from "./linker";
import type { FxInstance } from "../../fx";
import { hubDomain, hubName, hubNode, type LinkHub } from "./logic";
import { CountUp, useInView, useTyped } from "./parts";
import { inlineCites, splitAction } from "./evidence";

/** Ranked risk with domain index, rank and level. */
export type Risk = z.infer<typeof RankedRiskSchema> & { level: RiskLevel; i: number; rank: number };
/** Similar incident flattened with its match score and domain index. */
export type Match = z.infer<typeof IncidentSummarySchema> & { score: number; i: number; severity?: number | null };

/** "Changed" tag for rows whose score moved since the previous check. */
function Changed({ on }: { on: boolean }) {
  return on ? <span className="at-changed">{t("results.changed")}</span> : null;
}

/** Galaxy tour stop as reported by the galaxy's onStop. */
export interface NowStop {
  stop: { type: string; id?: number; domain?: number };
  k: number;
  total: number;
}

/** Left panel on the results star map: mode badge, typed headline, top risks, closest incidents, tour status. */
export function StagePanel({
  a,
  risks,
  matches,
  changed,
  now,
  galaxy,
  delay,
}: {
  a: AssessmentResult;
  risks: Risk[];
  matches: Match[];
  changed: Set<number>;
  now: NowStop | null;
  galaxy: RefObject<FxInstance | null>;
  delay: number;
}) {
  const llm = a.mode === "llm";
  const full = a.summary?.headline ?? t("results.summary.empty");
  const headline = useTyped(full, delay + 300);
  const tour = (stop: unknown) => fxCall(galaxy.current, "tourTo", stop);
  const nowLabel = (() => {
    const s = now?.stop;
    if (!s || s.type === "check") return t("fx.galaxy.you");
    if (s.type === "domain") return t(`domain.${s.domain}.short`);
    const m = matches.find((x) => x.incident_id === s.id);
    return m ? t("atlas.now.incident", { id: m.incident_id, title: m.title, pct: pct(m.score) }) : `#${s.id}`;
  })();
  return (
    <div className="at-sp at-rise" style={{ ["--at-d" as string]: `${reduced() ? 0 : delay}ms` }}>
      <div data-part="panel">
        <Tooltip content={t(llm ? "results.mode.llm.tip" : a.notice === "ai_limit" ? "results.busy.tip" : "results.mode.template.tip")}>
          <span className="at-mode" tabIndex={0}>
            {llm ? <Bot className="ic" aria-hidden="true" /> : <FileText className="ic" aria-hidden="true" />}
            {t(llm ? "results.mode.llm" : "results.mode.template")}
          </span>
        </Tooltip>
        <p className="at-headline at-typed" aria-label={full} title={full}>
          {/* The untyped rest stays in the layout (transparent), so lines never rewrap or grow while typing. */}
          <span aria-hidden="true">
            {headline}
            <span className="at-typed-rest">{full.slice(headline.length)}</span>
          </span>
        </p>
        <p className="ts-caption">{t("results.top")}</p>
        <ol className="at-sp-list">
          {risks.slice(0, 3).map((r, k) => (
            <li key={r.domain} data-dom={r.i} tabIndex={0} onFocus={() => tour({ type: "domain", domain: r.i })}>
              <span className="at-ldot" style={{ ["--d" as string]: `var(--c-stage-series-${r.i})` }} />
              <span className="at-sp-name">
                {t(`domain.${r.i}.short`)}
                <Changed on={changed.has(r.i)} />
              </span>
              <LevelBadge level={r.level} />
              <Tooltip content={t("results.score.tip", { model: pct(r.classifier_probability ?? 0), share: pct(r.neighbour_share) })}>
                <span className="tabular at-sp-score">
                  <CountUp value={pct(r.score)} delay={delay + 250 + k * 80} />
                </span>
              </Tooltip>
            </li>
          ))}
        </ol>
        <p className="ts-caption">{t("atlas.closest")}</p>
        <div className="at-sp-chips">
          {matches.slice(0, 4).map((s) => (
            <button
              key={s.incident_id}
              type="button"
              className="at-tchip mo-press"
              data-star={s.incident_id}
              style={{ ["--d" as string]: `var(--c-stage-series-${s.i || 6})` }}
              aria-label={t("atlas.now.incident", { id: s.incident_id, title: s.title, pct: pct(s.score) })}
              onClick={() => tour({ type: "incident", id: s.incident_id })}
            >
              #{s.incident_id}
            </button>
          ))}
        </div>
      </div>
      <div className="at-now" aria-live="polite">
        <span className="ts-caption">{t("atlas.now")}</span>
        <p className="at-now-label">{nowLabel}</p>
        {now && now.total > 1 && !reduced() && (
          <div className="at-steps">
            {Array.from({ length: now.total }, (_, j) => (
              <button
                key={j}
                type="button"
                className="at-step"
                aria-label={t("atlas.step", { n: j + 1, total: now.total })}
                aria-current={j === now.k}
                onClick={() => {
                  const stops = galaxy.current?.stops;
                  if (Array.isArray(stops) && stops[j]) tour(stops[j]);
                }}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/** Two-part score meter: model part (solid) and similar-incident part (light). */
function Split({ r, k }: { r: Risk; k: number }) {
  const tip = t("atlas.split.tip", { model: pct(r.classifier_probability ?? 0), share: pct(r.neighbour_share), score: pct(r.score), mw: pct(MODEL_WEIGHT), sw: pct(SIMILAR_WEIGHT) });
  const parts = scoreParts(r.score, r.classifier_probability, r.neighbour_share);
  return (
    <Tooltip content={tip}>
      <span className="at-score" tabIndex={0}>
        <span className="at-split" role="img" aria-label={tip} style={{ ["--d" as string]: `var(--c-series-${r.i || 6})`, ["--k" as string]: k }}>
          <i className="at-seg at-seg-m" style={{ width: `${100 * parts.model}%` }} />
          <i className="at-seg at-seg-n" style={{ width: `${100 * parts.similar}%` }} />
        </span>
        <span className="tabular ts-data">{pct(r.score)}</span>
      </span>
    </Tooltip>
  );
}

/** All ranked risks with level, split meter and supporting incident citations. */
export function RiskList({ risks, changed, onOpen }: { risks: Risk[]; changed: Set<number>; onOpen: (id: number) => void }) {
  if (!risks.length) return <EmptyState title={t("results.risks.empty")} />;
  return (
    <ol className="at-risks">
      <li className="at-split-legend ts-caption" aria-hidden="true">
        <span className="at-split-legend-in">
          <span><i className="at-seg at-seg-m" />{t("atlas.split.model")}</span>
          <span><i className="at-seg at-seg-n" />{t("atlas.split.similar")}</span>
        </span>
      </li>
      {risks.map((r, k) => (
        <li key={r.domain} className={`at-risk${changed.has(r.i) ? " results-changed" : ""}`} data-dom={r.i}>
          <span className="ts-caption tabular">{r.rank}</span>
          <span className="at-risk-name">
            <span className="results-dot" style={{ ["--d" as string]: `var(--c-series-${r.i || 6})` }} aria-hidden="true" />
            <Tooltip content={t(`domain.${r.i}.hint`)}>
              <span tabIndex={0}>{t(`domain.${r.i}.short`)}</span>
            </Tooltip>
            <Changed on={changed.has(r.i)} />
          </span>
          <LevelBadge level={r.level} />
          <Split r={r} k={k} />
          <span className="at-cites">
            {(r.supporting_incident_ids ?? []).slice(0, 3).map((id) => (
              <span key={id} data-star={id}><Cite id={id} onOpen={onOpen} /></span>
            ))}
            {(r.supporting_incident_ids?.length ?? 0) > 3 && <span className="ts-caption at-cites-more tabular">+{(r.supporting_incident_ids?.length ?? 0) - 3}</span>}
          </span>
        </li>
      ))}
      <li className="at-risk-foot ts-caption">{t("results.level.tip")}</li>
    </ol>
  );
}

/** Similar incidents list; hover lights the star, graph node and timeline dot, click opens the incident. */
export function SimilarList({ matches, onOpen, emptyAction }: { matches: Match[]; onOpen: (id: number) => void; emptyAction: React.ReactNode }) {
  if (!matches.length) return <EmptyState title={t("results.similar.empty")} body={t("results.similar.emptyBody")} action={emptyAction} />;
  return (
    <ul className="at-incs">
      {matches.map((m) => (
        <li key={m.incident_id} data-inc={m.incident_id}>
          <button type="button" className="at-inc" data-star={m.incident_id} onClick={() => onOpen(m.incident_id)}>
            <span className="results-dot" style={{ ["--d" as string]: m.i ? `var(--c-series-${m.i})` : "var(--c-text-muted)" }} aria-hidden="true" />
            <span className="at-clamp ts-body-sm">
              <span className="results-id tabular">#{m.incident_id}</span> {m.title}
            </span>
            {m.severity != null && (
              <Tooltip content={t("extras.severity.tip")}>
                <span className="ts-caption tabular extras-sim-sev">{t("extras.results.severityShort", { n: m.severity })}</span>
              </Tooltip>
            )}
            <Tooltip content={t("results.match.tip")}>
              <span className="ts-caption tabular">{pct(m.score)}%</span>
            </Tooltip>
          </button>
        </li>
      ))}
    </ul>
  );
}

/** Read a CSS custom property from `el`. */
const cssVar = (cs: CSSStyleDeclaration, name: string) => cs.getPropertyValue(name).trim();

/** Evidence timeline on a dark mini stage: year × match %, dots in domain color, top three labeled; the chart starts once `ready`. */
export function Timeline({ matches, hostRef, onHover, onOpen, ready = true }: { matches: Match[]; hostRef: RefObject<HTMLDivElement | null>; onHover: (id: number | null) => void; onOpen: (id: number) => void; ready?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const visible = useInView(box, undefined, ready);
  const [chart, setChart] = useState<echarts.ECharts | null>(null);
  const handlers = useRef({ onHover, onOpen });
  useEffect(() => {
    handlers.current = { onHover, onOpen };
  });
  const dated = useMemo(() => matches.filter((m) => (m.year ?? Number(m.incident_date?.slice(0, 4))) > 0), [matches]);

  useEffect(() => {
    const el = hostRef.current;
    if (!visible || !el) return;
    const c = echarts.init(el, null, { renderer: "canvas" });
    const ro = new ResizeObserver(() => c.resize());
    ro.observe(el);
    c.on("mouseover", (e) => {
      const id = e.data && typeof e.data === "object" && "id" in e.data ? Number(e.data.id) : NaN;
      if (Number.isFinite(id)) handlers.current.onHover(id);
    });
    c.on("mouseout", () => handlers.current.onHover(null));
    c.on("click", (e) => {
      const id = e.data && typeof e.data === "object" && "id" in e.data ? Number(e.data.id) : NaN;
      if (Number.isFinite(id)) handlers.current.onOpen(id);
    });
    setChart(c);
    return () => {
      ro.disconnect();
      c.dispose();
      setChart(null);
    };
  }, [visible, hostRef]);

  useEffect(() => {
    const el = hostRef.current;
    if (!chart || !el || !dated.length) return;
    const cs = getComputedStyle(el);
    const top = [...dated].sort((x, y) => y.score - x.score).slice(0, 3).map((s) => s.incident_id);
    const data = dated.map((s) => {
      const col = cssVar(cs, `--c-stage-series-${s.i}`) || cssVar(cs, "--c-stage-unlabeled");
      return {
        id: s.incident_id,
        title: s.title,
        value: [s.year ?? Number(s.incident_date?.slice(0, 4)), pct(s.score)],
        symbolSize: 8 + s.score * 18,
        itemStyle: { color: col, shadowBlur: 12, shadowColor: col, borderColor: cssVar(cs, "--c-stage"), borderWidth: 1 },
        label: { show: top.includes(s.incident_id), formatter: `#${s.incident_id}`, position: "right", color: cssVar(cs, "--c-stage-text"), fontFamily: cssVar(cs, "--f-mono"), fontSize: 11 },
      };
    });
    const ys = data.map((d) => d.value[0]);
    const ms = data.map((d) => d.value[1]);
    const axis = {
      axisLine: { lineStyle: { color: cssVar(cs, "--c-stage-line") } },
      axisTick: { show: false },
      axisLabel: { color: cssVar(cs, "--c-stage-muted"), fontSize: 11 },
      splitLine: { lineStyle: { color: cssVar(cs, "--c-stage-line"), type: "dashed" } },
      nameTextStyle: { color: cssVar(cs, "--c-stage-muted"), fontSize: 11 },
    };
    const esc = (s: string) => s.replace(/[&<>"']/g, (ch) => `&#${ch.charCodeAt(0)};`);
    chart.setOption(
      {
        ...(reduced() ? { animation: false } : { animationDuration: 900, animationEasing: "bounceOut", animationDelay: (i: number) => i * 90 }),
        textStyle: { fontFamily: cs.fontFamily },
        grid: { left: 8, right: 56, top: 24, bottom: 8, containLabel: true },
        tooltip: {
          confine: true,
          backgroundColor: cssVar(cs, "--c-stage-2"),
          borderColor: cssVar(cs, "--c-stage-line"),
          textStyle: { color: cssVar(cs, "--c-stage-text"), fontSize: 12 },
          formatter: (p: { data: { id: number; title: string }; value: number[] }) =>
            `#${p.data.id} ${esc(p.data.title)}<br>${esc(t("atlas.timeline.tip", { year: p.value[0], pct: p.value[1] }))}`,
        },
        xAxis: { type: "value", name: t("atlas.timeline.x"), nameLocation: "end", min: Math.min(...ys) - 1, max: Math.max(...ys), minInterval: 1, splitNumber: 6, ...axis, axisLabel: { ...axis.axisLabel, formatter: String } },
        yAxis: { type: "value", name: t("atlas.timeline.y"), min: Math.floor((Math.min(...ms) - 4) / 5) * 5, max: Math.ceil((Math.max(...ms) + 2) / 5) * 5, ...axis },
        series: [{ type: "scatter", data, emphasis: { scale: 1.5, label: { show: true } } }],
      },
      true,
    );
  }, [chart, dated, hostRef]);

  const best = dated.length ? [...dated].sort((x, y) => y.score - x.score)[0] : null;
  const years = dated.map((m) => m.year ?? Number(m.incident_date?.slice(0, 4)));
  const summary = best
    ? t("results.timeline.summary", { n: dated.length, from: Math.min(...years), to: Math.max(...years), id: best.incident_id, pct: pct(best.score) })
    : t("common.noData");
  return (
    <figure className="at-tl" ref={box}>
      <figcaption>
        <p className="ts-label">{t("atlas.timeline")}</p>
        <p className="ts-caption at-muted">{t("results.timeline.body")}</p>
      </figcaption>
      <div className="fx-stage at-tl-stage" role="img" aria-label={summary}>
        {dated.length ? <div ref={hostRef} className="at-tl-chart" /> : <EmptyState title={t("common.noData")} />}
      </div>
    </figure>
  );
}

/** Column count for n key-risk cards so no row holds a lonely card. */
function evCols(n: number) {
  return n <= 1 ? 1 : n === 2 || n === 4 ? 2 : 3;
}

/** One key-risk card: domain header, rationale with in-place cites, leftover cites. */
function KeyRiskCard({ k, onOpen }: { k: NonNullable<AssessmentResult["summary"]>["key_risks"][number]; onOpen: (id: number) => void }) {
  const i = domainIndex(k.risk_domain);
  const n = k.cited_incident_ids.length;
  const { segments, rest } = useMemo(() => inlineCites(k.rationale, k.cited_incident_ids), [k.rationale, k.cited_incident_ids]);
  return (
    <li className="results-ev-card" data-dom={i} style={{ ["--d" as string]: `var(--c-series-${i || 6})` }}>
      <div className="results-ev-head">
        <p className="ts-label results-dom">
          <span className="results-dot" aria-hidden="true" />
          {t(`domain.${i}.short`)}
        </p>
        {n > 0 && <span className="ts-caption results-ev-count">{n === 1 ? t("results.summary.cites.one") : t("results.summary.cites.many", { n })}</span>}
      </div>
      <p className="results-ev-text">
        {segments.map((s, j) =>
          s.kind === "text" ? (
            <span key={j}>{s.text}</span>
          ) : (
            <span key={j} className="results-ev-inline">
              {s.ids.map((id) => (
                <span key={id} data-star={id}><Cite id={id} onOpen={onOpen} /></span>
              ))}
            </span>
          ),
        )}
      </p>
      {rest.length > 0 && (
        <p className="results-ev-cites">
          {rest.map((id) => (
            <span key={id} data-star={id}><Cite id={id} onOpen={onOpen} /></span>
          ))}
        </p>
      )}
    </li>
  );
}

/** The summary's key risks as domain cards, then the numbered recommended actions. */
export function Evidence({ a, onOpen }: { a: AssessmentResult; onOpen: (id: number) => void }) {
  const s = a.summary;
  const defs = useMemo(() => {
    const m = new Map<string, string>();
    for (const list of Object.values(a.mitigations ?? {})) for (const x of list) m.set(x.mitigation_id, x.definition);
    return m;
  }, [a.mitigations]);
  if (!s || (!s.key_risks.length && !s.recommended_actions.length)) return <EmptyState title={t("results.summary.empty")} />;
  return (
    <div className="results-evidence">
      {s.key_risks.length > 0 && (
        <section className="results-ev-block">
          <p className="ts-label results-ev-over">{t("results.summary.keyRisks")}</p>
          <ul className="at-keyrisks" style={{ ["--cols" as string]: evCols(s.key_risks.length) }}>
            {s.key_risks.map((k) => <KeyRiskCard key={k.risk_domain} k={k} onOpen={onOpen} />)}
          </ul>
        </section>
      )}
      {s.recommended_actions.length > 0 && (
        <section className="results-ev-block">
          <p className="ts-label results-ev-over">{t("results.summary.beforeLaunch")}</p>
          <ol className="results-actions-list">
            {s.recommended_actions.map((x, j) => {
              const { refs, body } = splitAction(x);
              return (
                <li key={x}>
                  <span className="results-ev-num" aria-hidden="true">{String(j + 1).padStart(2, "0")}</span>
                  <div className="results-ev-act">
                    {refs.length > 0 && (
                      <p className="results-ev-title">
                        <strong>{refs.map((r) => r.name).join(" · ")}</strong>
                        {refs.map((r) => (
                          <Tooltip key={r.id} content={defs.get(r.id) ?? r.id}>
                            <span className="results-ev-id" tabIndex={0}>{r.id}</span>
                          </Tooltip>
                        ))}
                      </p>
                    )}
                    {body && <p className="ts-body-sm results-ev-body">{body}</p>}
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      )}
    </div>
  );
}

/** Strongest links next to the graph, in plain words, with cite chips. */
export function LinkList({ hubs, onOpen }: { hubs: LinkHub[]; onOpen: (id: number) => void }) {
  return (
    <ol>
      {hubs.map((h) => {
        const type = h.type === "subdomain" || h.type === "developer" || h.type === "deployer" ? h.type : "deployer";
        return (
          <li key={h.key} className="at-link" data-hub={hubNode(h)} data-dom={hubDomain(h) || undefined}>
            <p className="ts-label">{t(`atlas.link.${type}`, { name: hubName(h) })}</p>
            <p className="ts-caption">{t("atlas.link.count", { n: h.ids.length })}</p>
            <span className="at-cites">
              {h.ids.slice(0, 5).map((id) => (
                <Cite key={id} id={id} onOpen={onOpen} />
              ))}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

/** Fixes grouped per top risk, with who does it and the source. */
export function Fixes({ a }: { a: AssessmentResult }) {
  const groups = mitigations(a).slice(0, 3);
  if (!groups.length) return null;
  return (
    <div className="at-fixes">
      {groups.map((g) => (
        <section key={g.domain} className="at-fixgroup" data-dom={g.i}>
          <p className="ts-subheading results-dom">
            <span className="results-dot" style={{ ["--d" as string]: `var(--c-series-${g.i || 6})` }} aria-hidden="true" />
            {t(`domain.${g.i}.short`)}
          </p>
          <ul>
            {g.items.slice(0, 4).map((m) => (
              <li key={m.mitigation_id}>
                <Tooltip content={m.definition}>
                  <p className="ts-label" tabIndex={0}>{m.name}</p>
                </Tooltip>
                <p className="at-fix-meta ts-caption">
                  <span>
                    <UserRound className="ic" aria-hidden="true" />
                    {t("results.actor")}: {m.actor || t("results.actor.any")}
                  </span>
                  {m.source_reference && (
                    <span>
                      <BookOpenText className="ic" aria-hidden="true" />
                      {m.source_url ? <ExternalLink href={m.source_url} icon={false}>{m.source_reference.split(".")[0]}</ExternalLink> : m.source_reference.split(".")[0]}
                    </span>
                  )}
                </p>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

/** Collapsible checklist: one group per domain with its concrete steps. */
export function Checklist({ a }: { a: AssessmentResult }) {
  const [open, setOpen] = useState(false);
  const count = a.checklist.reduce((n, s) => n + s.items.length, 0);
  if (!count) return <EmptyState icon={ListChecks} title={t("results.checklist.empty")} />;
  return (
    <details className="results-checklist" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="btn btn-secondary btn-sm mo-press">
        <ListChecks className="ic" aria-hidden="true" />
        <span>{t(open ? "results.checklist.hide" : "results.checklist.show")}</span>
        <span className="ts-caption tabular">{t("results.checklist.count", { count })}</span>
      </summary>
      <div className="results-checklist-body">
        {a.checklist.map((s) => {
          const i = domainIndex(s.domain);
          return (
            <section key={s.domain} className="at-fixgroup" data-dom={i}>
              <p className="ts-subheading results-dom">
                <span className="results-dot" style={{ ["--d" as string]: `var(--c-series-${i || 6})` }} aria-hidden="true" />
                {t(`domain.${i}.short`)}
              </p>
              <p className="ts-body-sm at-muted">{s.summary}</p>
              <ul>
                {s.items.map((it) => (
                  <li key={it.id}>
                    <label className="results-check">
                      <input type="checkbox" />
                      <span>
                        <span className="ts-label">{it.title}</span>
                        <span className="ts-caption at-muted">{it.detail}</span>
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </div>
    </details>
  );
}
