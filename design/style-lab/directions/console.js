// Style E, Console: the category standard played straight. Left sidebar, top bar with search, card grid.
// This file is also the reference implementation of the direction contract (see README.md).
(function () {
  "use strict";

  const NAV = [
    { id: "assess", icon: "scan-search", key: "nav.assess" },
    { id: "trends", icon: "chart-column", key: "nav.trends" },
    { id: "companies", icon: "building-2", key: "nav.companies" },
    { id: "library", icon: "library", key: "nav.library" },
    { id: "model", icon: "cpu", key: "nav.model" },
  ];

  /** Page title for the top bar. */
  function title(ctx) {
    const page = ctx.page === "chat" ? "results" : ctx.page;
    return { assess: ctx.t("nav.assess"), results: ctx.t("results.title"), trends: ctx.t("trends.title"), error: ctx.code, system: "System" }[page];
  }

  /** Sidebar, top bar and the content slot. */
  function shell(ctx, content) {
    const { t, icon, esc, ui } = ctx;
    const active = ctx.page === "results" || ctx.page === "chat" ? "assess" : ctx.page;
    const nav = NAV.map((n) => `<a class="cn-nav-item${n.id === active ? " is-active" : ""}" href="#" ${n.id === "assess" || n.id === "trends" ? `data-go="${n.id}"` : 'data-go="error"'} aria-current="${n.id === active ? "page" : "false"}">${icon(n.icon)}<span>${esc(t(n.key))}</span></a>`).join("");
    const recent = ctx.recent.map((r, k) => `<a class="cn-recent" href="#" data-go="results" title="${esc(r.text)}"><span class="cn-recent-dot" style="--d: var(--c-series-${[1, 7, 1][k]})"></span><span class="domain-name">${esc(r.text)}</span></a>`).join("");
    return `
      <a class="sr-only" href="#main">${esc(t("nav.skip"))}</a>
      <div class="cn">
        <aside class="cn-side">
          <a class="cn-brand" href="#" data-go="assess"><span class="cn-mark" data-mark></span><span>${esc(t("app.name"))}</span></a>
          <nav class="cn-nav" aria-label="Main">${nav}</nav>
          <div class="cn-recents"><p class="ts-caption">${esc(t("nav.recent"))}</p>${recent}</div>
          <div class="cn-side-foot">${ui.button({ label: t("nav.ask"), icon: "message-square-text", variant: "secondary", attrs: { "data-action": "chat" } })}<p class="ts-caption">${esc(t("results.snapshot", { date: ctx.date(ctx.data.snapshot.date) }))}</p></div>
        </aside>
        <div class="cn-main">
          <header class="cn-top"><p class="ts-subheading">${esc(title(ctx))}</p><div class="cn-top-search">${ui.search({ placeholder: t("nav.search") })}</div>${ui.button({ label: t("nav.ask"), icon: "message-square-text", variant: "quiet", iconOnly: true, attrs: { "data-action": "chat" } })}</header>
          <main id="main" class="cn-content">${content}</main>
        </div>
      </div>`;
  }

  /** Assess start page: one input, examples, recent checks. */
  function assess(ctx) {
    const { t, ui, esc, num } = ctx;
    const ex = [["hr", 0], ["triage", 1], ["school", 2]].map(([k, i]) => ui.chip({ label: t(`assess.example.${k}`), icon: "corner-down-right", attrs: { "data-action": "example", "data-i": i } })).join("");
    const recent = ctx.recent.map((r) => `<a class="cn-check" href="#" data-go="results"><span class="ts-body-sm">${esc(r.headline)}</span><span class="ts-caption domain-name">${esc(r.text)}</span></a>`).join("");
    return `<div class="cn-assess">
      <section class="panel cn-assess-main">
        <h1 class="ts-title">${esc(t("assess.title"))}</h1>
        ${ui.textarea({ id: "describe", label: t("assess.title"), hint: t("assess.hint"), placeholder: t("assess.placeholder"), rows: 6 })}
        <div class="cn-assess-row"><span class="ts-caption">${esc(t("assess.examples"))}</span>${ex}</div>
        <div class="cn-assess-row cn-assess-submit">${ui.button({ label: t("assess.submit"), icon: "scan-search", variant: "primary", size: "lg", attrs: { "data-action": "submit" } })}<span class="ts-caption">${esc(t("assess.basis", { incidents: num(ctx.data.snapshot.incidents), mitigations: num(ctx.data.snapshot.mitigations) }))}</span></div>
        <div data-working></div>
      </section>
      <aside class="panel cn-assess-side"><p class="ts-subheading">${esc(t("nav.recent"))}</p>${recent}</aside>
    </div>`;
  }

  /** Working state shown while the check runs. */
  function working(ctx) {
    return `<div class="cn-working">${ctx.ui.note("info", ctx.t("assess.working.steps"))}${ctx.ui.skeleton("70%", "1.1em")}${ctx.ui.skeleton()}${ctx.ui.skeleton("90%")}</div>`;
  }

  /** Results: summary and top risks lead; evidence and fixes on the right. */
  function results(ctx) {
    const { t, ui, esc, pct, assessment: a } = ctx;
    const s = a.summary;
    const risks = ctx.risks.map((r, k) => `<tr><td class="num ts-muted">${r.rank}</td><td>${ui.domain(r.i)}</td><td>${ui.levelBadge(r.score)}</td><td style="width:34%"><span class="cn-score" data-tip="${esc(t("results.score.tip", { model: pct(r.classifier_probability), share: pct(r.neighbour_share) }))}">${ui.meter(r.score, { domain: r.i, i: k })}<span class="tabular">${pct(r.score)}</span></span></td><td>${r.supporting_incident_ids.slice(0, 3).map(ui.cite).join("")}</td></tr>`).join("");
    const keyRisks = s.key_risks.map((k) => `<li><p class="ts-label">${ui.domain(ctx.domainIndex(k.risk_domain))}</p><p class="ts-body-sm">${esc(k.rationale)} ${k.cited_incident_ids.map(ui.cite).join("")}</p></li>`).join("");
    const similar = ctx.similar.map((inc) => `<li><button type="button" class="cn-inc" data-incident="${inc.incident_id}">${ui.domainMark(inc.i, { size: "sm" })}<span class="cn-inc-title">${esc(inc.title)}</span><span class="ts-caption tabular" data-tip="${esc(t("results.match.tip"))}">${pct(inc.score)}%</span></button></li>`).join("");
    const groups = ctx.mitigations;
    const tabs = ui.tabs(groups.map((g) => ({ id: `m${g.i}`, label: t(`domain.${g.i}.short`), count: g.items.length })), `m${groups[0].i}`);
    const lists = groups.map((g, gi) => `<ul class="cn-fixes" data-panel="m${g.i}"${gi ? " hidden" : ""}>${g.items.slice(0, 5).map((m) => `<li><p class="ts-label">${esc(m.name)}</p><p class="cn-fix-meta"><span class="ts-caption">${ctx.icon("user-round")}${esc(m.actor)}</span><a class="ts-caption" href="${esc(m.source_url || "#")}" target="_blank" rel="noreferrer">${esc(m.source_reference.split(".")[0])}</a></p></li>`).join("")}</ul>`).join("");
    return `<div class="cn-results">
      <header class="cn-res-head panel panel-pad">
        <div class="cn-res-desc"><p class="ts-caption">${esc(t("results.title"))}</p><p class="ts-body">${esc(a.request.description)}</p></div>
        <div class="cn-res-actions">${ui.button({ label: t("results.edit"), icon: "pencil", variant: "quiet", attrs: { "data-go": "assess" } })}${ui.button({ label: t("results.copy"), icon: "link", attrs: { "data-toast": "copied" } })}${ui.button({ label: t("results.export"), icon: "download", variant: "primary", attrs: { "data-toast": "exported" } })}</div>
      </header>
      <section class="panel panel-pad cn-summary"><div class="cn-row"><h2 class="ts-heading">${esc(t("results.summary"))}</h2><span class="level level-low" data-tip="${esc(t("results.mode.llm.tip"))}">${ctx.icon("bot")}${esc(t("results.mode.llm"))}</span></div><p class="ts-title cn-headline">${esc(s.headline)}</p><ul class="cn-keyrisks">${keyRisks}</ul></section>
      <section class="panel cn-risks"><div class="cn-row panel-pad"><h2 class="ts-heading">${esc(t("results.top"))}</h2></div><table class="table"><thead><tr><th class="num">#</th><th>Risk type</th><th>Level</th><th>${esc(t("results.score"))}</th><th>Evidence</th></tr></thead><tbody>${risks}</tbody></table></section>
      <section class="panel panel-pad cn-similar"><div class="cn-row"><h2 class="ts-heading">${esc(t("results.similar"))}</h2><span class="ts-caption">${esc(t("results.match"))}</span></div><ul class="cn-inc-list">${similar}</ul></section>
      <section class="panel panel-pad cn-todo"><h2 class="ts-heading">${esc(t("results.todo"))}</h2>${tabs}${lists}<p class="ts-caption">${esc(t("results.attribution"))}</p></section>
      <p class="ts-caption cn-disclaimer">${ctx.icon("info")} ${esc(t("results.disclaimer"))}</p>
    </div>`;
  }

  /** Trends: KPI row, filters, four charts. */
  function trends(ctx) {
    const { t, ui, esc, num } = ctx;
    const s = ctx.data.snapshot;
    const kpi = (key, value, spark) => `<div class="panel panel-pad cn-kpi"><p class="ts-caption">${esc(t(key))}</p><p class="ts-figure" data-count="${value}">${num(value)}</p>${spark ? '<div class="cn-spark" data-chart="spark"></div>' : ""}</div>`;
    const chips = [1, 2, 3, 4, 5, 6, 7].map((i) => ui.chip({ label: t(`domain.${i}.short`), selected: true, attrs: { "data-domain": i } })).join("");
    const card = (key, chart, extra = "", note = "") => `<section class="panel panel-pad cn-chart"><div class="cn-row"><h2 class="ts-heading">${esc(t(key))}</h2>${extra}</div><div class="cn-canvas" data-chart="${chart}"></div>${note}</section>`;
    return `<div class="cn-trends">
      <div class="cn-kpis">${kpi("trends.kpi.incidents", s.incidents, true)}${kpi("trends.kpi.reports", s.reports)}${kpi("trends.kpi.labeled", s.labeled)}${kpi("trends.kpi.mitigations", s.mitigations)}</div>
      <div class="cn-filters"><span class="ts-label">${esc(t("trends.filter.risks"))}</span>${chips}${ui.button({ label: t("trends.filter.reset"), variant: "quiet", size: "sm" })}</div>
      <div class="cn-grid">
        ${card("trends.perYear", "perYear", "", ui.note("caution", t("trends.caveat.partial", { date: ctx.date(s.date) })))}
        ${card("trends.byRisk", "byRisk")}
        ${card("trends.topDevelopers", "topOrgs", ui.segmented("role", [{ value: "developer", label: t("trends.role.developer") }, { value: "deployer", label: t("trends.role.deployer") }], "developer"))}
        ${card("trends.coverage", "coverage", "", `<p class="ts-caption">${esc(t("trends.caveat.dates"))}</p>`)}
      </div>
    </div>`;
  }

  /** Error page: the mark with a broken or empty ring, code, one line, one action. */
  function error(ctx) {
    const { t, ui, esc } = ctx;
    const key = ctx.code;
    const primary = key === "404" ? ui.button({ label: t("error.action.home"), icon: "scan-search", variant: "primary", attrs: { "data-go": "assess" } }) : ui.button({ label: t("error.action.retry"), icon: "refresh-cw", variant: "primary", attrs: { "data-toast": "network" } });
    return `<div class="cn-error"><span class="cn-error-mark" data-mark="${key}"></span><p class="err-code">${key === "offline" ? "" : esc(key)}</p><h1 class="ts-title">${esc(t(`error.${key}.title`))}</h1><p class="ts-body ts-muted">${esc(t(`error.${key}.body`))}</p><div class="err-actions">${primary}${ui.button({ label: t("error.action.back"), variant: "quiet", attrs: { "data-go": "assess" } })}</div></div>`;
  }

  /** Draw marks, charts and count-up numbers after render. */
  function mount(ctx, app) {
    const cs = getComputedStyle(app);
    const accent = cs.getPropertyValue("--c-accent").trim();
    const ink = cs.getPropertyValue("--c-accent-ink").trim();
    app.querySelectorAll("[data-mark]").forEach((el) => {
      const code = el.dataset.mark;
      el.innerHTML = window.LabMark.svg({ accent, ink, size: code ? 96 : 28, lit: code === "404" ? -1 : 1, broken: code === "500" || code === "503" || code === "offline" });
    });
    const charts = {};
    app.querySelectorAll("[data-chart]").forEach((el) => {
      const kind = el.dataset.chart;
      charts[kind] = window.LabCharts.render(el, kind, kind === "perYear" ? { kind: "bar", legend: false } : {});
    });
    app.querySelectorAll("[data-count]").forEach((el) => countUp(el, Number(el.dataset.count)));
    app._charts = charts;
  }

  /** Count a number up once (skipped under reduced motion). */
  function countUp(el, to) {
    if (document.getElementById("app").dataset.motion === "reduced" || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const start = performance.now();
    const dur = 900;
    const step = (now) => {
      const p = Math.min(1, (now - start) / dur);
      el.textContent = window.LabCore.num(Math.round(to * (1 - Math.pow(1 - p, 3))));
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  /** Tabs switch the mitigation list. */
  function onTab(id, ctx, app) {
    app.querySelectorAll("[data-panel]").forEach((p) => (p.hidden = p.dataset.panel !== id));
  }

  /** Role toggle re-renders the organizations chart. */
  function onSegment(name, value, ctx, app) {
    if (name !== "role") return;
    const el = app.querySelector('[data-chart="topOrgs"]');
    window.echarts.getInstanceByDom(el)?.dispose();
    window.LabCharts.render(el, "topOrgs", { role: value });
    el.closest(".cn-chart").querySelector(".ts-heading").textContent = ctx.t(value === "deployer" ? "trends.topDeployers" : "trends.topDevelopers");
  }

  /** Example chips fill the description box. */
  function onAction(action, el, ctx, app) {
    if (action === "example") {
      const ta = app.querySelector("#describe");
      ta.value = ctx.data.assessments[Number(el.dataset.i)].request.description;
      ta.dispatchEvent(new Event("input"));
      ta.focus();
    }
  }

  window.LAB.registerDirection({
    id: "console",
    name: "Console",
    palette: "cobalt",
    info: {
      kind: "The category standard",
      thesis: "A familiar analytics app: sidebar, search, cards. Nothing to learn, nothing surprising.",
      world: "The common SaaS dashboard (sidebar navigation, top search, card grid).",
      layout: "Left sidebar with recent checks, top bar with search, two-column card grid.",
      density: "Medium to high: 40px rows, 16px panel padding.",
      type: "IBM Plex Sans with Plex Mono for IDs.",
      signature: "None on purpose. Numbers count up once; everything else stays still.",
      kept: [],
      risk: "Looks like many other dashboards, so it is easy to forget and earns no first-minute surprise.",
      source: "Standing exit of the impeccable direction round, played straight.",
    },
    shell, pages: { assess, results, trends, error }, working, mount, onTab, onSegment, onAction,
  });
})();
