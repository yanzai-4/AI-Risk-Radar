// Builds AI-Risk-Radar.pptx: the 15-minute class presentation.
// Google Slides friendly by design: 16:9, Google Fonts only (Host Grotesk, JetBrains Mono, the
// app's own type), PNG/JPEG images only, every diagram and chart drawn from native shapes (so it
// stays editable after import), no gradients, no native chart objects, speaker notes per slide.
// Run `node build-assets.mjs` first; it renders assets/build/.
const path = require("node:path");
const fs = require("node:fs");
const pptxgen = require("pptxgenjs");
const sharp = require("sharp");

const ROOT = __dirname;
const A = (...p) => path.join(ROOT, "assets", "build", ...p);
const SCREEN = (file) => path.join(ROOT, "assets", "screens", file);
const OUT = path.join(ROOT, "AI-Risk-Radar.pptx");

// ---------------------------------------------------------------- design tokens (Frost Teal)
const F = "Host Grotesk";
const M = "JetBrains Mono";
const C = {
  bg: "F7F9FA", surface: "FFFFFF", surface2: "ECF0F2", ink: "1F3038", muted: "5D6B72",
  border: "D5DDE1", borderStrong: "8A979E", accent: "0D7480", accentSoft: "E2EEF0", accentLine: "9CC5CA",
  caution: "A35A00", cautionSoft: "F6ECE0",
  stage: "07171F", stage2: "0D202A", stageText: "EEF2F8", stageMuted: "9BA7BB", stageLine: "22343D", glow: "86C5CC",
  bright: "3FD0C0",
};
// One color per MIT risk domain, exactly as in the app (light pages / dark stage).
const SERIES = ["3B6FD8", "0F8F85", "C08A12", "C2508A", "4F9A3A", "D07A3C", "5F7391"];
const SW = 13.333;
const TOTAL = 24;
const SECTIONS = ["Problem", "Design", "Code", "Demo", "Next"];

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.title = "AI Risk Radar";
pres.subject = "CS5130 final project presentation";
pres.author = "AI Risk Radar team";
pres.theme = { headFontFace: F, bodyFontFace: F };

// ---------------------------------------------------------------- primitives

/** Adds a text box with the deck defaults (no padding, top aligned, body font). */
function text(slide, value, o) {
  slide.addText(value, { fontFace: F, color: C.ink, margin: 0, valign: "top", isTextBox: true, fit: "none", ...o });
}

/** Adds a rounded (or square) rectangle; returns nothing. */
function box(slide, { x, y, w, h, fill = C.surface, line = C.border, lineW = 1, radius = 0.08, dash, transparency, name }) {
  slide.addShape(radius ? pres.shapes.ROUNDED_RECTANGLE : pres.shapes.RECTANGLE, {
    x, y, w, h,
    fill: fill ? { color: fill, transparency: transparency ?? 0 } : { type: "none" },
    line: line ? { color: line, width: lineW, dashType: dash || "solid" } : { type: "none" },
    rectRadius: radius || undefined,
    objectName: name,
  });
}

/** Adds a straight connector with an optional arrow head at the end. */
function arrow(slide, x1, y1, x2, y2, { color = C.borderStrong, w = 1.25, dash, head = "triangle", tail } = {}) {
  const flipH = x2 < x1;
  const flipV = y2 < y1;
  slide.addShape(pres.shapes.LINE, {
    x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1) || 0.001, h: Math.abs(y2 - y1) || 0.001,
    flipH, flipV,
    line: { color, width: w, dashType: dash || "solid", endArrowType: head || undefined, beginArrowType: tail || undefined },
  });
}

/** Adds a lucide icon (pre-rendered PNG) of a given color at x, y. */
function icon(slide, name, x, y, size, color = "teal") {
  slide.addImage({ path: A("icons", `${name}-${color}.png`), x, y, w: size, h: size, altText: name });
}

/** Adds an icon centred in a filled circle (the deck's recurring motif). */
function iconDot(slide, name, x, y, d, { fill = C.accentSoft, color = "teal", line } = {}) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: line ? { color: line, width: 1 } : { type: "none" } });
  const s = d * 0.52;
  icon(slide, name, x + (d - s) / 2, y + (d - s) / 2, s, color);
}

/** Crops an image by fractions of its size and returns base64 data plus pixel size. */
async function cropped(file, crop) {
  const img = sharp(SCREEN(file));
  const meta = await img.metadata();
  let buf;
  let w = meta.width;
  let h = meta.height;
  if (crop) {
    const left = Math.round(crop[0] * meta.width);
    const top = Math.round(crop[1] * meta.height);
    w = Math.round((crop[2] - crop[0]) * meta.width);
    h = Math.round((crop[3] - crop[1]) * meta.height);
    buf = await img.extract({ left, top, width: w, height: h }).jpeg({ quality: 90, chromaSubsampling: "4:4:4" }).toBuffer();
  } else {
    buf = fs.readFileSync(SCREEN(file));
  }
  return { data: "image/jpeg;base64," + buf.toString("base64"), w, h };
}

/** Places a screenshot inside a box (contain fit, aligned), with an optional hairline frame.
 *  cover: trims the crop to the box aspect (no letterbox); matte: fills the box behind with the
 *  image's own corner color so a letterboxed screenshot reads as one panel. */
async function shot(slide, file, { x, y, w, h, crop, align = "center", valign = "middle", frame = C.border, alt, cover = false, matte = false }) {
  let region = crop;
  if (cover) {
    const meta = await sharp(SCREEN(file)).metadata();
    const [l, t, r, b] = crop || [0, 0, 1, 1];
    const pw = (r - l) * meta.width;
    const ph = (b - t) * meta.height;
    const target = w / h;
    if (pw / ph > target) {
      const nw = (ph * target) / meta.width;
      const cx = (l + r) / 2;
      region = [cx - nw / 2, t, cx + nw / 2, b];
    } else {
      const nh = pw / target / meta.height;
      const cy = (t + b) / 2;
      region = [l, cy - nh / 2, r, cy + nh / 2];
    }
  }
  const im = await cropped(file, region);
  if (matte) {
    const raw = Buffer.from(im.data.split(",")[1], "base64");
    const { data } = await sharp(raw).extract({ left: 3, top: 3, width: 1, height: 1 }).raw().toBuffer({ resolveWithObject: true });
    const hex = [...data.slice(0, 3)].map((v) => v.toString(16).padStart(2, "0")).join("").toUpperCase();
    slide.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: hex }, line: frame ? { color: frame, width: 0.75 } : { type: "none" } });
  }
  const r = im.w / im.h;
  let iw = w;
  let ih = w / r;
  if (ih > h) { ih = h; iw = h * r; }
  const ix = align === "left" ? x : align === "right" ? x + w - iw : x + (w - iw) / 2;
  const iy = valign === "top" ? y : valign === "bottom" ? y + h - ih : y + (h - ih) / 2;
  slide.addImage({ data: im.data, x: ix, y: iy, w: iw, h: ih, altText: alt || file });
  if (frame && !matte) {
    slide.addShape(pres.shapes.RECTANGLE, { x: ix, y: iy, w: iw, h: ih, fill: { type: "none" }, line: { color: frame, width: 0.75 } });
  }
  return { x: ix, y: iy, w: iw, h: ih };
}

/** A text run that is a hyperlink. */
function link(value, url, options = {}) {
  return [{ text: value, options: { hyperlink: { url }, ...options } }];
}

// ---------------------------------------------------------------- slide chrome

/** Creates a slide with the light (dot grid) or dark (contour stage) background. */
function newSlide(kind) {
  const s = pres.addSlide();
  s.background = { path: A(kind === "galaxy" ? "bg-galaxy.png" : kind === "dark" ? "bg-stage.png" : "bg-light.png") };
  return s;
}

/** Kicker + assertion title + section rail + footer: the frame of every content slide. */
function chrome(s, { n, section, kicker, title, dark = false }) {
  const ink = dark ? C.stageText : C.ink;
  const muted = dark ? C.stageMuted : C.muted;
  text(s, kicker.toUpperCase(), { x: 0.6, y: 0.42, w: 6.5, h: 0.25, fontFace: M, fontSize: 10.5, bold: true, color: dark ? C.glow : C.accent, charSpacing: 1.5 });
  text(s, title, { x: 0.6, y: 0.72, w: 12.1, h: 0.75, fontSize: 30, bold: true, color: ink, valign: "middle" });
  // Section rail, styled like the app's process rail: a dot per section, the current one lit.
  const x0 = 8.0;
  const step = 0.95;
  SECTIONS.forEach((label, i) => {
    const x = x0 + i * step;
    const on = i === section;
    const done = i < section;
    s.addShape(pres.shapes.OVAL, {
      x, y: 0.475, w: 0.11, h: 0.11,
      fill: { color: on ? (dark ? C.bright : C.accent) : done ? (dark ? C.glow : C.accentLine) : dark ? C.stage : C.bg },
      line: { color: on ? (dark ? C.bright : C.accent) : dark ? C.stageMuted : C.borderStrong, width: 0.75 },
    });
    text(s, label, { x: x + 0.17, y: 0.42, w: 0.8, h: 0.22, fontFace: M, fontSize: 9, bold: on, color: on ? ink : muted, valign: "middle" });
  });
  text(s, "AI Risk Radar", { x: 0.6, y: 7.05, w: 3, h: 0.22, fontFace: M, fontSize: 9, color: muted });
  text(s, `${String(n).padStart(2, "0")} / ${TOTAL}`, { x: 11.13, y: 7.05, w: 1.6, h: 0.22, fontFace: M, fontSize: 9, color: muted, align: "right" });
}

/** Small mono uppercase label (used for captions above groups). */
function label(s, value, x, y, w, color = C.muted) {
  text(s, value.toUpperCase(), { x, y, w, h: 0.22, fontFace: M, fontSize: 9, bold: true, color, charSpacing: 1 });
}

/** A pill-shaped chip with mono text. */
function chip(s, value, x, y, w, { fill = C.accentSoft, color = C.accent, line = null, size = 10, h = 0.32, bold = false } = {}) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: h / 2, fill: { color: fill }, line: line ? { color: line, width: 0.75 } : { type: "none" } });
  text(s, value, { x, y, w, h, fontFace: M, fontSize: size, color, bold, align: "center", valign: "middle" });
}

// ---------------------------------------------------------------- tiny Python highlighter

const PY_KEYWORDS = new Set(["class", "def", "return", "with", "if", "else", "for", "in", "import", "from", "as", "lambda", "assert", "not", "and", "None", "True", "False", "self"]);
const CODE = { text: "E6EDF5", kw: "7EA6FF", str: "F3C64F", com: "7F8EA3", dec: "3FD0C0", name: "8FDC7A", num: "FFB27A" };

