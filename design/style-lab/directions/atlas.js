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
    const tip = ctx.t("results.score.tip", { model: ctx.pct(r.classifier_probability), share: ctx.pct(r.neighbour_share) });
    return `<span class="at-score" data-tip="${ctx.esc(tip)}">${ctx.ui.meter(r.score, { domain: r.i, i: k })}<span class="tabular ts-data">${ctx.pct(r.score)}</span></span>`;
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
      <p class="ts-caption">${esc(t("results.top"))}</p><ol class="at-sp-list">${top}</ol>`;
  }

  /** Ranked risk list with meters and evidence citations. */
  function riskList(ctx, risks, prev) {
    const { t, ui, esc } = ctx;
    return risks.map((r, k) => `<li class="at-risk" data-dom="${r.i}"><span class="ts-caption tabular">${r.rank}</span><span class="at-risk-name">${ui.domain(r.i)}${changed(ctx, r, prev)}</span>${ui.levelBadge(r.score)}${score(ctx, r, k)}<span class="at-cites">${r.supporting_incident_ids.slice(0, 3).map(ui.cite).join("")}</span></li>`).join("") + `<li class="at-risk-foot ts-caption">${esc(t("results.level.tip"))}</li>`;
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
        <div class="at-sp" data-part="panel">${stagePanel(ctx, a, ctx.risks)}</div>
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
      <section class="at-wrap at-sec" data-sec="search"><div class="at-sec-head"><h2 class="ts-heading">${esc(t("results.similar"))}</h2><span class="ts-caption">${esc(t("results.match"))}</span></div><ul class="at-incs" data-part="similar">${similarList(ctx, ctx.similar)}</ul></section>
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

  /** Mount effects for the page the lab just rendered. */
  const mounts = {
    assess(ctx, app) {
      fx.galaxy = ctx.fx.mount("galaxy", app.querySelector('[data-fx="galaxy"]'), { map: ctx.map, check: null, mode: "full", fit: "cover", flyIn: false, labels: false, onPick: ctx.openIncident });
      fx.field = ambient(ctx, app, "galaxy", 0.2);
      fx.ticker = ctx.fx.mount("ticker", app.querySelector('[data-fx="ticker"]'), { items: ctx.data.latest, onStage: false, onPick: ctx.openIncident });
    },
    results(ctx, app) {
      const cont = handoff;
      handoff = false;
      fx.galaxy = ctx.fx.mount("galaxy", app.querySelector('[data-fx="galaxy"]'), { map: ctx.map, check: 0, flyIn: !cont, landed: cont, mode: "focus", labels: true, fit: "cover", padding: panelPad(), onPick: ctx.openIncident, onHover: (id) => graphFocus(id) });
      fx.field = ambient(ctx, app, "galaxy", ctx.risks[0].score);
      fx.radar = ctx.fx.mount("radar", app.querySelector('[data-fx="radar"]'), { risks: ctx.risks, similar: ctx.similar, onPick: ctx.openIncident, onDomain: (i) => lightDomain(i), onHover: (i) => lightDomain(i || pinned, "radar") });
      fx.graph = ctx.fx.mount("graph", app.querySelector('[data-fx="graph"]'), { assessment: ctx.assessment, onPick: ctx.openIncident });
      const chart = window.echarts.getInstanceByDom(app.querySelector('[data-fx="graph"]').firstElementChild);
      chart?.on("mouseover", (e) => { if (e.dataType === "node" && /^i\d+$/.test(e.name)) lightIncident(Number(e.name.slice(1)), false); });
      chart?.on("mouseout", () => app.querySelectorAll("[data-inc].is-lit").forEach((n) => n.classList.remove("is-lit")));
      fx.flow = ctx.fx.mount("flow", app.querySelector('[data-fx="flow"]'), { assessment: ctx.assessment, onDomain: (i) => jump(app, "score", i), onFix: (m) => m.source_url && window.open(m.source_url, "_blank", "noreferrer") });
      if (ctx.page === "results") reveal(app, cont);
      watch(app);
    },
    trends(ctx, app) {
      fx.stream = ctx.fx.mount("stream", app.querySelector('[data-fx="stream"]'), { trend: ctx.data.trend });
      fx.field = ambient(ctx, app, "stream", 0.35);
      fx.ticker = ctx.fx.mount("ticker", app.querySelector('[data-fx="ticker"]'), { items: ctx.data.latest, onStage: true, onPick: ctx.openIncident });
      app.querySelectorAll("[data-chart]").forEach((el) => {
        window.LabCharts.render(el, el.dataset.chart, el.dataset.chart === "perYear" ? { kind: "bar", legend: false } : {});
        const c = window.echarts.getInstanceByDom(el);
        c?.on("mouseover", (e) => fx.stream?.highlightDomain(domainOfName(ctx, e.seriesName) || domainOfName(ctx, e.name) || pinned));
        c?.on("mouseout", () => fx.stream?.highlightDomain(pinned));
      });
      if (!reducedMotion()) app.querySelectorAll("[data-count]").forEach((el, k) => { el.textContent = "0"; later(() => window.LabFx.scramble(el, Number(el.dataset.count), { ms: 1100 }), 150 + k * 90); });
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

  /** One incident: fly the star map to it, light its graph node and its list row. */
  function lightIncident(id, toGraph) {
    fx.galaxy?.focusIncident(id);
    if (toGraph) graphFocus(id);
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
    if (name == null) document.querySelectorAll("#app [data-inc].is-lit").forEach((n) => n.classList.remove("is-lit"));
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
      fx.galaxy?.update({ check: 3 });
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
