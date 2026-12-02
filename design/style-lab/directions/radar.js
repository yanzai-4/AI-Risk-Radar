// Direction B "Radar": a premium data-product shell (left sidebar, light content) built around the risk radar scope.
// Dark stages carry the effects: radar + readout, flow band, star map / graph, stream, ticker, field on errors.
(function () {
  "use strict";
  Object.assign(window.STRINGS["en-US"], {
    "radar.idle.label": "All incidents",
    "radar.idle.note": "Before a check, the radar shows how the {count} people-labeled incidents split across the seven risk types.",
    "radar.stage.title": "Risk scope",
    "radar.readout.hint": "Point at a row to find it on the radar. Click a row or a sector to read why.",
    "radar.readout.why": "Why",
    "radar.readout.fixes": "Fixes for this risk",
    "radar.readout.none": "The summary does not explain this risk. Its score comes from the matched incidents.",
    "radar.flow.title": "From your description to fixes",
    "radar.flow.note": "Band width is the risk score. Fixes are shown for the top three risks.",
    "radar.tab.map": "Map",
    "radar.tab.links": "Connections",
    "radar.col.incident": "Incident",
    "radar.col.year": "Year",
    "radar.col.type": "Risk type",
    "radar.col.cite": "Cite",
    "radar.stream.title": "Every incident, by year",
    "radar.stream.note": "Each point is one incident. Columns stack by risk type.",
    "radar.ticker": "Newest incidents",
    "radar.kpi.perIncident": "{n} reports per incident",
    "radar.kpi.share": "{n}% of all incidents",
    "radar.kpi.domains": "Across 7 risk types",
    "radar.rerun.note": "Checked again with an edited description. Changed risks are marked.",
  });

  const C = window.LabCore;
  const { t, esc, icon, ui, num, pct } = C;
  let view = null; // live Results state: assessment, risks, selected sector, effect instances
  let fx = {}; // effect instances of the current page

  /** Paint product marks into [data-rd-mark] slots with the palette's accent pair. */
  function paintMarks(app) {
    const cs = getComputedStyle(app);
    const accent = cs.getPropertyValue("--c-accent").trim();
    const ink = cs.getPropertyValue("--c-accent-ink").trim();
    app.querySelectorAll("[data-rd-mark]").forEach((el) => (el.innerHTML = window.LabMark.svg({ accent, ink, size: Number(el.dataset.rdMark) || 28, broken: el.hasAttribute("data-broken") })));
  }

  /** Pseudo-assessment for the idle radar: share of people-labeled incidents per risk type, labeled honestly. */
  function idleRisks(ctx) {
    const rows = ctx.data.distribution.rows.filter((r) => r.label_source === "human" && C.domainIndex(r.label));
    const total = rows.reduce((s, r) => s + r.count, 0);
    return {
      total,
      risks: rows.sort((a, b) => b.count - a.count).map((r, k) => ({ domain: r.label, i: C.domainIndex(r.label), score: r.count / total, classifier_probability: r.share, neighbour_share: r.share, supporting_incident_ids: [], rank: k + 1 })),
    };
  }

  // ---------- Shell ----------

  /** App frame: left sidebar (mark, nav, recent checks, Ask, data date), top bar (search, data pill), main. */
  function shell(ctx, pageHtml) {
    const snap = ctx.date(ctx.data.snapshot.date);
    const nav = [["assess", "scan-search"], ["trends", "chart-column"], ["companies", "building-2"], ["library", "library"], ["model", "cpu"]];
    const item = ([id, ic]) => {
      const go = id === "assess" || id === "trends";
      const cur = id === ctx.page || (id === "assess" && ctx.page === "results");
      return `<a href="#" class="rd-nav-item"${go ? ` data-go="${id}"` : ` data-toast="template"`}${cur ? ' aria-current="page"' : ""}>${icon(ic)}<span>${esc(t(`nav.${id}`))}</span></a>`;
    };
    const recent = ctx.recent.map((r, k) => `<a href="#" class="rd-recent-item" data-go="results"${ctx.page === "results" && k === 0 ? ' aria-current="true"' : ""}>${icon("history")}<span>${esc(r.text)}</span></a>`).join("");
    return `<div class="rd-app">
      <a class="sr-only" href="#main">${esc(t("nav.skip"))}</a>
      <aside class="rd-side">
        <a href="#" class="rd-brand" data-go="assess"><span data-rd-mark="28"></span><span class="rd-brand-name">${esc(t("app.name"))}</span></a>
        <nav class="rd-nav" aria-label="${esc(t("app.name"))}">${nav.map(item).join("")}</nav>
        <p class="rd-side-h ts-caption">${esc(t("nav.recent"))}</p>
        <div class="rd-recent">${recent || `<p class="ts-caption">${esc(t("assess.recent.empty"))}</p>`}</div>
        <div class="rd-side-foot">
          ${ui.button({ label: t("nav.ask"), icon: "message-square-text", variant: "secondary", attrs: { "data-action": "chat" } })}
          <p class="ts-caption tabular">${esc(t("results.snapshot", { date: snap }))}</p>
        </div>
      </aside>
      <div class="rd-body">
        <header class="rd-top">${ui.search({ placeholder: t("nav.search") })}<span class="rd-pill">${icon("database")}<span class="tabular">${esc(t("results.snapshot", { date: snap }))}</span></span></header>
        <main id="main" class="rd-main">${pageHtml}</main>
      </div>
    </div>`;
  }

  // ---------- Assess ----------

  /** Assess: light form left, dark idle radar stage right (ticker along its bottom), recent checks below the form. */
  function assess(ctx) {
    const idle = idleRisks(ctx);
    const ex = [["hr", 0], ["triage", 1], ["school", 2]].map(([k, n]) => ui.chip({ label: t(`assess.example.${k}`), icon: "corner-down-right", attrs: { "data-action": "rd-example", "data-n": n } })).join("");
    const recent = ctx.recent.map((r) => `<li><a href="#" class="rd-check" data-go="results">${icon("radar")}<span class="rd-check-text">${esc(r.text)}</span><span class="ts-caption tabular">${esc(ctx.date(r.created.slice(0, 10)))}</span></a></li>`).join("");
    return `<div class="rd-assess">
      <div class="rd-col">
        <section class="panel rd-form">
          <h1 class="ts-title">${esc(t("assess.title"))}</h1>
          ${ui.textarea({ id: "rd-desc", label: t("assess.title"), hint: t("assess.hint"), placeholder: t("assess.placeholder"), rows: 6 })}
          <div class="rd-ex"><span class="ts-caption">${esc(t("assess.examples"))}</span>${ex}</div>
          <div class="rd-submit">${ui.button({ label: t("assess.submit"), icon: "scan-search", variant: "primary", size: "lg", attrs: { "data-action": "submit" } })}<span class="ts-caption">${esc(t("assess.basis", { incidents: num(ctx.data.snapshot.incidents), mitigations: num(ctx.data.snapshot.mitigations) }))}</span></div>
        </section>
        <section class="rd-recent-block"><h2 class="ts-subheading">${esc(t("nav.recent"))}</h2>${recent ? `<ul class="rd-checks">${recent}</ul>` : ui.empty({ title: t("assess.recent.empty") })}</section>
      </div>
      <section class="fx-stage rd-idle" aria-label="${esc(t("radar.stage.title"))}">
        <div class="rd-stage-head"><p class="rd-stage-title">${icon("radar")}${esc(t("radar.idle.label"))}</p><p class="ts-caption">${esc(t("radar.idle.note", { count: num(idle.total) }))}</p></div>
        <div class="rd-idle-radar" data-rd="idle-radar"></div>
        <div class="rd-ticker" data-rd="ticker" aria-label="${esc(t("radar.ticker"))}"></div>
        <div class="rd-slot" data-working></div>
      </section>
    </div>`;
  }

  /** Working: a host that the reasoning console fills, covering the right stage. */
  function working(ctx) {
    setTimeout(() => {
      const host = document.querySelector("[data-rd-work]");
      if (host) ctx.fx.mount("reasoning", host, { assessment: ctx.assessment, description: document.getElementById("rd-desc")?.value || ctx.assessment.request.description, duration: 1300 });
    }, 0);
    return `<div class="fx-stage rd-work" data-rd-work></div>`;
  }

  // ---------- Results ----------

  /** One ranked row of the readout list. */
  function riskRow(r, sel, changed) {
    const tip = t("results.score.tip", { model: pct(r.classifier_probability), share: pct(r.neighbour_share) });
    return `<li><button type="button" class="rd-row${r.i === sel ? " is-sel" : ""}${changed ? " rd-pulse" : ""}" data-action="rd-sel" data-d="${r.i}" aria-pressed="${r.i === sel}">
      <span class="rd-rank tabular">${r.rank}</span>${ui.domainMark(r.i)}<span class="rd-row-name">${esc(t(`domain.${r.i}.short`))}${changed ? `<span class="rd-changed">${esc(t("results.changed"))}</span>` : ""}</span>
      ${ui.levelBadge(r.score)}<span class="rd-score tabular" data-tip="${esc(tip)}">${pct(r.score)}</span></button></li>`;
  }

  /** Detail for the selected sector: summary rationale with cites, then its top fixes. */
  function detail(v) {
    const r = v.risks.find((x) => x.i === v.sel) || v.risks[0];
    const kr = v.a.summary.key_risks.find((k) => C.domainIndex(k.risk_domain) === r.i);
    const ids = kr ? kr.cited_incident_ids : r.supporting_incident_ids;
    const fixes = (v.a.mitigations[r.domain] || []).slice(0, 3);
    return `<div class="rd-detail mo-fade-in">
      <p class="rd-detail-h">${ui.domainMark(r.i)}<span>${esc(t(`domain.${r.i}.full`))}</span></p>
      <p class="rd-k">${esc(t("radar.readout.why"))}</p>
      <p class="rd-why">${esc(kr ? kr.rationale : t("radar.readout.none"))} ${ids.map((id) => ui.cite(id)).join("")}</p>
      ${fixes.length ? `<p class="rd-k">${esc(t("radar.readout.fixes"))}</p><ul class="rd-fixes">${fixes.map((m) => `<li><span>${esc(m.name)}</span><span class="ts-caption">${esc(m.actor)}</span></li>`).join("")}</ul>` : ""}
    </div>`;
  }

  /** Readout panel inside the stage: headline, ranked list, selected detail. */
  function readout(v) {
    return `<p class="rd-headline">${C.richText(v.a.summary.headline)}</p>
      ${v.rerun ? `<p class="rd-rerun-note">${icon("refresh-cw")}${esc(t("radar.rerun.note"))}</p>` : ""}
      <p class="ts-caption">${esc(t("radar.readout.hint"))}</p>
      <ol class="rd-rows" aria-label="${esc(t("results.top"))}">${v.risks.map((r) => riskRow(r, v.sel, v.changed.has(r.i))).join("")}</ol>
      <div data-rd="detail">${detail(v)}</div>`;
  }

  /** Similar incidents table: match, year, risk type, cite. */
  function similarTable(v) {
    const rows = C.similar(v.a).map((s) => `<tr><td><button type="button" class="rd-link" data-incident="${s.incident_id}">${esc(s.title)}</button></td><td class="tabular"><span data-tip="${esc(t("results.match.tip"))}">${pct(s.score)}%</span></td><td class="tabular">${s.year || ""}</td><td>${s.i ? ui.domain(s.i) : `<span class="ts-caption">${esc(t("fx.radar.unlabeled"))}</span>`}</td><td>${ui.cite(s.incident_id)}</td></tr>`).join("");
    return `<table class="table rd-table"><thead><tr><th>${esc(t("radar.col.incident"))}</th><th>${esc(t("results.match"))}</th><th>${esc(t("radar.col.year"))}</th><th>${esc(t("radar.col.type"))}</th><th>${esc(t("radar.col.cite"))}</th></tr></thead><tbody>${rows}</tbody></table>`;
  }

  /** Mitigations grouped by risk, each with actor and source. */
  function mitigationList(v) {
    return C.mitigations(v.a).map((g) => `<section class="rd-mit">
      <h3 class="rd-mit-h">${ui.domain(g.i)}${ui.levelBadge(g.score)}</h3>
      <ul>${g.items.map((m) => `<li><div><p class="ts-label">${esc(m.name)}</p><p class="ts-body-sm ts-muted">${esc(m.definition)}</p></div><dl><dt class="ts-caption">${esc(t("results.actor"))}</dt><dd class="ts-body-sm">${esc(m.actor)}</dd><dt class="ts-caption">${esc(t("results.source"))}</dt><dd class="ts-body-sm"><a href="${esc(m.source_url)}" target="_blank" rel="noreferrer">${esc(m.source_reference.split(".")[0])}${icon("external-link")}</a></dd></dl></li>`).join("")}</ul>
    </section>`).join("");
  }

  /** Results: header row, radar stage with readout, flow band, incidents + map/graph, mitigations, notes. */
  function results(ctx) {
    view = { a: ctx.assessment, risks: ctx.risks, sel: ctx.risks[0].i, rerun: false, changed: new Set() };
    const llm = ctx.assessment.mode === "llm";
    return `<div class="rd-results">
      <header class="rd-head">
        <div class="rd-head-text"><p class="ts-caption">${esc(t("results.title"))}</p><h1 class="ts-heading" data-rd="desc">${esc(ctx.assessment.request.description)}</h1></div>
        <span class="level level-low" data-tip="${esc(t(llm ? "results.mode.llm.tip" : "results.mode.template.tip"))}">${icon(llm ? "sparkles" : "file-text")}${esc(t(llm ? "results.mode.llm" : "results.mode.template"))}</span>
        <div class="rd-actions">
          ${ui.button({ label: t("results.rerun"), icon: "refresh-cw", variant: "primary", attrs: { "data-action": "rerun" } })}
          ${ui.button({ label: t("results.ask"), icon: "message-square-text", attrs: { "data-action": "chat" } })}
          ${ui.button({ label: t("results.export"), icon: "download", iconOnly: true, attrs: { "data-toast": "exported" } })}
          ${ui.button({ label: t("results.copy"), icon: "link", iconOnly: true, attrs: { "data-toast": "copied" } })}
          ${ui.button({ label: t("results.edit"), icon: "pencil", iconOnly: true, attrs: { "data-go": "assess" } })}
        </div>
      </header>
      <section class="fx-stage rd-scope" aria-label="${esc(t("results.top"))}">
        <div class="rd-scope-radar" data-rd="radar"></div>
        <div class="rd-readout" data-rd="readout">${readout(view)}</div>
      </section>
      <section class="fx-stage rd-band">
        <div class="rd-stage-head"><p class="rd-stage-title">${icon("waypoints")}${esc(t("radar.flow.title"))}</p><p class="ts-caption">${esc(t("radar.flow.note"))}</p></div>
        <div class="rd-flow" data-rd="flow"></div>
      </section>
      <div class="rd-pair">
        <section class="panel rd-panel"><h2 class="ts-subheading">${esc(t("results.similar"))}</h2><div data-rd="similar">${similarTable(view)}</div></section>
        <section class="panel rd-panel">
          ${ui.tabs([{ id: "rd-map", label: t("radar.tab.map"), icon: "orbit" }, { id: "rd-links", label: t("radar.tab.links"), icon: "share-2" }], "rd-map")}
          <div class="fx-stage rd-mini" data-rd="mini"></div>
          <p class="ts-caption" data-rd="mini-cap">${esc(t("fx.galaxy.method"))}</p>
        </section>
      </div>
      <section class="panel rd-panel"><h2 class="ts-subheading">${esc(t("results.todo"))}</h2><div data-rd="mits">${mitigationList(view)}</div></section>
      <footer class="rd-notes"><p class="ts-caption">${esc(t("results.attribution"))}</p>${ui.note("info", t("results.disclaimer"))}</footer>
    </div>`;
  }

  /** Re-render the readout text parts and wire row hover to the radar. */
  function renderReadout(app) {
    const box = app.querySelector('[data-rd="readout"]');
    box.innerHTML = readout(view);
    window.lucide?.createIcons({ icons: window.lucide.icons, root: box, attrs: { "stroke-width": 1.75 } });
  }

  /** Light sector d on the radar (null clears) through its highlight API. */
  function focusSector(app, d) {
    fx.radar?.highlight?.(d || null);
  }

  /** Select a sector: update the detail and the row states. */
  function select(app, d) {
    view.sel = d;
    app.querySelectorAll(".rd-row").forEach((b) => {
      const on = Number(b.dataset.d) === d;
      b.classList.toggle("is-sel", on);
      b.setAttribute("aria-pressed", String(on));
    });
    const box = app.querySelector('[data-rd="detail"]');
    box.innerHTML = detail(view);
  }

  /** Mount the lower map stage: galaxy (focus mode) or graph, one at a time. */
  function mountMini(ctx, app, which) {
    const el = app.querySelector('[data-rd="mini"]');
    fx.mini?.destroy?.();
    el.innerHTML = "";
    const pick = (id) => ctx.openIncident(id);
    fx.mini = which === "rd-links"
      ? ctx.fx.mount("graph", el, { assessment: view.a, onPick: pick })
      : ctx.fx.mount("galaxy", el, { map: ctx.map, check: view.rerun ? 3 : 0, mode: "focus", onPick: pick });
    fx.miniKind = which;
    app.querySelector('[data-rd="mini-cap"]').hidden = which === "rd-links";
  }

  /** Check again: swap in the re-run, update every effect and text part, pulse changed sectors. */
  function rerun(ctx, app) {
    const before = new Map(view.risks.map((r) => [r.i, r]));
    view = { ...view, a: ctx.rerun, risks: ctx.rerunRisks, rerun: true };
    view.changed = new Set(view.risks.filter((r) => { const b = before.get(r.i); return !b || b.rank !== r.rank || C.level(b.score) !== C.level(r.score); }).map((r) => r.i));
    if (!view.risks.some((r) => r.i === view.sel)) view.sel = view.risks[0].i;
    fx.radar?.update({ risks: view.risks, similar: C.similar(ctx.rerun) });
    fx.flow?.update({ assessment: ctx.rerun });
    if (fx.miniKind === "rd-links") mountMini(ctx, app, "rd-links");
    else fx.mini?.update({ check: 3 });
    app.querySelector('[data-rd="desc"]').textContent = ctx.rerun.request.description;
    renderReadout(app);
    const sim = app.querySelector('[data-rd="similar"]');
    sim.innerHTML = similarTable(view);
    const mits = app.querySelector('[data-rd="mits"]');
    mits.innerHTML = mitigationList(view);
    for (const root of [sim, mits]) window.lucide?.createIcons({ icons: window.lucide.icons, root, attrs: { "stroke-width": 1.75 } });
    const first = [...view.changed][0];
    if (first) {
      focusSector(app, first);
      setTimeout(() => focusSector(app, 0), 1600);
    }
    setTimeout(() => app.querySelectorAll(".rd-pulse").forEach((el) => el.classList.remove("rd-pulse")), 1800);
  }

  // ---------- Trends ----------

  /** Trends: KPI cards with sparkline, stream stage, ticker strip, four charts with caveats. */
  function trends(ctx) {
    const s = ctx.data.snapshot;
    const partial = ctx.date(ctx.data.trend.partial_period_end || s.date);
    const kpi = (label, value, foot, spark) => `<div class="panel rd-kpi"><p class="ts-caption">${esc(label)}</p><p class="ts-figure tabular">${value}</p>${spark ? '<div class="rd-spark" data-chart="spark"></div>' : ""}<p class="ts-caption">${foot}</p></div>`;
    const chart = (title, kind, extra = "", foot = "") => `<section class="panel rd-panel rd-chart"><div class="rd-chart-h"><h2 class="ts-subheading">${esc(title)}</h2>${extra}</div><div class="rd-chart-box" data-chart="${kind}"></div>${foot}</section>`;
    return `<div class="rd-trends">
      <h1 class="ts-title">${esc(t("trends.title"))}</h1>
      <div class="rd-kpis">
        ${kpi(t("trends.kpi.incidents"), num(s.incidents), esc(t("trends.caveat.partial", { date: partial })), true)}
        ${kpi(t("trends.kpi.reports"), num(s.reports), esc(t("radar.kpi.perIncident", { n: (s.reports / s.incidents).toFixed(1) })))}
        ${kpi(t("trends.kpi.labeled"), num(s.labeled), `${ui.meter(s.labeled / s.incidents, { max: 1, domain: 6 })}${esc(t("radar.kpi.share", { n: pct(s.labeled / s.incidents) }))}`)}
        ${kpi(t("trends.kpi.mitigations"), num(s.mitigations), esc(t("radar.kpi.domains")))}
      </div>
      <section class="fx-stage rd-streamstage">
        <div class="rd-stage-head"><p class="rd-stage-title">${icon("chart-column-stacked")}${esc(t("radar.stream.title"))}</p><p class="ts-caption">${esc(t("radar.stream.note"))}</p></div>
        <div class="rd-stream" data-rd="stream"></div>
        <div class="rd-ticker" data-rd="ticker" aria-label="${esc(t("radar.ticker"))}"></div>
      </section>
      <div class="rd-charts">
        ${chart(t("trends.perYear"), "perYear", "", `<p class="ts-caption">${esc(t("trends.caveat.predicted"))}</p>`)}
        ${chart(t("trends.byRisk"), "byRisk")}
        ${chart(t("trends.topDevelopers"), "topOrgs", ui.segmented("role", [{ value: "developer", label: t("trends.role.developer") }, { value: "deployer", label: t("trends.role.deployer") }], "developer"))}
        ${chart(t("trends.coverage"), "coverage")}
      </div>
      <div class="rd-caveats">${ui.note("caution", t("trends.caveat.partial", { date: partial }))}${ui.note("info", t("trends.caveat.dates"))}</div>
    </div>`;
  }

  // ---------- Error ----------

  /** Error page: a field stage with the mark, code, copy and actions. */
  function error(ctx) {
    const key = ctx.code === "offline" ? "offline" : ctx.code;
    const action = ctx.code === "404"
      ? ui.button({ label: t("error.action.home"), icon: "scan-search", variant: "primary", attrs: { "data-go": "assess" } })
      : ui.button({ label: t("error.action.retry"), icon: "refresh-cw", variant: "primary", attrs: { "data-action": "retry" } });
    return `<section class="fx-stage rd-err">
      <div class="rd-err-field" data-rd="field"></div>
      <div class="fx-layer rd-err-body">
        <span data-rd-mark="56"${ctx.code === "404" ? "" : " data-broken"}></span>
        <p class="rd-err-code tabular">${ctx.code === "offline" ? icon("wifi-off") : esc(ctx.code)}</p>
        <h1 class="ts-title">${esc(t(`error.${key}.title`))}</h1>
        <p class="ts-body">${esc(t(`error.${key}.body`))}</p>
        <div class="rd-err-actions">${action}${ui.button({ label: t("error.action.back"), variant: "quiet", attrs: { "data-go": "assess" } })}</div>
      </div>
    </section>`;
  }

  // ---------- Mount and events ----------

  /** Mount effects and charts for the current page. */
  function mount(ctx, app) {
    fx = {};
    paintMarks(app);
    const q = (k) => app.querySelector(`[data-rd="${k}"]`);
    const pick = (id) => ctx.openIncident(id);
    const ticker = q("ticker");
    if (ticker) fx.ticker = ctx.fx.mount("ticker", ticker, { items: ctx.data.latest, onStage: true, onPick: pick });
    if (ctx.page === "assess") {
      fx.radar = ctx.fx.mount("radar", q("idle-radar"), { risks: idleRisks(ctx).risks, similar: [], mode: "overview", caption: t("radar.idle.label") });
    }
    if (ctx.page === "results" || ctx.page === "chat") {
      fx.radar = ctx.fx.mount("radar", q("radar"), { risks: view.risks, similar: ctx.similar, onPick: pick, onDomain: (d) => select(app, d), onHover: (d) => app.querySelectorAll(".rd-row").forEach((b) => b.classList.toggle("is-hot", Number(b.dataset.d) === d)) });
      fx.flow = ctx.fx.mount("flow", q("flow"), { assessment: view.a, onDomain: (d) => { select(app, d); focusSector(app, d); }, onFix: (m) => m.source_url && window.open(m.source_url, "_blank", "noopener") });
      mountMini(ctx, app, "rd-map");
      const box = q("readout");
      box.addEventListener("pointerover", (e) => {
        const row = e.target.closest(".rd-row");
        if (row && row.dataset.d !== box.dataset.hot) {
          box.dataset.hot = row.dataset.d;
          focusSector(app, Number(row.dataset.d));
        }
      });
      box.addEventListener("pointerleave", () => {
        box.dataset.hot = "";
        focusSector(app, 0);
      });
    }
    if (ctx.page === "trends") {
      fx.stream = ctx.fx.mount("stream", q("stream"), { trend: ctx.data.trend, from: 2012 });
      app.querySelectorAll("[data-chart]").forEach((el) => {
        const kind = el.dataset.chart;
        window.LabCharts.render(el, kind, kind === "perYear" ? { legend: true } : kind === "topOrgs" ? { role: "developer" } : {});
      });
    }
    if (ctx.page === "error") {
      const level = { 404: 0.25, 500: 0.85, 503: 0.6, offline: 0.4 }[ctx.code];
      fx.field = ctx.fx.mount("field", q("field"), { intensity: level, kind: ctx.code === "offline" ? "dots" : "contour" });
    }
  }

  /** Direction actions: example fill, sector select, check again. */
  function onAction(name, el, ctx, app) {
    if (name === "rd-example") {
      const ta = app.querySelector("#rd-desc");
      ta.value = ctx.data.assessments[Number(el.dataset.n)].request.description;
      ta.dispatchEvent(new Event("input"));
      ta.focus();
    }
    if (name === "rd-sel") {
      const d = Number(el.dataset.d);
      select(app, d);
      focusSector(app, d);
    }
    if (name === "rerun" && view) rerun(ctx, app);
  }

  /** Tabs: switch the lower stage between the star map and the knowledge graph. */
  function onTab(id, ctx, app) {
    if (id === "rd-map" || id === "rd-links") mountMini(ctx, app, id);
  }

  /** Segments: the top organizations role toggle. */
  function onSegment(name, value, ctx, app) {
    if (name !== "role") return;
    const el = app.querySelector('[data-chart="topOrgs"]');
    window.echarts.getInstanceByDom(el)?.dispose();
    window.LabCharts.render(el, "topOrgs", { role: value });
    el.closest(".rd-chart").querySelector("h2").textContent = t(value === "deployer" ? "trends.topDeployers" : "trends.topDevelopers");
  }

  /** Chat drawer frame: slim stage strip on top of the light panel. */
  function chatFrame(ctx, inner) {
    return `<div class="rd-chat"><div class="fx-stage rd-chat-strip">${icon("radar")}<span>${esc(t("app.name"))}</span><span class="ts-caption tabular">${esc(t("results.snapshot", { date: ctx.date(ctx.data.snapshot.date) }))}</span></div>${inner}</div>`;
  }

  window.LAB.registerDirection({
    id: "radar",
    name: "Radar",
    palette: "navy",
    info: {
      kind: "Round 2",
      thesis: "Your system on a radar: seven risk types, the closest incidents appear as the beam passes.",
      world: "Premium data products such as Cloudflare Radar: a calm light shell with dark instrument stages.",
      layout: "Left sidebar, top bar with search and the data date, wide light content with dark stages.",
      density: "Medium: one large stage per view, readouts beside it, tables below.",
      type: "Manrope for the interface, JetBrains Mono for numbers in the stages.",
      signature: "The risk radar scope with a ranked readout synced to its sectors.",
      kept: ["Sectors fixed by risk type", "Honest idle state (all incidents)", "Pause on every moving stage"],
      risk: "Radar imagery can feel like a military cliche if the scope gets busy; keep it calm and labelled.",
      source: "cloudflare-radar, kaspersky-cybermap, embedding-atlas references.",
    },
    shell,
    pages: { assess, results, trends, error },
    working,
    chatFrame,
    mount,
    onAction,
    onTab,
    onSegment,
  });
})();