/** Turns Python source into pptxgenjs text runs with app-stage syntax colors. */
function pyRuns(src, size) {
  const runs = [];
  const lines = src.split("\n");
  lines.forEach((line, li) => {
    const re = /(#.*$)|("""[^"]*"""|"[^"]*"|'[^']*')|(@\w+(?:\.\w+)*)|(\b\d[\d_.]*\b)|(\b[A-Za-z_]\w*\b)|(\s+)|(.)/g;
    let m;
    let prev = "";
    const parts = [];
    while ((m = re.exec(line))) {
      const [tok, com, str, dec, num, word] = m;
      let color = CODE.text;
      let italic = false;
      if (com) {
        const tag = /normal|edge|invalid/.exec(com);
        color = tag ? { normal: CODE.dec, edge: CODE.str, invalid: "F48FBF" }[tag[0]] : CODE.com;
        italic = !tag;
      }
      else if (str) { color = str.startsWith('"""') ? CODE.com : CODE.str; italic = str.startsWith('"""'); }
      else if (dec) color = CODE.dec;
      else if (num) color = CODE.num;
      else if (word) {
        if (PY_KEYWORDS.has(word)) color = CODE.kw;
        else if (prev === "class" || prev === "def") color = CODE.name;
      }
      if (word) prev = word;
      parts.push({ text: tok, options: { color, italic, fontFace: M, fontSize: size } });
    }
    if (!parts.length) parts.push({ text: " ", options: { fontFace: M, fontSize: size } });
    parts[parts.length - 1].options.breakLine = li < lines.length - 1;
    runs.push(...parts);
  });
  return runs;
}

/** A dark code card in the app's stage colors with a file tab. */
function codeCard(s, { x, y, w, h, file, src, size = 11 }) {
  box(s, { x, y, w, h, fill: C.stage, line: C.stage, radius: 0.12 });
  text(s, file, { x: x + 0.3, y: y + 0.18, w: w - 0.6, h: 0.24, fontFace: M, fontSize: 9.5, color: C.glow });
  s.addShape(pres.shapes.LINE, { x: x + 0.3, y: y + 0.52, w: w - 0.6, h: 0, line: { color: C.stageLine, width: 0.75 } });
  text(s, pyRuns(src, size), { x: x + 0.3, y: y + 0.66, w: w - 0.6, h: h - 0.8, lineSpacingMultiple: 1.12, color: CODE.text });
}

// ================================================================= slide helpers

/** A numbered circle used as a step marker. */
function numDot(s, n, x, y, d, { fill = C.accent, color = "FFFFFF", size = 13 } = {}) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { type: "none" } });
  text(s, String(n), { x, y, w: d, h: d, fontFace: M, fontSize: size, bold: true, color, align: "center", valign: "middle" });
}

/** A white card: icon, plain-language title, optional code name, body text and an optional "where you see it" footer. */
function explainCard(s, { x, y, w, h, ic, head, code, body, foot, bodySize = 12, headSize = 15, iconD = 0.56 }) {
  box(s, { x, y, w, h, fill: C.surface, line: C.border, radius: 0.1 });
  iconDot(s, ic, x + 0.2, y + 0.2, iconD);
  const tx = x + 0.2 + iconD + 0.18;
  const tw = x + w - tx - 0.12;
  text(s, head, { x: tx, y: y + 0.16, w: tw, h: 0.34, fontSize: headSize, bold: true, valign: "middle" });
  if (code) text(s, code, { x: tx, y: y + 0.5, w: tw, h: 0.24, fontFace: M, fontSize: 9, color: C.accent });
  const by = y + 0.2 + iconD + 0.14;
  text(s, body, { x: x + 0.22, y: by, w: w - 0.44, h: y + h - by - (foot ? 0.5 : 0.12), fontSize: bodySize, color: C.ink });
  if (foot) {
    icon(s, "mouse-pointer-click", x + 0.22, y + h - 0.38, 0.2, "teal");
    text(s, foot, { x: x + 0.5, y: y + h - 0.44, w: w - 0.7, h: 0.32, fontSize: 10.5, color: C.muted, valign: "middle" });
  }
}

/** Adds a native table: tinted header row, white body rows, hairline borders. Cells are strings or { text, mono, bold, color, size }. */
function table(s, rows, { x, y, w, colW, rowH, fontSize = 10.5 }) {
  const data = rows.map((r, i) => r.map((cell) => {
    const c = typeof cell === "string" ? { text: cell } : cell;
    const head = i === 0;
    return {
      text: c.text,
      options: {
        fontFace: c.mono ? M : F,
        fontSize: head ? fontSize - 0.5 : c.size || fontSize,
        bold: head || !!c.bold,
        color: head ? C.accent : c.color || C.ink,
        fill: { color: head ? C.accentSoft : C.surface },
        valign: "middle",
        margin: [0.05, 0.1, 0.05, 0.1],
      },
    };
  }));
  s.addTable(data, { x, y, w, colW, rowH, border: { type: "solid", pt: 0.75, color: C.border } });
}

// ================================================================= slides

/** Slide 1: title over the real incident galaxy. */
async function slideTitle() {
  const s = newSlide("galaxy");
  s.addImage({ path: A("logo.png"), x: 0.8, y: 1.15, w: 0.62, h: 0.62, altText: "AI Risk Radar logo" });
  text(s, "CS5130  ·  FINAL PROJECT", { x: 1.6, y: 1.29, w: 5, h: 0.34, fontFace: M, fontSize: 12, bold: true, color: C.glow, charSpacing: 1, valign: "middle" });
  text(s, "AI Risk Radar", { x: 0.8, y: 2.15, w: 7.5, h: 1.2, fontSize: 64, bold: true, color: C.stageText, valign: "middle" });
  text(s, "See how AI products like yours already failed, before you launch.", { x: 0.8, y: 3.4, w: 6.6, h: 1.0, fontSize: 24, color: C.stageMuted });
  const chips = [["1,832", "real AI failures"], ["7", "types of risk"], ["2,124", "known fixes"]];
  chips.forEach(([num, lab], i) => {
    const x = 0.8 + i * 2.15;
    box(s, { x, y: 4.75, w: 1.95, h: 0.95, fill: C.stage2, line: C.stageLine, radius: 0.1, transparency: 10 });
    text(s, num, { x: x + 0.2, y: 4.85, w: 1.6, h: 0.45, fontFace: M, fontSize: 22, bold: true, color: C.stageText });
    text(s, lab, { x: x + 0.2, y: 5.3, w: 1.7, h: 0.28, fontSize: 11.5, color: C.stageMuted });
  });
  text(s, link("riskradar.ryan-yan.site", "https://riskradar.ryan-yan.site"), { x: 0.8, y: 6.55, w: 5, h: 0.3, fontFace: M, fontSize: 12, color: C.glow });
  text(s, "Each dot is one real incident. Similar stories sit close together; the color shows the type of risk.", { x: 5.3, y: 6.95, w: 7.5, h: 0.3, fontSize: 9.5, color: C.stageMuted, align: "right" });
  s.addNotes(`[Speaker A · 0:00-0:20]
Hi, we are presenting AI Risk Radar. Every dot behind us is one real case where an AI system caused harm, 1,832 in total. Cases that tell a similar story sit close together, and the color shows the type of risk.
In one sentence: you describe the AI product you plan to launch, and we show you how similar products already failed, and what to do about it.`);
}

/** Slide 2: the hook, incidents per year, and what an incident is. */
async function slideHook() {
  const s = newSlide("dark");
  chrome(s, { n: 2, section: 0, dark: true, kicker: "01 · The problem", title: "AI failures are piling up in public" });
  await shot(s, "trends-stage.jpg", { x: 0.6, y: 1.95, w: 8.6, h: 3.3, frame: C.stageLine, valign: "top", alt: "Incidents per year, one dot per incident, 2012 to 2026" });
  text(s, "Each dot is one incident, placed in the year it became public. 2026 is not over yet.", { x: 0.6, y: 5.4, w: 8.6, h: 0.28, fontSize: 11, color: C.stageMuted });
  box(s, { x: 0.6, y: 5.85, w: 8.6, h: 0.95, fill: C.stage2, line: C.stageLine, radius: 0.1 });
  text(s, [
    { text: "What is an AI incident?  ", options: { bold: true, color: C.stageText } },
    { text: "A real event where an AI system caused harm, or nearly did, and the news reported it. Example: a chatbot that gave dangerous medical advice.", options: { color: C.stageMuted } },
  ], { x: 0.85, y: 5.85, w: 8.1, h: 0.95, fontSize: 12.5, valign: "middle" });
  text(s, "59×", { x: 9.75, y: 1.8, w: 3, h: 1.05, fontFace: M, fontSize: 60, bold: true, color: C.bright });
  text(s, "more incidents became public in 2025 than in 2012 (8 → 474)", { x: 9.75, y: 2.9, w: 3, h: 0.8, fontSize: 14, color: C.stageText });
  s.addShape(pres.shapes.LINE, { x: 9.75, y: 3.95, w: 2.95, h: 0, line: { color: C.stageLine, width: 1 } });
  text(s, "1,832", { x: 9.75, y: 4.2, w: 3, h: 1.05, fontFace: M, fontSize: 54, bold: true, color: C.stageText });
  text(s, "incidents in the AI Incident Database, a public collection built from 7,379 news reports", { x: 9.75, y: 5.25, w: 3, h: 1.1, fontSize: 14, color: C.stageMuted });
  s.addNotes(`[Speaker A · 0:20-0:50]
This chart is from our Trends page. Each dot is one AI incident, placed in the year it became public. An incident is a real event where an AI system caused harm or nearly did, for example a chatbot giving dangerous medical advice.
In 2012 there were 8. In 2025 there were 474, about 59 times more. Most of these failures repeat a pattern that already happened somewhere else.
One caveat: the year is when a case became public, so the chart also reflects media attention.`);
}

/** Slide 3: why teams cannot use that history, and who it is for. */
async function slideGap() {
  const s = newSlide("light");
  chrome(s, { n: 3, section: 0, kicker: "01 · The problem", title: "Teams can't easily learn from those past failures" });
  // Left: the builder's question.
  box(s, { x: 0.6, y: 1.8, w: 4.6, h: 3.05, fill: C.stage, line: C.stage, radius: 0.14 });
  icon(s, "quote", 0.95, 2.1, 0.5, "glow");
  text(s, "We launch a hospital triage chatbot next month. What could go wrong?", { x: 0.95, y: 2.75, w: 3.95, h: 1.4, fontSize: 21, italic: true, color: C.stageText });
  text(s, "A product manager, the week before launch", { x: 0.95, y: 4.3, w: 3.9, h: 0.3, fontSize: 11.5, color: C.stageMuted });
  // Right: three obstacles, in plain words.
  const rows = [
    ["list-checks", "Checklists are one-size-fits-all", "A chatbot and a self-driving car get the same questions."],
    ["search", "Search needs the exact words", "You only find cases that use the same words you typed."],
    ["layers", "The facts are spread out", "Past failures, risk lists and fixes sit in 33 separate sources."],
  ];
  rows.forEach(([ic, head, sub], i) => {
    const y = 1.8 + i * 1.07;
    box(s, { x: 5.6, y, w: 7.13, h: 0.9, fill: C.surface, line: C.border, radius: 0.1 });
    iconDot(s, ic, 5.8, y + 0.17, 0.56, { fill: C.cautionSoft, color: "warn" });
    text(s, head, { x: 6.6, y: y + 0.14, w: 5.9, h: 0.34, fontSize: 16, bold: true });
    text(s, sub, { x: 6.6, y: y + 0.5, w: 5.9, h: 0.3, fontSize: 13, color: C.muted });
  });
  // Bottom: who it is for, one sentence.
  box(s, { x: 0.6, y: 5.3, w: 12.13, h: 1.3, fill: C.accentSoft, line: null, radius: 0.12 });
  iconDot(s, "users", 0.9, 5.58, 0.74, { fill: C.surface });
  text(s, "Who it is for", { x: 1.95, y: 5.5, w: 6, h: 0.34, fontSize: 16, bold: true, color: C.accent });
  text(s, "Anyone who builds, buys or studies AI: a team before launch, a reviewer checking a vendor, a student who wants to understand AI harm.", { x: 1.95, y: 5.88, w: 10.5, h: 0.55, fontSize: 13.5, color: C.ink });
  s.addNotes(`[Speaker A · 0:50-1:20]
Picture a product manager one week before launching a hospital triage chatbot. They ask: what could go wrong?
Today that is hard to answer. Checklists ask every product the same questions. Incident search only finds cases that use the exact words you typed. And the facts are spread over 33 separate sources: past failures, risk lists, fixes, company ratings.
This matters to anyone who builds, buys or studies AI.`);
}

