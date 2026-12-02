// Style C, Pipeline: light Stripe/Linear-like pages with a persistent pipeline rail and dark stages that show the
// check's data flowing through the AI: words to numbers to risks to fixes.
(function () {
  "use strict";
  Object.assign(window.STRINGS["en-US"], {
    "pipeline.rail": "How a check works",
    "pipeline.stage.describe": "Describe",
    "pipeline.stage.embed": "Embed",
    "pipeline.stage.search": "Search 1,832 incidents",
    "pipeline.stage.score": "Score 7 risk types",
    "pipeline.stage.explain": "Explain",
    "pipeline.stage.act": "Act",
    "pipeline.stage.failed": "This step failed",
    "pipeline.idle.title": "What happens when you check",
    "pipeline.idle.describe": "Your words, as you wrote them",
    "pipeline.idle.embed": "384 numbers that hold the meaning",
    "pipeline.idle.search": "The closest real incidents",
    "pipeline.idle.score": "A score for each risk type",
    "pipeline.idle.explain": "A short summary with sources",
    "pipeline.idle.act": "Fixes, each with who does it",
    "pipeline.flow": "From your system to risks to fixes",
    "pipeline.search.body": "Your check sits among the incidents most like it.",
    "pipeline.score.body": "Each risk type gets a score from the model and from similar incidents.",
    "pipeline.explain.body": "Why these risks, with the incidents behind them.",
    "pipeline.graph": "How the incidents connect",
    "pipeline.trends.lead": "Every point is one incident, placed in the year it became public.",
    "pipeline.latest": "Newest incidents",
  });

  const STAGES = ["describe", "embed", "search", "score", "explain", "act"];
  const NAV = [
    { id: "assess", key: "nav.assess" },
    { id: "trends", key: "nav.trends" },
    { id: "companies", key: "nav.companies" },
    { id: "library", key: "nav.library" },
    { id: "model", key: "nav.model" },
  ];
  // Live effect instances and the scroll spy for the current render.
  let fx = {};
  let spy = null;

  /** Pipeline rail: six stages on one line with flowing particles; links on Results, failing stage on errors. */
  function rail(ctx) {
    const { t, esc } = ctx;
    const failed = ctx.page === "error" ? { 500: "score", 503: "search" }[ctx.code] : null;
    const live = ctx.page === "results" || ctx.page === "chat";
    const nodes = STAGES.map((s, k) => {
      const label = esc(t(`pipeline.stage.${s}`));
      const cls = `pl-node${failed === s ? " is-failed" : ""}`;
      const inner = `<span class="pl-dot" aria-hidden="true"></span><span class="pl-num tabular" aria-hidden="true">${k + 1}</span><span class="pl-lbl">${label}</span>`;
      if (failed === s) return `<li class="${cls}" data-tip="${esc(t("pipeline.stage.failed"))}">${ctx.icon("triangle-alert")}<span class="pl-lbl">${label}</span><span class="sr-only">${esc(t("pipeline.stage.failed"))}</span></li>`;
      return live ? `<li class="${cls}"><button type="button" data-action="rail" data-stage="${s}">${inner}</button></li>` : `<li class="${cls}"><span>${inner}</span></li>`;
    }).join("");
    return `<nav class="pl-rail${failed ? " is-broken" : ""}" aria-label="${esc(t("pipeline.rail"))}"><div class="pl-rail-in"><span class="pl-track" aria-hidden="true"><span class="pl-particles"></span></span><ol>${nodes}</ol></div></nav>`;
  }

  /** Light top bar plus the pipeline rail and the content slot. */
  function shell(ctx, content) {
    const { t, esc, ui } = ctx;
    const active = ctx.page === "results" || ctx.page === "chat" ? "assess" : ctx.page;
    const tabs = NAV.map((n) => `<a class="pl-tab${n.id === active ? " is-active" : ""}" href="#"${n.id === "assess" || n.id === "trends" ? ` data-go="${n.id}"` : ""}${n.id === active ? ' aria-current="page"' : ""}>${esc(t(n.key))}</a>`).join("");
    return `
      <a class="sr-only" href="#main">${esc(t("nav.skip"))}</a>
      <div class="pl-head">
        <header class="pl-top">
          <a class="pl-brand" href="#" data-go="assess"><span class="pl-mark" data-mark></span><span>${esc(t("app.name"))}</span></a>
          <nav class="pl-tabs" aria-label="Main">${tabs}</nav>
          <div class="pl-search">${ui.search({ placeholder: t("nav.search") })}</div>
          ${ui.button({ label: t("nav.ask"), icon: "message-square-text", variant: "secondary", size: "sm", attrs: { "data-action": "chat" } })}
        </header>
        ${rail(ctx)}
      </div>
      <main id="main" class="pl-main">${content}</main>`;
  }

  /** Assess: big clean input, then a dark stage with the idle pipeline diagram over a faint terrain. */
  function assess(ctx) {
    const { t, ui, esc, num } = ctx;
    const ex = [["hr", 0], ["triage", 1], ["school", 2]].map(([k, i]) => ui.chip({ label: t(`assess.example.${k}`), icon: "corner-down-right", attrs: { "data-action": "example", "data-i": i } })).join("");
    const steps = STAGES.map((s, k) => `<li><span class="pl-step-n tabular">${String(k + 1).padStart(2, "0")}</span><span class="ts-label">${esc(t(`pipeline.stage.${s}`))}</span><span class="ts-caption">${esc(t(`pipeline.idle.${s}`))}</span></li>`).join("");
    const recent = ctx.recent.map((r) => `<a class="pl-recent" href="#" data-go="results"><span class="ts-label pl-clamp">${esc(r.headline)}</span><span class="ts-caption pl-clamp">${esc(r.text)}</span><span class="ts-caption tabular">${esc(ctx.date(r.created.slice(0, 10)))}</span></a>`).join("");
    return `
      <section class="pl-wrap pl-ask">
        <h1 class="pl-display">${esc(t("assess.title"))}</h1>
        <p class="ts-body pl-muted">${esc(t("assess.hint"))}</p>
        <div class="pl-input">
          ${ui.textarea({ id: "describe", label: t("assess.title"), placeholder: t("assess.placeholder"), rows: 5 })}
          <div class="pl-input-foot">
            <div class="pl-row"><span class="ts-caption">${esc(t("assess.examples"))}</span>${ex}</div>
            ${ui.button({ label: t("assess.submit"), icon: "scan-search", variant: "primary", size: "lg", attrs: { "data-action": "submit" } })}
          </div>
        </div>
        <p class="ts-caption pl-muted">${esc(t("assess.basis", { incidents: num(ctx.data.snapshot.incidents), mitigations: num(ctx.data.snapshot.mitigations) }))}</p>
      </section>
      <section class="pl-wrap"><div class="fx-stage pl-idle" data-stage="assess">
        <div class="pl-layer pl-faint" data-fx="field"></div>
        <div class="pl-idle-in"><h2 class="ts-heading">${esc(t("pipeline.idle.title"))}</h2><ol class="pl-steps">${steps}</ol></div>
        <div class="pl-working" data-working></div>
      </div></section>
      <section class="pl-wrap pl-sec"><h2 class="ts-heading">${esc(t("nav.recent"))}</h2><div class="pl-recent-row">${recent}</div></section>`;
  }

  /** Working: the full-width reasoning console takes over the idle stage (short run, the lab navigates after). */
  function working(ctx) {
    setTimeout(() => {
      const host = document.querySelector(".pl-working");
      if (!host) return;
      host.closest(".pl-idle").classList.add("is-working");
      host.closest(".pl-idle").scrollIntoView({ block: "center", behavior: "smooth" });
      fx.reasoning = ctx.fx.mount("reasoning", host, { assessment: ctx.assessment, description: document.querySelector("#describe")?.value || undefined, duration: 1300 });
    });
    return "";
  }

  /** Score cell: meter, number and the score tooltip. */
  function score(ctx, r, k) {
    const tip = ctx.t("results.score.tip", { model: ctx.pct(r.classifier_probability), share: ctx.pct(r.neighbour_share) });
    return `<span class="pl-score" data-tip="${ctx.esc(tip)}">${ctx.ui.meter(r.score, { domain: r.i, i: k })}<span class="tabular ts-data">${ctx.pct(r.score)}</span></span>`;
  }

  /** Light header above the hero: mode, LLM headline and the actions. */
  function headline(ctx, a) {
    const { t, esc, icon } = ctx;
    return `<span class="pl-mode" data-tip="${esc(t("results.mode.llm.tip"))}">${icon("bot")}${esc(t("results.mode.llm"))}</span>
      <h1 class="pl-headline">${esc(a.summary.headline)}</h1>
      <p class="ts-body-sm pl-muted pl-clamp">${esc(a.request.description)}</p>`;
  }

  /** Ranked risk list with meters, levels and evidence citations. */
  function riskList(ctx, risks) {
    const { t, ui, esc } = ctx;
    return risks.map((r, k) => `<li class="pl-risk" data-dom="${r.i}"><span class="ts-caption tabular">${r.rank}</span>${ui.domain(r.i)}${ui.levelBadge(r.score)}${score(ctx, r, k)}<span class="pl-cites">${r.supporting_incident_ids.slice(0, 3).map(ui.cite).join("")}</span></li>`).join("") + `<li class="pl-risk-foot ts-caption">${esc(t("results.level.tip"))}</li>`;
  }

  /** Similar incidents; hover focuses the star, click opens the incident. */
  function similarList(ctx, list) {
    const { t, ui, esc, pct } = ctx;
    return list.map((inc) => `<li><button type="button" class="pl-inc" data-incident="${inc.incident_id}" data-star="${inc.incident_id}">${ui.domainMark(inc.i, { size: "sm" })}<span class="pl-clamp ts-body-sm">${esc(inc.title)}</span><span class="ts-caption tabular" data-tip="${esc(t("results.match.tip"))}">${pct(inc.score)}%</span></button></li>`).join("");
  }

  /** Key risks from the summary with their cited incidents. */
  function evidence(ctx, a) {
    return a.summary.key_risks.map((k) => `<li><p class="ts-label">${ctx.ui.domain(ctx.domainIndex(k.risk_domain))}</p><p class="ts-body-sm">${ctx.esc(k.rationale)} ${k.cited_incident_ids.map(ctx.ui.cite).join("")}</p></li>`).join("");
  }

  /** Mitigations grouped per top risk, with actor and source. */
  function fixes(ctx, groups) {
    const { esc, icon, t } = ctx;
    return groups.slice(0, 3).map((g) => `<section class="pl-fixgroup"><p class="ts-subheading">${ctx.ui.domain(g.i)}</p><ul>${g.items.slice(0, 4).map((m) => `<li><p class="ts-label">${esc(m.name)}</p><p class="pl-fix-meta ts-caption"><span>${icon("user-round")}${esc(t("results.actor"))}: ${esc(m.actor)}</span><a href="${esc(m.source_url || "#")}" target="_blank" rel="noreferrer">${icon("book-open-text")}${esc(m.source_reference.split(".")[0])}</a></p></li>`).join("")}</ul></section>`).join("");
  }

  /** Section heading for one rail stage. */
  function secHead(ctx, stage, body) {
    return `<div class="pl-sec-head"><div><h2 class="ts-heading">${ctx.esc(ctx.t(`pipeline.stage.${stage}`))}</h2>${body ? `<p class="ts-body-sm pl-muted">${ctx.esc(ctx.t(body))}</p>` : ""}</div></div>`;
  }

  /** Results: light headline and actions, the flow hero, then one section per rail stage. */
  function results(ctx) {
    const { t, ui, esc } = ctx;
    const a = ctx.assessment;
    const btn = (label, icon, variant, attrs) => ui.button({ label: t(label), icon, variant, size: "sm", attrs });
    return `
      <section class="pl-wrap pl-res-head" data-sec="describe">
        <div class="pl-res-text" data-part="head">${headline(ctx, a)}</div>
        <div class="pl-actions">
          ${btn("results.edit", "pencil", "quiet", { "data-go": "assess" })}
          ${btn("results.rerun", "refresh-cw", "secondary", { "data-action": "rerun" })}
          ${btn("results.ask", "message-square-text", "secondary", { "data-action": "chat" })}
          ${btn("results.copy", "link", "secondary", { "data-toast": "copied" })}
          ${btn("results.export", "download", "primary", { "data-toast": "exported" })}
        </div>
      </section>
      <section class="pl-wrap" aria-label="${esc(t("pipeline.flow"))}">
        <div class="fx-stage pl-hero">
          <div class="pl-layer" data-fx="field"></div>
          <div class="pl-layer pl-flow" data-fx="flow"></div>
          <div class="pl-replay" data-replay></div>
        </div>
      </section>
      <section class="pl-wrap pl-sec" data-sec="search" id="pl-search">
        ${secHead(ctx, "search", "pipeline.search.body")}
        <div class="pl-split">
          <div class="fx-stage pl-galaxy"><div class="pl-layer" data-fx="galaxy"></div><p class="ts-caption pl-method">${esc(t("fx.galaxy.method"))}</p></div>
          <div><div class="pl-sub"><h3 class="ts-subheading">${esc(t("results.similar"))}</h3><span class="ts-caption">${esc(t("results.match"))}</span></div><ul class="pl-incs" data-part="similar">${similarList(ctx, ctx.similar)}</ul></div>
        </div>
      </section>
      <section class="pl-wrap pl-sec" data-sec="score" id="pl-score">
        ${secHead(ctx, "score", "pipeline.score.body")}
        <div class="pl-split">
          <div class="fx-stage pl-radar"><div class="pl-layer" data-fx="radar"></div></div>
          <ol class="pl-risks" data-part="risks">${riskList(ctx, ctx.risks)}</ol>
        </div>
      </section>
      <section class="pl-wrap pl-sec" data-sec="explain" id="pl-explain">
        ${secHead(ctx, "explain", "pipeline.explain.body")}
        <div class="pl-split">
          <ul class="pl-keyrisks" data-part="evidence">${evidence(ctx, a)}</ul>
          <div><h3 class="ts-subheading pl-sub">${esc(t("pipeline.graph"))}</h3><div class="fx-stage pl-graph"><div class="pl-layer" data-fx="graph"></div></div></div>
        </div>
      </section>
      <section class="pl-wrap pl-sec" data-sec="act" id="pl-act">
        ${secHead(ctx, "act")}
        <div class="pl-fixes" data-part="fixes">${fixes(ctx, ctx.mitigations)}</div>
        <div class="pl-actions pl-actions-end">
          ${btn("results.copy", "link", "secondary", { "data-toast": "copied" })}
          ${btn("results.export", "download", "primary", { "data-toast": "exported" })}
        </div>
        <p class="ts-caption pl-muted">${esc(t("results.attribution"))}</p>
        <p class="ts-caption pl-disclaimer">${ctx.icon("info")}<span>${esc(t("results.disclaimer"))}</span></p>
      </section>`;
  }

  /** Trends: dark stream stage with the ticker, KPIs, four charts and the caveats. */
  function trends(ctx) {
    const { t, ui, esc, num } = ctx;
    const s = ctx.data.snapshot;
    const kpi = (key, value) => `<div class="pl-kpi"><p class="ts-caption">${esc(t(key))}</p><p class="ts-figure tabular">${num(value)}</p></div>`;
    const card = (key, chart, extra = "", note = "") => `<section class="pl-panel"><div class="pl-sub"><h2 class="ts-heading">${esc(t(key))}</h2>${extra}</div><div class="pl-chart" data-chart="${chart}"></div>${note}</section>`;
    return `
      <section class="pl-wrap pl-trends-head"><h1 class="pl-display">${esc(t("trends.perYear"))}</h1><p class="ts-body pl-muted">${esc(t("pipeline.trends.lead"))}</p></section>
      <section class="pl-wrap">
        <div class="fx-stage pl-stream-stage"><div class="pl-layer" data-fx="stream"></div></div>
        <div class="fx-stage pl-ticker" data-fx="ticker" aria-label="${esc(t("pipeline.latest"))}"></div>
      </section>
      <div class="pl-wrap">
        <div class="pl-kpis">${kpi("trends.kpi.incidents", s.incidents)}${kpi("trends.kpi.reports", s.reports)}${kpi("trends.kpi.labeled", s.labeled)}${kpi("trends.kpi.mitigations", s.mitigations)}</div>
        <div class="pl-charts">
          ${card("trends.perYear", "perYear", "", ui.note("caution", t("trends.caveat.partial", { date: ctx.date(s.date) })))}
          ${card("trends.byRisk", "byRisk")}
          ${card("trends.topDevelopers", "topOrgs", ui.segmented("role", [{ value: "developer", label: t("trends.role.developer") }, { value: "deployer", label: t("trends.role.deployer") }], "developer"))}
          ${card("trends.coverage", "coverage", "", `<p class="ts-caption">${esc(t("trends.caveat.predicted"))}</p>`)}
        </div>
        <p class="ts-caption pl-disclaimer">${ctx.icon("info")}<span>${esc(t("trends.caveat.dates"))}</span></p>
      </div>`;
  }

  /** Error page on a terrain stage: mark, code, one line, actions. */
  function error(ctx) {
    const { t, ui, esc } = ctx;
    const key = ctx.code;
    const primary = key === "404" ? ui.button({ label: t("error.action.home"), icon: "scan-search", variant: "primary", attrs: { "data-go": "assess" } }) : ui.button({ label: t("error.action.retry"), icon: "refresh-cw", variant: "primary", attrs: { "data-toast": "network" } });
    return `<section class="pl-wrap"><div class="fx-stage pl-error"><div class="pl-layer" data-fx="field"></div>
      <div class="pl-error-in"><span class="pl-error-mark" data-mark="${key}"></span>${key === "offline" ? "" : `<p class="err-code tabular">${esc(key)}</p>`}<h1 class="ts-title">${esc(t(`error.${key}.title`))}</h1><p class="ts-body">${esc(t(`error.${key}.body`))}</p><div class="err-actions">${primary}${ui.button({ label: t("error.action.back"), variant: "secondary", attrs: { "data-go": "assess" } })}</div></div></div></section>`;
  }

  /** Chat drawer: light panel under a slim stage strip with flowing particles. */
  function chatFrame(ctx, inner) {
    return `<div class="pl-chat"><div class="pl-chat-strip fx-stage" aria-hidden="true"><span class="pl-particles"></span></div>${inner}</div>`;
  }

  /** Mount effects for each page. */
  const mounts = {
    assess(ctx, app) {
      fx.field = ctx.fx.mount("field", app.querySelector('[data-fx="field"]'), { kind: "contour", intensity: 0.12 });
    },
    results(ctx, app) {
      const q = (n) => app.querySelector(`[data-fx="${n}"]`);
      fx.field = ctx.fx.mount("field", q("field"), { kind: "contour", intensity: ctx.risks[0].score, controls: false });
      linkPause(app);
      fx.flow = ctx.fx.mount("flow", q("flow"), { assessment: ctx.assessment, onDomain: (i) => fx.radar && jump(app, "score"), onFix: (m) => m.source_url && window.open(m.source_url, "_blank", "noreferrer") });
      fx.galaxy = ctx.fx.mount("galaxy", q("galaxy"), { map: ctx.map, check: 0, flyIn: true, mode: "focus", labels: true, onPick: ctx.openIncident });
      fx.radar = ctx.fx.mount("radar", q("radar"), { risks: ctx.risks, similar: ctx.similar, onPick: ctx.openIncident, onDomain: (i) => fx.galaxy?.setDomain(i) });
      fx.graph = ctx.fx.mount("graph", q("graph"), { assessment: ctx.assessment, onPick: ctx.openIncident });
      watch(app);
    },
    trends(ctx, app) {
      fx.stream = ctx.fx.mount("stream", app.querySelector('[data-fx="stream"]'), { trend: ctx.data.trend });
      fx.ticker = ctx.fx.mount("ticker", app.querySelector('[data-fx="ticker"]'), { items: ctx.data.latest, onStage: true, onPick: ctx.openIncident });
      app.querySelectorAll("[data-chart]").forEach((el) => window.LabCharts.render(el, el.dataset.chart, el.dataset.chart === "perYear" ? { kind: "bar", legend: false } : {}));
    },
    error(ctx, app) {
      fx.field = ctx.fx.mount("field", app.querySelector('[data-fx="field"]'), { kind: "contour", intensity: { 404: 0.25, 500: 0.85, 503: 0.6, offline: 0.15 }[ctx.code] });
    },
  };

  /** Hero layers field under flow: the flow's pause button pauses both (field hides its own via controls:false). */
  function linkPause(app) {
    const hero = app.querySelector(".pl-hero");
    let paused = false;
    hero.addEventListener("click", (e) => {
      if (!e.target.closest('[data-fx="flow"] .fx-pause')) return;
      paused = !paused;
      paused ? fx.field?.pause?.() : fx.field?.resume?.();
    });
  }

  /** Scroll spy: light the rail node of the section in view. */
  function watch(app) {
    const nodes = app.querySelectorAll(".pl-rail [data-stage]");
    const rail = app.querySelector(".pl-rail");
    const mark = (stage) => nodes.forEach((n) => {
      const on = n.dataset.stage === stage;
      n.parentElement.classList.toggle("is-current", on);
      if (on && rail.scrollWidth > rail.clientWidth) {
        const r = n.getBoundingClientRect(), b = rail.getBoundingClientRect();
        rail.scrollTo({ left: rail.scrollLeft + r.left - b.left - (b.width - r.width) / 2, behavior: "smooth" });
      }
    });
    spy = new IntersectionObserver((entries) => {
      const hit = entries.filter((e) => e.isIntersecting).sort((x, y) => x.boundingClientRect.top - y.boundingClientRect.top)[0];
      if (hit) mark(hit.target.dataset.sec);
    }, { rootMargin: "-160px 0px -55% 0px" });
    app.querySelectorAll("[data-sec]").forEach((s) => spy.observe(s));
    mark("describe");
  }

  /** Scroll Results to the section matching a rail stage. */
  function jump(app, stage) {
    const sec = app.querySelector(`[data-sec="${stage}"]`);
    const reduced = app.dataset.motion === "reduced" || matchMedia("(prefers-reduced-motion: reduce)").matches;
    sec?.scrollIntoView({ block: "start", behavior: reduced ? "auto" : "smooth" });
  }

  /** Draw marks, mount the page's effects and wire hover links between lists and the stages. */
  function mount(ctx, app) {
    fx = {};
    spy?.disconnect();
    spy = null;
    const cs = getComputedStyle(app);
    const accent = cs.getPropertyValue("--c-accent").trim();
    const ink = cs.getPropertyValue("--c-accent-ink").trim();
    app.querySelectorAll("[data-mark]").forEach((el) => {
      const code = el.dataset.mark;
      el.innerHTML = window.LabMark.svg({ accent, ink, size: code ? 88 : 22, lit: code === "404" ? -1 : 1, broken: ["500", "503", "offline"].includes(code) });
    });
    mounts[ctx.page === "chat" ? "results" : ctx.page]?.(ctx, app);
    if (app._plWired) return;
    app._plWired = true;
    app.addEventListener("pointerover", (e) => hover(e, true));
    app.addEventListener("pointerout", (e) => hover(e, false));
  }

  /** Hovering a risk or incident highlights it on the star map and radar. */
  function hover(e, on) {
    const star = e.target.closest("[data-star]");
    if (star && on) return fx.galaxy?.focusIncident(Number(star.dataset.star));
    const dom = e.target.closest("[data-dom]");
    if (!dom || (!on && dom.contains(e.relatedTarget))) return;
    fx.galaxy?.setDomain(on ? Number(dom.dataset.dom) : 0);
  }

  /** Role toggle re-renders the organizations chart. */
  function onSegment(name, value, ctx, app) {
    if (name !== "role") return;
    const el = app.querySelector('[data-chart="topOrgs"]');
    window.echarts.getInstanceByDom(el)?.dispose();
    window.LabCharts.render(el, "topOrgs", { role: value });
    el.closest(".pl-panel").querySelector(".ts-heading").textContent = ctx.t(value === "deployer" ? "trends.topDeployers" : "trends.topDevelopers");
  }

  /** Check again: replay a short reasoning over the hero, then move every effect and text part to the edited check. */
  function rerun(ctx, app) {
    const a = ctx.rerun;
    const host = app.querySelector("[data-replay]");
    if (!host || host.classList.contains("is-on")) return;
    jump(app, "describe");
    host.classList.add("is-on");
    host.closest(".pl-hero").classList.add("is-replay");
    const apply = () => {
      const similar = window.LabCore.similar(a);
      fx.flow?.update({ assessment: a });
      fx.field?.update({ intensity: ctx.rerunRisks[0].score });
      fx.galaxy?.update({ check: 3 });
      fx.radar?.update({ risks: ctx.rerunRisks, similar });
      fx.graph?.update?.({ assessment: a });
      const parts = { head: headline(ctx, a), risks: riskList(ctx, ctx.rerunRisks), similar: similarList(ctx, similar), evidence: evidence(ctx, a), fixes: fixes(ctx, window.LabCore.mitigations(a)) };
      for (const [k, html] of Object.entries(parts)) {
        const node = app.querySelector(`[data-part="${k}"]`);
        node.innerHTML = html;
        node.classList.remove("mo-fade-in");
        void node.offsetWidth;
        node.classList.add("mo-fade-in");
        if (window.lucide) window.lucide.createIcons({ icons: window.lucide.icons, root: node, attrs: { "stroke-width": 1.75 } });
      }
      host.classList.remove("is-on");
      host.closest(".pl-hero").classList.remove("is-replay");
      fx.replay?.destroy?.();
      host.replaceChildren();
    };
    fx.replay = ctx.fx.mount("reasoning", host, { assessment: a, description: a.request.description, duration: 1500, onDone: () => setTimeout(apply, 250) });
  }

  /** Examples fill the box; rail nodes jump to sections; Check again replays the pipeline. */
  function onAction(action, el, ctx, app) {
    if (action === "example") {
      const ta = app.querySelector("#describe");
      ta.value = ctx.data.assessments[Number(el.dataset.i)].request.description;
      ta.dispatchEvent(new Event("input"));
      ta.focus();
    }
    if (action === "rail") jump(app, el.dataset.stage === "embed" ? "search" : el.dataset.stage);
    if (action === "rerun") rerun(ctx, app);
  }

  window.LAB.registerDirection({
    id: "pipeline",
    name: "Pipeline",
    palette: "sheet",
    info: {
      kind: "Round 2",
      thesis: "Watch your description travel through the AI: from words to numbers to risks to fixes.",
      world: "Developer-tool product pages (Stripe, Linear) with live data-flow stages.",
      layout: "Top bar plus a slim pipeline rail; light sections, one per pipeline stage, around dark stages.",
      density: "Medium: generous type up top, compact ranked lists below.",
      type: "Onest for UI and headings, IBM Plex Mono for step numbers and scores.",
      signature: "The pipeline rail: six real stages with data flowing along them; on Results it jumps to each stage.",
      kept: ["Stripe input typography", "Linear hairlines", "Real backend steps as navigation"],
      risk: "Process visuals can slow down repeat users, so the rail must stay a shortcut, not a gate.",
      source: "Round 2 brief: light premium pages with dark animated stages.",
    },
    shell, pages: { assess, results, trends, error }, working, chatFrame, mount, onSegment, onAction,
  });
})();
