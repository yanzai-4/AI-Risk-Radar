// Style A, Outlook: read risk like a public outlook product. Header band, issued stamp, one ordered strip of
// risk levels, plain discussion text. Navigation and controls stay standard web components.
(function () {
  "use strict";

  Object.assign(window.STRINGS["en-US"], {
    "outlook.strip": "Risk by type for your system",
    "outlook.issued": "Issued {date}",
    "outlook.levels": "Levels",
    "outlook.rank": "Rank {n}",
    "outlook.discussion": "Discussion",
    "outlook.evidence": "Evidence",
    "outlook.described": "Your description",
    "outlook.ribbon.data": "Data",
    "outlook.ribbon.model": "Model",
    "outlook.ribbon.incidents": "Incidents",
    "outlook.ribbon.fixes": "Fixes",
    "outlook.year": "Year {year}",
    "outlook.share": "Incidents by risk type",
    "outlook.share.note": "{count} incidents labeled by people. Each part is its share of the total.",
    "outlook.rerun.note": "Checked again with the edited description. Places stay put; values change in place.",
    "outlook.recent.issued": "Issued {date}",
  });

  const NAV = [
    { id: "assess", key: "nav.assess" },
    { id: "trends", key: "nav.trends" },
    { id: "companies", key: "nav.companies" },
    { id: "library", key: "nav.library" },
    { id: "model", key: "nav.model" },
  ];
  const LEVEL_ICON = { high: "triangle-alert", elevated: "circle-alert", low: "circle-minus" };
  let custom = [];

  /** ISO timestamp to the shared date format. */
  const day = (ctx, iso) => ctx.date(String(iso || "").slice(0, 10));

  /** Header band, product ribbon and the content slot. */
  function shell(ctx, content) {
    const { t, icon, esc, ui, num } = ctx;
    const active = ctx.page === "results" || ctx.page === "chat" ? "assess" : ctx.page;
    const tabs = NAV.map((n) => `<a class="ol-tab${n.id === active ? " is-active" : ""}" href="#" ${n.id === "assess" || n.id === "trends" ? `data-go="${n.id}"` : 'data-go="error"'}${n.id === active ? ' aria-current="page"' : ""}>${esc(t(n.key))}</a>`).join("");
    const s = ctx.data.snapshot;
    const item = (k, v) => `<span class="ol-rib-item"><span class="ts-muted">${esc(t(k))}</span> <span class="tabular">${esc(v)}</span></span>`;
    return `
      <a class="sr-only" href="#main">${esc(t("nav.skip"))}</a>
      <div class="ol">
        <header class="ol-band">
          <a class="ol-brand" href="#" data-go="assess"><span class="ol-mark" data-mark></span><span>${esc(t("app.name"))}</span></a>
          <nav class="ol-tabs" aria-label="Main">${tabs}</nav>
          <div class="ol-band-end">${ui.button({ label: t("common.search"), icon: "search", variant: "quiet", iconOnly: true })}${ui.button({ label: t("nav.ask"), icon: "message-square-text", variant: "primary", size: "sm", attrs: { "data-action": "chat" } })}</div>
        </header>
        <div class="ol-ribbon ts-caption">${item("outlook.ribbon.data", ctx.date(s.date))}${item("outlook.ribbon.model", ctx.data.model.model_version)}${item("outlook.ribbon.incidents", num(s.incidents))}${item("outlook.ribbon.fixes", num(s.mitigations))}</div>
        <main id="main" class="ol-main">${content}</main>
      </div>`;
  }

  /** Assess: one wide request panel, recent checks as a row below. */
  function assess(ctx) {
    const { t, ui, esc, num } = ctx;
    const ex = [["hr", 0], ["triage", 1], ["school", 2]].map(([k, i]) => ui.chip({ label: t(`assess.example.${k}`), icon: "corner-down-right", attrs: { "data-action": "example", "data-i": i } })).join("");
    const recent = ctx.recent.map((r) => `<a class="ol-check" href="#" data-go="results"><span class="ts-body-sm ol-clamp">${esc(r.headline)}</span><span class="ts-caption tabular">${esc(t("outlook.recent.issued", { date: day(ctx, r.created) }))}</span></a>`).join("");
    return `<div class="ol-page ol-assess">
      <section class="panel ol-request">
        <h1 class="ts-title">${esc(t("assess.title"))}</h1>
        ${ui.textarea({ id: "describe", label: t("assess.title"), hint: t("assess.hint"), placeholder: t("assess.placeholder"), rows: 6 })}
        <div class="ol-row"><span class="ts-caption">${esc(t("assess.examples"))}</span>${ex}</div>
        <div class="ol-row ol-submit">${ui.button({ label: t("assess.submit"), icon: "scan-search", variant: "primary", size: "lg", attrs: { "data-action": "submit" } })}<span class="ts-caption">${esc(t("assess.basis", { incidents: num(ctx.data.snapshot.incidents), mitigations: num(ctx.data.snapshot.mitigations) }))}</span></div>
        <div data-working></div>
      </section>
      <section class="ol-recent"><h2 class="ts-subheading">${esc(t("nav.recent"))}</h2><div class="ol-checks">${recent}</div></section>
    </div>`;
  }

  /** Working state shown while the check runs. */
  function working(ctx) {
    const cells = [1, 2, 3, 4, 5, 6, 7].map(() => ctx.ui.skeleton("100%", "40px")).join("");
    return `<div class="ol-working">${ctx.ui.note("info", ctx.t("assess.working.steps"))}<div class="ol-working-strip">${cells}</div></div>`;
  }

  /** Inner content of one strip cell (also used to update a cell in place). */
  function cellInner(ctx, r) {
    const { t, esc, pct, icon } = ctx;
    const lv = ctx.level(r.score);
    return `<span class="ol-cell-top"><span class="ts-caption tabular">${esc(t("outlook.rank", { n: r.rank }))}</span><span class="ol-cell-lv">${icon(LEVEL_ICON[lv])}<span>${esc(t(`results.level.${lv}`))}</span></span></span>
      <span class="ol-cell-name">${ctx.ui.domainMark(r.i)}<span>${esc(t(`domain.${r.i}.short`))}</span></span>
      <span class="ol-cell-score" data-tip="${esc(t("results.score.tip", { model: pct(r.classifier_probability), share: pct(r.neighbour_share) }))}"><span class="ts-caption">${esc(t("results.score"))}</span><span class="ol-cell-num tabular">${pct(r.score)}</span></span>`;
  }

  /** The outlook strip: seven ranked cells stepped by level, legend and issued stamp. */
  function strip(ctx) {
    const { t, esc, icon, assessment: a } = ctx;
    const cells = ctx.risks.map((r, k) => `<li class="ol-cell" data-level="${ctx.level(r.score)}" data-rank="${k}" style="--i:${k}"><span class="ol-cell-fill mo-grow-x" aria-hidden="true"></span>${cellInner(ctx, r)}</li>`).join("");
    const legend = ["low", "elevated", "high"].map((lv) => `<li class="ol-key" data-level="${lv}"><span class="ol-key-sw"></span>${icon(LEVEL_ICON[lv])}<span>${esc(t(`results.level.${lv}`))}</span></li>`).join("");
    return `<section class="panel ol-strip" aria-labelledby="ol-strip-h">
      <div class="ol-strip-head"><h1 class="ts-heading" id="ol-strip-h">${esc(t("outlook.strip"))}</h1><p class="ol-stamp ts-caption tabular">${icon("stamp")}<span>${esc(t("outlook.issued", { date: day(ctx, a.created_at) }))}</span><span>${esc(t("results.snapshot", { date: ctx.date(ctx.data.snapshot.date) }))}</span></p></div>
      <div class="ol-strip-body"><ol class="ol-cells">${cells}</ol><div class="ol-legend" data-tip="${esc(t("results.level.tip"))}"><p class="ts-caption">${esc(t("outlook.levels"))}</p><ul>${legend}</ul></div></div>
      <p class="ol-rerun-note ts-caption" hidden>${icon("refresh-cw")}<span>${esc(t("outlook.rerun.note"))}</span></p>
    </section>`;
  }

  /** Results: strip, sticky actions, then discussion and evidence columns. */
  function results(ctx) {
    const { t, ui, esc, pct, icon, assessment: a } = ctx;
    const s = a.summary;
    const llm = a.mode === "llm";
    const keyRisks = s.key_risks.map((k) => `<li><h3 class="ts-label">${ui.domain(ctx.domainIndex(k.risk_domain))}</h3><p class="ts-read">${esc(k.rationale)} ${k.cited_incident_ids.map(ui.cite).join("")}</p></li>`).join("");
    const similar = ctx.similar.map((inc) => {
      const on = ctx.pinned.has(String(inc.incident_id));
      return `<li class="ol-inc"><button type="button" class="ol-inc-open" data-incident="${inc.incident_id}">${ui.domainMark(inc.i, { size: "sm" })}<span class="ol-inc-title">${esc(inc.title)}</span><span class="ts-caption tabular ol-inc-meta"><span data-tip="${esc(t("results.match.tip"))}">${esc(t("results.match"))} ${pct(inc.score)}%</span><span>${esc(t("outlook.year", { year: inc.year }))}</span></span></button><button type="button" class="ol-pin mo-press" data-action="pin" data-id="${inc.incident_id}" aria-pressed="${on}">${icon("pin")}<span class="ol-pin-off">${esc(t("results.pin"))}</span><span class="ol-pin-on">${esc(t("results.pinned"))}</span></button></li>`;
    }).join("");
    const groups = ctx.mitigations.map((g) => `<div class="ol-fixgroup"><h3 class="ts-label">${ui.domain(g.i)}</h3><ul class="ol-fixes">${g.items.slice(0, 3).map((m) => `<li><p class="ts-body-sm">${esc(m.name)}</p><p class="ol-fix-meta ts-caption"><span>${icon("user-round")}${esc(t("results.actor"))}: ${esc(m.actor)}</span><a href="${esc(m.source_url || "#")}" target="_blank" rel="noreferrer">${esc(t("results.source"))}: ${esc(m.source_reference.split(".")[0])}</a></p></li>`).join("")}</ul></div>`).join("");
    return `<div class="ol-page ol-results">
      ${strip(ctx)}
      <div class="ol-actions">${ui.button({ label: t("results.export"), icon: "download", variant: "primary", attrs: { "data-toast": "exported" } })}${ui.button({ label: t("results.copy"), icon: "link", attrs: { "data-toast": "copied" } })}${ui.button({ label: t("results.ask"), icon: "message-square-text", attrs: { "data-action": "chat" } })}${ui.button({ label: t("results.edit"), icon: "pencil", variant: "quiet", attrs: { "data-go": "assess" } })}<span class="ol-actions-gap"></span>${ui.button({ label: t("results.rerun"), icon: "refresh-cw", variant: "secondary", attrs: { "data-action": "rerun" } })}</div>
      <div class="ol-cols">
        <div class="ol-stack">
        <section class="panel ol-discussion" aria-labelledby="ol-disc-h">
          <div class="ol-row ol-between"><h2 class="ts-heading" id="ol-disc-h">${esc(t("outlook.discussion"))}</h2><span class="level level-low" data-tip="${esc(t(llm ? "results.mode.llm.tip" : "results.mode.template.tip"))}">${icon("bot")}${esc(t(llm ? "results.mode.llm" : "results.mode.template"))}</span></div>
          <p class="ts-title ol-headline">${esc(s.headline)}</p>
          <ul class="ol-keyrisks">${keyRisks}</ul>
          <div class="ol-described"><p class="ts-caption">${esc(t("outlook.described"))}</p><p class="ts-body-sm">${esc(a.request.description)}</p></div>
        </section>
          <section class="panel ol-todo" aria-labelledby="ol-todo-h"><h2 class="ts-heading" id="ol-todo-h">${esc(t("results.todo"))}</h2>${groups}<p class="ts-caption">${esc(t("results.attribution"))}</p></section>
        </div>
        <div class="ol-evidence">
          <section class="panel" aria-labelledby="ol-sim-h"><h2 class="ts-heading" id="ol-sim-h">${esc(t("outlook.evidence"))}</h2><p class="ts-subheading">${esc(t("results.similar"))}</p><ul class="ol-incs">${similar}</ul></section>
        </div>
      </div>
      <p class="ts-caption ol-disclaimer">${icon("info")}<span>${esc(t("results.disclaimer"))}</span></p>
    </div>`;
  }

  /** Trends: KPI line, proportional domain strip, then the four charts. */
  function trends(ctx) {
    const { t, ui, esc, num, pct } = ctx;
    const s = ctx.data.snapshot;
    const rows = ctx.data.distribution.rows.map((r) => ({ i: ctx.domainIndex(r.label), count: r.count }));
    const total = rows.reduce((n, r) => n + r.count, 0);
    const segs = rows.map((r, k) => `<span class="ol-seg mo-grow-x" style="flex:${r.count} 1 0; --d: var(--c-series-${r.i}); --i:${k}" data-tip="${esc(t(`domain.${r.i}.full`))}: ${num(r.count)}">${r.count / total >= 0.08 ? `<span class="tabular">${pct(r.count / total)}%</span>` : ""}</span>`).join("");
    const keys = rows.map((r) => `<li>${ui.domainMark(r.i, { size: "sm" })}<span>${esc(t(`domain.${r.i}.short`))}</span><span class="tabular ts-muted">${num(r.count)} (${pct(r.count / total)}%)</span></li>`).join("");
    const kpi = (key, v) => `<div class="ol-kpi"><p class="ts-caption">${esc(t(key))}</p><p class="ts-figure tabular">${num(v)}</p></div>`;
    const card = (key, chart, extra = "", note = "", cls = "") => `<section class="panel ol-chart ${cls}"><div class="ol-row ol-between"><h2 class="ts-heading" data-title="${chart}">${esc(t(key))}</h2>${extra}</div><div class="ol-canvas" data-chart="${chart}"></div>${note}</section>`;
    return `<div class="ol-page ol-trends">
      <div class="panel ol-kpis">${kpi("trends.kpi.incidents", s.incidents)}${kpi("trends.kpi.reports", s.reports)}${kpi("trends.kpi.labeled", s.labeled)}${kpi("trends.kpi.mitigations", s.mitigations)}</div>
      <section class="panel ol-share" aria-labelledby="ol-share-h">
        <div class="ol-row ol-between"><h1 class="ts-heading" id="ol-share-h">${esc(t("outlook.share"))}</h1><p class="ts-caption">${esc(t("outlook.share.note", { count: num(total) }))}</p></div>
        <div class="ol-segs" role="img" aria-label="${esc(t("outlook.share"))}">${segs}</div>
        <ul class="ol-share-keys ts-body-sm">${keys}</ul>
      </section>
      <div class="ol-grid">
        ${card("trends.perYear", "perYear", "", ui.note("caution", t("trends.caveat.partial", { date: ctx.date(s.date) })), "ol-wide")}
        ${card("trends.byRisk", "byRisk")}
        ${card("trends.topDevelopers", "topOrgs", ui.segmented("role", [{ value: "developer", label: t("trends.role.developer") }, { value: "deployer", label: t("trends.role.deployer") }], "developer"))}
        ${card("trends.coverage", "coverage", "", `<p class="ts-caption">${esc(t("trends.caveat.dates"))}</p>`, "ol-wide")}
      </div>
    </div>`;
  }

  /** Error page: mark, code, title, body, actions. */
  function error(ctx) {
    const { t, ui, esc } = ctx;
    const key = ctx.code;
    const primary = key === "404" ? ui.button({ label: t("error.action.home"), icon: "scan-search", variant: "primary", attrs: { "data-go": "assess" } }) : ui.button({ label: t("error.action.retry"), icon: "refresh-cw", variant: "primary", attrs: { "data-toast": "network" } });
    return `<div class="ol-page"><section class="panel ol-error"><span class="ol-error-mark" data-mark="${key}"></span><div class="err"><p class="err-code">${key === "offline" ? "" : esc(key)}</p><h1 class="ts-title">${esc(t(`error.${key}.title`))}</h1><p class="ts-body ts-muted">${esc(t(`error.${key}.body`))}</p><div class="err-actions">${primary}${ui.button({ label: t("error.action.back"), variant: "quiet", attrs: { "data-go": "assess" } })}</div></div></section></div>`;
  }

  /** Draw marks and charts after render. */
  function mount(ctx, app) {
    custom.forEach((c) => c.dispose());
    custom = [];
    const cs = getComputedStyle(app);
    const accent = cs.getPropertyValue("--c-accent").trim();
    const ink = cs.getPropertyValue("--c-accent-ink").trim();
    app.querySelectorAll("[data-mark]").forEach((el) => {
      const code = el.dataset.mark;
      el.innerHTML = window.LabMark.svg({ accent, ink, size: code ? 88 : 24, lit: code === "404" ? -1 : 1, broken: code === "500" || code === "503" || code === "offline" });
    });
    app.querySelectorAll("[data-chart]").forEach((el) => {
      const kind = el.dataset.chart;
      window.LabCharts.render(el, kind, kind === "perYear" ? { kind: "area", legend: true } : {});
    });
  }

  /** Example chips fill the box; "rerun" updates the strip cells in place. */
  function onAction(action, el, ctx, app) {
    if (action === "example") {
      const ta = app.querySelector("#describe");
      ta.value = ctx.data.assessments[Number(el.dataset.i)].request.description;
      ta.dispatchEvent(new Event("input"));
      ta.focus();
    }
    if (action === "rerun") {
      app.querySelectorAll(".ol-cell").forEach((cell) => {
        const r = ctx.rerunRisks[Number(cell.dataset.rank)];
        const before = cell.querySelector(".ol-cell-name").textContent + cell.querySelector(".ol-cell-num").textContent;
        cell.dataset.level = ctx.level(r.score);
        cell.querySelectorAll(":scope > :not(.ol-cell-fill)").forEach((n) => n.remove());
        cell.insertAdjacentHTML("beforeend", cellInner(ctx, r));
        const after = cell.querySelector(".ol-cell-name").textContent + cell.querySelector(".ol-cell-num").textContent;
        cell.classList.remove("is-changed");
        if (before !== after) { void cell.offsetWidth; cell.classList.add("is-changed"); }
      });
      app.querySelector(".ol-rerun-note").hidden = false;
      el.disabled = true;
      if (window.lucide) window.lucide.createIcons({ icons: window.lucide.icons, root: app.querySelector(".ol-strip"), attrs: { "stroke-width": 1.75 } });
    }
  }

  /** Role toggle re-renders the organizations chart and its title. */
  function onSegment(name, value, ctx, app) {
    if (name !== "role") return;
    const el = app.querySelector('[data-chart="topOrgs"]');
    window.echarts.getInstanceByDom(el)?.dispose();
    window.LabCharts.render(el, "topOrgs", { role: value });
    app.querySelector('[data-title="topOrgs"]').textContent = ctx.t(value === "deployer" ? "trends.topDeployers" : "trends.topDevelopers");
  }

  window.LAB.registerDirection({
    id: "outlook",
    name: "Outlook",
    palette: "frost",
    info: {
      kind: "The roll",
      thesis: "Read risk like a public outlook: ordered levels in one strip, an issued stamp, and a plain discussion below.",
      world: "A public severe-weather outlook product (product header band, issued stamp, ordered category legend, forecast discussion).",
      layout: "Top header band with tabs and a thin product ribbon, no sidebar. Results open on a full-width outlook strip, then discussion (60%) and evidence (40%).",
      density: "Medium: 40px rows, 20px panel padding, flat 1px panels.",
      type: "Public Sans for everything; IDs use its tabular figures.",
      signature: "The outlook strip: all seven risk types as ranked cells whose fill steps by level, with legend and issued stamp. Cells fill left to right once.",
      kept: [
        "Proportional domain strip on Trends (from the acetate tab manual).",
        "Pin to report on incidents, with a persisted pinned look (from the convention catalog).",
        "Accent only on things you can press (from the warm consumer app).",
        "Cells and columns never move; values update in place on Check again (from the split-flap board).",
      ],
      risk: "Weather language can imply the certainty of a forecast, so the strip always says Score, never Chance.",
      source: "NOAA Storm Prediction Center convective outlook, translated to a working product.",
    },
    shell, pages: { assess, results, trends, error }, working, mount, onAction, onSegment,
  });
})();
