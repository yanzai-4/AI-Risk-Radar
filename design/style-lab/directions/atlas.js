// Style A, Atlas: light, Linear-like pages around dark stages. Signature: the risk star map, where every incident
// is a star and a check lands among the ones most like it. Merged in from the dropped styles: the pipeline rail
// (persistent under the top bar), the contour field as ambient ground, and the big knowledge graph on Results.
(function () {
  "use strict";
  Object.assign(window.STRINGS["en-US"], {
    "atlas.legend": "Risk types",
    "atlas.rail": "How a check works",
    "atlas.stage.describe": "Describe",
    "atlas.stage.embed": "Embed",
    "atlas.stage.search": "Search 1,832 incidents",
    "atlas.stage.score": "Score 7 risk types",
    "atlas.stage.explain": "Explain",
    "atlas.stage.act": "Act",
    "atlas.flow": "From your description to fixes",
    "atlas.flow.body": "Each band is one risk type. Wider bands mean a higher score.",
    "atlas.graph": "How the incidents connect",
    "atlas.graph.body": "Your system sits in the middle, linked to its closest incidents. Squares are companies; rings are kinds of harm.",
    "atlas.links": "Strongest links",
    "atlas.links.body": "Incidents that share a company or a kind of harm with your closest matches.",
    "atlas.link.deployer": "Same company using the AI: {name}",
    "atlas.link.developer": "Same company building the AI: {name}",
    "atlas.link.subdomain": "Same kind of harm: {name}",
    "atlas.link.count": "{n} incidents share this",
    "atlas.trends.lead": "Every point is one incident, placed in the year it became public.",
    "atlas.latest": "Newest incidents",
    "atlas.now": "Now showing",
    "atlas.now.incident": "#{id} {title} · {pct}% match",
    "atlas.step": "Stop {n} of {total}",
    "atlas.closest": "Closest incidents",
    "atlas.split.model": "Model",
    "atlas.split.similar": "Similar incidents",
    "atlas.split.tip": "Score {score}: half from the model ({model}) and half from similar incidents ({share}).",
    "atlas.timeline": "When the closest incidents happened",
    "atlas.timeline.body": "Higher dots match your system more closely. Bigger dots had more news reports.",
    "atlas.timeline.tip": "{year} · {pct}% match",
    "atlas.timeline.x": "Year",
    "atlas.timeline.y": "Match %",
    "atlas.river": "Incidents by risk type over time",
    "atlas.river.note": "Labeled by people",
    "atlas.heat": "Incidents per year and risk type",
  });

  const NAV = [
    { id: "assess", key: "nav.assess" },
    { id: "trends", key: "nav.trends" },
    { id: "companies", key: "nav.companies" },
    { id: "library", key: "nav.library" },
    { id: "model", key: "nav.model" },
  ];
  const DOMAINS = [1, 2, 3, 4, 5, 6, 7];
  const STAGES = ["describe", "embed", "search", "score", "explain", "act"];
  // Reasoning step weights (lib/fx/reasoning.js): the rail lights each stage when its step starts; Act at the end.
  const STEP_AT = [0, 0.14, 0.29, 0.56, 0.73, 1];
  const WORK_MS = 3000;
  // Live effect instances, pending timers and listeners for the current render (reset in mount).
  let fx = {};
  let timers = [];
  let offScroll = null;
  let pinned = 0;
  let handoff = false; // the working state already played the fly-in; Results continues from the landed camera
  let observers = []; // first-view observers for charts and counters
  let ownCharts = []; // ECharts instances this direction made (the lab disposes only LabCharts ones)
  let tourStops = []; // galaxy tour stops seen so far, by index (for the step dots)
  let curSimilar = []; // similar incidents of the check on screen (changes on Check again)
  const later = (fn, ms) => timers.push(setTimeout(fn, ms));
  const reducedMotion = () => document.getElementById("app").dataset.motion === "reduced" || matchMedia("(prefers-reduced-motion: reduce)").matches;

  /** Pipeline rail: six stages joined by a line with moving dots; buttons on Results, neutral on error pages. */
  function rail(ctx) {
    const { t, esc } = ctx;
    const live = ctx.page === "results" || ctx.page === "chat";
    const nodes = STAGES.map((s, k) => {
      const inner = `<span class="at-rdot" aria-hidden="true"></span><span class="at-rnum tabular" aria-hidden="true">${k + 1}</span><span class="at-rlbl">${esc(t(`atlas.stage.${s}`))}</span>`;
      return `<li class="at-rnode" data-node="${s}">${live ? `<button type="button" data-action="rail" data-stage="${s}">${inner}</button>` : `<span>${inner}</span>`}</li>`;
    }).join("");
    return `<nav class="at-rail${ctx.page === "error" ? " is-neutral" : ""}" aria-label="${esc(t("atlas.rail"))}"><div class="at-rail-in"><span class="at-track" aria-hidden="true"><span class="at-particles"></span></span><ol>${nodes}</ol></div></nav>`;
  }

  /** Slim light top bar with the pipeline rail under it, and the content slot. */
  function shell(ctx, content) {
    const { t, esc, ui } = ctx;
    const active = ctx.page === "results" || ctx.page === "chat" ? "assess" : ctx.page;
    const tabs = NAV.map((n) => `<a class="at-tab${n.id === active ? " is-active" : ""}" href="#"${n.id === "assess" || n.id === "trends" ? ` data-go="${n.id}"` : ""}${n.id === active ? ' aria-current="page"' : ""}>${esc(t(n.key))}</a>`).join("");
    return `
      <a class="sr-only" href="#main">${esc(t("nav.skip"))}</a>
      <div class="at-head">
        <header class="at-top">
          <a class="at-brand" href="#" data-go="assess"><span class="at-mark" data-mark></span><span>${esc(t("app.name"))}</span></a>
          <nav class="at-tabs" aria-label="Main">${tabs}</nav>
          <div class="at-search">${ui.search({ placeholder: t("nav.search") })}</div>
          ${ui.button({ label: t("nav.ask"), icon: "message-square-text", variant: "secondary", size: "sm", attrs: { "data-action": "chat" } })}
        </header>
        ${rail(ctx)}
      </div>
      <main id="main" class="at-main">${content}</main>`;
  }

  /** Row of seven legend chips; hovering one highlights that risk type, clicking pins it. */
  function legend(ctx) {
    return `<div class="at-legend" role="group" aria-label="${ctx.esc(ctx.t("atlas.legend"))}">${DOMAINS.map((i) => `<button type="button" class="at-lchip mo-press" data-dom="${i}" data-action="domain" aria-pressed="false" data-tip="${ctx.esc(`${ctx.t(`domain.${i}.full`)}. ${ctx.t(`domain.${i}.hint`)}`)}"><span class="at-ldot" style="--d: var(--c-stage-series-${i})"></span>${ctx.esc(ctx.t(`domain.${i}.short`))}</button>`).join("")}</div>`;
  }

  /** Assess: full-bleed star map over ripples, a floating question card, recent checks that preview on the map. */
  function assess(ctx) {
    const { t, ui, esc, num } = ctx;
    const ex = [["hr", 0], ["triage", 1], ["school", 2]].map(([k, i]) => ui.chip({ label: t(`assess.example.${k}`), icon: "corner-down-right", attrs: { "data-action": "example", "data-i": i } })).join("");
    const recent = ctx.recent.map((r, i) => `<a class="at-recent" href="#" data-go="results" data-check="${i}"><span class="ts-label at-clamp">${esc(r.headline)}</span><span class="ts-caption at-clamp">${esc(r.text)}</span><span class="ts-caption tabular">${esc(ctx.date(r.created.slice(0, 10)))}</span></a>`).join("");
    return `
      <section class="fx-stage at-hero at-galaxy-stage" data-stage="assess">
        <div class="at-layer at-field" data-fx="field"></div>
        <div class="at-layer" data-fx="galaxy"></div>
        <div class="at-working" data-working></div>
        <div class="at-hero-center">
          <div class="at-card">
            <h1 class="ts-title">${esc(t("assess.title"))}</h1>
            ${ui.textarea({ id: "describe", label: t("assess.title"), hint: t("assess.hint"), placeholder: t("assess.placeholder"), rows: 4 })}
            <div class="at-row"><span class="ts-caption">${esc(t("assess.examples"))}</span>${ex}</div>
            <div class="at-row at-submit">${ui.button({ label: t("assess.submit"), icon: "scan-search", variant: "primary", size: "lg", attrs: { "data-action": "submit" } })}<span class="ts-caption">${esc(t("assess.basis", { incidents: num(ctx.data.snapshot.incidents), mitigations: num(ctx.data.snapshot.mitigations) }))}</span></div>
          </div>
          ${legend(ctx)}
        </div>
        <p class="ts-caption at-method">${esc(t("fx.galaxy.method"))}</p>
      </section>
      <section class="at-wrap at-recents"><h2 class="ts-heading">${esc(t("nav.recent"))}</h2><div class="at-recent-row">${recent}</div></section>
      <section class="at-wrap at-feed"><p class="ts-label">${esc(t("atlas.latest"))}</p><div class="at-ticker" data-fx="ticker"></div></section>`;
  }

  /** Light the rail stages one after another over `ms` (in step with the reasoning console), then settle. */
  function playRail(app, ms) {
    const r = app.querySelector(".at-rail");
    if (!r) return;
    r.classList.add("is-playing");
    const nodes = [...r.querySelectorAll(".at-rnode")];
    nodes.forEach((n) => n.classList.remove("is-current", "is-done"));
    STEP_AT.forEach((f, k) => later(() => {
      nodes.forEach((n, j) => { n.classList.toggle("is-done", j < k); n.classList.toggle("is-current", j === k); });
      keepInView(r, nodes[k]);
    }, f * ms));
    later(() => {
      r.classList.remove("is-playing");
      delete r.dataset.cur;
      dispatchEvent(new Event("scroll"));
    }, ms + 300);
  }

  /** Working state: reasoning over the stage's left side while the star map flies in and the rail plays. */
  function working(ctx) {
    setTimeout(() => {
      const app = document.getElementById("app");
      const host = app.querySelector(".at-working");
      if (!host) return;
      host.closest(".at-hero").classList.add("is-working");
      fx.reasoning = ctx.fx.mount("reasoning", host, { assessment: ctx.assessment, description: app.querySelector("#describe")?.value || undefined, duration: WORK_MS });
      fx.galaxy?.update({ check: 0, flyIn: true, mode: "focus", labels: true, padding: panelPad() });
      fx.field?.update({ intensity: ctx.risks[0].score });
      playRail(app, WORK_MS);
      handoff = true;
    });
    return "";
  }

  /** Free area left of the summary panel on wide screens. */
  const panelPad = () => (matchMedia("(min-width: 901px)").matches ? { left: 452 } : undefined);

  /** Score cell: meter, number and the score tooltip. */
  function score(ctx, r, k) {
    const tip = ctx.t("atlas.split.tip", { model: ctx.pct(r.classifier_probability), share: ctx.pct(r.neighbour_share), score: ctx.pct(r.score) });
    return `<span class="at-score" data-tip="${ctx.esc(tip)}"><span class="at-split" role="img" aria-label="${ctx.esc(tip)}" style="--d: var(--c-series-${r.i}); --k: ${k}"><i class="at-seg at-seg-m" style="width: ${50 * r.classifier_probability}%"></i><i class="at-seg at-seg-n" style="width: ${50 * r.neighbour_share}%"></i></span><span class="tabular ts-data">${ctx.pct(r.score)}</span></span>`;
  }

  /** "Changed" tag when a risk's score moved since the previous check. */
  function changed(ctx, r, prev) {
    const p = prev?.find((x) => x.i === r.i);
    return p && ctx.pct(p.score) !== ctx.pct(r.score) ? `<span class="at-changed">${ctx.esc(ctx.t("results.changed"))}</span>` : "";
  }

  /** Stage panel: LLM headline, mode badge and the top three risks. */
  function stagePanel(ctx, a, risks, prev) {
    const { t, esc, icon, pct } = ctx;
    const top = risks.slice(0, 3).map((r) => `<li data-dom="${r.i}"><span class="at-ldot" style="--d: var(--c-stage-series-${r.i})"></span><span class="at-sp-name">${esc(t(`domain.${r.i}.short`))}${changed(ctx, r, prev)}</span>${ctx.ui.levelBadge(r.score)}<span class="tabular at-sp-score" data-n="${pct(r.score)}" data-tip="${esc(t("results.score.tip", { model: pct(r.classifier_probability), share: pct(r.neighbour_share) }))}">${pct(r.score)}</span></li>`).join("");
    return `<span class="at-mode" data-tip="${esc(t("results.mode.llm.tip"))}">${icon("bot")}${esc(t("results.mode.llm"))}</span>
      <p class="at-headline" data-headline>${esc(a.summary.headline)}</p>
      <p class="ts-caption">${esc(t("results.top"))}</p><ol class="at-sp-list">${top}</ol>
      <p class="ts-caption">${esc(t("atlas.closest"))}</p><div class="at-sp-chips">${window.LabCore.similar(a).slice(0, 4).map((s) => `<button type="button" class="at-tchip mo-press" data-action="tour" data-id="${s.incident_id}" data-star="${s.incident_id}" style="--d: var(--c-stage-series-${s.i})">#${s.incident_id}</button>`).join("")}</div>`;
  }

  /** Ranked risk list with meters and evidence citations. */
  function riskList(ctx, risks, prev) {
    const { t, ui, esc } = ctx;
    const legend = `<li class="at-split-legend ts-caption" aria-hidden="true"><span><i class="at-seg at-seg-m"></i>${esc(t("atlas.split.model"))}</span><span><i class="at-seg at-seg-n"></i>${esc(t("atlas.split.similar"))}</span></li>`;
    return legend + risks.map((r, k) => `<li class="at-risk" data-dom="${r.i}"><span class="ts-caption tabular">${r.rank}</span><span class="at-risk-name">${ui.domain(r.i)}${changed(ctx, r, prev)}</span>${ui.levelBadge(r.score)}${score(ctx, r, k)}<span class="at-cites">${r.supporting_incident_ids.slice(0, 3).map(ui.cite).join("")}</span></li>`).join("") + `<li class="at-risk-foot ts-caption">${esc(t("results.level.tip"))}</li>`;
  }

  /** Similar incidents list; hover lights the star and the graph node, click opens it. */
  function similarList(ctx, list) {
    const { t, ui, esc, pct } = ctx;
    return list.map((inc) => `<li data-inc="${inc.incident_id}"><button type="button" class="at-inc" data-incident="${inc.incident_id}" data-star="${inc.incident_id}">${ui.domainMark(inc.i, { size: "sm" })}<span class="at-clamp ts-body-sm">${esc(inc.title)}</span><span class="ts-caption tabular" data-tip="${esc(t("results.match.tip"))}">${pct(inc.score)}%</span></button></li>`).join("");
  }

  /** The summary's key risks with their cited incidents. */
  function evidence(ctx, a) {
    return `<ul class="at-keyrisks">${a.summary.key_risks.map((k) => { const i = ctx.domainIndex(k.risk_domain); return `<li data-dom="${i}"><p class="ts-label">${ctx.ui.domain(i)}</p><p class="ts-body-sm">${ctx.esc(k.rationale)} ${k.cited_incident_ids.map(ctx.ui.cite).join("")}</p></li>`; }).join("")}</ul>`;
  }

  /** Shared company or kind of harm between the closest incidents and their neighbours, strongest first. */
  function strongLinks(similar, related) {
    const hubs = new Map();
    for (const s of similar) {
      for (const r of related[s.incident_id] || []) {
        for (const reason of r.reasons) {
          const at = reason.indexOf(":");
          const h = hubs.get(reason) || { type: reason.slice(0, at), val: reason.slice(at + 1), ids: new Set() };
          h.ids.add(s.incident_id).add(r.incident_id);
          hubs.set(reason, h);
        }
      }
    }
    return [...hubs.values()].sort((a, b) => b.ids.size - a.ids.size).slice(0, 5);
  }

  /** Side list for the graph: the strongest links in plain words, with cite chips. */
  function linkList(ctx, similar) {
    const { t, esc, ui } = ctx;
    const name = (h) => (h.type === "subdomain" ? h.val.replace(/^[\d.]+\s*/, "") : h.val.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()));
    return strongLinks(similar, ctx.data.related).map((h) => `<li class="at-link" data-hub="${esc((h.type === "subdomain" ? "s" : "o") + h.val)}"${h.type === "subdomain" ? ` data-dom="${ctx.domainIndex(h.val)}"` : ""}><p class="ts-label">${esc(t(`atlas.link.${h.type}`, { name: name(h) }))}</p><p class="ts-caption">${esc(t("atlas.link.count", { n: h.ids.size }))}</p><span class="at-cites">${[...h.ids].slice(0, 5).map(ui.cite).join("")}</span></li>`).join("");
  }

  /** Mitigations grouped per top risk, with actor and source. */
  function fixes(ctx, groups) {
    const { esc, icon, t } = ctx;
    return groups.slice(0, 3).map((g) => `<section class="at-fixgroup" data-dom="${g.i}"><p class="ts-subheading">${ctx.ui.domain(g.i)}</p><ul>${g.items.slice(0, 4).map((m) => `<li><p class="ts-label">${esc(m.name)}</p><p class="at-fix-meta ts-caption"><span>${icon("user-round")}${esc(t("results.actor"))}: ${esc(m.actor)}</span><a href="${esc(m.source_url || "#")}" target="_blank" rel="noreferrer">${icon("book-open-text")}${esc(m.source_reference.split(".")[0])}</a></p></li>`).join("")}</ul></section>`).join("");
  }

  /** Results: the star map over ripples with the summary panel; then one light section per rail stage. */
  function results(ctx) {
    const { t, ui, esc } = ctx;
    const a = ctx.assessment;
    return `
      <section class="fx-stage at-res-stage at-galaxy-stage" data-sec="embed">
        <div class="at-layer at-field" data-fx="field"></div>
        <div class="at-layer" data-fx="galaxy"></div>
        <div class="at-sp"><div data-part="panel">${stagePanel(ctx, a, ctx.risks)}</div><div class="at-now" aria-live="polite"><span class="ts-caption">${esc(t("atlas.now"))}</span><p class="at-now-label" data-now-label>${esc(t("fx.galaxy.you"))}</p><div class="at-steps" data-now-dots></div></div></div>
        <div class="at-working at-replay" data-replay-host></div>
        <p class="ts-caption at-method">${esc(t("fx.galaxy.method"))}</p>
      </section>
      <div class="at-actions">
        <div class="at-wrap at-actions-in">
          <p class="ts-body-sm at-clamp at-desc" data-part="desc">${esc(a.request.description)}</p>
          ${ui.button({ label: t("results.edit"), icon: "pencil", variant: "quiet", size: "sm", attrs: { "data-go": "assess" } })}
          ${ui.button({ label: t("results.rerun"), icon: "refresh-cw", variant: "secondary", size: "sm", attrs: { "data-action": "rerun" } })}
          ${ui.button({ label: t("results.ask"), icon: "message-square-text", variant: "secondary", size: "sm", attrs: { "data-action": "chat" } })}
          ${ui.button({ label: t("results.copy"), icon: "link", variant: "secondary", size: "sm", attrs: { "data-toast": "copied" } })}
          ${ui.button({ label: t("results.export"), icon: "download", variant: "primary", size: "sm", attrs: { "data-toast": "exported" } })}
        </div>
      </div>
      <section class="at-wrap at-sec" data-sec="search"><div class="at-sec-head"><h2 class="ts-heading">${esc(t("results.similar"))}</h2><span class="ts-caption">${esc(t("results.match"))}</span></div>
        <div class="at-sim-grid"><ul class="at-incs" data-part="similar">${similarList(ctx, ctx.similar)}</ul>
        <figure class="at-tl"><figcaption><p class="ts-label">${esc(t("atlas.timeline"))}</p><p class="ts-caption at-muted">${esc(t("atlas.timeline.body"))}</p></figcaption><div class="fx-stage at-tl-stage"><div class="at-tl-chart" data-own="timeline"></div></div></figure></div></section>
      <div class="at-wrap at-grid" data-sec="score">
        <section class="at-sec"><h2 class="ts-heading">${esc(t("results.top"))}</h2><ol class="at-risks" data-part="risks">${riskList(ctx, ctx.risks)}</ol></section>
        <div class="fx-stage at-radar" data-fx="radar"></div>
      </div>
      <section class="at-wrap at-sec" data-sec="explain"><h2 class="ts-heading">${esc(t("results.summary"))}</h2><div data-part="evidence">${evidence(ctx, a)}</div></section>
      <section class="at-wrap at-sec at-graph-sec" data-sec="explain">
        <div class="at-graph-head"><h2 class="ts-heading">${esc(t("atlas.graph"))}</h2><p class="ts-body-sm at-muted">${esc(t("atlas.graph.body"))}</p></div>
        <div class="at-graph-grid">
          <div class="fx-stage at-graph" data-fx="graph"></div>
          <aside class="at-links"><p class="ts-subheading">${esc(t("atlas.links"))}</p><p class="ts-caption at-muted">${esc(t("atlas.links.body"))}</p><ol data-part="links">${linkList(ctx, ctx.similar)}</ol></aside>
        </div>
      </section>
      <section class="at-band" data-sec="act">
        <div class="at-wrap"><h2 class="ts-heading">${esc(t("atlas.flow"))}</h2><p class="ts-body-sm at-band-muted">${esc(t("atlas.flow.body"))}</p></div>
        <div class="at-wrap"><div class="fx-stage at-flow" data-fx="flow"></div></div>
      </section>
      <section class="at-wrap at-sec" data-sec="act"><h2 class="ts-heading">${esc(t("results.todo"))}</h2><div class="at-fixes" data-part="fixes">${fixes(ctx, ctx.mitigations)}</div><p class="ts-caption">${esc(t("results.attribution"))}</p></section>
      <p class="at-wrap ts-caption at-disclaimer">${ctx.icon("info")}<span>${esc(t("results.disclaimer"))}</span></p>`;
  }

  /** Trends: ripples and the stream hero with the ticker, KPIs, four charts and the caveats. */
  function trends(ctx) {
    const { t, ui, esc, num } = ctx;
    const s = ctx.data.snapshot;
    const kpi = (key, value) => `<div class="at-kpi"><p class="ts-caption">${esc(t(key))}</p><p class="ts-figure tabular" data-count="${value}">${num(value)}</p></div>`;
    const card = (key, chart, extra = "", note = "") => `<section class="at-panel"><div class="at-sec-head"><h2 class="ts-heading">${esc(t(key))}</h2>${extra}</div><div class="at-chart" data-chart="${chart}"></div>${note}</section>`;
    return `
      <section class="fx-stage at-trends-stage">
        <div class="at-layer at-field" data-fx="field"></div>
        <div class="at-trends-head"><h1 class="ts-title">${esc(t("trends.perYear"))}</h1><p class="ts-body-sm">${esc(t("atlas.trends.lead"))}</p></div>
        <div class="at-stream" data-fx="stream"></div>
        ${legend(ctx)}
      </section>
      <div class="at-stage-ticker fx-stage" data-fx="ticker"></div>
      <div class="at-wrap">
        <div class="at-kpis">${kpi("trends.kpi.incidents", s.incidents)}${kpi("trends.kpi.reports", s.reports)}${kpi("trends.kpi.labeled", s.labeled)}${kpi("trends.kpi.mitigations", s.mitigations)}</div>
        <div class="at-charts">
          ${card("trends.perYear", "perYear", "", ui.note("caution", t("trends.caveat.partial", { date: ctx.date(s.date) })))}
          ${card("trends.byRisk", "byRisk")}
          <section class="at-panel at-panel-wide"><div class="at-sec-head"><h2 class="ts-heading">${esc(t("atlas.river"))}</h2><span class="ts-caption at-muted">${esc(t("atlas.river.note"))}</span></div><div class="at-chart at-chart-tall" data-own="river"></div></section>
          <section class="at-panel at-panel-wide"><div class="at-sec-head"><h2 class="ts-heading">${esc(t("atlas.heat"))}</h2><span class="ts-caption at-muted">${esc(t("atlas.river.note"))}</span></div><div class="at-chart at-chart-tall" data-own="heat"></div></section>
          ${card("trends.topDevelopers", "topOrgs", ui.segmented("role", [{ value: "developer", label: t("trends.role.developer") }, { value: "deployer", label: t("trends.role.deployer") }], "developer"))}
          ${card("trends.coverage", "coverage", "", `<p class="ts-caption">${esc(t("trends.caveat.predicted"))}</p>`)}
        </div>
        <p class="ts-caption at-caveat">${ctx.icon("info")}<span>${esc(t("trends.caveat.dates"))}</span></p>
      </div>`;
  }

  /** Error page on a ripple stage: mark, code, one line, actions. */
  function error(ctx) {
    const { t, ui, esc } = ctx;
    const key = ctx.code;
    const primary = key === "404" ? ui.button({ label: t("error.action.home"), icon: "scan-search", variant: "primary", attrs: { "data-go": "assess" } }) : ui.button({ label: t("error.action.retry"), icon: "refresh-cw", variant: "primary", attrs: { "data-toast": "network" } });
    return `<section class="fx-stage at-error"><div class="at-layer" data-fx="field"></div>
      <div class="at-error-in"><span class="at-error-mark" data-mark="${key}"></span>${key === "offline" ? "" : `<p class="err-code tabular">${esc(key)}</p>`}<h1 class="ts-title">${esc(t(`error.${key}.title`))}</h1><p class="ts-body">${esc(t(`error.${key}.body`))}</p><div class="err-actions">${primary}${ui.button({ label: t("error.action.back"), variant: "secondary", attrs: { "data-go": "assess" } })}</div></div></section>`;
  }

  /** Chat drawer: light panel under a slim stage strip. */
  function chatFrame(ctx, inner) {
    return `<div class="at-chat"><div class="at-chat-strip fx-stage" aria-hidden="true"></div>${inner}</div>`;
  }

  /** Mount the ripple field under another effect; that effect's pause button drives both layers. */
  function ambient(ctx, app, host, intensity) {
    const field = ctx.fx.mount("field", app.querySelector('[data-fx="field"]'), { kind: "contour", intensity, controls: false });
    app.querySelector(`[data-fx="${host}"]`).addEventListener("fx-pause", (e) => (e.detail.paused ? field.pause() : field.resume()));
    return field;
  }

  /** Domain number for an ECharts series or category name (strips the "(model)" suffix). */
  function domainOfName(ctx, name) {
    const base = String(name || "").replace(/\s*\(.*\)$/, "");
    return DOMAINS.find((d) => ctx.t(`domain.${d}.short`) === base) || 0;
  }

  /** Run `fn(el)` once, the first time `el` scrolls into view (charts animate in only when seen). */
  function whenVisible(el, fn) {
    if (!el) return;
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.disconnect();
      fn(el);
    }, { rootMargin: "0px 0px -10% 0px" });
    io.observe(el);
    observers.push(io);
  }

  /** Entrance motion for chart k: tokens' 600 ms cubic-out, staggered by chart and by item. */
  const anim = (k) => (reducedMotion() ? { animation: false } : { animationDuration: 600, animationEasing: "cubicOut", animationDelay: (i) => k * 80 + i * 12 });

  /** An ECharts instance owned by this direction (disposed on the next render). */
  function own(el, option, wire) {
    const c = window.echarts.init(el, null, { renderer: "canvas" });
    c.setOption(option);
    ownCharts.push(c);
    wire?.(c);
    return c;
  }

  /** Hovering a risk type in a chart highlights it in the stream. */
  function syncStream(ctx, c) {
    c?.on("mouseover", (e) => fx.stream?.highlightDomain(domainOfName(ctx, e.seriesName) || domainOfName(ctx, Array.isArray(e.data) ? e.data[2] : e.name) || (e.seriesType === "heatmap" ? e.value[1] + 1 : 0) || pinned));
    c?.on("mouseout", () => fx.stream?.highlightDomain(pinned));
  }

  const tooltip = (th) => ({ confine: true, backgroundColor: th.inverse, borderWidth: 0, padding: [6, 8], textStyle: { color: th.inverseText, fontFamily: th.font, fontSize: 12 } });

  /** Streamgraph of human-labeled incidents per risk type and year. */
  function riverOption(ctx, th) {
    const { years, human } = window.LabCharts.yearMatrix(ctx.data.trend, 2012);
    const data = DOMAINS.flatMap((d) => years.map((y, k) => [y, human[d][k], ctx.t(`domain.${d}.short`)]));
    return {
      ...anim(2), color: th.series, textStyle: { fontFamily: th.font, color: th.muted, fontSize: 11 },
      tooltip: { ...tooltip(th), trigger: "axis", axisPointer: { type: "line", lineStyle: { color: th.border } }, formatter: (ps) => `${Math.round(ps[0].value[0])}<br>${ps.filter((p) => p.value[1]).map((p) => `${p.marker}${ctx.esc(p.value[2])}: ${ctx.num(p.value[1])}`).join("<br>")}` },
      singleAxis: { type: "value", min: years[0], max: years[years.length - 1], interval: 2, top: 12, bottom: 28, left: 16, right: 16, axisLabel: { formatter: String, color: th.muted }, axisLine: { lineStyle: { color: th.border } }, axisTick: { lineStyle: { color: th.border } }, splitLine: { show: false } },
      series: [{ type: "themeRiver", data, label: { show: false }, emphasis: { focus: "self", label: { show: false } }, blur: { itemStyle: { opacity: 0.2 } } }],
    };
  }

  /** Year × risk type heatmap with counts; sequential scale from the surface to the accent. */
  function heatOption(ctx, th, app) {
    const { years, human } = window.LabCharts.yearMatrix(ctx.data.trend, 2012);
    const ink = getComputedStyle(app).getPropertyValue("--c-accent-ink").trim();
    const max = Math.max(...DOMAINS.flatMap((d) => human[d]));
    const data = DOMAINS.flatMap((d) => years.map((y, k) => ({ value: [k, d - 1, human[d][k]], label: { color: human[d][k] > max * 0.5 ? ink : th.text } })));
    return {
      ...anim(3), textStyle: { fontFamily: th.font, color: th.muted, fontSize: 11 },
      tooltip: { ...tooltip(th), formatter: (p) => `${ctx.esc(ctx.t(`domain.${p.value[1] + 1}.short`))} · ${years[p.value[0]]}: ${ctx.num(p.value[2])}` },
      grid: { left: 4, right: 8, top: 8, bottom: 24, containLabel: true },
      xAxis: { type: "category", data: years.map(String), axisLine: { lineStyle: { color: th.border } }, axisTick: { show: false }, axisLabel: { color: th.muted }, splitArea: { show: false } },
      yAxis: { type: "category", inverse: true, data: DOMAINS.map((d) => ctx.t(`domain.${d}.short`)), axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: th.text } },
      visualMap: { show: false, min: 0, max, inRange: { color: [th.surface2, th.accent] } },
      series: [{ type: "heatmap", data, label: { show: true, fontSize: 10, fontFamily: th.mono, formatter: (p) => (p.value[2] ? p.value[2] : "") }, itemStyle: { borderColor: th.surface, borderWidth: 2, borderRadius: 3 }, emphasis: { itemStyle: { borderColor: th.text, borderWidth: 1 } } }],
    };
  }

  /** Evidence timeline on a dark mini stage: year × match %, dots in domain color sized by news reports. */
  function timelineOption(ctx, el, list) {
    const cs = getComputedStyle(el);
    const v = (n) => cs.getPropertyValue(n).trim();
    const top = [...list].sort((a, b) => b.score - a.score).slice(0, 3).map((s) => s.incident_id);
    const data = list.map((s) => {
      const rep = ctx.data.incidents[s.incident_id]?.reports;
      const col = v(`--c-stage-series-${s.i}`) || v("--c-stage-unlabeled");
      return { id: s.incident_id, title: s.title, value: [s.year, Math.round(s.score * 100)], symbolSize: rep ? 8 + Math.sqrt(rep) * 2.2 : 12, itemStyle: { color: col, shadowBlur: 12, shadowColor: col, borderColor: v("--c-stage"), borderWidth: 1 }, label: { show: top.includes(s.incident_id), formatter: `#${s.incident_id}`, position: "right", color: v("--c-stage-text"), fontFamily: v("--f-mono"), fontSize: 11 } };
    });
    const ys = data.map((d) => d.value[0]), ms = data.map((d) => d.value[1]);
    const axis = { axisLine: { lineStyle: { color: v("--c-stage-line") } }, axisTick: { show: false }, axisLabel: { color: v("--c-stage-muted"), fontSize: 11 }, splitLine: { lineStyle: { color: v("--c-stage-line"), type: "dashed" } }, nameTextStyle: { color: v("--c-stage-muted"), fontSize: 11 } };
    return {
      ...(reducedMotion() ? { animation: false } : { animationDuration: 900, animationEasing: "bounceOut", animationDelay: (i) => i * 90 }),
      textStyle: { fontFamily: cs.fontFamily },
      grid: { left: 8, right: 56, top: 24, bottom: 8, containLabel: true },
      tooltip: { confine: true, backgroundColor: v("--c-stage-2"), borderColor: v("--c-stage-line"), textStyle: { color: v("--c-stage-text"), fontSize: 12 }, formatter: (p) => `#${p.data.id} ${ctx.esc(p.data.title)}<br>${ctx.esc(ctx.t("atlas.timeline.tip", { year: p.value[0], pct: p.value[1] }))}` },
      xAxis: { type: "value", name: ctx.t("atlas.timeline.x"), nameLocation: "end", min: Math.min(...ys) - 1, max: Math.max(...ys), minInterval: 1, splitNumber: 6, ...axis, axisLabel: { ...axis.axisLabel, formatter: String } },
      yAxis: { type: "value", name: ctx.t("atlas.timeline.y"), min: Math.floor((Math.min(...ms) - 4) / 5) * 5, max: Math.ceil((Math.max(...ms) + 2) / 5) * 5, ...axis },
      series: [{ type: "scatter", data, emphasis: { scale: 1.5, label: { show: true } } }],
    };
  }

  /** The galaxy's tour order for a check (lib/fx/galaxy.js buildStops): each match, the whole check, the top 3 risk types. */
  function stopsFor(ctx, k, a) {
    const ids = new Set(ctx.map.rows.map((r) => r[0]));
    const near = (ctx.map.checks[k]?.neighbours || []).filter((id) => ids.has(id)).map((id) => ({ type: "incident", id }));
    return [...near, { type: "check" }, ...window.LabCore.rankedRisks(a).filter((r) => r.i).slice(0, 3).map((r) => ({ type: "domain", domain: r.i }))];
  }

  /** "Now showing" strip: the galaxy tour's current stop and clickable step dots. */
  function nowShowing(ctx, app, stop, k, total) {
    if (!stop) return;
    tourStops[k] = stop;
    const lbl = app.querySelector("[data-now-label]");
    const dots = app.querySelector("[data-now-dots]");
    if (!lbl) return;
    if (stop.type === "incident") {
      const s = curSimilar.find((x) => x.incident_id === stop.id);
      const title = s?.title || ctx.map.rows.find((r) => r[0] === stop.id)?.[5] || "";
      lbl.textContent = s ? ctx.t("atlas.now.incident", { id: stop.id, title, pct: ctx.pct(s.score) }) : `#${stop.id} ${title}`;
    } else lbl.textContent = stop.type === "domain" ? ctx.t(`domain.${stop.domain}.short`) : ctx.t("fx.galaxy.you");
    if (dots.childElementCount !== total) dots.innerHTML = Array.from({ length: total }, (_, j) => `<button type="button" class="at-step" data-action="tourstep" data-k="${j}" aria-label="${ctx.esc(ctx.t("atlas.step", { n: j + 1, total }))}"></button>`).join("");
    [...dots.children].forEach((b, j) => b.setAttribute("aria-current", String(j === k)));
  }

  /** Mount effects for the page the lab just rendered. Charts mount when first scrolled into view. */
  const mounts = {
    assess(ctx, app) {
      fx.galaxy = ctx.fx.mount("galaxy", app.querySelector('[data-fx="galaxy"]'), { map: ctx.map, check: null, mode: "full", fit: "cover", flyIn: false, labels: false, interactive: false, autopilot: true, onPick: ctx.openIncident, onStop: (stop) => app.querySelectorAll(".at-lchip").forEach((c) => c.classList.toggle("is-touring", stop?.type === "domain" && Number(c.dataset.dom) === stop.domain)) });
      fx.field = ambient(ctx, app, "galaxy", 0.2);
      fx.ticker = ctx.fx.mount("ticker", app.querySelector('[data-fx="ticker"]'), { items: ctx.data.latest, onStage: false, onPick: ctx.openIncident });
    },
    results(ctx, app) {
      const cont = handoff;
      handoff = false;
      curSimilar = ctx.similar;
      tourStops = stopsFor(ctx, 0, ctx.assessment);
      fx.galaxy = ctx.fx.mount("galaxy", app.querySelector('[data-fx="galaxy"]'), { map: ctx.map, check: 0, flyIn: !cont, landed: cont, mode: "focus", labels: true, fit: "cover", padding: panelPad(), interactive: false, autopilot: true, onPick: ctx.openIncident, onHover: (id) => graphFocus(id), onStop: (stop, k, total) => nowShowing(ctx, app, stop, k, total) });
      fx.field = ambient(ctx, app, "galaxy", ctx.risks[0].score);
      fx.radar = ctx.fx.mount("radar", app.querySelector('[data-fx="radar"]'), { risks: ctx.risks, similar: ctx.similar, onPick: ctx.openIncident, onDomain: (i) => lightDomain(i), onHover: (i) => lightDomain(i || pinned, "radar") });
      fx.graph = ctx.fx.mount("graph", app.querySelector('[data-fx="graph"]'), { assessment: ctx.assessment, onPick: ctx.openIncident });
      const chart = window.echarts.getInstanceByDom(app.querySelector('[data-fx="graph"]').firstElementChild);
      chart?.on("mouseover", (e) => { if (e.dataType === "node" && /^i\d+$/.test(e.name)) lightIncident(Number(e.name.slice(1)), false); });
      chart?.on("mouseout", () => app.querySelectorAll("[data-inc].is-lit").forEach((n) => n.classList.remove("is-lit")));
      fx.flow = ctx.fx.mount("flow", app.querySelector('[data-fx="flow"]'), { assessment: ctx.assessment, onDomain: (i) => jump(app, "score", i), onFix: (m) => m.source_url && window.open(m.source_url, "_blank", "noreferrer") });
      whenVisible(app.querySelector('[data-own="timeline"]'), (el) => own(el, timelineOption(ctx, el, ctx.similar), (c) => {
        c.on("mouseover", (e) => lightIncident(e.data.id, true));
        c.on("mouseout", () => graphFocus(null));
      }));
      if (ctx.page === "results") reveal(app, cont);
      watch(app);
    },
    trends(ctx, app) {
      fx.stream = ctx.fx.mount("stream", app.querySelector('[data-fx="stream"]'), { trend: ctx.data.trend });
      fx.field = ambient(ctx, app, "stream", 0.35);
      fx.ticker = ctx.fx.mount("ticker", app.querySelector('[data-fx="ticker"]'), { items: ctx.data.latest, onStage: true, onPick: ctx.openIncident });
      app.querySelectorAll("[data-chart]").forEach((el, k) => whenVisible(el, () => {
        window.LabCharts.render(el, el.dataset.chart, { ...(el.dataset.chart === "perYear" ? { kind: "bar", legend: false } : {}), patch: () => anim(k) });
        syncStream(ctx, window.echarts.getInstanceByDom(el));
      }));
      const th = window.LabCharts.theme(app);
      whenVisible(app.querySelector('[data-own="river"]'), (el) => own(el, riverOption(ctx, th), (c) => syncStream(ctx, c)));
      whenVisible(app.querySelector('[data-own="heat"]'), (el) => own(el, heatOption(ctx, th, app), (c) => syncStream(ctx, c)));
      if (!reducedMotion()) app.querySelectorAll("[data-count]").forEach((el, k) => { el.textContent = "0"; whenVisible(el, () => later(() => window.LabFx.scramble(el, Number(el.dataset.count), { ms: 1100 }), k * 90)); });
    },
    error(ctx, app) {
      fx.field = ctx.fx.mount("field", app.querySelector('[data-fx="field"]'), { kind: "contour", intensity: { 404: 0.25, 500: 0.85, 503: 0.6, offline: 0.15 }[ctx.code] });
    },
  };

  /** Results reveal: fly-in and links, then the panel rises, top scores count up, the headline types in. */
  function reveal(app, cont) {
    if (reducedMotion()) return;
    const panel = app.querySelector(".at-sp");
    const delay = cont ? 150 : 1700;
    panel.style.setProperty("--at-d", `${delay}ms`);
    panel.classList.add("at-rise");
    const nums = [...panel.querySelectorAll("[data-n]")];
    const head = panel.querySelector("[data-headline]");
    const text = head.textContent;
    nums.forEach((n) => (n.textContent = "0"));
    head.textContent = "";
    later(() => nums.forEach((n) => window.LabFx.scramble(n, Number(n.dataset.n), { ms: 700, format: String })), delay + 250);
    later(() => window.LabFx.typewriter(head, text, { cps: 140 }), delay + 900);
  }

  /** Keep a rail node visible when the rail scrolls sideways (narrow screens). */
  function keepInView(r, node) {
    if (!node || r.scrollWidth <= r.clientWidth) return;
    const a = node.getBoundingClientRect(), b = r.getBoundingClientRect();
    r.scrollTo({ left: r.scrollLeft + a.left - b.left - (b.width - a.width) / 2, behavior: reducedMotion() ? "auto" : "smooth" });
  }

  /** Scroll spy: light the rail node of the section under the sticky header. */
  function watch(app) {
    const r = app.querySelector(".at-rail");
    const nodes = [...r.querySelectorAll(".at-rnode")];
    const secs = [...app.querySelectorAll("[data-sec]")];
    let raf = 0;
    const mark = () => {
      raf = 0;
      if (r.classList.contains("is-playing")) return;
      const line = Math.max(app.querySelector(".at-head").getBoundingClientRect().bottom + 120, innerHeight * 0.45);
      let s = scrollY < 60 ? "describe" : "embed";
      if (s !== "describe") for (const sec of secs) if (sec.getBoundingClientRect().top <= line) s = sec.dataset.sec;
      if (s === r.dataset.cur) return;
      r.dataset.cur = s;
      nodes.forEach((n) => { const on = n.dataset.node === s; n.classList.toggle("is-current", on); n.classList.remove("is-done"); if (on) keepInView(r, n); });
    };
    const onScroll = () => { if (!raf) raf = requestAnimationFrame(mark); };
    addEventListener("scroll", onScroll, { passive: true });
    offScroll = () => { removeEventListener("scroll", onScroll); cancelAnimationFrame(raf); };
    mark();
  }

  /** Scroll Results to the section for a rail stage (Describe is the top; Embed keeps the star map in view). */
  function jump(app, stage, dom) {
    const behavior = reducedMotion() ? "auto" : "smooth";
    if (dom) lightDomain(dom);
    if (stage === "describe") return scrollTo({ top: 0, behavior });
    const sec = app.querySelector(`[data-sec="${stage}"]`);
    const head = app.querySelector(".at-head").getBoundingClientRect().bottom;
    const top = sec.getBoundingClientRect().top + scrollY - head - (app.querySelector(".at-actions")?.offsetHeight || 0) - 8;
    scrollTo({ top: stage === "embed" ? Math.max(top, 120) : top, behavior });
  }

  /** Draw marks, mount the page's effects and wire hover links between lists and the stages. */
  function mount(ctx, app) {
    fx = {};
    timers.forEach(clearTimeout);
    timers = [];
    observers.forEach((o) => o.disconnect());
    observers = [];
    ownCharts.forEach((c) => c.dispose());
    ownCharts = [];
    tourStops = [];
    offScroll?.();
    offScroll = null;
    pinned = 0;
    const cs = getComputedStyle(app);
    const accent = cs.getPropertyValue("--c-accent").trim();
    const ink = cs.getPropertyValue("--c-accent-ink").trim();
    app.querySelectorAll("[data-mark]").forEach((el) => {
      const code = el.dataset.mark;
      el.innerHTML = window.LabMark.svg({ accent, ink, size: code ? 88 : 22, lit: code === "404" ? -1 : 1, broken: ["500", "503", "offline"].includes(code) });
    });
    const page = ctx.page === "chat" ? "results" : ctx.page;
    if (page !== "assess" && page !== "results") handoff = false;
    mounts[page]?.(ctx, app);
    if (app._atWired) return;
    app._atWired = true;
    app.addEventListener("pointerover", (e) => hover(e, true));
    app.addEventListener("pointerout", (e) => hover(e, false));
  }

  /** Hovering a risk type or an incident anywhere lights it on every live stage and in the lists. */
  function hover(e, on) {
    const app = e.currentTarget;
    const rc = e.target.closest?.("[data-check]");
    if (rc && fx.galaxy && app.dataset.page === "assess") {
      if (rc.contains(e.relatedTarget)) return;
      return fx.galaxy.update(on ? { check: Number(rc.dataset.check), flyIn: true, mode: "focus", labels: true } : { check: null, mode: "full", labels: false });
    }
    const inc = e.target.closest?.("[data-star],[data-incident]");
    if (inc) {
      if (inc.contains(e.relatedTarget)) return;
      return on ? lightIncident(Number(inc.dataset.star || inc.dataset.incident), true) : graphFocus(null);
    }
    const hub = e.target.closest?.("[data-hub]");
    if (hub && !hub.contains(e.relatedTarget)) graphName(on ? hub.dataset.hub : null);
    const key = e.target.closest?.(".at-flow [data-key]")?.dataset.key;
    if (key) {
      const d = /^[rf](\d)/.exec(key);
      return lightDomain(on && d ? Number(d[1]) : pinned);
    }
    const dom = e.target.closest?.("[data-dom]");
    if (!dom || (!on && dom.contains(e.relatedTarget))) return;
    if (dom.getAttribute("aria-pressed") === "true") return;
    if (on && dom.closest(".at-sp")) fx.galaxy?.tourTo?.({ type: "domain", domain: Number(dom.dataset.dom) });
    lightDomain(on ? Number(dom.dataset.dom) : pinned);
  }

  /** One risk type (0 = all) on the star map, radar, stream and charts; other rows dim. */
  function lightDomain(i, from) {
    fx.galaxy?.setDomain(i);
    if (from !== "radar") fx.radar?.highlight(i || null);
    fx.stream?.highlightDomain(i);
    if (document.querySelector("#app [data-chart]")) window.LabCharts.focusDomain(i ? window.LabCore.t(`domain.${i}.short`) : null);
    document.querySelectorAll("#app li[data-dom], #app .at-lchip, #app .at-fixgroup").forEach((n) => n.classList.toggle("is-dim", !!i && Number(n.dataset.dom) !== i));
  }

  /** One incident: tour the star map to it (or focus it), light its graph node, timeline dot and list row. */
  function lightIncident(id, toGraph) {
    if (fx.galaxy?.tourTo) fx.galaxy.tourTo({ type: "incident", id });
    else fx.galaxy?.focusIncident(id);
    if (toGraph) graphFocus(id);
    const tl = document.querySelector('#app [data-own="timeline"]');
    const c = tl && window.echarts.getInstanceByDom(tl);
    if (c) {
      c.dispatchAction({ type: "downplay", seriesIndex: 0 });
      const k = c.getOption().series[0].data.findIndex((d) => d.id === id);
      if (k >= 0) c.dispatchAction({ type: "highlight", seriesIndex: 0, dataIndex: k });
    }
    document.querySelectorAll("#app [data-inc]").forEach((n) => n.classList.toggle("is-lit", Number(n.dataset.inc) === id));
  }

  /** Highlight a graph node by incident id (null clears). */
  const graphFocus = (id) => graphName(id == null ? null : `i${id}`);
  function graphName(name) {
    const el = document.querySelector('#app [data-fx="graph"]');
    const chart = el && window.echarts.getInstanceByDom(el.firstElementChild);
    if (!chart) return;
    chart.dispatchAction({ type: "downplay", seriesIndex: 0 });
    if (name) chart.dispatchAction({ type: "highlight", seriesIndex: 0, name });
    if (name == null) {
      document.querySelectorAll("#app [data-inc].is-lit").forEach((n) => n.classList.remove("is-lit"));
      const tl = document.querySelector('#app [data-own="timeline"]');
      if (tl) window.echarts.getInstanceByDom(tl)?.dispatchAction({ type: "downplay", seriesIndex: 0 });
    }
  }

  /** Role toggle re-renders the organizations chart. */
  function onSegment(name, value, ctx, app) {
    if (name !== "role") return;
    const el = app.querySelector('[data-chart="topOrgs"]');
    window.echarts.getInstanceByDom(el)?.dispose();
    window.LabCharts.render(el, "topOrgs", { role: value });
    el.closest(".at-panel").querySelector(".ts-heading").textContent = ctx.t(value === "deployer" ? "trends.topDeployers" : "trends.topDevelopers");
  }

  /** Check again: a short reasoning replay over the stage, then every effect and text part moves to the edited check. */
  function rerun(ctx, app) {
    const host = app.querySelector("[data-replay-host]");
    if (!host || host.classList.contains("is-on")) return;
    const a = ctx.rerun;
    jump(app, "describe");
    host.classList.add("is-on");
    playRail(app, 1500);
    const apply = () => {
      const similar = window.LabCore.similar(a);
      fx.replay?.destroy();
      fx.replay = null;
      host.replaceChildren();
      host.classList.remove("is-on");
      curSimilar = similar;
      tourStops = stopsFor(ctx, 3, a);
      fx.galaxy?.update({ check: 3 });
      const tl = app.querySelector('[data-own="timeline"]');
      if (tl) window.echarts.getInstanceByDom(tl)?.setOption(timelineOption(ctx, tl, similar), true);
      fx.field?.update({ intensity: ctx.rerunRisks[0].score });
      fx.radar?.update({ risks: ctx.rerunRisks, similar });
      fx.flow?.update({ assessment: a });
      fx.graph?.update({ assessment: a });
      const parts = { panel: stagePanel(ctx, a, ctx.rerunRisks, ctx.risks), desc: ctx.esc(a.request.description), risks: riskList(ctx, ctx.rerunRisks, ctx.risks), similar: similarList(ctx, similar), evidence: evidence(ctx, a), links: linkList(ctx, similar), fixes: fixes(ctx, window.LabCore.mitigations(a)) };
      for (const [k, html] of Object.entries(parts)) {
        const node = app.querySelector(`[data-part="${k}"]`);
        node.innerHTML = html;
        node.classList.remove("mo-fade-in", "at-rise");
        void node.offsetWidth;
        node.classList.add("mo-fade-in");
        if (window.lucide) window.lucide.createIcons({ icons: window.lucide.icons, root: node, attrs: { "stroke-width": 1.75 } });
      }
      if (!reducedMotion()) app.querySelectorAll(".at-sp [data-n]").forEach((n) => window.LabFx.scramble(n, Number(n.dataset.n), { ms: 600, format: String }));
    };
    // Timed, not onDone: the console's loop pauses off screen, and the update must land even if the user scrolls away.
    fx.replay = ctx.fx.mount("reasoning", host, { assessment: a, description: a.request.description, duration: 1500 });
    later(apply, reducedMotion() ? 0 : 1750);
  }

  /** Examples fill the box; legend chips pin a risk type; rail nodes jump; Check again replays the check. */
  function onAction(action, el, ctx, app) {
    if (action === "example") {
      const ta = app.querySelector("#describe");
      ta.value = ctx.data.assessments[Number(el.dataset.i)].request.description;
      ta.dispatchEvent(new Event("input"));
      ta.focus();
    }
    if (action === "domain") {
      const i = Number(el.dataset.dom);
      pinned = pinned === i ? 0 : i;
      app.querySelectorAll(".at-lchip").forEach((c) => c.setAttribute("aria-pressed", String(Number(c.dataset.dom) === pinned)));
      lightDomain(pinned);
      if (i) fx.galaxy?.tourTo?.({ type: "domain", domain: i });
    }
    if (action === "tour") fx.galaxy?.tourTo?.({ type: "incident", id: Number(el.dataset.id) });
    if (action === "tourstep") {
      const stop = tourStops[Number(el.dataset.k)];
      if (stop) fx.galaxy?.tourTo?.(stop);
    }
    if (action === "rail") jump(app, el.dataset.stage);
    if (action === "rerun") rerun(ctx, app);
  }

  window.LAB.registerDirection({
    id: "atlas",
    name: "Atlas",
    palette: "frost",
    workingMs: WORK_MS + 200,
    info: {
      kind: "Round 3",
      thesis: "Every incident is a star; your system lands among the ones most like it, and the pipeline rail shows how it got there.",
      world: "Embedding atlases and live threat maps over a slow contour terrain, framed by a calm Linear-like product UI.",
      layout: "Slim top bar with the six-stage pipeline rail; full-bleed dark stages (star map, knowledge graph, flow) carry the data; light sections, one per rail stage, hold the detail.",
      density: "Low on top, medium below: generous whitespace, hairline dividers.",
      type: "Host Grotesk for UI and headings, JetBrains Mono for scores and IDs.",
      signature: "The risk star map over ripples that run faster and warmer with higher risk; every risk type and incident you hover lights up on every stage.",
      kept: ["Linear spacing and hairlines", "Embedding Atlas point map", "Kaspersky live feed", "Pipeline rail (from C)", "Contour field (from C)", "Knowledge graph (from C)"],
      risk: "Many moving layers: the ripples must stay quiet under the stars, and the linked highlights must stay readable rather than busy.",
      source: "Round 3: Atlas picked; rail, ripples and graph merged in from Pipeline.",
    },
    shell, pages: { assess, results, trends, error }, working, chatFrame, mount, onSegment, onAction,
  });
})();
