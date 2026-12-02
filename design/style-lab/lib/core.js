// Shared helpers for the style lab: text lookup, formatting, risk-domain helpers and the component builders.
// Directions compose pages from these builders so every style shares one component library.
(function () {
  "use strict";

  const state = { locale: "en-US" };

  /** Escape text for safe insertion into HTML strings. */
  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  }

  /** Pseudo-localize a string (accents plus about 30% expansion) to prove no text is hard-coded. */
  function pseudo(text) {
    const map = { a: "á", e: "é", i: "í", o: "ó", u: "ú", c: "ç", n: "ñ", s: "š", y: "ý", A: "Á", E: "É", I: "Í", O: "Ó", U: "Ú" };
    const accented = text.replace(/\{[^}]+\}|[aeioucnsyAEIOU]/g, (m) => (m.length > 1 ? m : map[m] || m));
    return `[${accented}${"~".repeat(Math.ceil(text.length * 0.3))}]`;
  }

  /** Look up a text key, fill {placeholders}, and apply the active locale. */
  function t(key, vars) {
    const table = window.STRINGS["en-US"];
    let text = table[key];
    if (text === undefined) {
      console.warn("missing text key", key);
      return key;
    }
    if (state.locale === "en-XA") text = pseudo(text);
    return vars ? text.replace(/\{(\w+)\}/g, (_, name) => (vars[name] ?? `{${name}}`)) : text;
  }

  const nf = new Intl.NumberFormat("en-US");
  const df = new Intl.DateTimeFormat("en-US", { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" });

  /** Format an integer with US grouping. */
  const num = (n) => nf.format(n);
  /** Format a 0..1 share as a whole percent number (no sign). */
  const pct = (x) => Math.round(x * 100);
  /** Format an ISO date as "Aug 10, 2016". */
  const date = (iso) => (iso ? df.format(new Date(`${iso}T00:00:00Z`)) : "");

  /** Return the MIT domain number (1-7) from a label such as "1. Discrimination and Toxicity". */
  function domainIndex(label) {
    const m = /^(\d)\./.exec(label || "");
    return m ? Number(m[1]) : 0;
  }

  /** Map a ranked-risk score to a level; thresholds are a lab proposal (see results.level.tip). */
  function level(score) {
    if (score >= 0.25) return "high";
    if (score >= 0.12) return "elevated";
    return "low";
  }

  /** Render a Lucide icon placeholder (hydrated by LAB.hydrateIcons). */
  function icon(name, cls = "") {
    return `<i data-lucide="${name}" class="ic ${cls}" aria-hidden="true"></i>`;
  }

  /** Attribute string helper: turns {a: 1, b: true} into ` a="1" b`. */
  function attrs(obj = {}) {
    return Object.entries(obj)
      .filter(([, v]) => v !== false && v !== null && v !== undefined)
      .map(([k, v]) => (v === true ? ` ${k}` : ` ${k}="${esc(v)}"`))
      .join("");
  }

  const ui = {
    /** Button: variant primary | secondary | quiet | danger; size sm | md | lg. */
    button({ label, icon: ic, variant = "secondary", size = "md", tip, attrs: a = {}, iconOnly = false } = {}) {
      const content = `${ic ? icon(ic) : ""}${iconOnly ? `<span class="sr-only">${esc(label)}</span>` : `<span class="btn-label">${esc(label)}</span>`}`;
      return `<button type="button" class="btn btn-${variant} btn-${size}${iconOnly ? " btn-icon" : ""} mo-press"${attrs({ "data-tip": tip || (iconOnly ? label : null), ...a })}>${content}</button>`;
    },
    /** Chip: a small pressable filter or suggestion. */
    chip({ label, icon: ic, selected = false, attrs: a = {} }) {
      return `<button type="button" class="chip mo-press" aria-pressed="${selected}"${attrs(a)}>${ic ? icon(ic) : ""}<span>${esc(label)}</span></button>`;
    },
    /** Domain mark: colored bullet with the domain number (color is never the only cue). */
    domainMark(i, { size = "md" } = {}) {
      return `<span class="dmark dmark-${size}" style="--d: var(--c-series-${i})" aria-hidden="true">${i}</span>`;
    },
    /** Domain label with mark, short name and a hover hint. */
    domain(i, { full = false, hint = true } = {}) {
      const name = t(`domain.${i}.${full ? "full" : "short"}`);
      return `<span class="domain"${hint ? attrs({ "data-tip": `${t(`domain.${i}.full`)}. ${t(`domain.${i}.hint`)}` }) : ""}>${ui.domainMark(i)}<span class="domain-name">${esc(name)}</span></span>`;
    },
    /** Risk level badge; "high" is the only place the reserved critical color appears in results. */
    levelBadge(score) {
      const lv = level(score);
      const ic = lv === "high" ? "triangle-alert" : lv === "elevated" ? "circle-alert" : "circle-minus";
      return `<span class="level level-${lv}"${attrs({ "data-tip": t("results.level.tip") })}>${icon(ic)}<span>${esc(t(`results.level.${lv}`))}</span></span>`;
    },
    /** Horizontal score meter (0..max), filled with the domain's series color. */
    meter(value, { max = 0.5, domain = 0, reveal = true, i = 0 } = {}) {
      const w = Math.max(2, Math.min(100, (value / max) * 100));
      return `<span class="meter" role="img" aria-label="${pct(value)} out of 100"><span class="meter-fill${reveal ? " mo-grow-x" : ""}" style="width:${w}%; --i:${i}; --d: var(--c-series-${domain || 6})"></span></span>`;
    },
    /** Citation chip pointing at an incident id. */
    cite(id) {
      return `<button type="button" class="cite mo-press" data-incident="${id}"${attrs({ "data-tip": t("common.details") })}>#${id}</button>`;
    },
    /** Keyboard key hint. */
    kbd(keys) {
      return `<kbd class="kbd">${esc(keys)}</kbd>`;
    },
    /** Status note (info | success | caution | critical) with icon; critical uses the reserved color. */
    note(tone, text) {
      const ic = { info: "info", success: "circle-check", caution: "triangle-alert", critical: "octagon-alert" }[tone];
      return `<p class="note note-${tone}">${icon(ic)}<span>${esc(text)}</span></p>`;
    },
    /** Empty state with one action. */
    empty({ icon: ic = "radar", title, body, action }) {
      return `<div class="empty">${icon(ic, "empty-icon")}<p class="ts-subheading">${esc(title)}</p>${body ? `<p class="ts-body-sm ts-muted">${esc(body)}</p>` : ""}${action || ""}</div>`;
    },
    /** Skeleton line placeholder. */
    skeleton(width = "100%", height = "0.9em") {
      return `<span class="mo-skeleton" style="display:block;width:${width};height:${height}"></span>`;
    },
    /** Segmented control (single choice). */
    segmented(name, options, value) {
      return `<div class="segmented" role="radiogroup">${options
        .map((o) => `<button type="button" role="radio" class="seg mo-press" aria-checked="${o.value === value}" data-seg="${name}" data-value="${esc(o.value)}">${o.icon ? icon(o.icon) : ""}<span>${esc(o.label)}</span></button>`)
        .join("")}</div>`;
    },
    /** Tabs (visual only in the lab). */
    tabs(items, active) {
      return `<div class="tabs" role="tablist">${items
        .map((it) => `<button type="button" role="tab" class="tab" aria-selected="${it.id === active}" data-tab="${it.id}">${it.icon ? icon(it.icon) : ""}<span>${esc(it.label)}</span>${it.count != null ? `<span class="tab-count tabular">${num(it.count)}</span>` : ""}</button>`)
        .join("")}</div>`;
    },
    /** Text area with label, hint and counter. */
    textarea({ id, label, hint, placeholder, value = "", rows = 5, error }) {
      return `<div class="field${error ? " field-error" : ""}"><label class="ts-label" for="${id}">${esc(label)}</label>${hint ? `<p class="ts-caption" id="${id}-hint">${esc(hint)}</p>` : ""}<textarea id="${id}" class="input textarea" rows="${rows}" placeholder="${esc(placeholder)}" aria-describedby="${id}-hint">${esc(value)}</textarea><div class="field-foot"><span class="ts-caption field-error-text">${error ? icon("octagon-alert") + esc(error) : ""}</span><span class="ts-caption tabular" data-counter="${id}">${esc(t("assess.counter", { count: num(value.length) }))}</span></div></div>`;
    },
    /** Search input with icon and shortcut hint. */
    search({ placeholder, shortcut = "Ctrl K" }) {
      return `<label class="search">${icon("search")}<input class="input" type="search" placeholder="${esc(placeholder)}" aria-label="${esc(placeholder)}">${shortcut ? ui.kbd(shortcut) : ""}</label>`;
    },
  };

  /** Pick the main fields of a ranked risk with its domain index. */
  function rankedRisks(assessment) {
    return assessment.ranked_risks.map((r, k) => ({ ...r, i: domainIndex(r.domain), rank: k + 1 }));
  }

  /** Similar incidents flattened (incident fields + score). */
  function similar(assessment) {
    return assessment.similar_incidents.map((s) => ({ ...s.incident, score: s.score, i: domainIndex(s.incident.risk?.domain) }));
  }

  /** Mitigations grouped by top domain, in ranked order. */
  function mitigations(assessment) {
    return rankedRisks(assessment)
      .filter((r) => assessment.mitigations[r.domain])
      .map((r) => ({ ...r, items: assessment.mitigations[r.domain] }));
  }

  /** Render inline Markdown-ish chat text: **bold**, `code`, (incident ids) to citation chips, bullet lists. */
  function richText(text) {
    const lines = esc(text).split("\n");
    let html = "";
    let inList = false;
    for (const line of lines) {
      const bullet = /^\s*[-*] (.*)/.exec(line);
      let body = (bullet ? bullet[1] : line)
        .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
        .replace(/\*(.+?)\*/g, "<em>$1</em>")
        .replace(/`([^`]+)`/g, '<code class="ts-code">$1</code>')
        .replace(/\((\d{1,4})\)/g, (_, id) => ui.cite(id));
      if (bullet) {
        if (!inList) html += "<ul>";
        inList = true;
        html += `<li>${body}</li>`;
      } else {
        if (inList) html += "</ul>";
        inList = false;
        if (body.trim()) html += `<p>${body}</p>`;
      }
    }
    return html + (inList ? "</ul>" : "");
  }

  window.LabCore = { state, esc, t, num, pct, date, domainIndex, level, icon, attrs, ui, rankedRisks, similar, mitigations, richText, pseudo };
})();
