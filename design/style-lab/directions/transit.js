// Style C, Transit: a midnight rail map. The seven MIT risk domains are seven lines; the chosen line burns brightest.
// Signature: the Results route diagram (lines run from "Your system" through the incidents behind each risk) and
// "burn the chosen line" focus plus context across Results and Trends.
(function () {
  "use strict";

  Object.assign(window.STRINGS["en-US"], {
    "transit.origin": "Your system",
    "transit.network": "All risk types",
    "transit.line": "Line {n}",
    "transit.stations": "{count} incidents on this line",
    "transit.noRationale": "The summary does not discuss this risk type. Open the incidents on its line to see why it ranks here.",
    "transit.fixes": "Fixes for this risk",
    "transit.route": "Route from your system to the incidents",
    "transit.pick": "Pick a line to see why it ranks here.",
    "transit.legend": "Show or hide a line",
  });

  const NAV = [
    { id: "assess", icon: "scan-search", key: "nav.assess" },
    { id: "trends", icon: "chart-column", key: "nav.trends" },
    { id: "companies", icon: "building-2", key: "nav.companies" },
    { id: "library", icon: "library", key: "nav.library" },
    { id: "model", icon: "cpu", key: "nav.model" },
  ];

  // Route geometry (px). Rows are fixed height so the SVG and the HTML rows line up.
  const G = { lanes: [26, 50, 74], mid: 50, originH: 76, headH: 52, stopH: 36, endH: 18, text: 104 };
  let customCharts = [];

  /** Page title for the top bar. */
  function title(ctx) {
    const page = ctx.page === "chat" ? "results" : ctx.page;
    return { assess: ctx.t("nav.assess"), results: ctx.t("results.title"), trends: ctx.t("trends.title"), error: ctx.code, system: "System" }[page];
  }

  /** Icon rail on the left, slim top bar, content slot. */
  function shell(ctx, content) {
    const { t, icon, esc, ui } = ctx;
    const active = ctx.page === "results" || ctx.page === "chat" ? "assess" : ctx.page;
    const nav = NAV.map((n) => `<a class="tr-rail-item${n.id === active ? " is-active" : ""}" href="#" data-go="${n.id === "assess" || n.id === "trends" ? n.id : "error"}" data-tip="${esc(t(n.key))}" aria-label="${esc(t(n.key))}" aria-current="${n.id === active ? "page" : "false"}">${icon(n.icon)}</a>`).join("");
    return `
      <a class="sr-only" href="#main">${esc(t("nav.skip"))}</a>
      <div class="tr">
        <nav class="tr-rail" aria-label="Main">
          <a class="tr-rail-mark" href="#" data-go="assess" aria-label="${esc(t("app.name"))}" data-tip="${esc(t("app.name"))}"><span data-mark></span></a>
          <div class="tr-rail-nav">${nav}</div>
          <button type="button" class="tr-rail-item tr-rail-ask" data-action="chat" data-tip="${esc(t("nav.ask"))}" aria-label="${esc(t("nav.ask"))}">${icon("message-square-text")}</button>
        </nav>
        <div class="tr-main">
          <header class="tr-top"><p class="ts-subheading tr-top-title">${esc(title(ctx))}</p><div class="tr-top-search">${ui.search({ placeholder: t("nav.search") })}</div>${ui.button({ label: t("nav.ask"), icon: "message-square-text", variant: "secondary", attrs: { "data-action": "chat" } })}</header>
          <main id="main" class="tr-content">${content}</main>
        </div>
      </div>`;
  }

  /** Assess: the description box with examples, recent checks as small route rows. */
  function assess(ctx) {
    const { t, ui, esc, num } = ctx;
    const ex = [["hr", 0], ["triage", 1], ["school", 2]].map(([k, i]) => ui.chip({ label: t(`assess.example.${k}`), icon: "corner-down-right", attrs: { "data-action": "example", "data-i": i } })).join("");
    const recent = ctx.data.assessments.map((a) => {
      const marks = a.ranked_risks.slice(0, 3).map((r) => ui.domainMark(ctx.domainIndex(r.domain), { size: "sm" })).join('<span class="tr-hop"></span>');
      return `<a class="tr-check" href="#" data-go="results"><span class="tr-check-route">${marks}</span><span class="ts-body-sm tr-clamp">${esc(a.summary.headline)}</span><span class="ts-caption domain-name">${esc(a.request.description)}</span></a>`;
    }).join("");
    return `<div class="tr-assess">
      <section class="panel tr-assess-main">
        <h1 class="ts-title">${esc(t("assess.title"))}</h1>
        ${ui.textarea({ id: "describe", label: t("assess.title"), hint: t("assess.hint"), placeholder: t("assess.placeholder"), rows: 6 })}
        <div class="tr-row-wrap"><span class="ts-caption">${esc(t("assess.examples"))}</span>${ex}</div>
        <div class="tr-row-wrap tr-submit">${ui.button({ label: t("assess.submit"), icon: "scan-search", variant: "primary", size: "lg", attrs: { "data-action": "submit" } })}<span class="ts-caption">${esc(t("assess.basis", { incidents: num(ctx.data.snapshot.incidents), mitigations: num(ctx.data.snapshot.mitigations) }))}</span></div>
        <div data-working></div>
      </section>
      <aside class="panel tr-assess-side"><h2 class="ts-subheading">${esc(t("nav.recent"))}</h2>${recent}</aside>
    </div>`;
  }

  /** Working state shown while the check runs. */
  function working(ctx) {
    return `<div class="tr-working">${ctx.ui.note("info", ctx.t("assess.working.steps"))}${ctx.ui.skeleton("70%", "1.1em")}${ctx.ui.skeleton()}${ctx.ui.skeleton("90%")}</div>`;
  }

  /** Incident title and year for a station label. */
  function station(ctx, id) {
    const inc = ctx.data.incidents[id] || {};
    const sim = ctx.similar.find((s) => s.incident_id === id);
    const title = inc.title || sim?.title || `#${id}`;
    const year = (inc.date || sim?.incident_date || "").slice(0, 4);
    return { id, title, year };
  }

  /** Lay out route rows (origin, then per line: head, stations, terminus) with their y centers. */
  function routeLayout(ctx) {
    const top = ctx.risks.slice(0, 3);
    const rows = [];
    let y = G.originH;
    const ends = [];
    top.forEach((r, k) => {
      rows.push({ type: "head", r, k, y: y + G.headH / 2, h: G.headH });
      y += G.headH;
      r.supporting_incident_ids.forEach((id) => {
        rows.push({ type: "stop", r, k, s: station(ctx, id), y: y + G.stopH / 2, h: G.stopH });
        y += G.stopH;
      });
      ends[k] = y - G.stopH / 2;
      y += G.endH;
    });
    return { top, rows, ends, height: y };
  }

  /** The route diagram SVG: lines branch from the origin at 45 degrees, then run straight down. */
  function routeSvg(ctx, L) {
    const oy = 24;
    const paths = L.top.map((r, k) => {
      const x = G.lanes[k];
      const dx = Math.abs(x - G.mid);
      const bendTop = oy + 18;
      const d = `M ${G.mid} ${oy} V ${bendTop} L ${x} ${bendTop + dx} V ${L.ends[k]}`;
      const len = Math.round(18 + dx * Math.SQRT2 + (L.ends[k] - bendTop - dx));
      return `<path class="tr-line mo-draw" data-dom="${r.i}" d="${d}" style="--len:${len}; --i:${k * 3}; stroke: var(--c-series-${r.i})"/>`
        + `<line class="tr-term" data-dom="${r.i}" x1="${x - 8}" x2="${x + 8}" y1="${L.ends[k]}" y2="${L.ends[k]}" style="stroke: var(--c-series-${r.i})"/>`;
    }).join("");
    const ticks = L.rows.filter((row) => row.type === "stop").map((row) => {
      const x = G.lanes[row.k];
      return `<line class="tr-tick" data-dom="${row.r.i}" x1="${x}" x2="${G.text - 14}" y1="${row.y}" y2="${row.y}" style="stroke: var(--c-series-${row.r.i})"/><circle class="tr-stop" data-dom="${row.r.i}" cx="${x}" cy="${row.y}" r="5" style="stroke: var(--c-series-${row.r.i})"/>`;
    }).join("");
    return `<svg class="tr-svg" width="${G.text}" height="${L.height}" viewBox="0 0 ${G.text} ${L.height}" aria-hidden="true">${paths}${ticks}<circle class="tr-origin" cx="${G.mid}" cy="${oy}" r="11"/><circle class="tr-origin-core" cx="${G.mid}" cy="${oy}" r="4"/></svg>`;
  }

  /** HTML rows that sit beside the SVG: line bullets (selectable) and incident stations (open the dialog). */
  function routeRows(ctx, L) {
    const { t, ui, esc, pct } = ctx;
    return L.rows.map((row) => {
      const top = row.y - row.h / 2;
      if (row.type === "head") {
        const r = row.r;
        return `<button type="button" class="tr-bullet" data-dom="${r.i}" data-action="line" data-line="${r.i}" aria-pressed="${row.k === 0}" style="top:${top}px; height:${row.h}px; padding-left:${G.lanes[row.k] - 16}px; --d: var(--c-series-${r.i})">
          <span class="tr-bullet-pill">${ui.domainMark(r.i, { size: "lg" })}<span class="tabular">${pct(r.score)}</span></span>
          <span class="tr-bullet-name">${esc(t(`domain.${r.i}.short`))}</span>${ui.levelBadge(r.score)}</button>`;
      }
      return `<button type="button" class="tr-station" data-dom="${row.r.i}" data-incident="${row.s.id}" style="top:${top}px; height:${row.h}px"><span class="tr-station-title">${esc(row.s.title)}</span><span class="ts-caption tabular">${esc(row.s.year)}</span></button>`;
    }).join("");
  }

  /** Detail panel for the selected line: name, level, score, rationale with cites, fixes. */
  function detail(ctx, i) {
    const { t, ui, esc, pct, icon } = ctx;
    const r = ctx.risks.find((x) => x.i === i);
    const kr = ctx.assessment.summary.key_risks.find((k) => ctx.domainIndex(k.risk_domain) === i);
    const group = ctx.mitigations.find((g) => g.i === i);
    const fixes = group ? group.items.slice(0, 4).map((m) => `<li><p class="ts-label">${esc(m.name)}</p><p class="tr-fix-meta"><span class="ts-caption">${icon("user-round")}${esc(m.actor)}</span><a class="ts-caption" href="${esc(m.source_url || "#")}" target="_blank" rel="noreferrer">${icon("external-link")}${esc(m.source_reference.split(".")[0])}</a></p></li>`).join("") : "";
    return `<div class="tr-detail-head">${ui.domainMark(i, { size: "lg" })}<h2 class="ts-heading">${esc(t(`domain.${i}.full`))}</h2></div>
      <div class="tr-detail-meta">${ui.levelBadge(r.score)}<span class="tr-score" data-tip="${esc(t("results.score.tip", { model: pct(r.classifier_probability), share: pct(r.neighbour_share) }))}"><span class="ts-caption">${esc(t("results.score"))}</span><span class="ts-data tabular">${pct(r.score)}</span></span><span class="ts-caption">${esc(t("transit.stations", { count: r.supporting_incident_ids.length }))}</span></div>
      <p class="ts-body tr-rationale">${kr ? `${esc(kr.rationale)} ${kr.cited_incident_ids.map(ui.cite).join("")}` : esc(t("transit.noRationale"))}</p>
      ${fixes ? `<h3 class="ts-subheading">${esc(t("transit.fixes"))}</h3><ul class="tr-fixes">${fixes}</ul>` : ""}`;
  }

  /** Results: header with actions, route diagram plus selected-line detail, then the full network and incidents. */
  function results(ctx) {
    const { t, ui, esc, pct, assessment: a } = ctx;
    const L = routeLayout(ctx);
    const desc = a.request.description;
    const network = ctx.risks.map((r, k) => `<li><button type="button" class="tr-net" data-dom="${r.i}" data-action="line" data-line="${r.i}" data-tip="${esc(t(`domain.${r.i}.full`))}. ${esc(t(`domain.${r.i}.hint`))}"><span class="ts-caption tabular tr-rank">${r.rank}</span>${ui.domainMark(r.i)}<span class="tr-net-name">${esc(t(`domain.${r.i}.short`))}</span>${ui.meter(r.score, { domain: r.i, i: k })}<span class="tabular tr-net-score" data-tip="${esc(t("results.score.tip", { model: pct(r.classifier_probability), share: pct(r.neighbour_share) }))}">${pct(r.score)}</span></button></li>`).join("");
    const similar = ctx.similar.map((inc) => `<li><button type="button" class="tr-inc" data-dom="${inc.i}" data-incident="${inc.incident_id}">${ui.domainMark(inc.i, { size: "sm" })}<span class="tr-inc-title">${esc(inc.title)}</span><span class="ts-caption tabular" data-tip="${esc(t("results.match.tip"))}">${pct(inc.score)}%</span></button></li>`).join("");
    return `<div class="tr-results" data-burnable>
      <header class="panel tr-res-head">
        <div class="tr-res-desc"><p class="ts-body tr-clamp" title="${esc(desc)}">${esc(desc)}</p><p class="tr-headline"><span class="level level-low" data-tip="${esc(t("results.mode.llm.tip"))}">${ctx.icon("bot")}${esc(t("results.mode.llm"))}</span><span class="ts-body-sm">${esc(a.summary.headline)}</span></p></div>
        <div class="tr-res-actions">${ui.button({ label: t("results.edit"), icon: "pencil", variant: "quiet", attrs: { "data-go": "assess" } })}${ui.button({ label: t("results.ask"), icon: "message-square-text", variant: "quiet", attrs: { "data-action": "chat" } })}${ui.button({ label: t("results.copy"), icon: "link", attrs: { "data-toast": "copied" } })}${ui.button({ label: t("results.export"), icon: "download", variant: "primary", attrs: { "data-toast": "exported" } })}</div>
      </header>
      <section class="panel tr-route" aria-label="${esc(t("transit.route"))}">
        <h2 class="ts-heading">${esc(t("results.top"))}</h2>
        <div class="tr-map" style="height:${L.height}px">
          ${routeSvg(ctx, L)}
          <div class="tr-origin-label" style="height:${G.originH - 16}px"><span class="ts-label">${esc(t("transit.origin"))}</span><span class="ts-caption tr-clamp">${esc(desc)}</span></div>
          ${routeRows(ctx, L)}
        </div>
      </section>
      <section class="panel tr-detail" data-detail aria-live="polite">${detail(ctx, L.top[0].i)}</section>
      <section class="panel tr-network"><h2 class="ts-heading">${esc(t("transit.network"))}</h2><ol class="tr-net-list">${network}</ol></section>
      <section class="panel tr-similar"><div class="tr-row"><h2 class="ts-heading">${esc(t("results.similar"))}</h2><span class="ts-caption">${esc(t("results.match"))}</span></div><ul class="tr-inc-list">${similar}</ul></section>
      <footer class="tr-foot"><p class="ts-caption">${esc(t("results.attribution"))}</p><p class="ts-caption tr-disclaimer">${ctx.icon("info")}<span>${esc(t("results.disclaimer"))}</span></p></footer>
    </div>`;
  }

  /** Trends: KPI row, a route-bullet legend, four charts with caveats. */
  function trends(ctx) {
    const { t, ui, esc, num } = ctx;
    const s = ctx.data.snapshot;
    const kpi = (key, value) => `<div class="panel tr-kpi"><p class="ts-caption">${esc(t(key))}</p><p class="ts-figure tabular">${num(value)}</p></div>`;
    const legend = [1, 2, 3, 4, 5, 6, 7].map((i) => `<button type="button" class="tr-legend-item mo-press" data-dom="${i}" data-action="legend" data-line="${i}" aria-pressed="true" data-tip="${esc(t("transit.legend"))}">${ui.domainMark(i)}<span>${esc(t(`domain.${i}.short`))}</span></button>`).join("");
    const card = (key, chart, extra = "", note = "", wide = false) => `<section class="panel tr-chart${wide ? " tr-chart-wide" : ""}"><div class="tr-row"><h2 class="ts-heading">${esc(t(key))}</h2>${extra}</div><div class="tr-canvas" data-chart="${chart}"></div>${note}</section>`;
    return `<div class="tr-trends" data-burnable>
      <div class="tr-kpis">${kpi("trends.kpi.incidents", s.incidents)}${kpi("trends.kpi.reports", s.reports)}${kpi("trends.kpi.labeled", s.labeled)}${kpi("trends.kpi.mitigations", s.mitigations)}</div>
      <div class="tr-grid">
        ${card("trends.perYear", "perYear", ui.button({ label: t("trends.filter.reset"), variant: "quiet", size: "sm", attrs: { "data-action": "legend-reset" } }), `<div class="tr-legend" role="group" aria-label="${esc(t("trends.filter.risks"))}">${legend}</div>${ui.note("caution", t("trends.caveat.partial", { date: ctx.date(s.date) }))}<p class="ts-caption">${esc(t("trends.caveat.dates"))}</p>`, true)}
        ${card("trends.byRisk", "byRisk")}
        ${card("trends.topDevelopers", "topOrgs", ui.segmented("role", [{ value: "developer", label: t("trends.role.developer") }, { value: "deployer", label: t("trends.role.deployer") }], "developer"))}
        ${card("trends.coverage", "coverage", "", `<p class="ts-caption">${esc(t("trends.caveat.dates"))}</p>`, true)}
      </div>
    </div>`;
  }

  /** Error page: the mark above a line that stops short, the code, one line of text, actions. */
  function error(ctx) {
    const { t, ui, esc } = ctx;
    const key = ctx.code;
    const primary = key === "404" ? ui.button({ label: t("error.action.home"), icon: "scan-search", variant: "primary", attrs: { "data-go": "assess" } }) : ui.button({ label: t("error.action.retry"), icon: "refresh-cw", variant: "primary", attrs: { "data-toast": "network" } });
    const track = `<svg class="tr-err-track" width="280" height="40" viewBox="0 0 280 40" aria-hidden="true"><path class="tr-err-line" d="M 10 30 H 110 L 130 10 H 160"/><path class="tr-err-gap" d="M 182 10 H 270"/><circle class="tr-err-stop" cx="10" cy="30" r="7"/><line class="tr-err-term" x1="160" x2="160" y1="2" y2="18"/><circle class="tr-err-stop tr-err-dead" cx="270" cy="10" r="7"/></svg>`;
    return `<div class="tr-error"><span data-mark="${key}"></span>${track}<p class="err-code tabular">${key === "offline" ? "" : esc(key)}</p><h1 class="ts-title">${esc(t(`error.${key}.title`))}</h1><p class="ts-body ts-muted">${esc(t(`error.${key}.body`))}</p><div class="err-actions">${primary}${ui.button({ label: t("error.action.back"), variant: "quiet", attrs: { "data-go": "assess" } })}</div></div>`;
  }

  /** Burn one domain (or clear with 0): CSS dims the rest; Trends charts follow. */
  function burn(root, i, ctx) {
    if (!root) return;
    if (i) root.dataset.burn = i; else delete root.dataset.burn;
    if (root.classList.contains("tr-trends")) window.LabCharts.focusDomain(i ? ctx.t(`domain.${i}.short`) : null);
  }

  /** Select a line on Results: mark its bullet and swap the detail panel. */
  function selectLine(app, ctx, i) {
    const panel = app.querySelector("[data-detail]");
    if (!panel || panel.dataset.line === String(i) || !ctx.risks.some((r) => r.i === i)) return;
    panel.dataset.line = i;
    panel.innerHTML = detail(ctx, i);
    window.lucide?.createIcons({ icons: window.lucide.icons, root: panel, attrs: { "stroke-width": 1.75 } });
    app.querySelectorAll(".tr-bullet").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.line) === i)));
  }

  /** Draw marks and charts, wire the burn (hover and focus) after render. */
  function mount(ctx, app) {
    customCharts.forEach((c) => c.dispose());
    customCharts = [];
    const cs = getComputedStyle(app);
    const accent = cs.getPropertyValue("--c-accent").trim();
    const ink = cs.getPropertyValue("--c-accent-ink").trim();
    app.querySelectorAll("[data-mark]").forEach((el) => {
      const code = el.dataset.mark;
      el.innerHTML = window.LabMark.svg({ accent, ink, size: code ? 88 : 32, lit: code === "404" ? -1 : 1, broken: code === "500" || code === "503" || code === "offline" });
    });
    app.querySelectorAll("[data-chart]").forEach((el) => {
      const kind = el.dataset.chart;
      const opts = kind === "perYear" ? { kind: "stations", legend: true, predicted: true, patch: () => ({ legend: { show: false } }) } : {};
      window.LabCharts.render(el, kind, opts);
    });
    const root = app.querySelector("[data-burnable]");
    if (root) {
      const enter = (e) => {
        const el = e.target.closest?.("[data-dom]");
        if (!el || !root.contains(el)) return;
        burn(root, Number(el.dataset.dom), ctx);
        if (el.classList.contains("tr-bullet")) selectLine(app, ctx, Number(el.dataset.dom));
      };
      const leave = (e) => {
        if (e.relatedTarget?.closest?.("[data-dom]") && root.contains(e.relatedTarget)) return;
        burn(root, 0, ctx);
      };
      root.addEventListener("pointerover", enter);
      root.addEventListener("focusin", enter);
      root.addEventListener("pointerout", leave);
      root.addEventListener("focusout", leave);
      const pv = root.querySelector('[data-chart="perYear"]');
      const chart = pv && window.echarts.getInstanceByDom(pv);
      if (chart) {
        chart.on("mouseover", (p) => { const i = [1, 2, 3, 4, 5, 6, 7].find((d) => ctx.t(`domain.${d}.short`) === p.seriesName); if (i) root.dataset.burn = i; });
        chart.on("mouseout", () => delete root.dataset.burn);
      }
    }
  }

  /** Role toggle re-renders the organizations chart. */
  function onSegment(name, value, ctx, app) {
    if (name !== "role") return;
    const el = app.querySelector('[data-chart="topOrgs"]');
    window.echarts.getInstanceByDom(el)?.dispose();
    window.LabCharts.render(el, "topOrgs", { role: value });
    el.closest(".tr-chart").querySelector(".ts-heading").textContent = ctx.t(value === "deployer" ? "trends.topDeployers" : "trends.topDevelopers");
  }

  /** Example chips, line selection and the Trends legend. */
  function onAction(action, el, ctx, app) {
    if (action === "example") {
      const ta = app.querySelector("#describe");
      ta.value = ctx.data.assessments[Number(el.dataset.i)].request.description;
      ta.dispatchEvent(new Event("input"));
      ta.focus();
    } else if (action === "line") {
      selectLine(app, ctx, Number(el.dataset.line));
    } else if (action === "legend" || action === "legend-reset") {
      const chart = window.echarts.getInstanceByDom(app.querySelector('[data-chart="perYear"]'));
      const items = action === "legend" ? [el] : [...app.querySelectorAll(".tr-legend-item")];
      items.forEach((b) => {
        const on = action === "legend-reset" ? true : b.getAttribute("aria-pressed") !== "true";
        b.setAttribute("aria-pressed", String(on));
        chart?.dispatchAction({ type: on ? "legendSelect" : "legendUnSelect", name: ctx.t(`domain.${b.dataset.line}.short`) });
      });
    }
  }

  window.LAB.registerDirection({
    id: "transit",
    name: "Transit",
    palette: "enamel",
    info: {
      kind: "Challenger (competitive)",
      thesis: "Each risk type is a line you can follow from your system to the incidents behind it.",
      world: "A metropolitan rail map as a midnight-blue enamel mural: colored lines bending at 45 and 90 degrees, round route bullets, station ticks, interchange circles.",
      layout: "64px icon rail and a slim top bar. Results: route diagram on the left, the selected line's detail on the right, the full network below.",
      density: "Medium: 10px panel radius, pill bullets, 36px station rows.",
      type: "Fira Sans, from the transit-signage lineage; Fira Code for IDs only.",
      signature: "The route diagram on Results, and the chosen line burns: hover or focus any risk type and it brightens everywhere while the rest dims.",
      kept: ["Focus plus context: the chosen line burns, the rest dims"],
      risk: "The dark default and metro metaphor can feel playful to compliance reviewers; seven line colors need the numbers to stay readable for colorblind users.",
      source: "wayfinding-cartography-signage-midnight-transit-diagram",
    },
    shell, pages: { assess, results, trends, error }, working, mount, onSegment, onAction,
  });
})();
