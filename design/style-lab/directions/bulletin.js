// Style B, Bulletin: results read like a short public-health surveillance report with a three-question Summary box.
(function () {
  "use strict";

  Object.assign(window.STRINGS["en-US"], {
    "bulletin.q.before": "What happened before?",
    "bulletin.q.mean": "What does this mean for you?",
    "bulletin.q.do": "What should you do?",
    "bulletin.a.before": "{count} similar incidents were found. The closest are",
    "bulletin.a.mean": "Your system shares the most risk with these types.",
    "bulletin.a.do": "Start with these fixes.",
    "bulletin.fig1": "Figure 1. Risk score by type",
    "bulletin.tab1": "Table 1. Most similar incidents",
    "bulletin.keyRisks": "Key risks",
    "bulletin.notes": "Notes",
    "bulletin.contents": "On this page",
    "bulletin.note.model": "Risk labels on most incidents come from people. Some come from a model and can be wrong.",
    "bulletin.note.open": "Read note {n}",
    "bulletin.col.incident": "Incident",
    "bulletin.col.title": "Title",
    "bulletin.col.year": "Year",
    "bulletin.col.type": "Risk type",
    "bulletin.col.level": "Level",
    "bulletin.tf1": "Figure 1. Incidents per year",
    "bulletin.tf2": "Figure 2. Incidents by risk type",
    "bulletin.tf3dev": "Figure 3. Top developers",
    "bulletin.tf3dep": "Figure 3. Top deployers",
    "bulletin.tf4": "Figure 4. How many incidents have a risk label",
    "bulletin.kpiTable": "Table 1. Data at a glance",
    "bulletin.col.measure": "Measure",
    "bulletin.col.count": "Count",
    "bulletin.errorReport": "Error {code}",
  });

  const NAV = [
    { id: "assess", icon: "scan-search", key: "nav.assess" },
    { id: "trends", icon: "chart-column", key: "nav.trends" },
    { id: "companies", icon: "building-2", key: "nav.companies" },
    { id: "library", icon: "library", key: "nav.library" },
    { id: "model", icon: "cpu", key: "nav.model" },
  ];

  let observer = null;

  /** Superscript footnote marker: hover shows the note, click jumps to it. */
  function fn(ctx, n, text) {
    return `<sup class="bt-fn"><button type="button" class="bt-fnbtn" data-action="note" data-n="${n}" data-tip="${ctx.esc(text)}" aria-label="${ctx.esc(ctx.t("bulletin.note.open", { n }))}">${n}</button></sup>`;
  }

  /** Sidebar, masthead band and the content slot. */
  function shell(ctx, content) {
    const { t, icon, esc, ui, assessment: a } = ctx;
    const active = ctx.page === "results" || ctx.page === "chat" ? "assess" : ctx.page;
    const nav = NAV.map((n) => `<a class="bt-nav-item${n.id === active ? " is-active" : ""}" href="#" ${n.id === "assess" || n.id === "trends" ? `data-go="${n.id}"` : 'data-go="error"'} aria-current="${n.id === active ? "page" : "false"}">${icon(n.icon)}<span>${esc(t(n.key))}</span></a>`).join("");
    const recent = ctx.recent.map((r) => `<a class="bt-recent" href="#" data-go="results" title="${esc(r.text)}">${esc(r.text)}</a>`).join("");
    const snap = t("results.snapshot", { date: ctx.date(ctx.data.snapshot.date) });
    const isResults = ctx.page === "results" || ctx.page === "chat";
    const label = isResults ? t("results.title") : ctx.page === "assess" ? t("nav.assess") : ctx.page === "trends" ? t("trends.title") : ctx.page === "error" ? t("bulletin.errorReport", { code: ctx.code }) : t("app.tagline");
    return `
      <a class="sr-only" href="#main">${esc(t("nav.skip"))}</a>
      <div class="bt">
        <aside class="bt-side">
          <a class="bt-brand" href="#" data-go="assess"><span data-mark></span><span>${esc(t("app.name"))}</span></a>
          <nav class="bt-nav" aria-label="Main">${nav}</nav>
          <div class="bt-recents"><p class="ts-caption">${esc(t("nav.recent"))}</p>${recent}</div>
          <div class="bt-side-foot">${ui.button({ label: t("nav.ask"), icon: "message-square-text", variant: "secondary", attrs: { "data-action": "chat" } })}<p class="ts-caption">${esc(snap)}</p></div>
        </aside>
        <div class="bt-main">
          <header class="bt-mast"><span class="bt-mast-name">${esc(t("app.name"))}</span><span>${esc(label)}</span>${isResults ? `<span class="bt-mast-id ts-code">${esc(a.assessment_id.slice(0, 8))}</span>` : ""}<span class="bt-mast-date">${esc(snap)}</span><span class="bt-mast-ask">${ui.button({ label: t("nav.ask"), icon: "message-square-text", variant: "quiet", iconOnly: true, attrs: { "data-action": "chat" } })}</span></header>
          <main id="main" class="bt-content">${content}</main>
        </div>
      </div>`;
  }

  /** Assess: a clean form in the reading column, recent checks listed below. */
  function assess(ctx) {
    const { t, ui, esc, num } = ctx;
    const ex = [["hr", 0], ["triage", 1], ["school", 2]].map(([k, i]) => ui.chip({ label: t(`assess.example.${k}`), icon: "corner-down-right", attrs: { "data-action": "example", "data-i": i } })).join("");
    const recent = ctx.recent.map((r) => `<li><a class="bt-check" href="#" data-go="results"><span class="bt-check-head">${esc(r.headline)}</span><span class="ts-caption bt-clamp">${esc(r.text)}</span></a><span class="ts-caption tabular">${esc(ctx.date(r.created.slice(0, 10)))}</span></li>`).join("");
    return `<div class="bt-col">
      <h1 class="ts-display bt-title">${esc(t("assess.title"))}</h1>
      <p class="ts-body ts-muted">${esc(t("app.tagline"))}</p>
      <section class="bt-form">
        ${ui.textarea({ id: "describe", label: t("assess.title"), hint: t("assess.hint"), placeholder: t("assess.placeholder"), rows: 7 })}
        <div class="bt-row"><span class="ts-caption">${esc(t("assess.examples"))}</span>${ex}</div>
        <div class="bt-row bt-submit">${ui.button({ label: t("assess.submit"), icon: "scan-search", variant: "primary", size: "lg", attrs: { "data-action": "submit" } })}<span class="ts-caption">${esc(t("assess.basis", { incidents: num(ctx.data.snapshot.incidents), mitigations: num(ctx.data.snapshot.mitigations) }))}</span></div>
        <div data-working></div>
      </section>
      <section><h2 class="ts-heading bt-h2">${esc(t("nav.recent"))}</h2><ol class="bt-checks">${recent}</ol></section>
    </div>`;
  }

  /** Working state while the check runs. */
  function working(ctx) {
    return `<div class="bt-working">${ctx.ui.note("info", ctx.t("assess.working.steps"))}${ctx.ui.skeleton("70%", "1.1em")}${ctx.ui.skeleton()}${ctx.ui.skeleton("90%")}</div>`;
  }

  /** The signature Summary box: three plain questions with short answers. */
  function summaryBox(ctx) {
    const { t, ui, esc } = ctx;
    const top = ctx.risks.slice(0, 3);
    const fixes = ctx.mitigations.slice(0, 3).map((g) => g.items[0]).filter(Boolean);
    const closest = ctx.similar.slice(0, 2).map((s) => ui.cite(s.incident_id)).join("");
    const q = (key, body) => `<div class="bt-q"><dt class="ts-subheading">${esc(t(key))}</dt><dd>${body}</dd></div>`;
    return `<section id="bt-summary" class="bt-sumbox mo-rise-in" data-sec aria-labelledby="bt-sum-h">
      <h2 id="bt-sum-h" class="bt-sumhead ts-heading">${esc(t("results.summary"))}</h2>
      <dl class="bt-qs">
        ${q("bulletin.q.before", `<p class="ts-body">${esc(t("bulletin.a.before", { count: ctx.similar.length }))} ${closest}</p>`)}
        ${q("bulletin.q.mean", `<p class="ts-body-sm ts-muted">${esc(t("bulletin.a.mean"))}</p><ul class="bt-inline">${top.map((r) => `<li>${ui.domain(r.i)}${ui.levelBadge(r.score)}</li>`).join("")}</ul>`)}
        ${q("bulletin.q.do", `<p class="ts-body-sm ts-muted">${esc(t("bulletin.a.do"))}</p><ol class="bt-fixlist">${fixes.map((m) => `<li class="ts-body">${esc(m.name)}</li>`).join("")}</ol>`)}
      </dl>
    </section>`;
  }

  /** Results: one reading column as a short report, sticky table of contents on the right. */
  function results(ctx) {
    const { t, ui, esc, pct, icon, assessment: a } = ctx;
    const s = a.summary;
    const notes = [t("results.disclaimer"), t("results.attribution"), t("bulletin.note.model")];
    const mode = a.mode === "template" ? "template" : "llm";
    const bars = ctx.risks.map((r, k) => `<li class="bt-bar"><span class="bt-bar-name">${ui.domain(r.i)}</span><span class="bt-bar-meter" data-tip="${esc(t("results.score.tip", { model: pct(r.classifier_probability), share: pct(r.neighbour_share) }))}">${ui.meter(r.score, { domain: r.i, i: k })}</span><span class="tabular bt-bar-val">${pct(r.score)}</span>${ui.levelBadge(r.score)}</li>`).join("");
    const rows = ctx.similar.map((inc) => `<tr><td>${ui.cite(inc.incident_id)}</td><td><button type="button" class="bt-link" data-incident="${inc.incident_id}">${esc(inc.title)}</button></td><td class="num tabular">${inc.year}</td><td>${inc.i ? ui.domain(inc.i) : ""}</td><td class="num tabular" data-tip="${esc(t("results.match.tip"))}">${pct(inc.score)}%</td></tr>`).join("");
    const groups = ctx.mitigations.slice(0, 3).map((g) => `<section class="bt-group"><h3 class="ts-subheading">${ui.domain(g.i)}</h3><ol class="bt-fixes">${g.items.slice(0, 4).map((m) => `<li><p class="ts-label">${esc(m.name)}</p><p class="ts-body-sm ts-muted">${esc(m.definition)}</p><p class="bt-meta"><span class="ts-caption">${icon("user-round")}${esc(t("results.actor"))}: ${esc(m.actor)}</span><a class="ts-caption" href="${esc(m.source_url || "#")}" target="_blank" rel="noreferrer">${icon("external-link")}${esc(m.source_reference.split(".")[0])}</a></p></li>`).join("")}</ol></section>`).join("");
    const keyRisks = s.key_risks.map((k) => `<li><p class="ts-label">${ui.domain(ctx.domainIndex(k.risk_domain))}</p><p class="ts-read">${esc(k.rationale)} ${k.cited_incident_ids.map(ui.cite).join("")}</p></li>`).join("");
    const toc = [["bt-summary", t("results.summary")], ["bt-fig1", t("bulletin.fig1").split(".")[0]], ["bt-tab1", t("bulletin.tab1").split(".")[0]], ["bt-todo", t("results.todo")], ["bt-notes", t("bulletin.notes")]];
    return `<div class="bt-report">
      <article class="bt-col">
        <h1 class="ts-display bt-title">${esc(s.headline)}</h1>
        <p class="bt-metaline"><span class="level level-low" data-tip="${esc(t(`results.mode.${mode}.tip`))}">${icon("bot")}${esc(t(`results.mode.${mode}`))}</span><span class="ts-caption">${esc(t("results.id"))} <span class="ts-code">${esc(a.assessment_id.slice(0, 8))}</span></span><span class="ts-caption">${esc(ctx.date(a.created_at.slice(0, 10)))}</span></p>
        <p class="ts-body-sm ts-muted bt-desc">${esc(a.request.description)}</p>
        <div class="bt-actions">${ui.button({ label: t("results.export"), icon: "download", variant: "primary", attrs: { "data-toast": "exported" } })}${ui.button({ label: t("results.copy"), icon: "link", attrs: { "data-toast": "copied" } })}${ui.button({ label: t("results.ask"), icon: "message-square-text", attrs: { "data-action": "chat" } })}${ui.button({ label: t("results.edit"), icon: "pencil", variant: "quiet", attrs: { "data-go": "assess" } })}</div>
        ${summaryBox(ctx)}
        <figure id="bt-fig1" class="bt-fig" data-sec><figcaption class="bt-cap">${esc(t("bulletin.fig1"))}${fn(ctx, 3, notes[2])}</figcaption><ol class="bt-bars">${bars}</ol><p class="ts-caption">${esc(t("results.level.tip"))}</p></figure>
        <figure id="bt-tab1" class="bt-fig" data-sec><figcaption class="bt-cap">${esc(t("bulletin.tab1"))}${fn(ctx, 1, notes[0])}</figcaption><div class="bt-scroll"><table class="table"><thead><tr><th>${esc(t("bulletin.col.incident"))}</th><th>${esc(t("bulletin.col.title"))}</th><th class="num">${esc(t("bulletin.col.year"))}</th><th>${esc(t("bulletin.col.type"))}</th><th class="num">${esc(t("results.match"))}</th></tr></thead><tbody>${rows}</tbody></table></div></figure>
        <section id="bt-todo" class="bt-sec" data-sec><h2 class="ts-title bt-h2">${esc(t("results.todo"))}${fn(ctx, 2, notes[1])}</h2>${groups}</section>
        <section class="bt-sec"><h2 class="ts-title bt-h2">${esc(t("bulletin.keyRisks"))}</h2><ul class="bt-keyrisks">${keyRisks}</ul></section>
        <section id="bt-notes" class="bt-sec bt-notes" data-sec><h2 class="ts-heading bt-h2">${esc(t("bulletin.notes"))}</h2><ol>${notes.map((n, k) => `<li id="bt-note-${k + 1}" class="ts-body-sm">${esc(n)}</li>`).join("")}</ol></section>
      </article>
      <nav class="bt-toc" aria-label="${esc(t("bulletin.contents"))}"><p class="ts-caption">${esc(t("bulletin.contents"))}</p><ol>${toc.map(([id, label], k) => `<li><button type="button" data-action="toc" data-id="${id}" class="bt-tocbtn${k ? "" : " is-current"}">${esc(label)}</button></li>`).join("")}</ol></nav>
    </div>`;
  }

  /** Trends: KPI summary table and four numbered figures with captions and footnotes. */
  function trends(ctx) {
    const { t, ui, esc, num } = ctx;
    const s = ctx.data.snapshot;
    const partial = t("trends.caveat.partial", { date: ctx.date(s.date) });
    const dates = t("trends.caveat.dates");
    const kpis = [["trends.kpi.incidents", s.incidents], ["trends.kpi.reports", s.reports], ["trends.kpi.labeled", s.labeled], ["trends.kpi.mitigations", s.mitigations]];
    const fig = (id, cap, chart, extra = "") => `<figure class="bt-fig bt-tfig" id="${id}"><div class="bt-capline"><figcaption class="bt-cap">${cap}</figcaption>${extra}</div><div class="bt-canvas" data-chart="${chart}"></div></figure>`;
    return `<div class="bt-col bt-wide">
      <h1 class="ts-display bt-title">${esc(t("trends.title"))}</h1>
      <figure class="bt-fig"><figcaption class="bt-cap">${esc(t("bulletin.kpiTable"))}${fn(ctx, 2, dates)}</figcaption><table class="table bt-kpis"><thead><tr><th>${esc(t("bulletin.col.measure"))}</th><th class="num">${esc(t("bulletin.col.count"))}</th></tr></thead><tbody>${kpis.map(([k, v]) => `<tr><td>${esc(t(k))}</td><td class="num tabular">${num(v)}</td></tr>`).join("")}</tbody></table></figure>
      ${fig("bt-tf1", `${esc(t("bulletin.tf1"))}${fn(ctx, 1, partial)}${fn(ctx, 2, dates)}`, "perYear")}
      <div class="bt-pair">
        ${fig("bt-tf2", `${esc(t("bulletin.tf2"))}${fn(ctx, 2, dates)}`, "byRisk")}
        ${fig("bt-tf3", `<span data-role-cap>${esc(t("bulletin.tf3dev"))}</span>`, "topOrgs", ui.segmented("role", [{ value: "developer", label: t("trends.role.developer") }, { value: "deployer", label: t("trends.role.deployer") }], "developer"))}
      </div>
      ${fig("bt-tf4", `${esc(t("bulletin.tf4"))}${fn(ctx, 2, dates)}`, "coverage")}
      <section id="bt-notes" class="bt-sec bt-notes"><h2 class="ts-heading bt-h2">${esc(t("bulletin.notes"))}</h2><ol><li id="bt-note-1" class="ts-body-sm">${esc(partial)}</li><li id="bt-note-2" class="ts-body-sm">${esc(dates)}</li></ol></section>
    </div>`;
  }

  /** Error page laid out like a short report: mark, code, title, body, actions. */
  function error(ctx) {
    const { t, ui, esc } = ctx;
    const key = ctx.code;
    const primary = key === "404" ? ui.button({ label: t("error.action.home"), icon: "scan-search", variant: "primary", attrs: { "data-go": "assess" } }) : ui.button({ label: t("error.action.retry"), icon: "refresh-cw", variant: "primary", attrs: { "data-toast": "network" } });
    return `<div class="bt-col bt-error"><span class="bt-error-mark" data-mark="${key}"></span>${key === "offline" ? "" : `<p class="ts-caption tabular">${esc(t("bulletin.errorReport", { code: key }))}</p>`}<h1 class="ts-display bt-title">${esc(t(`error.${key}.title`))}</h1><p class="ts-read">${esc(t(`error.${key}.body`))}</p><div class="err-actions">${primary}${ui.button({ label: t("error.action.back"), variant: "quiet", attrs: { "data-go": "assess" } })}</div></div>`;
  }

  /** Draw marks and charts; watch report sections for the table of contents. */
  function mount(ctx, app) {
    observer?.disconnect();
    observer = null;
    const cs = getComputedStyle(app);
    const accent = cs.getPropertyValue("--c-accent").trim();
    const ink = cs.getPropertyValue("--c-accent-ink").trim();
    app.querySelectorAll("[data-mark]").forEach((el) => {
      const code = el.dataset.mark;
      el.innerHTML = window.LabMark.svg({ accent, ink, size: code ? 72 : 24, lit: code === "404" ? -1 : 1, broken: code === "500" || code === "503" || code === "offline" });
    });
    app.querySelectorAll("[data-chart]").forEach((el) => {
      const kind = el.dataset.chart;
      window.LabCharts.render(el, kind, kind === "perYear" ? { kind: "bar", legend: true } : {});
    });
    const links = [...app.querySelectorAll(".bt-toc button")];
    if (!links.length) return;
    const visible = new Set();
    observer = new IntersectionObserver((entries) => {
      entries.forEach((e) => (e.isIntersecting ? visible.add(e.target.id) : visible.delete(e.target.id)));
      const first = links.find((l) => visible.has(l.dataset.id));
      if (first) links.forEach((l) => l.classList.toggle("is-current", l === first));
    }, { rootMargin: "-80px 0px -55% 0px" });
    app.querySelectorAll("[data-sec]").forEach((s) => observer.observe(s));
  }

  /** Role toggle re-renders the organizations chart and its caption. */
  function onSegment(name, value, ctx, app) {
    if (name !== "role") return;
    const el = app.querySelector('[data-chart="topOrgs"]');
    window.echarts.getInstanceByDom(el)?.dispose();
    window.LabCharts.render(el, "topOrgs", { role: value });
    app.querySelector("[data-role-cap]").textContent = ctx.t(value === "deployer" ? "bulletin.tf3dep" : "bulletin.tf3dev");
  }

  /** Examples fill the box; TOC links and footnotes scroll without touching the hash. */
  function onAction(action, el, ctx, app) {
    if (action === "example") {
      const ta = app.querySelector("#describe");
      ta.value = ctx.data.assessments[Number(el.dataset.i)].request.description;
      ta.dispatchEvent(new Event("input"));
      ta.focus();
    } else if (action === "toc" || action === "note") {
      const target = app.querySelector(action === "toc" ? `#${el.dataset.id}` : `#bt-note-${el.dataset.n}`);
      const reduced = app.dataset.motion === "reduced" || matchMedia("(prefers-reduced-motion: reduce)").matches;
      target?.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
    }
  }

  window.LAB.registerDirection({
    id: "bulletin",
    name: "Bulletin",
    palette: "navy",
    info: {
      kind: "Designer's pick",
      thesis: "Results read like a short public-health report: a boxed Summary answers three plain questions first, then numbered figures back it up.",
      world: "A weekly public-health surveillance bulletin (masthead band, report title, boxed summary, numbered figures, footnotes).",
      layout: "Left text sidebar, slim masthead band, one reading column, sticky table of contents on Results.",
      density: "Low to medium: reading rhythm, 44px rows, borders over shadows.",
      type: "Source Serif 4 for titles and figure captions, Source Sans 3 for everything you operate.",
      signature: "The Summary box: three plain questions with short answers, at the top of every report.",
      kept: [],
      risk: "Reads like a document, so it is slower to scan for daily repeated use and may feel like a publication rather than a tool.",
      source: "CDC Morbidity and Mortality Weekly Report layout, translated to a working app.",
    },
    shell, pages: { assess, results, trends, error }, working, mount, onSegment, onAction,
  });
})();