/** Slide 4: our answer, input to result. */
async function slideAnswer() {
  const s = newSlide("light");
  chrome(s, { n: 4, section: 0, kicker: "01 · Our answer", title: "Our idea: describe your product, get a risk report" });
  await shot(s, "home-filled.jpg", { x: 0.6, y: 1.75, w: 5.0, h: 3.45, crop: [0.215, 0.215, 0.78, 0.795], alt: "Risk check input with the hospital triage description" });
  text(s, "1  You describe your AI product in plain English", { x: 0.6, y: 5.35, w: 5.0, h: 0.3, fontSize: 12.5, color: C.muted, align: "center" });
  arrow(s, 5.78, 3.47, 6.42, 3.47, { color: C.accent, w: 2.25 });
  await shot(s, "result-top.jpg", { x: 6.6, y: 1.75, w: 6.13, h: 3.45, alt: "Result: AI summary over the incident star map" });
  text(s, "2  About 15 seconds later, you get a report", { x: 6.6, y: 5.35, w: 6.13, h: 0.3, fontSize: 12.5, color: C.muted, align: "center" });
  const outs = [
    ["gauge", "A score for 7 risk types"],
    ["file-search", "The most similar real failures"],
    ["message-square-quote", "A summary that cites sources"],
    ["shield-check", "Fixes for the top 3 risks"],
  ];
  outs.forEach(([ic, lab], i) => {
    const x = 0.6 + i * 3.08;
    box(s, { x, y: 6.0, w: 2.88, h: 0.66, fill: C.accentSoft, line: null, radius: 0.33 });
    icon(s, ic, x + 0.22, 6.15, 0.36, "teal");
    text(s, lab, { x: x + 0.7, y: 6.0, w: 2.1, h: 0.66, fontSize: 12, bold: true, color: C.accent, valign: "middle" });
  });
  s.addNotes(`[Speaker A · 1:20-1:40]
So we built AI Risk Radar. You type one paragraph about your product. About 15 seconds later you get four things: a score for each of 7 risk types, the most similar real failures, a short summary where every claim links to a real incident, and fixes for the top three risks. No sign-up, no API key.
Next: how it is built.`);
}

/** Slide 5: the five layers, in plain words. */
async function slideArchitecture() {
  const s = newSlide("light");
  chrome(s, { n: 5, section: 1, kicker: "02 · Architecture", title: "The big picture: five layers, top to bottom" });
  const X = 2.45;
  const W = 7.85;
  const rowH = 0.74;
  const rows = [1.7, 2.75, 3.8, 4.85, 5.9];
  // Layer names on the left: plain name plus what it means.
  [["Website", "what you see"], ["Server", "takes requests"], ["Features", "the logic"], ["Helpers", "shared skills"], ["Storage", "the data"]].forEach(([h, sub], i) => {
    text(s, h, { x: 0.6, y: rows[i] + 0.1, w: 1.7, h: 0.3, fontSize: 14, bold: true, color: C.accent });
    text(s, sub, { x: 0.6, y: rows[i] + 0.42, w: 1.7, h: 0.25, fontSize: 10.5, color: C.muted });
  });
  // Row 1: website.
  box(s, { x: X, y: rows[0], w: W, h: rowH, fill: C.surface, line: C.accent, lineW: 1.25 });
  text(s, "React web app", { x: X + 0.25, y: rows[0] + 0.1, w: 3.6, h: 0.3, fontSize: 14, bold: true });
  text(s, "The pages, charts and chat window in your browser", { x: X + 0.25, y: rows[0] + 0.42, w: 5.4, h: 0.25, fontSize: 10.5, color: C.muted });
  chip(s, "AWS Amplify", X + W - 1.75, rows[0] + 0.21, 1.5, { size: 9.5 });
  // Row 2: server.
  box(s, { x: X, y: rows[1], w: W, h: rowH, fill: C.surface, line: C.border });
  text(s, "FastAPI server", { x: X + 0.25, y: rows[1] + 0.1, w: 3.6, h: 0.3, fontSize: 14, bold: true });
  text(s, "33 web addresses the website calls · answers in JSON · limits AI use per visitor", { x: X + 0.25, y: rows[1] + 0.42, w: 7.3, h: 0.25, fontSize: 10.5, color: C.muted });
  // Row 3: features (service classes).
  const sw = (W - 0.3 * 3) / 4;
  [["Risk check", "RiskAssessmentService"], ["Similar cases", "SimilarIncidentSearch"], ["Chat assistant", "ChatAgent"], ["Statistics", "AnalyticsService"]].forEach(([n, code], i) => {
    const x = X + i * (sw + 0.3);
    box(s, { x, y: rows[2], w: sw, h: rowH, fill: C.surface, line: C.border });
    text(s, n, { x: x + 0.12, y: rows[2] + 0.1, w: sw - 0.2, h: 0.3, fontSize: 12.5, bold: true });
    text(s, code, { x: x + 0.12, y: rows[2] + 0.44, w: sw - 0.16, h: 0.22, fontFace: M, fontSize: 8, color: C.muted });
  });
  // Row 4: helpers (engines).
  [["Text → numbers", "Embedder"], ["Risk-type guesser", "Classifier"], ["AI writer", "LLM runner"], ["Quick memory", "Cache"]].forEach(([n, code], i) => {
    const x = X + i * (sw + 0.3);
    box(s, { x, y: rows[3], w: sw, h: rowH, fill: C.accentSoft, line: null });
    text(s, n, { x: x + 0.12, y: rows[3] + 0.1, w: sw - 0.2, h: 0.3, fontSize: 12, bold: true, color: C.accent });
    text(s, code, { x: x + 0.12, y: rows[3] + 0.44, w: sw - 0.16, h: 0.22, fontFace: M, fontSize: 8, color: C.ink });
  });
  // Row 5: storage.
  const tw = (W - 0.3 * 2) / 3;
  [["MySQL", "the main records"], ["Qdrant", "search by meaning"], ["Neo4j", "who is connected"]].forEach(([n, d], i) => {
    const x = X + i * (tw + 0.3);
    box(s, { x, y: rows[4], w: tw, h: rowH, fill: C.stage, line: null });
    icon(s, "database", x + 0.15, rows[4] + 0.2, 0.34, "glow");
    text(s, n, { x: x + 0.6, y: rows[4] + 0.1, w: tw - 0.7, h: 0.3, fontSize: 14, bold: true, color: C.stageText });
    text(s, d, { x: x + 0.6, y: rows[4] + 0.42, w: tw - 0.7, h: 0.25, fontSize: 10.5, color: C.stageMuted });
  });
  for (let i = 0; i < 4; i++) arrow(s, X + W / 2, rows[i] + rowH + 0.02, X + W / 2, rows[i + 1] - 0.02, { color: C.borderStrong });
  text(s, "requests and answers as JSON", { x: X + W / 2 + 0.12, y: rows[0] + rowH + 0.04, w: 3, h: 0.24, fontFace: M, fontSize: 9, color: C.muted });
  // Right: the offline data loader.
  const PX = 10.55;
  box(s, { x: PX, y: rows[0], w: 2.18, h: 3.85, fill: C.surface, line: C.border, dash: "dash" });
  icon(s, "workflow", PX + 0.2, rows[0] + 0.2, 0.42, "teal");
  text(s, "Data loader", { x: PX + 0.2, y: rows[0] + 0.72, w: 1.85, h: 0.3, fontSize: 14, bold: true });
  text(s, "Runs ahead of time, not per visit. Downloads 33 public sources, cleans them with pandas, fills all three databases.", { x: PX + 0.2, y: rows[0] + 1.08, w: 1.85, h: 1.45, fontSize: 11, color: C.muted });
  chip(s, "18 steps", PX + 0.2, rows[0] + 2.62, 1.5, { size: 9.5 });
  chip(s, "safe to re-run", PX + 0.2, rows[0] + 3.04, 1.5, { size: 9.5 });
  arrow(s, PX + 1.09, rows[0] + 3.87, PX + 1.09, rows[4] + 0.3, { color: C.accent, w: 1.5 });
  arrow(s, PX + 1.09, rows[4] + 0.37, X + W + 0.03, rows[4] + 0.37, { color: C.accent, w: 1.5 });
  s.addNotes(`[Speaker A · 1:40-2:15]
Here is the whole system on one page. A request travels from top to bottom.
At the top is the website you see. When you click something, it sends a request to our server, built with FastAPI. The server itself does not think; it hands the work to one of four features: the risk check, finding similar cases, the chat assistant and statistics. The features share four helpers, and all data lives in three databases.
On the right, a separate loader fills those databases ahead of time. The next two slides explain every box.`);
}

/** Slide 6: the four features (service classes), one card each. */
async function slideFeatures() {
  const s = newSlide("light");
  chrome(s, { n: 6, section: 1, kicker: "02 · Architecture · Features", title: "Four features do the real work" });
  const cards = [
    ["gauge", "Risk check", "RiskAssessmentService",
      "Builds the whole report for one description. It gets the 10 closest incidents from “Similar cases”, asks the risk-type guesser for its opinion, combines both into 7 scores, lets the AI writer draft a summary, and adds fixes for the top 3 risks.",
      "Home page → Check risks → result page"],
    ["scan-search", "Similar cases", "SimilarIncidentSearch",
      "Finds past incidents that mean the same thing as your text, even when the words differ. It turns the text into numbers, asks Qdrant for the closest matches, then reads their titles, dates and companies from MySQL.",
      "“Closest incidents” on the result page; the chat's search tool"],
    ["message-circle", "Chat assistant", "ChatAgent",
      "Answers free questions. It first decides which tools to use, runs them at the same time, then writes an answer that may cite only incidents the tools really found. Slide 12 shows the steps.",
      "“Ask” in the top bar, “Ask about this” on a result, company pages"],
    ["chart-column", "Statistics", "AnalyticsService",
      "Counts incidents with pandas: per year, per risk type, per company. It reads the incident table from MySQL once, keeps it in memory until the data changes, and builds every chart from that copy. Slide 18 shows the pandas steps.",
      "Trends page, Companies pages, the chat's statistics tool"],
  ];
  const w = (12.13 - 0.3) / 2;
  const h = 2.45;
  cards.forEach(([ic, head, code, body, foot], i) => {
    const x = 0.6 + (i % 2) * (w + 0.3);
    const y = 1.7 + Math.floor(i / 2) * (h + 0.2);
    explainCard(s, { x, y, w, h, ic, head, code, body, foot });
  });
  s.addNotes(`[Speaker A · 2:15-2:55]
These four features are four service classes in our code.
The risk check builds the whole report: it combines similar cases with our model's guess into scores, then adds a summary and fixes.
Similar cases finds incidents with the same meaning even when the words differ.
The chat assistant answers questions with tools and cites its sources; you open it from the Ask buttons.
Statistics uses pandas to count incidents for the Trends and Companies pages; we show the exact pandas steps later.`);
}

/** Slide 7: the four helpers (engines) and the three databases. */
async function slideHelpers() {
  const s = newSlide("light");
  chrome(s, { n: 7, section: 1, kicker: "02 · Architecture · Helpers and storage", title: "Helpers and databases, in plain words" });
  label(s, "Helpers: skills the features share", 0.6, 1.72, 6);
  const helpers = [
    ["binary", "Text → numbers", "Embedder", "A small AI model (bge-small) on our own server turns any text into 384 numbers. Similar meaning gives similar numbers."],
    ["brain", "Risk-type guesser", "Classifier", "Learned from 1,496 incidents that people labeled. Reads a text and gives a chance for each of the 7 risk types."],
    ["sparkles", "AI writer", "LLM runner", "Our only door to OpenAI. Forces a fixed answer format, retries on errors, and uses a template if the AI is down."],
    ["memory-stick", "Quick memory", "Cache", "Remembers recent results, so a repeated request is instant. AI answers are also saved in MySQL."],
  ];
  const hw = (12.13 - 0.3 * 3) / 4;
  helpers.forEach(([ic, head, code, body], i) => {
    explainCard(s, { x: 0.6 + i * (hw + 0.3), y: 2.02, w: hw, h: 2.05, ic, head, code, body, bodySize: 11, headSize: 13.5, iconD: 0.46 });
  });
  label(s, "Storage: three databases, one job each", 0.6, 4.35, 6);
  const stores = [
    ["database", "MySQL", "the main records", "Every incident, news report, company and fix, in 29 tables. Each change is logged, and nothing is ever truly deleted, only marked."],
    ["scan-search", "Qdrant", "search by meaning", "Holds the 384-number version of every incident and fix, and quickly finds the ones closest to your text."],
    ["network", "Neo4j", "who is connected", "A network of incidents and companies: who built the AI, who used it, who was harmed. Used to find related incidents."],
  ];
  const sw = (12.13 - 0.3 * 2) / 3;
  stores.forEach(([ic, head, code, body], i) => {
    explainCard(s, { x: 0.6 + i * (sw + 0.3), y: 4.65, w: sw, h: 2.1, ic, head, code, body, bodySize: 11.5, iconD: 0.5 });
  });
  s.addNotes(`[Speaker A · 2:55-3:35]
Under the features sit four helpers. The first turns text into 384 numbers, so texts with similar meaning get similar numbers; that is what makes search by meaning possible. The second is our trained risk-type guesser. The third is the only way our code talks to OpenAI, with a fixed answer format and a backup template. The fourth is a cache.
Data lives in three databases, each with one job: MySQL keeps the records and a history of every change, Qdrant finds the closest number versions, and Neo4j stores who is connected to whom.`);
}

