// Style D, Gate: a pass you carry (the check) beside a live board (the risks) that reranks rows in place.
(function () {
  "use strict";

  Object.assign(window.STRINGS["en-US"], {
    "gate.system": "System",
    "gate.topRisk": "Top risk",
    "gate.level": "Level",
    "gate.similar": "Similar incidents",
    "gate.fixes": "Fixes",
    "gate.rank": "Rank",
    "gate.risk": "Risk type",
    "gate.evidence": "Evidence",
    "gate.topFix": "Top fix",
    "gate.noFix": "None listed",
    "gate.board": "Risk board",
    "gate.scan": "Scan to open this check",
    "gate.edited": "Showing the check with the edited description.",
    "gate.original": "Showing the first check.",
    "gate.new": "New check",
    "gate.orgs": "Companies with the most incidents",
    "gate.org": "Company",
    "gate.view.chart": "Chart",
    "gate.view.table": "Table",
    "gate.incidents": "Incidents",
    "gate.asOf": "Data as of",
  });

  const NAV = [["assess", "nav.assess"], ["trends", "nav.trends"], ["companies", "nav.companies"], ["library", "nav.library"], ["model", "nav.model"]];
  let alt = false; // board shows the re-run when true
  let custom = []; // custom ECharts instances (none today, kept for disposal)

  /** Is reduced motion on (lab toggle or OS setting)? */
  const reduced = () => document.getElementById("app").dataset.motion === "reduced" || matchMedia("(prefers-reduced-motion: reduce)").matches;

  /** Top bar with the command field and the tab row below it. */
  function shell(ctx, content) {
    const { t, esc, ui } = ctx;
    const active = ctx.page === "results" || ctx.page === "chat" ? "assess" : ctx.page;
    const tabs = NAV.map(([id, key]) => `<a class="gt-tab${id === active ? " is-active" : ""}" href="#" data-go="${id === "assess" || id === "trends" ? id : "error"}" aria-current="${id === active ? "page" : "false"}">${esc(t(key))}</a>`).join("");
    return `
      <a class="sr-only" href="#main">${esc(t("nav.skip"))}</a>
      <div class="gt">
        <header class="gt-top">
          <a class="gt-brand" href="#" data-go="assess"><span data-mark></span><span>${esc(t("app.name"))}</span></a>
          <div class="gt-cmd">${ui.search({ placeholder: t("nav.search") })}</div>
          <div class="gt-top-end">${ui.button({ label: t("gate.new"), icon: "plus", variant: "secondary", attrs: { "data-go": "assess" } })}${ui.button({ label: t("nav.ask"), icon: "message-square-text", variant: "quiet", iconOnly: true, attrs: { "data-action": "chat" } })}</div>
        </header>
        <nav class="gt-tabs" aria-label="Main">${tabs}</nav>
        <main id="main" class="gt-main">${content}</main>
      </div>`;
  }

  /** Assess: the big command field, examples, submit, recent checks as stubs. */
  function assess(ctx) {
    const { t, ui, esc, num } = ctx;
    const ex = [["hr", 0], ["triage", 1], ["school", 2]].map(([k, i]) => ui.chip({ label: t(`assess.example.${k}`), icon: "corner-down-right", attrs: { "data-action": "example", "data-i": i } })).join("");
    const stubs = ctx.recent.map((r) => `<a class="gt-stub" href="#" data-go="results"><span class="ts-body-sm">${esc(r.headline)}</span><span class="gt-stub-id ts-code">${esc(r.id.slice(0, 8))}</span></a>`).join("");
    return `<div class="gt-assess">
      <section class="gt-entry">
        <h1 class="gt-h1">${esc(t("assess.title"))}</h1>
        ${ui.textarea({ id: "describe", label: t("assess.title"), hint: t("assess.hint"), placeholder: t("assess.placeholder"), rows: 5 })}
        <div class="gt-row"><span class="ts-caption">${esc(t("assess.examples"))}</span>${ex}</div>
        <div class="gt-row">${ui.button({ label: t("assess.submit"), icon: "scan-search", variant: "primary", size: "lg", attrs: { "data-action": "submit" } })}<span class="ts-caption">${esc(t("assess.basis", { incidents: num(ctx.data.snapshot.incidents), mitigations: num(ctx.data.snapshot.mitigations) }))}</span></div>
        <div data-working></div>
      </section>
      <aside class="gt-recent"><h2 class="gt-h2">${esc(t("nav.recent"))}</h2>${stubs}</aside>
    </div>`;
  }

  /** Working state shown while the check runs. */
  function working(ctx) {
    return `<div class="gt-working">${ctx.ui.note("info", ctx.t("assess.working.steps"))}${ctx.ui.skeleton("70%", "1.1em")}${ctx.ui.skeleton()}${ctx.ui.skeleton("90%")}</div>`;
  }

  /** Real QR code of the share link as an SVG drawn in currentColor. */
  function qr(url) {
    const q = window.qrcode(0, "M");
    q.addData(url);
    q.make();
    const n = q.getModuleCount();
    let rects = "";
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (q.isDark(r, c)) rects += `<rect x="${c}" y="${r}" width="1.02" height="1.02"/>`;
    return `<svg class="gt-qr" viewBox="-2 -2 ${n + 4} ${n + 4}" fill="currentColor" shape-rendering="crispEdges" role="img" aria-label="QR code">${rects}</svg>`;
  }

  /** Count of all listed fixes in an assessment. */
  const fixCount = (a) => Object.values(a.mitigations).reduce((s, l) => s + l.length, 0);

  /** The pass body: labeled fields, tear line, stub with check ID and QR code. */
  function passBody(ctx, a, risks) {
    const { t, ui, esc, num } = ctx;
    const top = risks[0];
    const f = (key, value, cls = "") => `<div class="gt-field ${cls}"><span class="gt-flabel">${esc(t(key))}</span><span class="gt-fvalue">${value}</span></div>`;
    return `${f("gate.system", `<span class="ts-body-sm">${esc(a.request.description)}</span>`, "gt-wide")}
      ${f("gate.topRisk", ui.domain(top.i), "gt-wide")}
      ${f("gate.level", ui.levelBadge(top.score))}
      ${f("results.score", `<span class="gt-fig">${ctx.pct(top.score)}</span>`)}
      ${f("gate.similar", `<span class="gt-fig">${num(a.similar_incidents.length)}</span>`)}
      ${f("gate.fixes", `<span class="gt-fig">${num(fixCount(a))}</span>`)}
      <div class="gt-tear" aria-hidden="true"></div>
      <div class="gt-stubrow">
        <div class="gt-stubfields">${f("results.id", `<span class="ts-code">${esc(a.assessment_id.slice(0, 8))}</span>`)}${f("gate.asOf", esc(ctx.date(ctx.data.snapshot.date)))}</div>
        <div class="gt-qrwrap" title="${esc(t("gate.scan"))}">${qr(`https://risk-radar.local/checks/${a.assessment_id}`)}</div>
      </div>`;
  }

  /** Board row cells for one ranked risk. */
  function rowCells(ctx, r, a, k) {
    const { t, ui, esc, pct } = ctx;
    const fix = a.mitigations[r.domain]?.[0]?.name;
    return `<td class="num gt-rank">${r.rank}</td>
      <td class="gt-c-risk">${ui.domain(r.i)}<span class="gt-tag">${esc(t("results.changed"))}</span></td>
      <td class="gt-c-score"><span class="gt-score" data-tip="${esc(t("results.score.tip", { model: pct(r.classifier_probability), share: pct(r.neighbour_share) }))}"><span class="tabular">${pct(r.score)}</span>${ui.meter(r.score, { domain: r.i, i: k, reveal: false })}</span></td>
      <td class="gt-c-level">${ui.levelBadge(r.score)}</td>
      <td class="gt-c-ev">${r.supporting_incident_ids.slice(0, 3).map(ui.cite).join("")}</td>
      <td class="gt-c-fix ts-body-sm">${fix ? esc(fix) : `<span class="ts-muted">${esc(t("gate.noFix"))}</span>`}</td>`;
  }

  /** Summary, similar incidents and fixes for one assessment. */
  function details(ctx, a) {
    const { t, ui, esc, pct } = ctx;
    const s = a.summary;
    const keyRisks = s.key_risks.map((k) => `<li><p class="ts-label">${ui.domain(ctx.domainIndex(k.risk_domain))}</p><p class="ts-body-sm">${esc(k.rationale)} ${k.cited_incident_ids.map(ui.cite).join("")}</p></li>`).join("");
    const similar = window.LabCore.similar(a).map((inc) => `<li><button type="button" class="gt-inc" data-incident="${inc.incident_id}"><span class="ts-code ts-muted">#${inc.incident_id}</span><span class="gt-inc-title">${esc(inc.title)}</span><span class="tabular" data-tip="${esc(t("results.match.tip"))}">${pct(inc.score)}</span></button></li>`).join("");
    const groups = window.LabCore.mitigations(a);
    const tabs = ui.tabs(groups.map((g) => ({ id: `m${g.i}`, label: t(`domain.${g.i}.short`), count: g.items.length })), `m${groups[0].i}`);
    const lists = groups.map((g, gi) => `<ul class="gt-fixes" data-panel="m${g.i}"${gi ? " hidden" : ""}>${g.items.slice(0, 5).map((m) => `<li><p class="ts-label">${esc(m.name)}</p><p class="gt-fix-meta"><span class="ts-caption">${ctx.icon("user-round")}${esc(m.actor)}</span><a class="ts-caption" href="${esc(m.source_url || "#")}" target="_blank" rel="noreferrer">${esc(m.source_reference.split(".")[0])}</a></p></li>`).join("")}</ul>`).join("");
    return `<section class="gt-panel gt-summary"><div class="gt-rowhead"><h2 class="gt-h2">${esc(t("results.summary"))}</h2><span class="level level-low" data-tip="${esc(t("results.mode.llm.tip"))}">${ctx.icon("bot")}${esc(t("results.mode.llm"))}</span></div><p class="gt-headline">${esc(s.headline)}</p><ul class="gt-keyrisks">${keyRisks}</ul></section>
      <section class="gt-panel gt-similar"><div class="gt-rowhead"><h2 class="gt-h2">${esc(t("results.similar"))}</h2><span class="ts-caption">${esc(t("results.match"))}</span></div><ul class="gt-inc-list">${similar}</ul></section>
      <section class="gt-panel gt-todo"><h2 class="gt-h2">${esc(t("results.todo"))}</h2>${tabs}${lists}<p class="ts-caption">${esc(t("results.attribution"))}</p></section>`;
  }

  /** Results: pass on the left, board on the right, details below. */
  function results(ctx) {
    alt = false;
    const { t, ui, esc, assessment: a } = ctx;
    const rows = ctx.risks.map((r, k) => `<tr data-dom="${r.i}" data-rank="${r.rank}">${rowCells(ctx, r, a, k)}</tr>`).join("");
    return `<div class="gt-results">
      <div class="gt-passcol">
        <section class="gt-pass" aria-label="${esc(t("results.title"))}"><h1 class="gt-pass-head">${esc(t("results.title"))}</h1><div class="gt-pass-body" data-pass>${passBody(ctx, a, ctx.risks)}</div></section>
        <div class="gt-actions">${ui.button({ label: t("results.export"), icon: "download", variant: "primary", attrs: { "data-toast": "exported" } })}${ui.button({ label: t("results.copy"), icon: "link", attrs: { "data-toast": "copied" } })}${ui.button({ label: t("results.ask"), icon: "message-square-text", attrs: { "data-action": "chat" } })}${ui.button({ label: t("results.edit"), icon: "pencil", variant: "quiet", attrs: { "data-go": "assess" } })}</div>
      </div>
      <section class="gt-boardwrap">
        <div class="gt-boardhead"><h2 class="gt-h2">${esc(t("gate.board"))}</h2><span class="ts-caption" data-boardnote aria-live="polite">${esc(t("gate.original"))}</span>${ui.button({ label: t("results.rerun"), icon: "refresh-cw", variant: "secondary", attrs: { "data-action": "rerun" } })}</div>
        <table class="table gt-board"><thead><tr><th class="num">${esc(t("gate.rank"))}</th><th>${esc(t("gate.risk"))}</th><th>${esc(t("results.score"))}</th><th class="gt-c-level">${esc(t("gate.level"))}</th><th class="gt-c-ev">${esc(t("gate.evidence"))}</th><th class="gt-c-fix">${esc(t("gate.topFix"))}</th></tr></thead><tbody>${rows}</tbody></table>
      </section>
      <div class="gt-details" data-details>${details(ctx, a)}</div>
      <p class="ts-caption gt-disclaimer">${ctx.icon("info")} ${esc(t("results.disclaimer"))}</p>
    </div>`;
  }

  /** Signature: swap the board to the other run and FLIP rows into their new places. */
  function rerank(ctx, app) {
    alt = !alt;
    const a = alt ? ctx.rerun : ctx.assessment;
    const risks = alt ? ctx.rerunRisks : ctx.risks;
    const tbody = app.querySelector(".gt-board tbody");
    const rows = [...tbody.rows];
    const first = new Map(rows.map((tr) => [tr, tr.getBoundingClientRect().top]));
    risks.forEach((r, k) => {
      const tr = rows.find((x) => Number(x.dataset.dom) === r.i);
      const moved = Number(tr.dataset.rank) !== r.rank;
      tr.innerHTML = rowCells(ctx, r, a, k);
      tr.dataset.rank = r.rank;
      tr.classList.remove("is-lit");
      if (moved) tr.classList.add("is-lit"), tr.addEventListener("mouseenter", unlit, { once: true }), tr.addEventListener("focusin", unlit, { once: true });
      tbody.appendChild(tr);
    });
    app.querySelector("[data-pass]").innerHTML = passBody(ctx, a, risks);
    app.querySelector("[data-details]").innerHTML = details(ctx, a);
    if (window.lucide) window.lucide.createIcons({ icons: window.lucide.icons, root: app.querySelector(".gt-results"), attrs: { "stroke-width": 1.75 } });
    app.querySelector("[data-boardnote]").textContent = ctx.t(alt ? "gate.edited" : "gate.original");
    if (reduced()) return;
    rows.forEach((tr) => {
      const dy = first.get(tr) - tr.getBoundingClientRect().top;
      if (!dy) return;
      tr.style.transition = "none";
      tr.style.transform = `translateY(${dy}px)`;
      requestAnimationFrame(() => requestAnimationFrame(() => {
        tr.style.transition = "transform var(--m-move) var(--e-move)";
        tr.style.transform = "";
      }));
    });
  }

  /** A lit row goes dark once the user has noticed it (hover or focus). */
  function unlit(e) {
    e.currentTarget.classList.remove("is-lit");
  }

  /** Trends: KPI strip, company board with meters, three charts, caveats. */
  function trends(ctx) {
    const { t, ui, esc, num } = ctx;
    const s = ctx.data.snapshot;
    const kpi = (key, v) => `<div class="gt-field"><span class="gt-flabel">${esc(t(key))}</span><span class="gt-fig gt-fig-lg">${num(v)}</span></div>`;
    const chart = (key, kind, note = "") => `<section class="gt-panel gt-chart"><h2 class="gt-h2">${esc(t(key))}</h2><div class="gt-canvas" data-chart="${kind}"></div>${note}</section>`;
    return `<div class="gt-trends">
      <section class="gt-pass gt-kpis">${kpi("trends.kpi.incidents", s.incidents)}${kpi("trends.kpi.reports", s.reports)}${kpi("trends.kpi.labeled", s.labeled)}${kpi("trends.kpi.mitigations", s.mitigations)}<div class="gt-field"><span class="gt-flabel">${esc(t("results.snapshot", { date: "" }).trim())}</span><span class="gt-fig gt-fig-lg">${esc(ctx.date(s.date))}</span></div></section>
      <div class="gt-tgrid">
        ${chart("trends.perYear", "perYear", ui.note("caution", t("trends.caveat.partial", { date: ctx.date(s.date) })))}
        <section class="gt-boardwrap gt-orgs"><div class="gt-boardhead"><h2 class="gt-h2">${esc(t("gate.orgs"))}</h2>${ui.segmented("role", [{ value: "developer", label: t("trends.role.developer") }, { value: "deployer", label: t("trends.role.deployer") }], "developer")}${ui.segmented("orgview", [{ value: "chart", label: t("gate.view.chart") }, { value: "table", label: t("gate.view.table") }], "chart")}</div><div class="gt-canvas gt-orgchart" data-chart="topOrgs"></div><div data-orgs hidden>${orgTable(ctx, "developer")}</div></section>
        ${chart("trends.byRisk", "byRisk")}
        ${chart("trends.coverage", "coverage", `<p class="ts-caption">${esc(t("trends.caveat.dates"))}</p>`)}
      </div>
    </div>`;
  }

  /** Board table of the top companies for one role. */
  function orgTable(ctx, role) {
    const { t, esc, num } = ctx;
    const rows = (role === "deployer" ? ctx.data.topDeployers : ctx.data.topDevelopers).rows.slice(0, 8);
    const max = rows[0].incidents;
    const body = rows.map((r, k) => `<tr><td class="num gt-rank">${k + 1}</td><td class="gt-org">${esc(r.display_name)}</td><td class="gt-c-score"><span class="gt-score"><span class="tabular">${num(r.incidents)}</span><span class="meter"><span class="meter-fill" style="width:${(r.incidents / max) * 100}%; --d: var(--c-accent)"></span></span></span></td></tr>`).join("");
    return `<table class="table gt-board"><thead><tr><th class="num">${esc(t("gate.rank"))}</th><th>${esc(t("gate.org"))}</th><th>${esc(t("gate.incidents"))}</th></tr></thead><tbody>${body}</tbody></table>`;
  }

  /** Error page: a pass card with the code in condensed figures. */
  function error(ctx) {
    const { t, ui, esc } = ctx;
    const key = ctx.code;
    const primary = key === "404" ? ui.button({ label: t("error.action.home"), icon: "scan-search", variant: "primary", attrs: { "data-go": "assess" } }) : ui.button({ label: t("error.action.retry"), icon: "refresh-cw", variant: "primary", attrs: { "data-toast": "network" } });
    return `<div class="gt-error"><section class="gt-pass gt-errpass">
      <div class="gt-errtop"><span class="gt-errmark" data-mark="${key}"></span><span class="gt-fig gt-errcode">${key === "offline" ? "" : esc(key)}</span></div>
      <div class="gt-errtext"><h1 class="gt-h1">${esc(t(`error.${key}.title`))}</h1><p class="ts-body ts-muted">${esc(t(`error.${key}.body`))}</p></div>
      <div class="gt-tear" aria-hidden="true"></div>
      <div class="err-actions gt-row">${primary}${ui.button({ label: t("error.action.back"), variant: "quiet", attrs: { "data-go": "assess" } })}</div>
    </section></div>`;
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
      el.innerHTML = window.LabMark.svg({ accent, ink, size: code ? 56 : 26, lit: code === "404" ? -1 : 1, broken: code === "500" || code === "503" || code === "offline" });
    });
    app.querySelectorAll("[data-chart]").forEach((el) => {
      const kind = el.dataset.chart;
      window.LabCharts.render(el, kind, kind === "perYear" ? { kind: "bar", legend: false, radius: 1 } : {});
    });
  }

  /** Tabs switch the mitigation list. */
  function onTab(id, ctx, app) {
    app.querySelectorAll("[data-panel]").forEach((p) => (p.hidden = p.dataset.panel !== id));
  }

  /** Role toggle swaps the company board. */
  function onSegment(name, value, ctx, app) {
    const chart = app.querySelector('[data-chart="topOrgs"]');
    const table = app.querySelector("[data-orgs]");
    if (name === "role") {
      table.innerHTML = orgTable(ctx, value);
      window.echarts.getInstanceByDom(chart)?.dispose();
      window.LabCharts.render(chart, "topOrgs", { role: value });
    } else if (name === "orgview") {
      chart.hidden = value !== "chart";
      table.hidden = value === "chart";
      if (!chart.hidden) window.echarts.getInstanceByDom(chart)?.resize();
    }
    app.querySelectorAll(`[data-seg="${name}"]`).forEach((b) => b.setAttribute("aria-checked", String(b.dataset.value === value)));
  }

  /** Examples fill the description; Check again reranks the board. */
  function onAction(action, el, ctx, app) {
    if (action === "example") {
      const ta = app.querySelector("#describe");
      ta.value = ctx.data.assessments[Number(el.dataset.i)].request.description;
      ta.dispatchEvent(new Event("input"));
      ta.focus();
    } else if (action === "rerun") rerank(ctx, app);
  }

  window.LAB.registerDirection({
    id: "gate",
    name: "Gate",
    palette: "sheet",
    info: {
      kind: "Challenger (competitive)",
      thesis: "Your check is a pass you can carry and share; the risks are a live board that reorders when your description changes.",
      world: "A boarding pass paired with a live departures board.",
      layout: "Command bar with one large field, tabs below; Results pairs the pass (left) with the ranked board (right).",
      density: "High: 36px rows, 2px and 4px corners, borders and inverse header rows instead of shadows.",
      type: "Barlow for UI, Barlow Condensed for board headings and figures, JetBrains Mono for check IDs.",
      signature: "Check again reranks board rows in place with a FLIP move; changed rows stay lit until hovered or focused.",
      kept: ["Columns never move; only their values change (from the split-flap board)"],
      risk: "The travel metaphor can confuse if labels drift into airline words; the dense board is heavy for phone users.",
      source: "vernacular-ephemera-boarding-pass-and-gate-board",
    },
    shell, pages: { assess, results, trends, error }, working, mount, onTab, onSegment, onAction,
  });
})();
