// Style A, Atlas: light, Linear-like pages around dark stages. Signature: the risk star map, where every incident
// is a star and a check lands among the ones most like it.
(function () {
  "use strict";
  Object.assign(window.STRINGS["en-US"], {
    "atlas.legend": "Risk types",
    "atlas.evidence": "Evidence map",
    "atlas.connections": "Connections",
    "atlas.flow": "From your description to fixes",
    "atlas.flow.body": "Each band is one risk type. Wider bands mean a higher score.",
    "atlas.trends.lead": "Every point is one incident, placed in the year it became public.",
    "atlas.latest": "Newest incidents",
    "atlas.yourCheck": "Your check",
  });

  const NAV = [
    { id: "assess", key: "nav.assess" },
    { id: "trends", key: "nav.trends" },
    { id: "companies", key: "nav.companies" },
    { id: "library", key: "nav.library" },
    { id: "model", key: "nav.model" },
  ];
  const DOMAINS = [1, 2, 3, 4, 5, 6, 7];
  // Live effect instances for the current render (reset in mount).
  let fx = {};

  /** Slim light top bar and the content slot. */
  function shell(ctx, content) {
    const { t, esc, ui, icon } = ctx;
    const active = ctx.page === "results" || ctx.page === "chat" ? "assess" : ctx.page;
    const tabs = NAV.map((n) => `<a class="at-tab${n.id === active ? " is-active" : ""}" href="#"${n.id === "assess" || n.id === "trends" ? ` data-go="${n.id}"` : ""}${n.id === active ? ' aria-current="page"' : ""}>${esc(t(n.key))}</a>`).join("");
    return `
      <a class="sr-only" href="#main">${esc(t("nav.skip"))}</a>
      <header class="at-top">
        <a class="at-brand" href="#" data-go="assess"><span class="at-mark" data-mark></span><span>${esc(t("app.name"))}</span></a>
        <nav class="at-tabs" aria-label="Main">${tabs}</nav>
        <div class="at-search">${ui.search({ placeholder: t("nav.search") })}</div>
        ${ui.button({ label: t("nav.ask"), icon: "message-square-text", variant: "secondary", size: "sm", attrs: { "data-action": "chat" } })}
      </header>
      <main id="main" class="at-main">${content}</main>`;
  }

  /** Row of seven legend chips; hovering one highlights that risk type on the stage effect. */
  function legend(ctx) {
    return `<div class="at-legend" role="group" aria-label="${ctx.esc(ctx.t("atlas.legend"))}">${DOMAINS.map((i) => `<button type="button" class="at-lchip mo-press" data-dom="${i}" data-action="domain" aria-pressed="false" data-tip="${ctx.esc(`${ctx.t(`domain.${i}.full`)}. ${ctx.t(`domain.${i}.hint`)}`)}"><span class="at-ldot" style="--d: var(--c-stage-series-${i})"></span>${ctx.esc(ctx.t(`domain.${i}.short`))}</button>`).join("")}</div>`;
  }

  /** Assess: full-bleed star map stage with a floating question card, recent checks and the ticker. */
  function assess(ctx) {
    const { t, ui, esc, num } = ctx;
    const ex = [["hr", 0], ["triage", 1], ["school", 2]].map(([k, i]) => ui.chip({ label: t(`assess.example.${k}`), icon: "corner-down-right", attrs: { "data-action": "example", "data-i": i } })).join("");
    const recent = ctx.recent.map((r) => `<a class="at-recent" href="#" data-go="results"><span class="ts-label at-clamp">${esc(r.headline)}</span><span class="ts-caption at-clamp">${esc(r.text)}</span><span class="ts-caption tabular">${esc(ctx.date(r.created.slice(0, 10)))}</span></a>`).join("");
    return `
      <section class="fx-stage at-hero" data-stage="assess">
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

  /** Working state: a host for the reasoning console over the stage's left side; the star map starts its fly-in. */
  function working(ctx) {
    setTimeout(() => {
      const host = document.querySelector(".at-working");
      if (!host) return;
      host.closest(".at-hero")?.classList.add("is-working");
      fx.reasoning = ctx.fx.mount("reasoning", host, { assessment: ctx.assessment, description: document.querySelector("#describe")?.value || undefined, duration: 1300 });
      fx.galaxy?.update({ check: 0, flyIn: true, mode: "focus" });
    });
    return "";
  }

  /** Score cell: meter, number and the score tooltip. */
  function score(ctx, r, k) {
    const tip = ctx.t("results.score.tip", { model: ctx.pct(r.classifier_probability), share: ctx.pct(r.neighbour_share) });
    return `<span class="at-score" data-tip="${ctx.esc(tip)}">${ctx.ui.meter(r.score, { domain: r.i, i: k })}<span class="tabular ts-data">${ctx.pct(r.score)}</span></span>`;
  }

  /** Stage panel: LLM headline, mode badge and the top three risks. */
  function stagePanel(ctx, a, risks) {
    const { t, esc, icon, pct } = ctx;
    const top = risks.slice(0, 3).map((r) => `<li data-dom="${r.i}"><span class="at-ldot" style="--d: var(--c-stage-series-${r.i})"></span><span class="at-sp-name">${esc(t(`domain.${r.i}.short`))}</span>${ctx.ui.levelBadge(r.score)}<span class="tabular at-sp-score" data-tip="${esc(t("results.score.tip", { model: pct(r.classifier_probability), share: pct(r.neighbour_share) }))}">${pct(r.score)}</span></li>`).join("");
    return `<span class="at-mode" data-tip="${esc(t("results.mode.llm.tip"))}">${icon("bot")}${esc(t("results.mode.llm"))}</span>
      <p class="at-headline">${esc(a.summary.headline)}</p>
      <p class="ts-caption">${esc(t("results.top"))}</p><ol class="at-sp-list">${top}</ol>`;
  }

  /** Ranked risk list with meters and evidence citations. */
  function riskList(ctx, risks) {
    const { t, ui, esc } = ctx;
    return risks.map((r, k) => `<li class="at-risk" data-dom="${r.i}"><span class="ts-caption tabular">${r.rank}</span>${ui.domain(r.i)}${ui.levelBadge(r.score)}${score(ctx, r, k)}<span class="at-cites">${r.supporting_incident_ids.slice(0, 3).map(ui.cite).join("")}</span></li>`).join("") + `<li class="at-risk-foot ts-caption">${esc(t("results.level.tip"))}</li>`;
  }

  /** Similar incidents list; hover focuses the star, click opens it. */
  function similarList(ctx, list) {
    const { t, ui, esc, pct } = ctx;
    return list.map((inc) => `<li><button type="button" class="at-inc" data-incident="${inc.incident_id}" data-star="${inc.incident_id}">${ui.domainMark(inc.i, { size: "sm" })}<span class="at-clamp ts-body-sm">${esc(inc.title)}</span><span class="ts-caption tabular" data-tip="${esc(t("results.match.tip"))}">${pct(inc.score)}%</span></button></li>`).join("");
  }

  /** Evidence map: the summary's key risks with their cited incidents. */
  function evidence(ctx, a) {
    return `<ul class="at-keyrisks">${a.summary.key_risks.map((k) => `<li><p class="ts-label">${ctx.ui.domain(ctx.domainIndex(k.risk_domain))}</p><p class="ts-body-sm">${ctx.esc(k.rationale)} ${k.cited_incident_ids.map(ctx.ui.cite).join("")}</p></li>`).join("")}</ul>`;
  }

  /** Mitigations grouped per top risk, with actor and source. */
  function fixes(ctx, groups) {
    const { esc, icon, t } = ctx;
    return groups.slice(0, 3).map((g) => `<section class="at-fixgroup"><p class="ts-subheading">${ctx.ui.domain(g.i)}</p><ul>${g.items.slice(0, 4).map((m) => `<li><p class="ts-label">${esc(m.name)}</p><p class="at-fix-meta ts-caption"><span>${icon("user-round")}${esc(t("results.actor"))}: ${esc(m.actor)}</span><a href="${esc(m.source_url || "#")}" target="_blank" rel="noreferrer">${icon("book-open-text")}${esc(m.source_reference.split(".")[0])}</a></p></li>`).join("")}</ul></section>`).join("");
  }

  /** Results: dark stage with the star map, summary panel and radar; then the light detail sections. */
  function results(ctx) {
    const { t, ui, esc } = ctx;
    const a = ctx.assessment;
    return `
      <section class="fx-stage at-res-stage">
        <div class="at-layer" data-fx="galaxy"></div>
        <div class="at-sp" data-part="panel">${stagePanel(ctx, a, ctx.risks)}</div>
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
      <div class="at-wrap at-grid">
        <section class="at-sec"><h2 class="ts-heading">${esc(t("results.top"))}</h2><ol class="at-risks" data-part="risks">${riskList(ctx, ctx.risks)}</ol></section>
        <div class="fx-stage at-radar" data-fx="radar"></div>
      </div>
      <div class="at-wrap">
        <section class="at-sec"><div class="at-sec-head"><h2 class="ts-heading">${esc(t("results.similar"))}</h2><span class="ts-caption">${esc(t("results.match"))}</span></div><ul class="at-incs" data-part="similar">${similarList(ctx, ctx.similar)}</ul></section>
      </div>
      <section class="at-band">
        <div class="at-wrap"><h2 class="ts-heading">${esc(t("atlas.flow"))}</h2><p class="ts-body-sm at-band-muted">${esc(t("atlas.flow.body"))}</p></div>
        <div class="at-wrap"><div class="fx-stage at-flow" data-fx="flow"></div></div>
      </section>
      <section class="at-wrap at-sec">
        ${ui.tabs([{ id: "evidence", label: t("atlas.evidence") }, { id: "connections", label: t("atlas.connections") }], "evidence")}
        <div data-panel="evidence" data-part="evidence">${evidence(ctx, a)}</div>
        <div data-panel="connections" hidden><div class="fx-stage at-graph" data-fx="graph"></div></div>
      </section>
      <section class="at-wrap at-sec"><h2 class="ts-heading">${esc(t("results.todo"))}</h2><div class="at-fixes" data-part="fixes">${fixes(ctx, ctx.mitigations)}</div><p class="ts-caption">${esc(t("results.attribution"))}</p></section>
      <p class="at-wrap ts-caption at-disclaimer">${ctx.icon("info")}<span>${esc(t("results.disclaimer"))}</span></p>`;
  }

  /** Trends: stream hero with the ticker, KPIs, four charts and the caveats. */
  function trends(ctx) {
    const { t, ui, esc, num } = ctx;
    const s = ctx.data.snapshot;
    const kpi = (key, value) => `<div class="at-kpi"><p class="ts-caption">${esc(t(key))}</p><p class="ts-figure tabular" data-count="${value}">${num(value)}</p></div>`;
    const card = (key, chart, extra = "", note = "") => `<section class="at-panel"><div class="at-sec-head"><h2 class="ts-heading">${esc(t(key))}</h2>${extra}</div><div class="at-chart" data-chart="${chart}"></div>${note}</section>`;
    return `
      <section class="fx-stage at-trends-stage">
        <div class="at-trends-head"><h1 class="ts-title">${esc(t("trends.perYear"))}</h1><p class="ts-body-sm">${esc(t("atlas.trends.lead"))}</p></div>
        <div class="at-stream" data-fx="stream"></div>
        ${legend(ctx)}
      </section>
      <div class="at-stage-ticker fx-stage" data-fx="ticker" data-onstage></div>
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

  /** Error page on a terrain stage: mark, code, one line, actions. */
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

  /** Mount effects for the page the lab just rendered. */
  const mounts = {
    assess(ctx, app) {
      fx.galaxy = ctx.fx.mount("galaxy", app.querySelector('[data-fx="galaxy"]'), { map: ctx.map, check: null, mode: "full", fit: "cover", flyIn: false, labels: false, onPick: ctx.openIncident });
      fx.ticker = ctx.fx.mount("ticker", app.querySelector('[data-fx="ticker"]'), { items: ctx.data.latest, onStage: false, onPick: ctx.openIncident });
    },
    results(ctx, app) {
      const wide = matchMedia("(min-width: 901px)").matches;
      fx.galaxy = ctx.fx.mount("galaxy", app.querySelector('[data-fx="galaxy"]'), { map: ctx.map, check: 0, flyIn: true, mode: "focus", labels: true, fit: "cover", padding: wide ? { left: 452 } : undefined, onPick: ctx.openIncident });
      fx.radar = ctx.fx.mount("radar", app.querySelector('[data-fx="radar"]'), { risks: ctx.risks, similar: ctx.similar, onPick: ctx.openIncident, onDomain: (i) => fx.galaxy?.setDomain(i) });
      fx.flow = ctx.fx.mount("flow", app.querySelector('[data-fx="flow"]'), { assessment: ctx.assessment, onDomain: (i) => fx.galaxy?.setDomain(i), onFix: (m) => m.source_url && window.open(m.source_url, "_blank", "noreferrer") });
    },
    trends(ctx, app) {
      fx.stream = ctx.fx.mount("stream", app.querySelector('[data-fx="stream"]'), { trend: ctx.data.trend });
      fx.ticker = ctx.fx.mount("ticker", app.querySelector('[data-fx="ticker"]'), { items: ctx.data.latest, onStage: true, onPick: ctx.openIncident });
      app.querySelectorAll("[data-chart]").forEach((el) => window.LabCharts.render(el, el.dataset.chart, el.dataset.chart === "perYear" ? { kind: "bar", legend: false } : {}));
      app.querySelectorAll("[data-count]").forEach((el) => countUp(el, Number(el.dataset.count)));
    },
    error(ctx, app) {
      fx.field = ctx.fx.mount("field", app.querySelector('[data-fx="field"]'), { kind: "contour", intensity: { 404: 0.25, 500: 0.85, 503: 0.6, offline: 0.15 }[ctx.code] });
    },
  };

  /** Draw marks, mount the page's effects and wire hover links between lists and the stage. */
  function mount(ctx, app) {
    fx = {};
    const cs = getComputedStyle(app);
    const accent = cs.getPropertyValue("--c-accent").trim();
    const ink = cs.getPropertyValue("--c-accent-ink").trim();
    app.querySelectorAll("[data-mark]").forEach((el) => {
      const code = el.dataset.mark;
      el.innerHTML = window.LabMark.svg({ accent, ink, size: code ? 88 : 22, lit: code === "404" ? -1 : 1, broken: ["500", "503", "offline"].includes(code) });
    });
    const page = ctx.page === "chat" ? "results" : ctx.page;
    mounts[page]?.(ctx, app);
    pinned = 0;
    app._atRerun = false;
    if (app._atWired) return;
    app._atWired = true;
    app.addEventListener("pointerover", (e) => hover(e, true));
    app.addEventListener("pointerout", (e) => hover(e, false));
  }

  /** Hovering a risk type or incident highlights it on whichever stage effect is live. */
  function hover(e, on) {
    const star = e.target.closest("[data-star]");
    if (star && on) return fx.galaxy?.focusIncident(Number(star.dataset.star));
    const dom = e.target.closest("[data-dom]");
    if (!dom || (!on && dom.contains(e.relatedTarget))) return;
    if (dom.getAttribute("aria-pressed") === "true") return;
    setDomain(on ? Number(dom.dataset.dom) : pinned);
  }

  let pinned = 0;
  /** Send one risk type (0 = all) to the star map, stream and charts. */
  function setDomain(i) {
    fx.galaxy?.setDomain(i);
    fx.stream?.highlightDomain(i);
    if (document.querySelector("[data-chart]")) window.LabCharts.focusDomain(i);
  }

  /** Count a number up once (skipped under reduced motion). */
  function countUp(el, to) {
    if (document.getElementById("app").dataset.motion === "reduced" || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const start = performance.now();
    const step = (now) => {
      const p = Math.min(1, (now - start) / 900);
      el.textContent = window.LabCore.num(Math.round(to * (1 - Math.pow(1 - p, 3))));
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  /** Evidence / Connections tabs; the graph mounts the first time it becomes visible. */
  function onTab(id, ctx, app) {
    app.querySelectorAll("[data-panel]").forEach((p) => (p.hidden = p.dataset.panel !== id));
    if (id === "connections" && !fx.graph) fx.graph = ctx.fx.mount("graph", app.querySelector('[data-fx="graph"]'), { assessment: app._atRerun ? ctx.rerun : ctx.assessment, onPick: ctx.openIncident });
  }

  /** Role toggle re-renders the organizations chart. */
  function onSegment(name, value, ctx, app) {
    if (name !== "role") return;
    const el = app.querySelector('[data-chart="topOrgs"]');
    window.echarts.getInstanceByDom(el)?.dispose();
    window.LabCharts.render(el, "topOrgs", { role: value });
    el.closest(".at-panel").querySelector(".ts-heading").textContent = ctx.t(value === "deployer" ? "trends.topDeployers" : "trends.topDevelopers");
  }

  /** Examples fill the box; legend chips pin a risk type; Check again moves every effect to the edited check. */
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
      setDomain(pinned);
    }
    if (action === "rerun") {
      const a = ctx.rerun;
      const similar = window.LabCore.similar(a);
      app._atRerun = true;
      fx.galaxy?.update({ check: 3 });
      fx.radar?.update({ risks: ctx.rerunRisks, similar });
      fx.flow?.update({ assessment: a });
      fx.graph?.update?.({ assessment: a });
      const parts = { panel: stagePanel(ctx, a, ctx.rerunRisks), desc: ctx.esc(a.request.description), risks: riskList(ctx, ctx.rerunRisks), similar: similarList(ctx, similar), evidence: evidence(ctx, a), fixes: fixes(ctx, window.LabCore.mitigations(a)) };
      for (const [k, html] of Object.entries(parts)) {
        const node = app.querySelector(`[data-part="${k}"]`);
        node.innerHTML = html;
        node.classList.remove("mo-fade-in");
        void node.offsetWidth;
        node.classList.add("mo-fade-in");
        if (window.lucide) window.lucide.createIcons({ icons: window.lucide.icons, root: node, attrs: { "stroke-width": 1.75 } });
      }
    }
  }

  window.LAB.registerDirection({
    id: "atlas",
    name: "Atlas",
    palette: "frost",
    info: {
      kind: "Round 2",
      thesis: "Every incident is a star; your system lands among the ones most like it.",
      world: "Embedding atlases and live threat maps, framed by a calm Linear-like product UI.",
      layout: "Slim top bar; full-bleed dark stages carry the data; light sections below hold the detail.",
      density: "Low on top, medium below: generous whitespace, hairline dividers.",
      type: "Host Grotesk for UI and headings, JetBrains Mono for scores and IDs.",
      signature: "The risk star map: the check flies in and links to its closest incidents.",
      kept: ["Linear spacing and hairlines", "Embedding Atlas point map", "Kaspersky live feed"],
      risk: "A dense map can look like decoration unless the matches and labels stay readable.",
      source: "Round 2 brief: light premium pages with dark animated stages.",
    },
    shell, pages: { assess, results, trends, error }, working, chatFrame, mount, onTab, onSegment, onAction,
  });
})();