/** Slide 8: the six-step risk check and how a score is made. */
async function slideFlow() {
  const s = newSlide("dark");
  chrome(s, { n: 8, section: 1, dark: true, kicker: "02 · How a risk check works", title: "Six steps from your description to fixes" });
  const steps = [
    ["pen-line", "Describe", "You write up to 4,000 characters"],
    ["binary", "Convert", "Text becomes 384 numbers that capture its meaning"],
    ["scan-search", "Search", "Keep the 10 closest of 1,832 incidents"],
    ["gauge", "Score", "Rate each of the 7 risk types (right)"],
    ["message-square-quote", "Explain", "AI writes a summary citing only those 10"],
    ["shield-check", "Fix", "Suggest fixes for the top 3 risks"],
  ];
  const w = 2.0;
  const gap = (12.13 - 6 * w) / 5;
  steps.forEach(([ic, head, sub], i) => {
    const x = 0.6 + i * (w + gap);
    if (i < 5) arrow(s, x + 0.78, 2.07, x + w + gap - 0.02, 2.07, { color: C.stageLine, w: 1.25, head: null });
    s.addShape(pres.shapes.OVAL, { x, y: 1.75, w: 0.64, h: 0.64, fill: { color: C.stage2 }, line: { color: C.bright, width: 1.25 } });
    icon(s, ic, x + 0.16, 1.91, 0.32, "glow");
    text(s, `${i + 1}  ${head}`, { x, y: 2.5, w: w + 0.1, h: 0.32, fontSize: 15, bold: true, color: C.stageText });
    text(s, sub, { x, y: 2.84, w: w + 0.05, h: 0.55, fontSize: 10.5, color: C.stageMuted });
  });
  await shot(s, "res-6.jpg", { x: 0.6, y: 3.6, w: 8.4, h: 3.2, crop: [0.12, 0.205, 0.88, 0.905], frame: C.stageLine, align: "left", alt: "Flow from the description through risk types to fixes" });
  // How a score is made.
  box(s, { x: 9.35, y: 3.6, w: 3.38, h: 3.2, fill: C.stage2, line: C.stageLine, radius: 0.12 });
  label(s, "How each risk score is made", 9.6, 3.8, 3, C.glow);
  text(s, [
    { text: "½ × ", options: { color: C.stageText } },
    { text: "model guess", options: { color: C.bright, bold: true, breakLine: true } },
    { text: "+ ½ × ", options: { color: C.stageText } },
    { text: "similar cases", options: { color: "F3C64F", bold: true } },
  ], { x: 9.6, y: 4.1, w: 3.0, h: 0.8, fontFace: M, fontSize: 15, lineSpacingMultiple: 1.2 });
  text(s, "Model guess: what our trained model thinks your text is about. Similar cases: the risk types of your 10 closest incidents; closer ones count more.", { x: 9.6, y: 4.95, w: 2.95, h: 1.15, fontSize: 11, color: C.stageMuted });
  chip(s, "High ≥ 25%", 9.6, 6.2, 1.35, { fill: C.stage, color: "FF8A80", line: "FF8A80", size: 10 });
  chip(s, "Elevated ≥ 12%", 11.05, 6.2, 1.5, { fill: C.stage, color: "F0A23B", line: "F0A23B", size: 10 });
  s.addNotes(`[Speaker A · 3:35-4:15]
This is what happens when you press Check risks; the app lights up these six steps while it works.
You describe your product. A small AI model turns the text into 384 numbers. We compare them with all 1,832 incidents and keep the 10 closest.
Then each of the 7 risk types gets a score: half from our trained model's guess, half from the risk types of those 10 neighbours, where closer ones count more. 25% or more is High.
Finally the AI writes a summary that may only cite those 10 incidents, and we add fixes for the top three risks.`);
}

/** Slide 9: sockets and plugs: interfaces, the parts that fit them, and the composition root. */
async function slideClasses() {
  const s = newSlide("light");
  chrome(s, { n: 9, section: 1, kicker: "02 · OOP design", title: "The code talks to sockets, not to brands" });
  const cols = [
    ["Embedder", "Protocol", "turn text into numbers", [["FastEmbedEmbedder", "real model"], ["HashingEmbedder", "backup, no internet"], ["CachedEmbedder", "adds memory"]]],
    ["VectorStore", "Protocol", "search by meaning", [["QdrantVectorStore", "Qdrant database"]]],
    ["RiskModel", "Protocol", "guess the risk type", [["SklearnRiskModel", "scikit-learn model"]]],
    ["StructuredOutputPort", "Protocol", "ask the AI writer", [["StructuredOutputRunner", "OpenAI"], ["DisabledStructuredOutput", "backup, no key"]]],
    ["Tool", "ABC", "one chat skill", [["SemanticSearchTool", ""], ["MitigationSearchTool", ""], ["+ 8 more tools", ""]]],
    ["GraphStore", "Protocol", "find connections", [["Neo4jGraphStore", "Neo4j database"], ["LazyGraphStore", "connects when needed"]]],
  ];
  const gap = 0.22;
  const w = (12.13 - gap * (cols.length - 1)) / cols.length;
  const cx = (i) => 0.6 + i * (w + gap) + w / 2;
  // Features bar: the classes that use the sockets.
  box(s, { x: 0.6, y: 1.7, w: 12.13, h: 0.58, fill: C.ink, line: null });
  text(s, [
    { text: "Features  ", options: { bold: true, color: C.stageText } },
    { text: "RiskAssessmentService · ChatAgent · OrganizationService", options: { fontFace: M, fontSize: 10.5, color: C.glow } },
    { text: "   only use the sockets below", options: { color: C.stageMuted } },
  ], { x: 0.85, y: 1.7, w: 11.7, h: 0.58, fontSize: 13, valign: "middle" });
  const pY = 2.68;
  const pH = 1.12;
  const iY = 4.22;
  const iH = 1.3;
  cols.forEach(([name, kind, role, parts], i) => {
    const x = 0.6 + i * (w + gap);
    arrow(s, cx(i), 2.3, cx(i), pY - 0.03, { color: C.borderStrong, w: 1, dash: "dash", head: "arrow" });
    box(s, { x, y: pY, w, h: pH, fill: C.surface, line: C.accent, lineW: 1.25, dash: "dash" });
    text(s, `«${kind}»`, { x, y: pY + 0.08, w, h: 0.22, fontFace: M, fontSize: 8.5, color: C.accent, align: "center" });
    text(s, name, { x, y: pY + 0.3, w, h: 0.34, fontFace: M, fontSize: name.length > 14 ? 9 : 11, bold: true, align: "center", valign: "middle" });
    text(s, role, { x: x + 0.05, y: pY + 0.68, w: w - 0.1, h: 0.36, fontSize: 11, color: C.muted, align: "center", valign: "middle" });
    box(s, { x, y: iY, w, h: iH, fill: C.surface, line: C.border });
    const runs = [];
    parts.forEach(([cls, tag], k) => {
      const last = k === parts.length - 1;
      runs.push({ text: cls, options: { fontFace: M, fontSize: 8, bold: !cls.startsWith("+"), color: cls.startsWith("+") ? C.muted : C.ink, breakLine: !last || !!tag } });
      if (tag) runs.push({ text: tag, options: { fontFace: F, fontSize: 9, color: C.muted, breakLine: !last } });
    });
    text(s, runs, { x: x + 0.06, y: iY + 0.08, w: w - 0.12, h: iH - 0.16, align: "center", valign: "middle", paraSpaceAfter: 2 });
    arrow(s, cx(i), iY - 0.02, cx(i), pY + pH + 0.02, { color: C.accent, w: 1.25, head: "triangle" });
  });
  text(s, "uses", { x: cx(0) + 0.08, y: 2.36, w: 0.8, h: 0.22, fontFace: M, fontSize: 8.5, color: C.muted });
  text(s, "plugs in", { x: cx(0) + 0.08, y: 3.88, w: 1.0, h: 0.22, fontFace: M, fontSize: 8.5, color: C.accent });
  text(s, "Socket = an interface: a list of methods a part must have.   Plug = a class that has those methods.", { x: 0.6, y: 5.6, w: 12.13, h: 0.28, fontSize: 11.5, color: C.muted, align: "center" });
  // Composition root.
  box(s, { x: 0.6, y: 6.0, w: 12.13, h: 0.8, fill: C.accentSoft, line: null, radius: 0.12 });
  icon(s, "plug", 0.85, 6.18, 0.44, "teal");
  text(s, [
    { text: "container.py ", options: { fontFace: M, bold: true, color: C.accent } },
    { text: "is the one place that picks the plug for each socket. Tests plug in fakes with ", options: { color: C.ink } },
    { text: "override()", options: { fontFace: M, bold: true, color: C.accent } },
    { text: ". No OpenAI key or no internet? The backup plug goes in; nothing else changes.", options: { color: C.ink } },
  ], { x: 1.5, y: 6.0, w: 11.0, h: 0.8, fontSize: 12.5, valign: "middle" });
  s.addNotes(`[Speaker B · 4:15-4:50]
Now the design idea behind the code. Think of wall sockets. A feature like the risk check never talks to Qdrant or OpenAI directly. It only knows a socket: an interface that lists what a part must do, for example "turn text into numbers". Any class with those methods fits. That is dependency inversion.
It gives us backups for free: with no OpenAI key, a disabled writer plugs in and the app uses templates; with no internet, a simple offline embedder plugs in. And one file, container.py, decides which plug goes where.`);
}

