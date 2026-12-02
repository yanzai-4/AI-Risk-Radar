// Style lab engine: state in the URL hash, lab controls, rendering of a direction's shell and pages, plus the
// shared overlays (toasts, tooltips, chat drawer, incident dialog, credits) and the shared System page.
(function () {
  "use strict";
  const C = window.LabCore;
  const { t, esc, icon, ui, num, pct, date } = C;
  const DATA = window.DEMO_DATA;

  const PAGES = [
    { id: "assess", label: "Assess", icon: "scan-search" },
    { id: "results", label: "Results", icon: "list-checks" },
    { id: "trends", label: "Trends", icon: "chart-column" },
    { id: "chat", label: "Chat", icon: "message-square-text" },
    { id: "error", label: "Errors", icon: "server-crash" },
    { id: "system", label: "System", icon: "layers" },
  ];
  const PALETTES = [
    { id: "frost", label: "Frost Teal", scheme: "light" },
    { id: "cobalt", label: "Cobalt Lab", scheme: "light" },
    { id: "stone", label: "Stone Blueprint", scheme: "light" },
    { id: "navy", label: "Analytics Navy", scheme: "light" },
    { id: "sheet", label: "Sheet & Biro", scheme: "light" },
    { id: "enamel", label: "Midnight Enamel", scheme: "dark" },
    { id: "graphite", label: "Graphite Slate", scheme: "dark" },
    { id: "bone", label: "Green-black Bone", scheme: "dark" },
  ];
  const ERRORS = ["404", "500", "503", "offline"];
  const directions = [];
  const state = { page: "assess", dir: null, pal: null, toast: "top-right", loc: "en-US", motion: "full", code: "404", run: 0, pinned: new Set() };

  /** Register a style direction (called by each directions/*.js file). */
  function registerDirection(def) {
    directions.push(def);
  }

  const dirById = (id) => directions.find((d) => d.id === id) || directions[0];

  /** Read lab state from the URL hash. */
  function readHash() {
    const p = new URLSearchParams(location.hash.slice(1));
    state.page = PAGES.some((x) => x.id === p.get("page")) ? p.get("page") : "assess";
    state.dir = dirById(p.get("dir")).id;
    state.pal = PALETTES.some((x) => x.id === p.get("pal")) ? p.get("pal") : dirById(state.dir).palette;
    state.toast = ["top-right", "top-center", "bottom-right"].includes(p.get("toast")) ? p.get("toast") : "top-right";
    state.loc = p.get("loc") === "en-XA" ? "en-XA" : "en-US";
    state.motion = p.get("motion") === "reduced" ? "reduced" : "full";
    state.code = ERRORS.includes(p.get("code")) ? p.get("code") : "404";
    C.state.locale = state.loc;
  }

  /** Write lab state to the URL hash (triggers a re-render). */
  function writeHash(patch) {
    Object.assign(state, patch);
    const p = new URLSearchParams({ page: state.page, dir: state.dir, pal: state.pal, toast: state.toast, loc: state.loc, motion: state.motion });
    if (state.page === "error") p.set("code", state.code);
    location.hash = p.toString();
  }

  /** Build the context object handed to direction renderers. */
  function context() {
    const assessment = DATA.assessments[0];
    return {
      t, esc, icon, ui, num, pct, date, data: DATA, assessment, domainIndex: C.domainIndex, level: C.level, richText: C.richText,
      risks: C.rankedRisks(assessment), similar: C.similar(assessment), mitigations: C.mitigations(assessment),
      page: state.page, palette: state.pal, code: state.code, run: state.run, pinned: state.pinned,
      recent: DATA.assessments.map((a) => ({ id: a.assessment_id, text: a.request.description, headline: a.summary.headline, created: a.created_at })),
      rerun: DATA.rerun, rerunRisks: C.rankedRisks(DATA.rerun), map: window.INCIDENT_MAP, fx: window.LabFx,
      go, toast, openChat, openIncident, LAB,
    };
  }

  // ---------- Lab bar ----------

  /** Render the lab control bar (kept neutral and outside the product UI). */
  function renderBar() {
    const d = dirById(state.dir);
    const opt = (list, value) => list.map((x) => `<option value="${x.id}"${x.id === value ? " selected" : ""}>${esc(x.label)}</option>`).join("");
    const palOpts = ["light", "dark"].map((s) => `<optgroup label="${s === "light" ? "Light" : "Dark"}">${opt(PALETTES.filter((p) => p.scheme === s), state.pal)}</optgroup>`).join("");
    document.getElementById("labbar").innerHTML = `
      <span class="lab-brand">${icon("flask-conical")}Style lab</span>
      <nav class="lab-pages" aria-label="Pages">${PAGES.map((p) => `<button type="button" class="lab-page" aria-pressed="${p.id === state.page}" data-lab-page="${p.id}" title="${p.label}">${icon(p.icon)}<span>${p.label}</span></button>`).join("")}</nav>
      ${state.page === "error" ? `<select class="lab-select" data-lab="code" aria-label="Error page">${ERRORS.map((c) => `<option${c === state.code ? " selected" : ""}>${c}</option>`).join("")}</select>` : ""}
      <span class="lab-sep"></span>
      <label class="lab-field" title="Style ([ and ] keys)"><span>Style</span><select class="lab-select" data-lab="dir">${directions.map((x, k) => `<option value="${x.id}"${x.id === state.dir ? " selected" : ""}>${String.fromCharCode(65 + k)}. ${esc(x.name)}</option>`).join("")}</select></label>
      <button type="button" class="lab-btn" data-lab-action="about" title="About this style">${icon("info")}</button>
      <label class="lab-field" title="Palette (, and . keys)"><span>Palette</span><select class="lab-select" data-lab="pal">${palOpts}</select></label>
      <label class="lab-field" title="Where toasts appear"><span>Toasts</span><select class="lab-select" data-lab="toast">${opt([{ id: "top-right", label: "Top right" }, { id: "top-center", label: "Top center" }, { id: "bottom-right", label: "Bottom right" }], state.toast)}</select></label>
      <button type="button" class="lab-btn" data-lab-action="toasts" title="Show every toast type">${icon("bell-ring")}</button>
      <label class="lab-field" title="Pseudo shows every string from the text library changed at once"><span>Text</span><select class="lab-select" data-lab="loc">${opt([{ id: "en-US", label: "English" }, { id: "en-XA", label: "Pseudo" }], state.loc)}</select></label>
      <button type="button" class="lab-btn" data-lab-action="motion" aria-pressed="${state.motion === "reduced"}" title="Reduced motion">${icon("activity")}</button>
      <button type="button" class="lab-btn" data-lab-action="credits" title="References and licenses">${icon("book-open-text")}</button>`;
    document.title = `${d.name} · Style lab · AI Risk Radar`;
  }

  // ---------- Rendering ----------

  /** Render the current direction, page and palette. */
  function render() {
    const before = `${state.page}|${state.dir}`;
    readHash();
    if (`${state.page}|${state.dir}` !== before) window.scrollTo(0, 0);
    renderBar();
    if (window.lucide) window.lucide.createIcons({ icons: window.lucide.icons, root: document.getElementById("labbar") });
    window.LabCharts.disposeAll();
    window.LabFx?.disposeAll();
    const d = dirById(state.dir);
    const app = document.getElementById("app");
    app.className = `app dir-${d.id}`;
    app.dataset.direction = d.id;
    app.dataset.palette = state.pal;
    app.dataset.motion = state.motion;
    app.dataset.page = state.page;
    const ctx = context();
    const page = state.page === "chat" ? "results" : state.page;
    const pageHtml = page === "system" ? systemPage(ctx) : (d.pages[page] || fallback[page])(ctx);
    app.innerHTML = d.shell(ctx, pageHtml);
    closeOverlays(true);
    hideTip();
    hydrate(app);
    d.mount?.(ctx, app);
    if (page === "system") mountSystem(app);
    updateFavicon(app);
    // Toasts and the tooltip live outside #app, so they get the same style and palette context.
    for (const el of [document.getElementById("toasts"), document.getElementById("tip")]) {
      el.classList.add(`dir-${d.id}`);
      [...el.classList].filter((c) => c.startsWith("dir-") && c !== `dir-${d.id}`).forEach((c) => el.classList.remove(c));
      Object.assign(el.dataset, { direction: d.id, palette: state.pal, motion: state.motion });
    }
    document.getElementById("toasts").dataset.pos = state.toast;
    if (state.page === "chat") openChat();
  }

  /** Turn icon placeholders into SVGs and wire counters. */
  function hydrate(root) {
    if (window.lucide) window.lucide.createIcons({ icons: window.lucide.icons, root, attrs: { "stroke-width": 1.75 } });
    root.querySelectorAll("textarea[id]").forEach((ta) => {
      const counter = root.querySelector(`[data-counter="${ta.id}"]`);
      if (counter) ta.addEventListener("input", () => (counter.textContent = t("assess.counter", { count: num(ta.value.length) })));
    });
  }

  /** Switch product page (used by in-product links). */
  function go(page, extra = {}) {
    writeHash({ page, ...extra });
  }

  const fallback = {
    /** Shared error page used when a direction has no own version. */
    error(ctx) {
      const code = ctx.code;
      const key = code === "offline" ? "offline" : code;
      const action = code === "404" ? ui.button({ label: t("error.action.home"), icon: "scan-search", variant: "primary", attrs: { "data-go": "assess" } }) : ui.button({ label: t("error.action.retry"), icon: "refresh-cw", variant: "primary", attrs: { "data-action": "retry" } });
      return `<section class="err">${code === "offline" ? icon("wifi-off", "err-icon") : `<p class="err-code">${code}</p>`}<h1 class="ts-title">${esc(t(`error.${key}.title`))}</h1><p class="ts-body ts-muted">${esc(t(`error.${key}.body`))}</p><div class="err-actions">${action}${ui.button({ label: t("error.action.back"), variant: "quiet", attrs: { "data-go": "assess" } })}</div></section>`;
    },
  };

  // ---------- Overlays ----------

  let tipEl;
  let tipTimer;
  /** Show the tooltip for a [data-tip] element, positioned with Floating UI. */
  function showTip(target, delay) {
    clearTimeout(tipTimer);
    tipTimer = setTimeout(() => {
      tipEl.textContent = target.dataset.tip;
      tipEl.setAttribute("data-show", "");
      const fui = window.FloatingUIDOM;
      if (!fui) return;
      fui.computePosition(target, tipEl, { placement: "top", strategy: "fixed", middleware: [fui.offset(6), fui.flip(), fui.shift({ padding: 8 })] }).then(({ x, y }) => Object.assign(tipEl.style, { left: `${x}px`, top: `${y}px` }));
    }, delay);
  }
  function hideTip() {
    clearTimeout(tipTimer);
    tipEl?.removeAttribute("data-show");
  }

  /** Show a toast in the fixed notification area. Critical toasts stay until dismissed. */
  function toast({ tone = "info", title, body, actions = [] }) {
    const region = document.getElementById("toasts");
    const ic = { success: "circle-check", info: "info", caution: "triangle-alert", critical: "octagon-alert" }[tone];
    const el = document.createElement("div");
    el.className = `toast toast-${tone}`;
    el.setAttribute("role", tone === "critical" ? "alert" : "status");
    el.innerHTML = `${icon(ic, "toast-icon")}<div><p class="toast-title">${esc(title)}</p>${body ? `<p class="toast-body">${esc(body)}</p>` : ""}</div><button type="button" class="btn btn-quiet btn-sm btn-icon" data-dismiss aria-label="${esc(t("toast.dismiss"))}">${icon("x")}</button>${actions.length ? `<div class="toast-actions">${actions.map((a) => ui.button({ label: a, size: "sm", variant: "secondary", attrs: { "data-dismiss": true } })).join("")}</div>` : ""}${tone === "critical" ? "" : '<span class="toast-bar"></span>'}`;
    region.appendChild(el);
    if (window.lucide) window.lucide.createIcons({ icons: window.lucide.icons, root: el });
    const close = () => {
      el.classList.add("leaving");
      setTimeout(() => el.remove(), 160);
    };
    el.addEventListener("click", (e) => e.target.closest("[data-dismiss]") && close());
    if (tone !== "critical") setTimeout(close, 4500);
  }

  const TOASTS = {
    exported: { tone: "success", title: () => t("toast.exported") },
    copied: { tone: "success", title: () => t("toast.copied") },
    saved: { tone: "success", title: () => t("toast.saved") },
    pinned: { tone: "success", title: () => t("toast.pinned"), actions: () => [t("toast.undo")] },
    template: { tone: "info", title: () => t("toast.template") },
    partial: { tone: "caution", title: () => t("toast.partial"), body: () => t("trends.caveat.dates") },
    network: { tone: "critical", title: () => t("toast.network"), body: () => t("toast.requestId", { id: "req-7f3a9c21" }), actions: () => [t("toast.retry")] },
    tooLong: { tone: "critical", title: () => t("toast.tooLong") },
  };
  /** Fire one of the named toasts. */
  function fireToast(name) {
    const d = TOASTS[name];
    toast({ tone: d.tone, title: d.title(), body: d.body?.(), actions: d.actions?.() || [] });
  }

  /** Mount an overlay (drawer or dialog) inside the app so it inherits the direction and palette. */
  function overlay(html, kind) {
    closeOverlays(true);
    const app = document.getElementById("app");
    const scrim = document.createElement("div");
    scrim.className = "scrim";
    scrim.dataset.overlay = "";
    const box = document.createElement(kind === "drawer" ? "aside" : "div");
    box.className = kind;
    box.dataset.overlay = "";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.innerHTML = html;
    app.append(scrim, box);
    hydrate(box);
    scrim.addEventListener("click", () => closeOverlays());
    box.querySelector("[autofocus], input, button")?.focus();
    return box;
  }

  /** Close open overlays (animated unless immediate). */
  function closeOverlays(immediate = false) {
    document.querySelectorAll("[data-overlay]").forEach((el) => {
      if (immediate) return el.remove();
      el.classList.add("leaving");
      setTimeout(() => el.remove(), 150);
    });
  }

  /** Open the chat side panel with the real demo conversation. */
  function openChat() {
    const c = DATA.chat;
    const d = dirById(state.dir);
    const sources = c.evidence.slice(0, 6).map((e) => `<div class="chat-source">${ui.cite(e.incident_id)}<span class="domain-name">${esc(e.title)}</span><span class="ts-caption tabular">${pct(e.score)}%</span></div>`).join("");
    const inner = `
      <header class="chat-head">${icon("message-square-text")}<p class="ts-subheading">${esc(t("chat.title"))}</p>${ui.button({ label: t("chat.new"), icon: "plus", variant: "quiet", size: "sm", iconOnly: true })}${ui.button({ label: t("chat.close"), icon: "x", variant: "quiet", size: "sm", iconOnly: true, attrs: { "data-action": "close" } })}</header>
      <div class="chat-log">
        <div class="msg msg-user"><span class="msg-who">${esc(t("chat.you"))}</span><div class="msg-body">${esc(c.question)}</div></div>
        <div class="msg msg-bot mo-rise-in"><span class="msg-who">${icon("radar")}${esc(t("chat.assistant"))}<span class="level level-low">${esc(t("results.mode.llm"))}</span></span><div class="msg-body">${C.richText(c.answer)}</div>
          <details class="chat-sources-wrap"><summary class="ts-label">${icon("chevron-right")}${esc(t("chat.sources"))} <span class="tabular ts-muted">${c.evidence.length}</span></summary><div class="chat-sources">${sources}</div></details>
          <p class="ts-caption">${esc(t("chat.followUps"))}</p><div class="chat-follow">${c.follow_ups.map((f) => ui.chip({ label: f, icon: "corner-down-right" })).join("")}</div>
        </div>
      </div>
      <form class="chat-input" onsubmit="return false">${'<input class="input" placeholder="' + esc(t("chat.placeholder")) + '" aria-label="' + esc(t("chat.placeholder")) + '">'}${ui.button({ label: t("chat.send"), icon: "send", variant: "primary", iconOnly: true })}</form>`;
    overlay(d.chatFrame ? d.chatFrame(context(), inner) : inner, "drawer");
  }

  /** Open the incident detail dialog for one incident id. */
  function openIncident(id) {
    const inc = DATA.incidents[id];
    if (!inc) return toast({ tone: "info", title: `Incident #${id}`, body: "Not in the demo data set." });
    const i = C.domainIndex(inc.risk?.domain);
    const who = (list) => (list || []).slice(0, 4).map((s) => s.replace(/-/g, " ")).join(", ");
    const html = `
      <div class="inc-head"><span class="ts-code ts-muted">#${inc.id}</span>${ui.button({ label: t("common.close"), icon: "x", variant: "quiet", size: "sm", iconOnly: true, attrs: { "data-action": "close" } })}</div>
      <h2 class="ts-title">${esc(inc.title)}</h2>
      <div class="inc-meta">${i ? ui.domain(i) : ""}<span class="ts-caption">${icon("calendar")} ${esc(date(inc.date))}</span><span class="ts-caption">${icon("newspaper")} ${esc(t("results.reports.count", { count: inc.reports }))}</span>${inc.risk?.source === "model" ? `<span class="level level-low">${icon("bot")}Model label</span>` : ""}</div>
      <p class="ts-body">${esc(inc.description)}</p>
      <dl class="inc-dl"><dt class="ts-caption">Deployed by</dt><dd>${esc(who(inc.deployers))}</dd><dt class="ts-caption">Built by</dt><dd>${esc(who(inc.developers))}</dd><dt class="ts-caption">Harmed</dt><dd>${esc(who(inc.harmed))}</dd></dl>
      ${inc.firstReport ? `<a class="link-row ts-label" href="${esc(inc.firstReport.url)}" target="_blank" rel="noreferrer">${icon("external-link")}${esc(inc.firstReport.title)} <span class="ts-caption">${esc(inc.firstReport.source)}</span></a>` : ""}`;
    overlay(html, "dialog");
  }

  /** Show the About panel for the current direction. */
  function openAbout() {
    const d = dirById(state.dir);
    const a = d.info;
    const row = (label, text) => `<dt class="ts-label">${esc(label)}</dt><dd class="ts-body-sm">${text}</dd>`;
    overlay(`<div class="inc-head"><span class="ts-caption">${esc(a.kind)}</span>${ui.button({ label: "Close", icon: "x", variant: "quiet", size: "sm", iconOnly: true, attrs: { "data-action": "close" } })}</div>
      <h2 class="ts-title">${esc(d.name)}</h2><p class="ts-body">${esc(a.thesis)}</p>
      <dl class="about-dl">${row("World", esc(a.world))}${row("Layout", esc(a.layout))}${row("Density", esc(a.density))}${row("Type", esc(a.type))}${row("Default palette", esc(PALETTES.find((p) => p.id === d.palette).label))}${row("Signature move", esc(a.signature))}${a.kept?.length ? row("Borrowed discipline", a.kept.map((k) => `<span class="about-kept">${esc(k)}</span>`).join("")) : ""}${row("Honest risk", esc(a.risk))}${row("Source", esc(a.source))}</dl>`, "dialog");
  }

  /** Show references and licenses. */
  function openCredits() {
    overlay(`<div class="inc-head"><span class="ts-caption">References</span>${ui.button({ label: "Close", icon: "x", variant: "quiet", size: "sm", iconOnly: true, attrs: { "data-action": "close" } })}</div>${window.LAB_CREDITS_HTML || ""}`, "dialog");
  }

  // ---------- Favicon ----------

  /** Rebuild the favicon from the current palette (seven-segment risk ring, one segment lit). */
  function updateFavicon(app) {
    const accent = getComputedStyle(app).getPropertyValue("--c-accent").trim();
    const ink = getComputedStyle(app).getPropertyValue("--c-accent-ink").trim();
    const svg = window.LabMark.svg({ accent, ink, size: 64 });
    document.getElementById("favicon").href = `data:image/svg+xml,${encodeURIComponent(svg)}`;
  }

  // ---------- System page (shared across styles) ----------

  /** Relative luminance of a hex color (WCAG). */
  function lum(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
    if (!m) return null;
    const n = parseInt(m[1], 16);
    const ch = [n >> 16, (n >> 8) & 255, n & 255].map((v) => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
  }
  /** WCAG contrast ratio between two hex colors. */
  function contrast(a, b) {
    const [x, y] = [lum(a), lum(b)];
    if (x == null || y == null) return null;
    return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
  }

  /** Render the shared System page: the five libraries for the active style and palette. */
  function systemPage() {
    const roles = ["bg", "surface", "surface-2", "text", "text-muted", "border", "border-strong", "accent", "accent-soft", "success", "caution", "critical"];
    const series = [1, 2, 3, 4, 5, 6, 7].map((i) => `<div class="sys-series">${ui.domainMark(i, { size: "lg" })}<span class="ts-body-sm">${esc(t(`domain.${i}.short`))}</span><span class="ts-caption">${esc(t(`domain.${i}.hint`))}</span></div>`).join("");
    const textStyles = [["ts-display", "Check risks before launch"], ["ts-title", "Top risks"], ["ts-heading", "Similar incidents"], ["ts-subheading", "What to do"], ["ts-body", "Describe it in plain English. One paragraph is enough."], ["ts-body-sm", "Compared with 1,832 real incidents and 2,124 known fixes."], ["ts-label", "Export report"], ["ts-caption", "Data as of Nov 23, 2026"], ["ts-data", "0.269  1,832  37%"], ["ts-figure", "1,832"], ["ts-code", "A1159_China_NTC2602024"]];
    const motions = [["mo-rise-in", "Rise in", "--m-panel"], ["mo-grow-x", "Grow bar", "--m-reveal"], ["mo-pop-in", "Pop in", "--m-panel"], ["mo-fade-in", "Fade in", "--m-base"]];
    const keys = Object.entries(window.STRINGS["en-US"]).slice(0, 18);
    return `<div class="sys">
      <section class="sys-sec"><h2 class="ts-title">Colors</h2><p class="ts-body-sm ts-muted">Every color is a role. Swap the palette and every page follows. Numbers are WCAG contrast on the page background.</p>
        <div class="sys-swatches" data-swatches="${roles.join(",")}"></div>
        ${ui.note("critical", "Reserved: this red only marks high risk, errors and destructive actions. Never decoration, links, charts or branding.")}
        <h3 class="ts-heading">Risk types (data series)</h3><div class="sys-series-grid">${series}</div></section>
      <section class="sys-sec"><h2 class="ts-title">Text styles</h2><div class="sys-type">${textStyles.map(([c, s]) => `<div class="sys-type-row"><span class="ts-caption">${c}</span><span class="${c}">${esc(s)}</span></div>`).join("")}</div></section>
      <section class="sys-sec"><h2 class="ts-title">Components</h2>
        <div class="sys-row">${ui.button({ label: "Check risks", icon: "scan-search", variant: "primary" })}${ui.button({ label: "Export report", icon: "download" })}${ui.button({ label: "Copy link", icon: "link", variant: "quiet" })}${ui.button({ label: "Delete chat", icon: "trash-2", variant: "danger" })}${ui.button({ label: "Sending", variant: "primary", attrs: { disabled: true } })}${ui.button({ label: "Ask", icon: "message-square-text", iconOnly: true })}</div>
        <div class="sys-row">${ui.chip({ label: "All", selected: true })}${ui.chip({ label: "2024" })}${ui.chip({ label: "Resume screening", icon: "corner-down-right" })}${ui.segmented("demo", [{ value: "dev", label: "Developers" }, { value: "dep", label: "Deployers" }], "dev")}${ui.cite(37)}${ui.kbd("Ctrl K")}</div>
        <div class="sys-row">${ui.levelBadge(0.3)}${ui.levelBadge(0.15)}${ui.levelBadge(0.05)}${ui.domain(1)}${ui.domain(7)}<span style="width:160px">${ui.meter(0.27, { domain: 1 })}</span></div>
        <div class="sys-row sys-wide">${ui.tabs([{ id: "a", label: "Similar incidents", count: 8 }, { id: "b", label: "What to do", count: 15 }, { id: "c", label: "Checklist" }], "a")}</div>
        <div class="sys-cols"><div>${ui.textarea({ id: "sys-ta", label: t("assess.title"), hint: t("assess.hint"), placeholder: t("assess.placeholder"), rows: 3 })}</div><div>${ui.textarea({ id: "sys-ta2", label: "With an error", placeholder: "", value: "x".repeat(12), rows: 3, error: t("toast.tooLong") })}</div></div>
        <div class="sys-cols">${ui.note("info", t("toast.template"))}${ui.note("success", t("toast.saved"))}${ui.note("caution", t("trends.caveat.partial", { date: "Nov 23, 2026" }))}${ui.note("critical", t("toast.network"))}</div>
        <div class="sys-row">${ui.button({ label: "Show success toast", attrs: { "data-toast": "exported" } })}${ui.button({ label: "Show info toast", attrs: { "data-toast": "template" } })}${ui.button({ label: "Show caution toast", attrs: { "data-toast": "partial" } })}${ui.button({ label: "Show error toast", attrs: { "data-toast": "network" } })}${ui.button({ label: "Open chat panel", icon: "panel-right-open", attrs: { "data-action": "chat" } })}${ui.button({ label: "Open incident", icon: "file-text", attrs: { "data-incident": 37 } })}</div>
        <div class="sys-cols"><div class="panel panel-pad">${ui.empty({ title: t("assess.recent.empty"), body: t("assess.hint") })}</div><div class="panel panel-pad" style="display:grid;gap:10px">${ui.skeleton("60%", "1.2em")}${ui.skeleton()}${ui.skeleton("85%")}${ui.skeleton("40%")}</div></div></section>
      <section class="sys-sec"><h2 class="ts-title">Motion</h2><p class="ts-body-sm ts-muted">Click a tile to replay. Durations and curves are tokens; reduced motion keeps only short fades.</p>
        <div class="sys-motion">${motions.map(([c, label, tok]) => `<button type="button" class="sys-mo panel" data-replay="${c}"><span class="sys-mo-box ${c}"></span><span class="ts-label">${label}</span><span class="ts-caption">${tok}</span></button>`).join("")}</div></section>
      <section class="sys-sec"><h2 class="ts-title">Icons and mark</h2><div class="sys-row sys-icons">${["scan-search", "chart-column", "building-2", "library", "cpu", "message-square-text", "triangle-alert", "octagon-alert", "circle-check", "info", "download", "link", "pin", "external-link", "history", "radar"].map((n) => `<span data-tip="${n}">${icon(n)}</span>`).join("")}</div><div class="sys-row" data-marks></div></section>
      <section class="sys-sec"><h2 class="ts-title">Text library</h2><p class="ts-body-sm ts-muted">All words live in one file. Switch Text to Pseudo in the lab bar to see every string change at once.</p>
        <table class="table"><thead><tr><th>Key</th><th>Text</th></tr></thead><tbody>${keys.map(([k]) => `<tr><td class="ts-code">${k}</td><td>${esc(t(k))}</td></tr>`).join("")}</tbody></table></section>
    </div>`;
  }

  /** Fill live swatches (with contrast ratios) and the favicon variants on the System page. */
  function mountSystem(app) {
    const cs = getComputedStyle(app);
    const bg = cs.getPropertyValue("--c-bg").trim();
    const box = app.querySelector("[data-swatches]");
    box.innerHTML = box.dataset.swatches.split(",").map((r) => {
      const v = cs.getPropertyValue(`--c-${r}`).trim();
      const ratio = /^#/.test(v) ? contrast(v, bg) : null;
      return `<div class="sys-swatch"><span class="sys-chip" style="background:var(--c-${r})"></span><span class="ts-label">${r}</span><span class="ts-caption ts-code">${esc(v.length > 9 ? "mix" : v)}</span><span class="ts-caption tabular">${ratio ? ratio.toFixed(1) + ":1" : ""}</span></div>`;
    }).join("");
    const accent = cs.getPropertyValue("--c-accent").trim();
    const ink = cs.getPropertyValue("--c-accent-ink").trim();
    app.querySelector("[data-marks]").innerHTML = [16, 32, 64, 128].map((s) => `<span class="sys-mark">${window.LabMark.svg({ accent, ink, size: s })}<span class="ts-caption">${s}px</span></span>`).join("");
  }

  // ---------- Events ----------

  document.addEventListener("click", (e) => {
    const el = e.target.closest("[data-lab-page],[data-lab-action],[data-go],[data-toast],[data-action],[data-incident],[data-replay],[data-seg],[data-tab]");
    if (!el) return;
    if (el.closest('a[href="#"]')) e.preventDefault();
    if (el.dataset.labPage) return writeHash({ page: el.dataset.labPage });
    const act = el.dataset.labAction;
    if (act === "about") return openAbout();
    if (act === "credits") return openCredits();
    if (act === "motion") return writeHash({ motion: state.motion === "reduced" ? "full" : "reduced" });
    if (act === "toasts") return ["exported", "template", "partial", "network"].forEach((n, k) => setTimeout(() => fireToast(n), k * 350));
    if (el.dataset.go) return go(el.dataset.go);
    if (el.dataset.toast) return fireToast(el.dataset.toast);
    if (el.dataset.incident) return openIncident(el.dataset.incident);
    if (el.dataset.replay) {
      const b = el.querySelector(".sys-mo-box");
      b.classList.remove(el.dataset.replay);
      void b.offsetWidth;
      return b.classList.add(el.dataset.replay);
    }
    if (el.dataset.seg) {
      el.parentElement.querySelectorAll(".seg").forEach((s) => s.setAttribute("aria-checked", String(s === el)));
      return dirById(state.dir).onSegment?.(el.dataset.seg, el.dataset.value, context(), document.getElementById("app"));
    }
    if (el.dataset.tab) {
      el.parentElement.querySelectorAll(".tab").forEach((s) => s.setAttribute("aria-selected", String(s === el)));
      return dirById(state.dir).onTab?.(el.dataset.tab, context(), document.getElementById("app"));
    }
    const a = el.dataset.action;
    if (a === "close") return closeOverlays();
    if (a === "chat") return openChat();
    if (a === "submit") return submitAssess();
    if (a === "retry") return toast({ tone: "info", title: t("common.loading") });
    if (a === "pin") {
      state.pinned.add(el.dataset.id);
      el.setAttribute("aria-pressed", "true");
      return fireToast("pinned");
    }
    dirById(state.dir).onAction?.(a, el, context(), document.getElementById("app"));
  });

  /** Simulate an assessment run: working state, then the results page with its reveal. */
  function submitAssess() {
    const d = dirById(state.dir);
    const slot = document.querySelector("[data-working]");
    if (slot && d.working) {
      slot.innerHTML = d.working(context());
      hydrate(slot);
    }
    const btn = document.querySelector('[data-action="submit"]');
    if (btn) {
      btn.setAttribute("aria-disabled", "true");
      btn.innerHTML = `<span class="spinner mo-spin"></span><span class="btn-label">${esc(t("assess.working"))}</span>`;
    }
    setTimeout(() => {
      go("results");
      setTimeout(() => fireToast("saved"), 400);
    }, d.workingMs || 1400);
  }

  document.addEventListener("change", (e) => {
    const k = e.target.dataset?.lab;
    if (!k) return;
    if (k === "dir") return writeHash({ dir: e.target.value, pal: dirById(e.target.value).palette });
    writeHash({ [k]: e.target.value });
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") return closeOverlays();
    if (e.target.matches("input, textarea, select")) return;
    const di = directions.findIndex((d) => d.id === state.dir);
    const pi = PALETTES.findIndex((p) => p.id === state.pal);
    if (e.key === "]" || e.key === "[") {
      const next = directions[(di + (e.key === "]" ? 1 : directions.length - 1)) % directions.length];
      writeHash({ dir: next.id, pal: next.palette });
    }
    if (e.key === "." || e.key === ",") writeHash({ pal: PALETTES[(pi + (e.key === "." ? 1 : PALETTES.length - 1)) % PALETTES.length].id });
  });

  document.addEventListener("pointerover", (e) => {
    const el = e.target.closest("[data-tip]");
    if (el) showTip(el, 300);
  });
  document.addEventListener("pointerout", (e) => e.target.closest("[data-tip]") && hideTip());
  document.addEventListener("focusin", (e) => (e.target.closest("[data-tip]") ? showTip(e.target.closest("[data-tip]"), 0) : hideTip()));

  window.addEventListener("hashchange", render);
  window.addEventListener("DOMContentLoaded", () => {
    tipEl = document.getElementById("tip");
    render();
  });

  const LAB = { registerDirection, toast, fireToast, openChat, openIncident, go, render, state, PALETTES, contrast };
  window.LAB = LAB;
})();