/** Slide 10: every interface, one row each, plus Protocol versus ABC. */
async function slideInterfaces() {
  const s = newSlide("light");
  chrome(s, { n: 10, section: 1, kicker: "02 · OOP design · Interfaces", title: "Each socket, one by one" });
  const name = (n, kind) => ({ text: [
    { text: n, options: { fontFace: M, fontSize: 10, bold: true, color: C.ink, breakLine: true } },
    { text: `«${kind}»`, options: { fontFace: M, fontSize: 8.5, color: C.accent } },
  ] });
  table(s, [
    ["Socket", "What it promises", "Real part", "Backup or extra"],
    [name("Embedder", "Protocol"), "embed_query(text): turn a text into 384 numbers that capture its meaning", "FastEmbedEmbedder: the bge-small model", "HashingEmbedder: works with no download · CachedEmbedder: remembers recent texts"],
    [name("VectorStore", "Protocol"), "search(numbers, 10): return the closest stored items; also save and soft-delete them", "QdrantVectorStore", "One class serves all 5 collections: incidents, fixes, jobs, attacks, disclosures"],
    [name("RiskModel", "Protocol"), "predict_proba(texts): a chance for each of the 7 risk types", "SklearnRiskModel", "Tests use a tiny fake model"],
    [name("StructuredOutputPort", "Protocol"), "run(question, format): an AI answer, checked against that format", "StructuredOutputRunner: OpenAI with retries and a cache", "DisabledStructuredOutput: no key, so features use templates"],
    [name("Tool", "ABC"), "run(action): evidence for the chat, meaning incidents plus extra data", "10 tools, one per skill (next slide)", "Shared input checks live in the parent class"],
    [name("GraphStore", "Protocol"), "related_incidents(id): incidents that share companies or risk types", "Neo4jGraphStore", "LazyGraphStore: connects on first use, so a Neo4j outage never blocks startup"],
  ], { x: 0.6, y: 1.7, w: 12.13, colW: [2.25, 3.8, 2.75, 3.33], rowH: [0.34, 0.56, 0.56, 0.56, 0.56, 0.56, 0.56], fontSize: 10.5 });
  const boxes = [
    ["Protocol = a promise", "It lists the methods a part must have. Any class that has them fits, no family tree needed, so a fake for tests is just a small class."],
    ["ABC = a parent class with shared code", "ABC means abstract base class. Tool already checks the inputs in run(); each of the 10 tools only writes its own _run()."],
  ];
  const bw = (12.13 - 0.3) / 2;
  boxes.forEach(([head, body], i) => {
    const x = 0.6 + i * (bw + 0.3);
    box(s, { x, y: 5.65, w: bw, h: 1.15, fill: C.accentSoft, line: null, radius: 0.12 });
    text(s, head, { x: x + 0.25, y: 5.75, w: bw - 0.5, h: 0.32, fontSize: 14, bold: true, color: C.accent });
    text(s, body, { x: x + 0.25, y: 6.08, w: bw - 0.5, h: 0.62, fontSize: 11.5, color: C.ink });
  });
  s.addNotes(`[Speaker B · 4:50-5:25]
Here are the six sockets one by one: what each promises, the real part we plug in, and the backup.
Five are Python Protocols. A Protocol is a promise: any class with the right methods fits, without inheriting anything, which makes fakes for tests trivial.
One, Tool, is an ABC, an abstract base class: a parent class with shared code. It already checks a tool's inputs, so each of our ten chat tools only writes its own part.
Note the backups: an offline embedder, a disabled AI writer, and a graph store that connects lazily, so a Neo4j outage never stops the site from starting.`);
}

/** Slide 11: container.py, the composition root, in plain words. */
async function slideContainer() {
  const s = newSlide("light");
  chrome(s, { n: 11, section: 1, kicker: "02 · OOP design · Composition root", title: "container.py: one place builds and connects every part" });
  box(s, { x: 0.6, y: 1.7, w: 12.13, h: 0.66, fill: C.accentSoft, line: null, radius: 0.12 });
  icon(s, "plug", 0.85, 1.81, 0.44, "teal");
  text(s, [
    { text: "Think of a stage manager.  ", options: { bold: true, color: C.accent } },
    { text: "Actors never fetch their own props; one person hands each actor what it needs. Our features never build their own parts; container.py hands them in.", options: { color: C.ink } },
  ], { x: 1.5, y: 1.7, w: 11.0, h: 0.66, fontSize: 12.5, valign: "middle" });
  // Left: what it does, four points.
  const points = [
    ["Builds a part the first time it is needed", "Nothing is created at startup. The first request that needs the risk check builds it, so a database that is down cannot stop the site from starting."],
    ["Builds each part only once", "All visitors share one risk check, one database connection pool, one model. A lock per part stops two requests from building it at the same time."],
    ["Picks the right plug from the settings", "No OpenAI key: the disabled AI writer. Embedding set to “hashing”: the offline embedder. Every AI call also passes the per-visitor limits."],
    ["Swaps parts for tests, cleans up at the end", "Tests call override() to put a fake part in before first use. At shutdown, close() releases connections in reverse order."],
  ];
  points.forEach(([head, body], i) => {
    const y = 2.62 + i * 1.05;
    numDot(s, i + 1, 0.6, y, 0.42, { size: 12 });
    text(s, head, { x: 1.2, y: y - 0.02, w: 5.4, h: 0.32, fontSize: 14, bold: true });
    text(s, body, { x: 1.2, y: y + 0.3, w: 5.45, h: 0.66, fontSize: 11.5, color: C.muted });
  });
  // Right: what one request for the risk check builds.
  codeCard(s, {
    x: 7.0, y: 2.62, w: 5.73, h: 2.95, file: "asking for the risk check builds what it needs, once", size: 10,
    src: `container.assessments          # risk check
├── search                     # similar cases
│   ├── embedder               # text to numbers
│   ├── vector_store           # Qdrant
│   └── db                     # MySQL
├── model_provider             # risk-type guesser
├── checklists
└── llm                        # AI writer + limits
    └── llm_backend            # OpenAI, or disabled`,
  });
  box(s, { x: 7.0, y: 5.75, w: 5.73, h: 1.05, fill: C.surface, line: C.border, radius: 0.12 });
  text(s, [
    { text: "Who uses it: ", options: { bold: true, color: C.accent } },
    { text: "the API creates one container at startup and closes it at shutdown (api/app.py); the command line does the same (cli.py). About 40 parts in total.", options: { color: C.ink } },
  ], { x: 7.25, y: 5.75, w: 5.3, h: 1.05, fontSize: 11.5, valign: "middle" });
  s.addNotes(`[Speaker B · 5:25-6:00]
Who connects all these parts? One file: container.py. Think of a stage manager who hands every actor their props: our features never build their own parts, the container hands them in.
It does four things. It builds a part only when it is first needed, so a database that is down cannot stop the site from starting. It builds each part only once, with a lock so two requests never build it twice. It picks the right plug from the settings, like the disabled AI writer when there is no key. And tests call override to put in a fake part; at shutdown, close releases everything.`);
}

/** Slide 12: the chat assistant: where it is used, its four steps and its ten tools. */
async function slideChat() {
  const s = newSlide("light");
  chrome(s, { n: 12, section: 1, kicker: "02 · Chat assistant (ChatAgent)", title: "How the chat assistant answers a question" });
  // Left: where it is used.
  box(s, { x: 0.6, y: 1.7, w: 3.55, h: 2.45, fill: C.accentSoft, line: null, radius: 0.12 });
  label(s, "Where you open it", 0.85, 1.88, 3, C.accent);
  const entries = [
    ["message-circle", "Ask button, top bar", "any question, from any page"],
    ["file-search", "“Ask about this” on a result", "it already knows your check"],
    ["building-2", "A company page", "a question about that company"],
  ];
  entries.forEach(([ic, head, sub], i) => {
    const y = 2.25 + i * 0.62;
    icon(s, ic, 0.85, y + 0.04, 0.3, "teal");
    text(s, head, { x: 1.3, y, w: 2.75, h: 0.26, fontSize: 12, bold: true });
    text(s, sub, { x: 1.3, y: y + 0.27, w: 2.75, h: 0.24, fontSize: 10.5, color: C.muted });
  });
  // Right: four steps.
  const steps = [
    ["Plan", "The AI picks the tools this question needs. No AI? Simple keyword rules pick them."],
    ["Run", "All chosen tools run at the same time, with one shared time limit. A failed tool only adds a warning."],
    ["Collect", "The incidents found by every tool are merged: duplicates removed, best matches first."],
    ["Answer", "The AI writes the answer and may cite only those incidents. No AI? A list with links."],
  ];
  const x0 = 4.45;
  const sw = (12.73 - x0 - 0.25 * 3) / 4;
  steps.forEach(([head, body], i) => {
    const x = x0 + i * (sw + 0.25);
    box(s, { x, y: 1.7, w: sw, h: 2.45, fill: C.surface, line: C.border, radius: 0.1 });
    numDot(s, i + 1, x + 0.18, 1.88, 0.42, { size: 12 });
    text(s, head, { x: x + 0.7, y: 1.88, w: sw - 0.8, h: 0.42, fontSize: 15, bold: true, valign: "middle" });
    text(s, body, { x: x + 0.18, y: 2.45, w: sw - 0.32, h: 1.6, fontSize: 11, color: C.ink });
    if (i < 3) arrow(s, x + sw + 0.02, 2.92, x + sw + 0.23, 2.92, { color: C.accent, w: 1.25 });
  });
  // Bottom: the ten tools.
  label(s, "Its 10 tools: each one is a small class built on the Tool parent class (ABC)", 0.6, 4.42, 9);
  const tools = [
    ["semantic_search", "find incidents with a similar meaning"],
    ["incident_lookup", "open one incident by its number"],
    ["related_incidents", "incidents linked to it in the graph"],
    ["organization_profile", "one company's incident record"],
    ["risk_statistics", "counts per year and per risk type"],
    ["mitigation_search", "fixes from the MIT fix list"],
    ["ai_usage", "how much people use AI for this work"],
    ["vendor_disclosures", "misuse cases AI companies reported"],
    ["atlas_techniques", "known attack methods (MITRE ATLAS)"],
    ["company_benchmarks", "a company's published safety ratings"],
  ];
  const tw = (12.13 - 0.3) / 2;
  tools.forEach(([n, d], i) => {
    const x = 0.6 + Math.floor(i / 5) * (tw + 0.3);
    const y = 4.75 + (i % 5) * 0.41;
    box(s, { x, y, w: tw, h: 0.34, fill: C.surface, line: C.border, radius: 0.06 });
    text(s, n, { x: x + 0.15, y, w: 2.3, h: 0.34, fontFace: M, fontSize: 9.5, bold: true, color: C.accent, valign: "middle" });
    text(s, d, { x: x + 2.5, y, w: tw - 2.6, h: 0.34, fontSize: 11, valign: "middle" });
  });
  s.addNotes(`[Speaker B · 6:00-6:40]
The chat assistant is the ChatAgent class. You open it from three places: the Ask button, "Ask about this" on a result, which passes your check along, and company pages.
It answers in four steps. Plan: the AI chooses tools; without AI, keyword rules choose. Run: the tools run in parallel with one time limit; a broken tool only adds a warning. Collect: the incidents are merged and ranked. Answer: the AI writes, and may cite only those incidents.
Below are its ten tools. Each is a small subclass of Tool, so adding a skill means adding one class; the assistant does not change.`);
}

/** Slide 13: the data loader in four plain steps. */
async function slideData() {
  const s = newSlide("light");
  chrome(s, { n: 13, section: 1, kicker: "02 · Data", title: "One loading job fills all three databases" });
  await shot(s, "sources-0.jpg", { x: 0.6, y: 1.72, w: 5.7, h: 3.45, crop: [0.03, 0.03, 0.97, 0.9], frame: null, align: "left", valign: "top", alt: "Sources page: 33 datasets flowing into six product areas" });
  text(s, "33 public sources, each shown with its licence and credit line", { x: 0.6, y: 5.22, w: 5.7, h: 0.28, fontSize: 11.5, color: C.muted });
  const PX = 6.75;
  label(s, "What the loader does, in order", PX, 1.75, 6);
  const steps = [
    ["Download", "Fetch a fixed copy of each source: incidents, news reports, fixes, ratings, usage data."],
    ["Clean", "pandas repairs broken rows, merges duplicate company names and drops bad links (slide 17)."],
    ["Load", "Write to MySQL, Qdrant and Neo4j in batches of 1,000 rows; only changed rows are written."],
    ["Learn", "Retrain the risk-type guesser when the labels change, then let it guess a type for every incident."],
  ];
  steps.forEach(([head, body], i) => {
    const y = 2.1 + i * 0.82;
    numDot(s, i + 1, PX, y, 0.42, { size: 12 });
    text(s, head, { x: PX + 0.6, y: y - 0.02, w: 5.3, h: 0.3, fontSize: 14, bold: true });
    text(s, body, { x: PX + 0.6, y: y + 0.3, w: 5.38, h: 0.48, fontSize: 11.5, color: C.muted });
  });
  box(s, { x: 0.6, y: 5.7, w: 12.13, h: 1.05, fill: C.accentSoft, line: null, radius: 0.12 });
  icon(s, "history", 0.85, 5.98, 0.48, "teal");
  text(s, [
    { text: "Safe to run again.  ", options: { bold: true, color: C.accent } },
    { text: "The loader has 18 small steps. Each remembers a fingerprint of its input and is skipped if nothing changed, so a second run with the same data writes 0 rows. If a step fails, the next run starts from there.", options: { color: C.ink } },
  ], { x: 1.55, y: 5.7, w: 11.0, h: 1.05, fontSize: 13, valign: "middle" });
  s.addNotes(`[Speaker B · 6:40-7:10]
Where does the data come from? The sources page lists all 33 public datasets; every chart credits its source.
One loading job fills the databases in four stages: download a fixed copy of each source, clean it with pandas, load it into MySQL, Qdrant and Neo4j, and retrain the model when labels change.
It is safe to run again: each of its 18 steps remembers a fingerprint of its input and is skipped when nothing changed. Running it twice writes zero rows, and after a failure it continues where it stopped.`);
}

/** Slide 14: four design decisions. */
async function slideDecisions() {
  const s = newSlide("light");
  chrome(s, { n: 14, section: 1, kicker: "02 · Design decisions", title: "Four rules keep the answers honest" });
  const cards = [
    ["quote", "The AI can only cite what we showed it", "We give it the 10 incident numbers. The answer format allows only those numbers, and a second check rejects anything else.", "services/summary.py"],
    ["wifi-off", "It still works without the AI", "No key, AI too slow, or AI down: a fixed template writes the summary instead, and the page says so.", "llm/runner.py"],
    ["split", "Extra background never changes the score", "Company ratings, usage data and attack lists appear next to the result, but the score uses only its two halves.", "services/assessment.py"],
    ["history", "Nothing is ever really deleted", "Records are only marked as deleted, and every add, change and restore is written to a log table.", "db/audit.py"],
  ];
  const w = (12.13 - 0.35) / 2;
  const h = 2.3;
  cards.forEach(([ic, head, sub, file], i) => {
    const x = 0.6 + (i % 2) * (w + 0.35);
    const y = 1.75 + Math.floor(i / 2) * (h + 0.3);
    box(s, { x, y, w, h, fill: C.surface, line: C.border, radius: 0.12 });
    iconDot(s, ic, x + 0.35, y + 0.35, 0.8);
    text(s, head, { x: x + 1.45, y: y + 0.38, w: w - 1.75, h: 0.75, fontSize: 19, bold: true });
    text(s, sub, { x: x + 1.45, y: y + 1.15, w: w - 1.75, h: 0.7, fontSize: 13.5, color: C.muted });
    text(s, file, { x: x + 1.45, y: y + h - 0.38, w: w - 1.75, h: 0.24, fontFace: M, fontSize: 9, color: C.accent });
  });
  s.addNotes(`[Speaker B · 7:10-7:40]
Four rules keep the answers honest.
One: early on, the AI cited incident numbers from memory that we never showed it. Now the answer format only allows the numbers we passed in, and a second check rejects anything else.
Two: if the AI is missing, slow or down, a template writes the summary and the page says so.
Three: extra background, like company ratings, never changes the score, so the same description always gets the same score.
Four: nothing is ever really deleted, and every change is logged.`);
}

/** Slide 15: from a code push to the live site. */
async function slideDeploy() {
  const s = newSlide("dark");
  chrome(s, { n: 15, section: 1, dark: true, kicker: "02 · Deployment", title: "From code to live website, automatically" });
  const steps = [
    ["git-branch", "Push code", "A teammate pushes to the main branch on GitHub."],
    ["check", "Automatic checks", "GitHub runs the style checker and 1,069 tests. Any failure stops here."],
    ["rocket", "Copy to server", "The new code is sent to our AWS server with a key that can do only this."],
    ["shield-check", "Switch safely", "Start the new version and check its health for 90 s. Not healthy? Switch back automatically."],
  ];
  const w = (12.13 - 0.4 * 3) / 4;
  steps.forEach(([ic, head, body], i) => {
    const x = 0.6 + i * (w + 0.4);
    box(s, { x, y: 1.75, w, h: 2.15, fill: C.stage2, line: C.stageLine, radius: 0.1 });
    numDot(s, i + 1, x + 0.22, 1.95, 0.42, { fill: C.bright, color: C.stage, size: 12 });
    icon(s, ic, x + w - 0.6, 1.98, 0.36, "glow");
    text(s, head, { x: x + 0.22, y: 2.5, w: w - 0.44, h: 0.36, fontSize: 15, bold: true, color: C.stageText });
    text(s, body, { x: x + 0.22, y: 2.9, w: w - 0.44, h: 0.95, fontSize: 12, color: C.stageMuted });
    if (i < 3) arrow(s, x + w + 0.04, 2.82, x + w + 0.36, 2.82, { color: C.glow, w: 1.5 });
  });
  label(s, "On the server (AWS EC2)", 0.6, 4.25, 5, C.glow);
  const parts = [
    ["lock", "nginx", "the front door: HTTPS, and at most 10 requests per second per visitor"],
    ["server", "FastAPI app", "our Python code, run as a system service"],
    ["database", "Databases", "MySQL, plus Qdrant and Neo4j in Docker"],
  ];
  const pw = (12.13 - 0.4 * 2) / 3;
  parts.forEach(([ic, head, body], i) => {
    const x = 0.6 + i * (pw + 0.4);
    box(s, { x, y: 4.6, w: pw, h: 1.15, fill: C.stage2, line: C.stageLine, radius: 0.1 });
    icon(s, ic, x + 0.22, 4.8, 0.36, "glow");
    text(s, head, { x: x + 0.75, y: 4.76, w: pw - 0.95, h: 0.36, fontSize: 14, bold: true, color: C.stageText, valign: "middle" });
    text(s, body, { x: x + 0.22, y: 5.2, w: pw - 0.44, h: 0.48, fontSize: 11, color: C.stageMuted });
    if (i < 2) arrow(s, x + pw + 0.04, 5.17, x + pw + 0.36, 5.17, { color: C.glow, w: 1.5 });
  });
  text(s, "The website pages are built and hosted by AWS Amplify. Both addresses run through Cloudflare DNS.", { x: 0.6, y: 6.1, w: 12.1, h: 0.3, fontSize: 12, color: C.stageMuted });
  s.addNotes(`[Speaker B · 7:40-8:05]
Releasing is automatic. A push to GitHub runs the style checker and all tests; any failure stops the release. If everything passes, the code is copied to our AWS server, the new version starts, and we check its health for 90 seconds. If it is not healthy, the server switches back to the old version by itself.
On the server, nginx is the front door, our FastAPI app runs behind it, and the three databases sit next to it. The website pages are hosted by AWS Amplify.`);
}

/** Slide 16: OOP code walkthrough. */
async function slideOop() {
  const s = newSlide("light");
  chrome(s, { n: 16, section: 2, kicker: "03 · Code walkthrough · OOP", title: "In code: a promise, a part, one place to connect them" });
  label(s, "1  The promise: the RiskModel socket", 0.6, 1.72, 5.8, C.accent);
  label(s, "2  The connection: container.py builds the risk check", 6.88, 1.72, 5.8, C.accent);
  codeCard(s, {
    x: 0.6, y: 2.05, w: 5.85, h: 3.6, file: "src/risk_radar/ml/base.py",
    src: `class RiskModel(Protocol):
    """A trained, read-only risk-domain classifier."""

    @property
    def version(self) -> str: ...

    @property
    def labels(self) -> tuple[str, ...]: ...

    def predict_proba(
        self, texts: Sequence[str]
    ) -> list[dict[str, float]]: ...`,
  });
  codeCard(s, {
    x: 6.88, y: 2.05, w: 5.85, h: 3.6, file: "src/risk_radar/container.py  (abridged)",
    src: `@property
def assessments(self) -> RiskAssessmentService:
    """Return the risk assessment service."""
    return self._lazy(
        "assessments",
        lambda: RiskAssessmentService(
            self.search,
            self.model_provider,
            self.checklists,
            self.llm,
            ...
        ),
    )`,
  });
  const notes = [
    ["Any class with these three members counts as a RiskModel. Our scikit-learn model fits, and so does a five-line fake in tests.", 0.6],
    ["The risk check gets its parts here. _lazy() builds it once, on first use; a lock stops two requests from building it twice.", 6.88],
  ];
  notes.forEach(([t, x]) => {
    iconDot(s, "check", x, 5.95, 0.42, { fill: C.accent, color: "white" });
    text(s, t, { x: x + 0.6, y: 5.85, w: 5.2, h: 0.85, fontSize: 13, color: C.ink, valign: "middle" });
  });
  s.addNotes(`[Speaker B · 8:05-8:35]
Here is the socket idea in real code. On the left, RiskModel is a Protocol: three members and no code. Our scikit-learn model fits it without inheriting from it, and so does any fake in a test.
On the right is container.py. It builds the risk check and hands it its parts: the search, the model, the checklists and the AI writer, all as sockets. _lazy builds it only once, on first use, and a lock stops two requests from building it at the same time.`);
}

/** Slide 17: pandas cleaning code and its results. */
async function slidePandas() {
  const s = newSlide("light");
  chrome(s, { n: 17, section: 2, kicker: "03 · Code walkthrough · Cleaning", title: "Cleaning: pandas turns messy data into clean tables" });
  codeCard(s, {
    x: 0.6, y: 1.72, w: 6.6, h: 3.3, file: "src/risk_radar/mitigations/reader.py  (abridged)", size: 10.5,
    src: `@staticmethod
def _repair_definitions(frame, quality):
    """Use 'Additional information' when definition is blank."""
    repair = (frame["definition"].isna()
              & frame["additional_information"].notna())
    quality.add(TABLE, "definition_from_additional_information",
                int(repair.sum()), "repaired",
                frame.loc[repair, "mitigation_id"])
    frame.loc[repair, "definition"] = (
        frame.loc[repair, "additional_information"])
    return frame`,
  });
  label(s, "What this code does", 0.6, 5.22, 4, C.accent);
  ["Find rows whose definition is empty but whose extra-info column is not", "Copy the extra info into the definition", "Count the repaired rows in a quality report: 402 this time"].forEach((t, i) => {
    const y = 5.55 + i * 0.42;
    numDot(s, i + 1, 0.6, y, 0.3, { size: 10 });
    text(s, t, { x: 1.05, y: y - 0.03, w: 6.1, h: 0.36, fontSize: 12.5, valign: "middle" });
  });
  // Before / after bars.
  const PX = 7.65;
  label(s, "Rows before → rows kept after cleaning", PX, 1.75, 5);
  const bars = [
    ["News reports", 8191, 7379],
    ["Fixes (mitigations)", 2206, 2124],
    ["Incidents", 1834, 1832],
  ];
  const maxW = 3.55;
  bars.forEach(([name, raw, kept], i) => {
    const y = 2.15 + i * 1.02;
    text(s, name, { x: PX, y, w: 2.8, h: 0.28, fontSize: 13, bold: true });
    box(s, { x: PX, y: y + 0.36, w: maxW, h: 0.2, fill: C.surface2, line: null, radius: 0.04 });
    box(s, { x: PX, y: y + 0.36, w: maxW * (kept / raw), h: 0.2, fill: C.accent, line: null, radius: 0.04 });
    text(s, `${raw.toLocaleString("en-US")} → ${kept.toLocaleString("en-US")}`, { x: PX + maxW + 0.15, y: y + 0.28, w: 1.4, h: 0.34, fontFace: M, fontSize: 11, bold: true, color: C.accent, valign: "middle" });
  });
  label(s, "Other cleaning rules", PX, 5.22, 5);
  const rules = ["fix broken lists", "merge duplicate reports", "merge company name variants", "read messy dates", "drop links to missing rows", "402 empty definitions filled"];
  rules.forEach((r, i) => {
    chip(s, r, PX + (i % 2) * 2.6, 5.52 + Math.floor(i / 2) * 0.44, 2.45, { fill: C.surface, color: C.ink, line: C.border, size: 9.5 });
  });
  s.addNotes(`[Speaker B · 8:35-9:05]
Public data is messy, so we clean it with pandas before loading.
This function is a typical rule. It finds rows where the definition is empty but another column has the text, copies that text over, and writes down how many rows it fixed: 402 here. Nothing is fixed silently.
On the right: 8,191 raw news-report rows become 7,379 clean ones. Other rules repair broken lists, merge duplicate reports and company name variants, and read messy dates. If a required column is missing, the load stops with a clear error.`);
}

/** Slide 18: pandas statistics behind the charts (AnalyticsService). */
async function slideStats() {
  const s = newSlide("light");
  chrome(s, { n: 18, section: 2, kicker: "03 · Code walkthrough · Statistics", title: "Statistics: pandas counts incidents for every chart" });
  // Left: a worked example.
  label(s, "A tiny example, with model guesses on", 0.6, 1.72, 5.6, C.accent);
  table(s, [
    ["Incident", "Year", "Risk type"],
    ["#101", "2024", "Misuse"],
    ["#102", "2024", "Misuse"],
    ["#103", "2024", "Privacy"],
    ["#104", "2025", "Misuse"],
    ["#105", "2025", { text: "Privacy (model)", color: C.muted }],
  ], { x: 0.6, y: 2.05, w: 2.75, colW: [0.8, 0.65, 1.3], rowH: 0.3, fontSize: 10.5 });
  arrow(s, 3.42, 2.95, 3.78, 2.95, { color: C.accent, w: 2 });
  table(s, [
    ["Year", "Risk type", "Count"],
    ["2024", "Misuse", { text: "2", bold: true }],
    ["2024", "Privacy", { text: "1", bold: true }],
    ["2025", "Misuse", { text: "1", bold: true }],
    ["2025", "Privacy", { text: "1", bold: true }],
  ], { x: 3.85, y: 2.05, w: 2.25, colW: [0.6, 0.9, 0.75], rowH: 0.3, fontSize: 10.5 });
  text(s, `df.groupby(["year", "risk_domain"]).size()`, { x: 0.6, y: 4.0, w: 5.4, h: 0.3, fontFace: M, fontSize: 11, bold: true, color: C.accent });
  text(s, "Put rows with the same year and risk type in one group, then count each group. Each count becomes one bar on the chart.", { x: 0.6, y: 4.32, w: 5.4, h: 0.55, fontSize: 11.5, color: C.muted });
  box(s, { x: 0.6, y: 5.05, w: 5.4, h: 1.75, fill: C.accentSoft, line: null, radius: 0.12 });
  text(s, "Which label counts?", { x: 0.85, y: 5.15, w: 5, h: 0.32, fontSize: 14, bold: true, color: C.accent });
  ["A person's label, if the incident has one", "Else the model's guess, only if “Include model guesses” is on", "Else “Unlabeled”"].forEach((t, i) => {
    const y = 5.55 + i * 0.38;
    numDot(s, i + 1, 0.85, y, 0.28, { size: 9.5 });
    text(s, t, { x: 1.25, y: y - 0.03, w: 4.65, h: 0.34, fontSize: 11.5, valign: "middle" });
  });
  // Right: the five calculations.
  label(s, "Five calculations behind the charts", 6.3, 1.72, 6, C.accent);
  table(s, [
    ["Result", "pandas steps", "Shown on"],
    ["Incidents per year", "filter years and risk types → groupby(year, type).size()", "Trends"],
    ["Top companies", "keep one role → groupby(company) → nunique(incident) → sort, top N", "Trends, Companies"],
    ["Share of each risk type", "groupby(type).size() ÷ number of labeled incidents", "Trends, chat"],
    ["How many are labeled", "mark each row human / model / none → groupby(year).sum()", "Trends"],
    ["Company timeline", "merge(company links, incidents) → sort by date", "Company page"],
  ], { x: 6.3, y: 2.05, w: 6.43, colW: [1.75, 3.18, 1.5], rowH: [0.34, 0.6, 0.6, 0.6, 0.6, 0.6], fontSize: 10.5 });
  box(s, { x: 6.3, y: 5.75, w: 6.43, h: 1.05, fill: C.surface, line: C.border, radius: 0.12 });
  icon(s, "memory-stick", 6.5, 6.02, 0.42, "teal");
  text(s, "The two input tables are read from MySQL once per data version and kept in memory. Every chart is computed from that copy, not from a new database query.", { x: 7.1, y: 5.75, w: 5.5, h: 1.05, fontSize: 11.5, color: C.ink, valign: "middle" });
  s.addNotes(`[Speaker B · 9:05-9:40]
The statistics feature is pandas too. The example on the left has five incidents. We group the rows that share a year and a risk type and count each group; that is groupby and size, and each count becomes one bar on the Trends chart.
Which label counts? A person's label first; the model's guess only if you switch it on; otherwise Unlabeled.
On the right are the five calculations: yearly counts, top companies counted by distinct incidents, the share of each risk type, how many incidents are labeled each year, and a company timeline built with a merge. The input is read once and kept in memory.`);
}

/** Slide 19: classifier comparison and evaluation views. */
async function slideModel() {
  const s = newSlide("light");
  chrome(s, { n: 19, section: 2, kicker: "03 · Code walkthrough · Model", title: "Three models compete; the best all-round score wins" });
  label(s, "Score: macro-F1 · 0 to 1 · every risk type counts equally", 0.6, 1.75, 6);
  const models = [["TF-IDF + logistic regression", 0.609, true], ["TF-IDF + linear SVM", 0.584, false], ["TF-IDF + naive Bayes", 0.565, false]];
  const maxW = 4.0;
  models.forEach(([n, v, win], i) => {
    const y = 2.2 + i * 0.95;
    text(s, n, { x: 0.6, y, w: 4.5, h: 0.3, fontSize: 14, bold: win, color: win ? C.ink : C.muted });
    box(s, { x: 0.6, y: y + 0.4, w: maxW, h: 0.32, fill: C.surface2, line: null, radius: 0.05 });
    box(s, { x: 0.6, y: y + 0.4, w: maxW * (v / 0.7), h: 0.32, fill: win ? C.accent : C.borderStrong, line: null, radius: 0.05 });
    text(s, v.toFixed(3), { x: 0.6 + maxW + 0.2, y: y + 0.36, w: 1.0, h: 0.4, fontFace: M, fontSize: 16, bold: true, color: win ? C.accent : C.muted, valign: "middle" });
    if (win) iconDot(s, "check", 0.6 + maxW + 1.2, y + 0.38, 0.36, { fill: C.accent, color: "white" });
  });
  text(s, "All three learn from 1,496 incidents that people labeled. TF-IDF turns a text into word weights; each model learns which words point to which risk type. Each is tested 5 times on data it has not seen.", { x: 0.6, y: 5.05, w: 5.8, h: 0.75, fontSize: 11.5, color: C.muted });
  box(s, { x: 0.6, y: 5.9, w: 5.8, h: 0.9, fill: C.accentSoft, line: null, radius: 0.1 });
  text(s, "Same data + same settings = same model. The version is a fingerprint of both, so nothing is retrained when nothing changed.", { x: 0.85, y: 5.9, w: 5.4, h: 0.9, fontSize: 12.5, color: C.ink, valign: "middle" });
  await shot(s, "model-4.jpg", { x: 6.9, y: 1.72, w: 5.83, h: 2.6, valign: "top", alt: "Confusion matrix of the active classifier" });
  text(s, "Where it gets confused: rows = true risk type, columns = the model's guess", { x: 6.9, y: 4.4, w: 5.83, h: 0.28, fontSize: 11, color: C.muted });
  await shot(s, "model-5.jpg", { x: 6.9, y: 4.85, w: 5.83, h: 1.6, valign: "top", alt: "Per risk type scores" });
  s.addNotes(`[Speaker B · 9:40-10:10]
This is the model behind half of every score. We train three scikit-learn models on the 1,496 incidents that people labeled. TF-IDF turns text into word weights, and each model learns which words point to which risk type.
We test each one five times on data it has not seen, and pick by macro-F1, a score where every risk type counts equally, so the rare ones matter too. Logistic regression wins with 0.609.
On the right you can see where it gets confused: misuse is easy, social harm is the hardest.`);
}

/** Slide 20: test suite numbers, a parametrized test and the release gate. */
async function slideTesting() {
  const s = newSlide("light");
  chrome(s, { n: 20, section: 2, kicker: "03 · Code walkthrough · Testing", title: "1,069 automatic tests check every layer" });
  const stats = [["1,069", "pytest cases", "run with no internet and no database"], ["9", "integration suites", "real MySQL, Qdrant, Neo4j, test-only data"], ["258", "website tests", "pages and logic of the web app"]];
  stats.forEach(([num, head, sub], i) => {
    const y = 1.75 + i * 1.32;
    text(s, num, { x: 0.6, y, w: 2.3, h: 0.7, fontFace: M, fontSize: 36, bold: true, color: i === 0 ? C.accent : C.ink });
    text(s, head, { x: 0.6, y: y + 0.68, w: 3.6, h: 0.28, fontSize: 14, bold: true });
    text(s, sub, { x: 0.6, y: y + 0.95, w: 3.8, h: 0.28, fontSize: 11.5, color: C.muted });
  });
  codeCard(s, {
    x: 4.75, y: 1.72, w: 7.98, h: 3.6, file: "tests/unit/domain/test_domain_models.py: one test, five inputs", size: 10,
    src: `@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("4. Malicious Actors & Misuse", "4. Malicious Actors & Misuse"),  # normal
        ("4", "4. Malicious Actors & Misuse"),  # edge: bare number
        ("  ", None),  # edge: blank
        (None, None),  # edge: missing
        ("9. Unknown", None),  # invalid: unknown domain
    ],
)
def test_normalize_risk_domain(raw, expected):
    assert normalize_risk_domain(raw) == expected`,
  });
  label(s, "Before every release", 4.75, 5.62, 5);
  const ci = [["style check", 1.5], ["format check", 1.6], ["all tests", 1.4], ["release", 1.4]];
  let cx = 4.75;
  ci.forEach(([t, cw], i) => {
    chip(s, t, cx, 5.95, cw, { fill: i === 3 ? C.accent : C.surface, color: i === 3 ? "FFFFFF" : C.ink, line: i === 3 ? null : C.border, size: 10.5, h: 0.42 });
    if (i < 3) arrow(s, cx + cw + 0.03, 6.16, cx + cw + 0.29, 6.16, { color: C.borderStrong, w: 1 });
    cx += cw + 0.32;
  });
  text(s, "Unit tests plug fake parts into container.py with override(): fast, offline, same result every time.", { x: 4.75, y: 6.5, w: 8, h: 0.3, fontSize: 11.5, color: C.muted });
  s.addNotes(`[Speaker B · 10:10-10:40]
Testing. We have 1,069 automatic test cases. This one is typical: one test, five inputs. A normal value, two odd but valid ones, a missing one, and a wrong one that must be rejected.
Unit tests plug fake parts into the container, so they need no internet and no database. Nine more suites run against real databases, but only on throw-away test data. The website has 258 tests of its own.
Every release runs the style check, the format check and all tests first; any failure stops it.`);
}

/** Slide 21: live demo storyboard. */
async function slideDemo() {
  const s = newSlide("dark");
  chrome(s, { n: 21, section: 3, dark: true, kicker: "04 · Live demo", title: "Live: check a hospital triage chatbot" });
  const steps = [
    ["home-filled.jpg", [0, 0, 1, 1], "Describe", "Paste one paragraph, press Check risks"],
    ["result-top.jpg", [0, 0, 1, 1], "Read", "Top risks, a summary with sources, the closest incidents"],
    ["trends-top.jpg", [0, 0, 1, 1], "Explore", "Trends filters, a company page, AI labs"],
    ["chat-full.jpg", [0, 0, 1, 1], "Ask", "“What should I fix first?”, answered with sources"],
  ];
  const w = 2.83;
  const gap = (12.13 - 4 * w) / 3;
  for (let i = 0; i < steps.length; i++) {
    const [file, crop, head, sub] = steps[i];
    const x = 0.6 + i * (w + gap);
    await shot(s, file, { x, y: 2.05, w, h: w * 0.5625, crop, frame: C.stageLine, alt: head });
    s.addShape(pres.shapes.OVAL, { x, y: 3.85, w: 0.5, h: 0.5, fill: { color: C.bright }, line: { type: "none" } });
    text(s, String(i + 1), { x, y: 3.85, w: 0.5, h: 0.5, fontFace: M, fontSize: 15, bold: true, color: C.stage, align: "center", valign: "middle" });
    text(s, head, { x: x + 0.65, y: 3.85, w: w - 0.65, h: 0.5, fontSize: 20, bold: true, color: C.stageText, valign: "middle" });
    text(s, sub, { x, y: 4.5, w, h: 0.75, fontSize: 13, color: C.stageMuted });
    if (i < 3) arrow(s, x + w + 0.04, 2.05 + (w * 0.5625) / 2, x + w + gap - 0.04, 2.05 + (w * 0.5625) / 2, { color: C.glow, w: 1.5 });
  }
  box(s, { x: 0.6, y: 5.65, w: 12.13, h: 0.95, fill: C.stage2, line: C.stageLine, radius: 0.12 });
  icon(s, "globe", 0.88, 5.92, 0.4, "glow");
  text(s, link("riskradar.ryan-yan.site", "https://riskradar.ryan-yan.site"), { x: 1.45, y: 5.65, w: 5, h: 0.95, fontFace: M, fontSize: 20, bold: true, color: C.stageText, valign: "middle" });
  text(s, "no sign-up · about 15 s per check · works without an AI key", { x: 6.2, y: 5.65, w: 6.3, h: 0.95, fontSize: 13, color: C.stageMuted, valign: "middle", align: "right" });
  s.addNotes(`[Speakers A + B · 10:40-14:00 · LIVE DEMO, about 3 minutes 20]
Speaker A drives steps 1-2, Speaker B drives steps 3-4. Open https://riskradar.ryan-yan.site in a second tab before the talk.
1 Describe (A, 35 s): click "Hospital triage chatbot" under the box, then Check risks. Point at the six steps lighting up, the same six from slide 8.
2 Read (A, 1:15): the AI summary over the star map; lines go to the closest incidents. Scroll: Top risks (each bar = model guess + similar cases), summary cards with incident chips (click one), What to do. Mention Export report.
3 Explore (B, 0:45): Trends page: change the year range, toggle a risk-type chip and "Include model guesses"; all charts update together (the pandas counts from slide 18).
4 Ask (B, 0:45): back on the result, "Ask about this", click "What should I fix first?". Show the cited incident chips and the Sources list (the tools from slide 12).
Fallback if the network fails: slide 22 shows the same views as screenshots.`);
}

/** Slide 22: six interactive visualizations and their controls. */
async function slideViz() {
  const s = newSlide("light");
  chrome(s, { n: 22, section: 3, kicker: "04 · Visualizations", title: "Every chart answers one question, and you can steer it" });
  const tiles = [
    ["trends-stage.jpg", [0.3, 0.12, 1, 0.84], "Incidents per year", "filter years and risk types", true],
    ["trends-card-2.jpg", [0.38, 0.1, 1, 0.95], "Year × risk type heatmap", "show model guesses, chart or table", true],
    ["res-4.jpg", [0, 0.1, 0.72, 0.8], "How incidents connect", "hover a dot to light its links", true],
    ["res-6.jpg", [0.12, 0.205, 0.88, 0.905], "From description to fixes", "wider band = higher risk score"],
    ["usage-0.jpg", [0, 0.08, 1, 0.78], "How people use AI", "switch the measure, search countries"],
    ["disc-0.jpg", [0, 0.2, 1, 0.84], "What AI companies disclosed", "company chips, risk filter, search"],
  ];
  const w = (12.13 - 0.3 * 2) / 3;
  const h = 1.95;
  for (let i = 0; i < tiles.length; i++) {
    const [file, crop, head, ctl] = tiles[i];
    const x = 0.6 + (i % 3) * (w + 0.3);
    const y = 1.7 + Math.floor(i / 3) * 2.68;
    await shot(s, file, { x, y, w, h, crop, frame: C.border, alt: head, cover: tiles[i][4] === true, matte: tiles[i][4] !== true });
    text(s, head, { x, y: y + h + 0.1, w, h: 0.28, fontSize: 13.5, bold: true });
    icon(s, "mouse-pointer-click", x, y + h + 0.43, 0.2, "teal");
    text(s, ctl, { x: x + 0.28, y: y + h + 0.4, w: w - 0.3, h: 0.26, fontSize: 11, color: C.muted });
  }
  s.addNotes(`[Speaker B · backup during the demo, or at the end if time allows]
Six of our interactive charts, all on real data. On the Trends page, the year range and risk-type filters drive every chart at once, and each chart can switch to a table for screen readers. The heatmap shows misuse growing fast after 2023. The connection graph and the flow diagram explain one risk check. The AI labs pages show how people use AI on a world map, and 285 misuse cases that AI companies disclosed, each with filters and search.`);
}

/** Slide 23: limitations and next steps. */
async function slideLimits() {
  const s = newSlide("light");
  chrome(s, { n: 23, section: 4, kicker: "05 · Limitations and next steps", title: "What the radar cannot see yet" });
  const colW = 5.85;
  label(s, "Limitations", 0.6, 1.75, 4, C.caution);
  label(s, "Next steps", 6.88, 1.75, 4, C.accent);
  const limits = [
    ["calendar-clock", "Dates mean “became public”", "Trends partly measure how much the media paid attention."],
    ["languages", "Over 95% of reports are in English", "Harm reported in other languages is under-counted."],
    ["tags", "Few labels for 2026", "About 30% labeled by people; the model scores 0.61 out of 1."],
    ["triangle-alert", "Not a safety certificate", "No similar past failure does not mean no risk."],
  ];
  const next = [
    ["languages", "Add non-English sources", "For example the full OECD incident monitor, translated."],
    ["user-check", "Ask people to label the hard cases", "Send the model's least confident guesses to human review."],
    ["server", "Handle more visitors", "Move the per-visitor AI limits into Redis, so several servers can share them."],
    ["history", "Saved checks with alerts", "Re-check a product when a new similar incident appears."],
  ];
  const draw = (items, x, warn) => items.forEach(([ic, head, sub], i) => {
    const y = 2.15 + i * 1.18;
    box(s, { x, y, w: colW, h: 1.0, fill: C.surface, line: C.border, radius: 0.1 });
    iconDot(s, ic, x + 0.22, y + 0.2, 0.6, warn ? { fill: C.cautionSoft, color: "warn" } : {});
    text(s, head, { x: x + 1.05, y: y + 0.15, w: colW - 1.2, h: 0.34, fontSize: 15.5, bold: true });
    text(s, sub, { x: x + 1.05, y: y + 0.52, w: colW - 1.2, h: 0.32, fontSize: 12.5, color: C.muted });
  });
  draw(limits, 0.6, true);
  draw(next, 6.88, false);
  s.addNotes(`[Speaker A · 14:00-15:00]
What the radar cannot see yet. The dates record when a case became public, so trends partly measure media attention. Over 95% of reports are in English. Only about 30% of 2026 incidents have a person's label, and our model scores 0.61, so we always show both halves of every score. And a quiet result means no similar history, not that a product is safe.
Next steps follow from these limits: non-English sources, sending the model's least confident guesses to people for labeling, moving the per-visitor AI limits into Redis so we can run several servers, and saved checks that alert you when a new similar incident appears.`);
}

/** Slide 24: thank you, Q&A, QR code. */
async function slideClose() {
  const s = newSlide("galaxy");
  text(s, "Thank you", { x: 0.8, y: 1.8, w: 7, h: 1.2, fontSize: 60, bold: true, color: C.stageText, valign: "middle" });
  text(s, "Questions?", { x: 0.8, y: 3.0, w: 7, h: 0.8, fontSize: 30, color: C.glow, valign: "middle" });
  const rows = [
    ["globe", "riskradar.ryan-yan.site", "https://riskradar.ryan-yan.site"],
    ["git-branch", "github.com/yanzai-4/AI-Risk-Radar", "https://github.com/yanzai-4/AI-Risk-Radar"],
  ];
  rows.forEach(([ic, t, url], i) => {
    icon(s, ic, 0.8, 4.45 + i * 0.6, 0.34, "glow");
    text(s, link(t, url), { x: 1.3, y: 4.42 + i * 0.6, w: 6, h: 0.4, fontFace: M, fontSize: 15, color: C.stageText, valign: "middle" });
  });
  box(s, { x: 9.55, y: 2.15, w: 2.75, h: 3.2, fill: "FFFFFF", line: null, radius: 0.16 });
  s.addImage({ path: A("qr-site.png"), x: 9.8, y: 2.4, w: 2.25, h: 2.25, altText: "QR code to riskradar.ryan-yan.site" });
  text(s, "Try it on your phone", { x: 9.55, y: 4.78, w: 2.75, h: 0.35, fontSize: 12.5, bold: true, color: C.ink, align: "center", valign: "middle" });
  text(s, "Data: AI Incident Database (CC BY-SA 4.0) · MIT AI Risk Repository and Mitigations (CC BY 4.0) · 30 more sources on /sources", { x: 0.8, y: 6.75, w: 11.9, h: 0.3, fontSize: 9.5, color: C.stageMuted });
  s.addNotes(`[Both · Q&A, 5 minutes]
Thank you. The QR code opens the live site; the code is on GitHub.
Likely questions:
- Why not let the AI decide the scores? Scores must be repeatable and explainable. The AI only writes the summary, and it can only cite incidents we found.
- How accurate is it? The model scores 0.609 macro-F1 over 7 risk types; the other half of each score comes straight from the closest real incidents, and both halves are shown.
- Why three databases? Each does one job: records with a change history (MySQL), search by meaning (Qdrant), connections (Neo4j).
- What did AI tools do? Covered in the report: they helped write code and reviews; every output was checked by tests, linters and manual review in the browser.`);
}

(async () => {
  await slideTitle();
  await slideHook();
  await slideGap();
  await slideAnswer();
  await slideArchitecture();
  await slideFeatures();
  await slideHelpers();
  await slideFlow();
  await slideClasses();
  await slideInterfaces();
  await slideContainer();
  await slideChat();
  await slideData();
  await slideDecisions();
  await slideDeploy();
  await slideOop();
  await slidePandas();
  await slideStats();
  await slideModel();
  await slideTesting();
  await slideDemo();
  await slideViz();
  await slideLimits();
  await slideClose();
  await pres.writeFile({ fileName: OUT });
  await stripFolderEntries(OUT);
  console.log("wrote", OUT);
})();

/** Rewrites the package without ZIP folder entries, which make cloud importers (Google Slides,
 *  OneDrive) reject the file; [Content_Types].xml stays the first entry. */
async function stripFolderEntries(file) {
  const JSZip = require("jszip");
  const src = await JSZip.loadAsync(fs.readFileSync(file));
  const out = new JSZip();
  const names = Object.keys(src.files).filter((n) => !src.files[n].dir);
  names.sort((a, b) => (a === "[Content_Types].xml" ? -1 : b === "[Content_Types].xml" ? 1 : 0));
  for (const name of names) {
    out.file(name, await src.files[name].async("nodebuffer"), { createFolders: false });
  }
  fs.writeFileSync(file, await out.generateAsync({ type: "nodebuffer", compression: "DEFLATE", compressionOptions: { level: 6 } }));
}
