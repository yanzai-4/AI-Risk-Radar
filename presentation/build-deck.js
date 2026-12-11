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
const TOTAL = 18;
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

// ================================================================= slides

/** Slide 1: title over the real incident galaxy. */
async function slideTitle() {
  const s = newSlide("galaxy");
  s.addImage({ path: A("logo.png"), x: 0.8, y: 1.15, w: 0.62, h: 0.62, altText: "AI Risk Radar logo" });
  text(s, "CS5130  ·  FINAL PROJECT", { x: 1.6, y: 1.29, w: 5, h: 0.34, fontFace: M, fontSize: 12, bold: true, color: C.glow, charSpacing: 1, valign: "middle" });
  text(s, "AI Risk Radar", { x: 0.8, y: 2.15, w: 7.5, h: 1.2, fontSize: 64, bold: true, color: C.stageText, valign: "middle" });
  text(s, "See how systems like yours failed, before you ship.", { x: 0.8, y: 3.4, w: 6.4, h: 1.0, fontSize: 24, color: C.stageMuted });
  const chips = [["1,832", "real incidents"], ["7", "MIT risk types"], ["2,124", "known fixes"]];
  chips.forEach(([num, lab], i) => {
    const x = 0.8 + i * 2.15;
    box(s, { x, y: 4.75, w: 1.95, h: 0.95, fill: C.stage2, line: C.stageLine, radius: 0.1, transparency: 10 });
    text(s, num, { x: x + 0.2, y: 4.85, w: 1.6, h: 0.45, fontFace: M, fontSize: 22, bold: true, color: C.stageText });
    text(s, lab, { x: x + 0.2, y: 5.3, w: 1.7, h: 0.28, fontSize: 11.5, color: C.stageMuted });
  });
  text(s, link("riskradar.ryan-yan.site", "https://riskradar.ryan-yan.site"), { x: 0.8, y: 6.55, w: 5, h: 0.3, fontFace: M, fontSize: 12, color: C.glow });
  text(s, "Each dot is one real incident, placed by meaning (t-SNE of its embedding) and colored by risk type.", { x: 5.3, y: 6.95, w: 7.5, h: 0.3, fontSize: 9.5, color: C.stageMuted, align: "right" });
  s.addNotes(`[Speaker A · 0:00-0:20]
Hi, we are presenting AI Risk Radar. The background is real data: every dot is one of the 1,832 incidents in the AI Incident Database, placed by the meaning of its description and colored by the MIT risk type it belongs to.
One sentence: you describe the AI system you plan to launch, and we show you how systems like it already failed, and what to do about it.`);
}

/** Slide 2: the hook, incidents per year. */
async function slideHook() {
  const s = newSlide("dark");
  chrome(s, { n: 2, section: 0, dark: true, kicker: "01 · The problem", title: "AI failures are piling up in public" });
  await shot(s, "trends-stage.jpg", { x: 0.6, y: 2.05, w: 8.6, h: 3.4, frame: C.stageLine, valign: "top", alt: "Incidents per year, one dot per incident, 2012 to 2026" });
  text(s, "One dot per incident, in the year it became public. 2026 is partial.", { x: 0.6, y: 5.6, w: 8.6, h: 0.28, fontSize: 11, color: C.stageMuted });
  text(s, "59×", { x: 9.75, y: 1.8, w: 3, h: 1.05, fontFace: M, fontSize: 60, bold: true, color: C.bright });
  text(s, "more incidents went public in 2025 than in 2012 (8 → 474)", { x: 9.75, y: 2.9, w: 3, h: 0.8, fontSize: 14, color: C.stageText });
  s.addShape(pres.shapes.LINE, { x: 9.75, y: 3.95, w: 2.95, h: 0, line: { color: C.stageLine, width: 1 } });
  text(s, "1,832", { x: 9.75, y: 4.2, w: 3, h: 1.05, fontFace: M, fontSize: 54, bold: true, color: C.stageText });
  text(s, "documented incidents, 7,379 news reports, in the AI Incident Database", { x: 9.75, y: 5.25, w: 3, h: 0.8, fontSize: 14, color: C.stageMuted });
  s.addNotes(`[Speaker A · 0:20-1:00]
This is our trends page. Each dot is one incident from the AI Incident Database, stacked in the year it became public. In 2012 there were 8. In 2025 there were 474, about 59 times more.
Chatbots giving harmful advice, deepfake fraud, biased hiring tools: most of these failures repeat patterns that already happened somewhere else.
Caveat we will come back to: dates are when an incident became public, so this also reflects media attention.`);
}

/** Slide 3: why teams cannot use that history, and who needs it. */
async function slideGap() {
  const s = newSlide("light");
  chrome(s, { n: 3, section: 0, kicker: "01 · The problem", title: "Teams can't learn from that history before they ship" });
  // Left: the builder's question.
  box(s, { x: 0.6, y: 1.8, w: 4.6, h: 3.05, fill: C.stage, line: C.stage, radius: 0.14 });
  icon(s, "quote", 0.95, 2.1, 0.5, "glow");
  text(s, "We launch a hospital triage chatbot next month. What could go wrong?", { x: 0.95, y: 2.75, w: 3.95, h: 1.4, fontSize: 21, italic: true, color: C.stageText });
  text(s, "A product manager, the week before launch", { x: 0.95, y: 4.3, w: 3.9, h: 0.3, fontSize: 11.5, color: C.stageMuted });
  // Right: three obstacles.
  const rows = [
    ["list-checks", "Checklists are generic", "The same questions for a chatbot and a self-driving car."],
    ["search", "Incident search is keyword-only", "You must already know what to look for."],
    ["layers", "Evidence is scattered", "Incidents, taxonomies, fixes and ratings live in 33 places."],
  ];
  rows.forEach(([ic, head, sub], i) => {
    const y = 1.8 + i * 1.07;
    box(s, { x: 5.6, y, w: 7.13, h: 0.9, fill: C.surface, line: C.border, radius: 0.1 });
    iconDot(s, ic, 5.8, y + 0.17, 0.56, { fill: C.cautionSoft, color: "warn" });
    text(s, head, { x: 6.6, y: y + 0.14, w: 5.9, h: 0.34, fontSize: 16, bold: true });
    text(s, sub, { x: 6.6, y: y + 0.5, w: 5.9, h: 0.3, fontSize: 13, color: C.muted });
  });
  // Bottom: who it is for.
  label(s, "Who needs the answer", 0.6, 5.25, 4);
  const users = [
    ["briefcase", "Builders", "PMs and developers about to ship an AI feature"],
    ["scale", "Reviewers", "procurement and compliance checking a vendor"],
    ["graduation-cap", "Students and public", "anyone curious about how AI goes wrong"],
  ];
  users.forEach(([ic, head, sub], i) => {
    const x = 0.6 + i * 4.1;
    iconDot(s, ic, x, 5.62, 0.62);
    text(s, head, { x: x + 0.8, y: 5.62, w: 3.2, h: 0.3, fontSize: 15, bold: true });
    text(s, sub, { x: x + 0.8, y: 5.94, w: 3.2, h: 0.55, fontSize: 12, color: C.muted });
  });
  s.addNotes(`[Speaker A · 1:00-1:40]
Picture a product manager a week before launching a hospital triage chatbot. What could go wrong?
Today they have three bad options. Generic checklists ask the same questions for every system. The AI Incident Database search is keyword-only, so you must already know what to search for. And the evidence is spread over dozens of datasets: incidents, risk taxonomies, mitigations, company ratings.
Our users: builders before launch, reviewers doing procurement or compliance, and students or the public who want to understand AI harm.`);
}

/** Slide 4: our answer, input to result. */
async function slideAnswer() {
  const s = newSlide("light");
  chrome(s, { n: 4, section: 0, kicker: "01 · Our answer", title: "One paragraph in, the whole risk picture out" });
  await shot(s, "home-filled.jpg", { x: 0.6, y: 1.75, w: 5.0, h: 3.45, crop: [0.215, 0.215, 0.78, 0.795], alt: "Risk check input with the hospital triage description" });
  text(s, "Describe your system in plain English", { x: 0.6, y: 5.35, w: 5.0, h: 0.3, fontSize: 12.5, color: C.muted, align: "center" });
  arrow(s, 5.78, 3.47, 6.42, 3.47, { color: C.accent, w: 2.25 });
  await shot(s, "result-top.jpg", { x: 6.6, y: 1.75, w: 6.13, h: 3.45, alt: "Result: AI summary over the incident star map" });
  text(s, "Get the closest real incidents and what to do", { x: 6.6, y: 5.35, w: 6.13, h: 0.3, fontSize: 12.5, color: C.muted, align: "center" });
  const outs = [
    ["gauge", "7 risk types scored"],
    ["file-search", "closest real incidents"],
    ["message-square-quote", "summary with citations"],
    ["shield-check", "fixes for the top 3 risks"],
  ];
  outs.forEach(([ic, lab], i) => {
    const x = 0.6 + i * 3.08;
    box(s, { x, y: 6.0, w: 2.88, h: 0.66, fill: C.accentSoft, line: null, radius: 0.33 });
    icon(s, ic, x + 0.22, 6.15, 0.36, "teal");
    text(s, lab, { x: x + 0.7, y: 6.0, w: 2.1, h: 0.66, fontSize: 13.5, bold: true, color: C.accent, valign: "middle" });
  });
  s.addNotes(`[Speaker A · 1:40-2:00]
So we built AI Risk Radar. You paste one paragraph. In about 15 seconds you get the closest real incidents, a score for each of the 7 MIT risk types, a summary where every claim cites an incident you can open, and concrete mitigations for the top risks. No sign-up, no API key.
Next: how it is built.`);
}

/** Slide 5: layered architecture diagram. */
async function slideArchitecture() {
  const s = newSlide("light");
  chrome(s, { n: 5, section: 1, kicker: "02 · Architecture", title: "Four layers, three stores, one composition root" });
  const X = 2.45;
  const W = 7.85;
  const rowH = 0.74;
  const rows = [1.7, 2.75, 3.8, 4.85, 5.9];
  // Layer labels on the left.
  ["Client", "API", "Services", "Engines", "Stores"].forEach((l, i) => label(s, l, 0.6, rows[i] + 0.26, 0.9));
  // Row 1: client.
  box(s, { x: X, y: rows[0], w: W, h: rowH, fill: C.surface, line: C.accent, lineW: 1.25 });
  text(s, "React 19 web app", { x: X + 0.25, y: rows[0] + 0.1, w: 3.6, h: 0.3, fontSize: 14, bold: true });
  text(s, "Vite · TypeScript · ECharts · TanStack Query · zod", { x: X + 0.25, y: rows[0] + 0.42, w: 4.5, h: 0.25, fontSize: 10.5, color: C.muted });
  chip(s, "AWS Amplify", X + W - 1.75, rows[0] + 0.21, 1.5, { size: 9.5 });
  // Row 2: API.
  box(s, { x: X, y: rows[1], w: W, h: rowH, fill: C.surface, line: C.border });
  text(s, "FastAPI  /api/v1", { x: X + 0.25, y: rows[1] + 0.1, w: 3.6, h: 0.3, fontSize: 14, bold: true });
  text(s, "33 endpoints · request ids · one error format · per-IP AI limits", { x: X + 0.25, y: rows[1] + 0.42, w: 6, h: 0.25, fontSize: 10.5, color: C.muted });
  // Row 3: services.
  const svc = [["RiskAssessmentService", "the risk check"], ["SimilarIncidentSearch", "vector search"], ["ChatAgent", "10 cited tools"], ["AnalyticsService", "pandas trends"]];
  const sw = (W - 0.3 * 3) / 4;
  svc.forEach(([n, d], i) => {
    const x = X + i * (sw + 0.3);
    box(s, { x, y: rows[2], w: sw, h: rowH, fill: C.surface, line: C.border });
    text(s, n, { x: x + 0.12, y: rows[2] + 0.12, w: sw - 0.16, h: 0.28, fontFace: M, fontSize: 8.5, bold: true });
    text(s, d, { x: x + 0.12, y: rows[2] + 0.42, w: sw - 0.2, h: 0.25, fontSize: 10.5, color: C.muted });
  });
  // Row 4: engines.
  const eng = [["Embedder", "bge-small-en · 384-d"], ["Classifier", "TF-IDF + logistic reg."], ["LLM runner", "strict JSON schema"], ["Cache", "theine L1 · MySQL L2"]];
  eng.forEach(([n, d], i) => {
    const x = X + i * (sw + 0.3);
    box(s, { x, y: rows[3], w: sw, h: rowH, fill: C.accentSoft, line: null });
    text(s, n, { x: x + 0.12, y: rows[3] + 0.12, w: sw - 0.2, h: 0.28, fontSize: 13, bold: true, color: C.accent });
    text(s, d, { x: x + 0.12, y: rows[3] + 0.42, w: sw - 0.2, h: 0.25, fontSize: 10.5, color: C.ink });
  });
  // Row 5: stores.
  const st = [["MySQL 8.4", "29 tables, audited"], ["Qdrant", "5 vector collections"], ["Neo4j", "incident graph"]];
  const tw = (W - 0.3 * 2) / 3;
  st.forEach(([n, d], i) => {
    const x = X + i * (tw + 0.3);
    box(s, { x, y: rows[4], w: tw, h: rowH, fill: C.stage, line: null });
    icon(s, "database", x + 0.15, rows[4] + 0.2, 0.34, "glow");
    text(s, n, { x: x + 0.6, y: rows[4] + 0.1, w: tw - 0.7, h: 0.3, fontSize: 14, bold: true, color: C.stageText });
    text(s, d, { x: x + 0.6, y: rows[4] + 0.42, w: tw - 0.7, h: 0.25, fontSize: 10.5, color: C.stageMuted });
  });
  // Vertical flow arrows between layers.
  for (let i = 0; i < 4; i++) arrow(s, X + W / 2, rows[i] + rowH + 0.02, X + W / 2, rows[i + 1] - 0.02, { color: C.borderStrong });
  text(s, "REST + JSON", { x: X + W / 2 + 0.12, y: rows[0] + rowH + 0.04, w: 2, h: 0.24, fontFace: M, fontSize: 9, color: C.muted });
  // Right: offline ingest pipeline feeding the stores.
  const PX = 10.55;
  box(s, { x: PX, y: rows[0], w: 2.18, h: 3.85, fill: C.surface, line: C.border, dash: "dash" });
  icon(s, "workflow", PX + 0.2, rows[0] + 0.2, 0.42, "teal");
  text(s, "Ingest pipeline", { x: PX + 0.2, y: rows[0] + 0.72, w: 1.85, h: 0.3, fontSize: 14, bold: true });
  text(s, "AIID snapshot + 33 registered sources, cleaned with pandas", { x: PX + 0.2, y: rows[0] + 1.08, w: 1.8, h: 0.95, fontSize: 11, color: C.muted });
  chip(s, "18 stages", PX + 0.2, rows[0] + 2.2, 1.3, { size: 9.5 });
  chip(s, "idempotent", PX + 0.2, rows[0] + 2.62, 1.3, { size: 9.5 });
  chip(s, "audited", PX + 0.2, rows[0] + 3.04, 1.3, { size: 9.5 });
  arrow(s, PX + 1.09, rows[0] + 3.87, PX + 1.09, rows[4] + 0.3, { color: C.accent, w: 1.5 });
  arrow(s, PX + 1.09, rows[4] + 0.37, X + W + 0.03, rows[4] + 0.37, { color: C.accent, w: 1.5 });
  // Left: the composition root.
  const ch = rows[3] + rowH - rows[1];
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 1.55, y: rows[1], w: 0.75, h: ch, rectRadius: 0.1, fill: { color: C.surface2 }, line: { color: C.border, width: 1 } });
  // Rotated horizontal text box instead of vertical text: Google Slides ignores vertical text direction.
  text(s, "container.py", { x: 1.925 - ch / 2, y: rows[1] + ch / 2 - 0.375, w: ch, h: 0.75, fontFace: M, fontSize: 10.5, bold: true, color: C.ink, align: "center", valign: "middle", rotate: 270 });
  s.addNotes(`[Speaker A · 2:00-2:50]
Four layers. The React app talks JSON over REST to a FastAPI backend with 33 endpoints. FastAPI only handles HTTP; the logic is in service classes like RiskAssessmentService, the vector search, the chat agent and the pandas analytics.
Services use engines: a local embedding model, a scikit-learn classifier, an LLM runner that forces a strict JSON schema, and a two-level cache.
Data lives in three stores, each for what it does best: MySQL is the system of record, Qdrant does similarity search on vectors, Neo4j holds the incident graph.
On the right, an offline ingest pipeline loads the AI Incident Database plus 33 other sources into all three stores.
On the left, container.py is the one file that creates concrete objects. That is our OOP backbone, next slide after the request flow.`);
}

/** Slide 6: the six-step risk check algorithm and score formula. */
async function slideFlow() {
  const s = newSlide("dark");
  chrome(s, { n: 6, section: 1, dark: true, kicker: "02 · Algorithm", title: "Six visible steps turn text into fixes" });
  const steps = [
    ["pen-line", "Describe", "≤ 4,000 chars"],
    ["binary", "Embed", "bge-small · 384-d"],
    ["scan-search", "Search", "cosine · top 10"],
    ["gauge", "Score", "model + neighbours"],
    ["message-square-quote", "Explain", "cites shown IDs only"],
    ["shield-check", "Act", "MIT fixes · top 3"],
  ];
  const w = 2.0;
  const gap = (12.13 - 6 * w) / 5;
  steps.forEach(([ic, head, sub], i) => {
    const x = 0.6 + i * (w + gap);
    if (i < 5) arrow(s, x + 0.78, 2.07, x + w + gap - 0.02, 2.07, { color: C.stageLine, w: 1.25, head: null });
    s.addShape(pres.shapes.OVAL, { x, y: 1.75, w: 0.64, h: 0.64, fill: { color: C.stage2 }, line: { color: C.bright, width: 1.25 } });
    icon(s, ic, x + 0.16, 1.91, 0.32, "glow");
    text(s, `${i + 1}  ${head}`, { x, y: 2.5, w: w + 0.1, h: 0.32, fontSize: 15, bold: true, color: C.stageText });
    text(s, sub, { x, y: 2.84, w: w + 0.1, h: 0.28, fontFace: M, fontSize: 9.5, color: C.stageMuted });
  });
  await shot(s, "res-6.jpg", { x: 0.6, y: 3.45, w: 8.4, h: 3.35, crop: [0.12, 0.205, 0.88, 0.905], frame: C.stageLine, align: "left", alt: "Flow from the description through risk types to fixes" });
  // Formula card.
  box(s, { x: 9.35, y: 3.45, w: 3.38, h: 3.35, fill: C.stage2, line: C.stageLine, radius: 0.12 });
  label(s, "Risk score per type", 9.6, 3.68, 3, C.glow);
  text(s, [
    { text: "0.5 × ", options: { color: C.stageText } },
    { text: "classifier", options: { color: C.bright, bold: true, breakLine: true } },
    { text: "+ 0.5 × ", options: { color: C.stageText } },
    { text: "similar share", options: { color: "F3C64F", bold: true } },
  ], { x: 9.6, y: 4.02, w: 3.0, h: 0.85, fontFace: M, fontSize: 15, lineSpacingMultiple: 1.2 });
  text(s, "Similar share: risk types of the closest incidents, weighted by how close they are.", { x: 9.6, y: 5.0, w: 2.95, h: 0.8, fontSize: 11.5, color: C.stageMuted });
  chip(s, "High ≥ 25", 9.6, 6.1, 1.35, { fill: C.stage, color: "FF8A80", line: "FF8A80", size: 10 });
  chip(s, "Elevated ≥ 12", 11.05, 6.1, 1.5, { fill: C.stage, color: "F0A23B", line: "F0A23B", size: 10 });
  s.addNotes(`[Speaker A · 2:50-3:40]
The app shows these six steps live while it works.
Describe: up to 4,000 characters. Embed: a local model, bge-small, turns the text into 384 numbers. Search: Qdrant finds the 10 closest of the 1,832 incident vectors by cosine similarity.
Score: for each of the 7 risk types we average two halves: what our trained classifier says about your text, and the share of that type among your closest incidents, weighted by closeness. 25 and up is High, 12 and up is Elevated.
Explain: the LLM writes the summary but can only cite incident IDs we showed it. Act: we pull mitigations from the MIT repository for the top three risks.
The screenshot is the result page view of exactly that: description, risk bands, fixes.`);
}

/** Slide 7: class diagram of Protocols, implementations and the composition root. */
async function slideClasses() {
  const s = newSlide("light");
  chrome(s, { n: 7, section: 1, kicker: "02 · OOP design", title: "Services depend on interfaces, never on vendors" });
  const protos = [
    ["Embedder", ["FastEmbedEmbedder", "HashingEmbedder", "CachedEmbedder"]],
    ["VectorStore", ["QdrantVectorStore"]],
    ["RiskModel", ["SklearnRiskModel"]],
    ["StructuredOutputPort", ["StructuredOutputRunner", "DisabledStructuredOutput"]],
    ["Tool", ["SemanticSearchTool", "MitigationSearchTool", "+ 8 more tools"]],
    ["GraphStore", ["Neo4jGraphStore", "LazyGraphStore"]],
  ];
  const n = protos.length;
  const gap = 0.22;
  const w = (12.13 - gap * (n - 1)) / n;
  const pY = 3.15;
  const iY = 4.5;
  const cx = (i) => 0.6 + i * (w + gap) + w / 2;
  // Services row with their dependencies.
  const services = [
    ["RiskAssessmentService", 3.0, [0, 1, 2, 3]],
    ["ChatAgent", 7.6, [3, 4]],
    ["OrganizationService", 11.1, [5]],
  ];
  services.forEach(([name, mid, deps]) => {
    const sw = 2.75;
    box(s, { x: mid - sw / 2, y: 1.7, w: sw, h: 0.62, fill: C.ink, line: null });
    text(s, name, { x: mid - sw / 2, y: 1.7, w: sw, h: 0.62, fontFace: M, fontSize: 11, bold: true, color: C.stageText, align: "center", valign: "middle" });
    deps.forEach((d) => arrow(s, mid, 2.34, cx(d), pY - 0.03, { color: C.borderStrong, w: 1, dash: "dash", head: "arrow" }));
  });
  protos.forEach(([name, impls], i) => {
    const x = 0.6 + i * (w + gap);
    box(s, { x, y: pY, w, h: 0.78, fill: C.surface, line: C.accent, lineW: 1.25, dash: "dash" });
    text(s, name === "Tool" ? "«ABC»" : "«Protocol»", { x, y: pY + 0.08, w, h: 0.24, fontFace: M, fontSize: 8.5, color: C.accent, align: "center" });
    text(s, name, { x, y: pY + 0.32, w, h: 0.36, fontFace: M, fontSize: name.length > 14 ? 9.5 : 11, bold: true, align: "center", valign: "middle" });
    box(s, { x, y: iY, w, h: 1.12, fill: C.surface, line: C.border });
    text(s, impls.map((t, k) => ({ text: t, options: { breakLine: k < impls.length - 1, color: t.startsWith("+") ? C.muted : C.ink } })), {
      x: x + 0.06, y: iY + 0.12, w: w - 0.12, h: 0.9, fontFace: M, fontSize: 8, align: "center", valign: "middle", paraSpaceAfter: 3,
    });
    arrow(s, x + w / 2, iY - 0.02, x + w / 2, pY + 0.8, { color: C.accent, w: 1.25, head: "triangle" });
  });
  text(s, "implements", { x: 0.6 + w / 2 + 0.08, y: 4.07, w: 1.2, h: 0.22, fontFace: M, fontSize: 8.5, color: C.accent });
  text(s, "uses", { x: 1.15, y: 2.55, w: 0.8, h: 0.22, fontFace: M, fontSize: 8.5, color: C.muted });
  // Composition root.
  box(s, { x: 0.6, y: 5.95, w: 12.13, h: 0.8, fill: C.accentSoft, line: null, radius: 0.12 });
  icon(s, "boxes", 0.85, 6.13, 0.44, "teal");
  text(s, [
    { text: "container.py ", options: { fontFace: M, bold: true, color: C.accent } },
    { text: "is the only file that calls constructors: lazy, thread-safe singletons. Tests swap in fakes with ", options: { color: C.ink } },
    { text: "override()", options: { fontFace: M, bold: true, color: C.accent } },
    { text: ". No key? The offline classes plug into the same slot.", options: { color: C.ink } },
  ], { x: 1.5, y: 5.95, w: 11.0, h: 0.8, fontSize: 13, valign: "middle" });
  s.addNotes(`[Speaker B · 3:40-4:40]
This is the class design. Top row: services, the use cases. Middle row: interfaces, written as Python Protocols, plus one abstract base class for chat tools. Bottom row: the concrete classes.
RiskAssessmentService only knows "an Embedder", "a VectorStore", "a RiskModel", "a StructuredOutputPort". It never imports Qdrant, scikit-learn or OpenAI. That is dependency inversion.
It also gives us graceful degradation for free: with no OpenAI key, DisabledStructuredOutput takes the same slot; with no network, HashingEmbedder replaces the real embedder.
And container.py is the composition root: the single place that calls constructors. Tests call override() to inject fakes, so unit tests never touch a real database.`);
}

/** Slide 8: ingest pipeline stages and the three stores. */
async function slideData() {
  const s = newSlide("light");
  chrome(s, { n: 8, section: 1, kicker: "02 · Data", title: "One idempotent import feeds three stores" });
  await shot(s, "sources-0.jpg", { x: 0.6, y: 1.72, w: 5.7, h: 3.45, crop: [0.03, 0.03, 0.97, 0.9], frame: null, align: "left", valign: "top", alt: "Sources page: 33 datasets flowing into six product areas" });
  text(s, "33 registered sources, each with licence and citation", { x: 0.6, y: 5.22, w: 5.7, h: 0.28, fontSize: 11.5, color: C.muted });
  // Pipeline stages grid.
  const PX = 6.75;
  label(s, "18 stages, skipped when their input fingerprint is unchanged", PX, 1.72, 6);
  const stages = ["acquire", "load_relational", "index_vectors", "sync_graph", "train_model", "predict_risks", "load_mitigations", "index_mitigations",
    "load_incident_links", "load_incident_ratings", "load_onet", "index_onet", "load_usage", "load_benchmarks", "load_atlas", "index_atlas", "load_disclosures", "index_disclosures"];
  const cw = 1.9;
  const ch = 0.34;
  stages.forEach((st, i) => {
    const col = i % 3;
    const row = Math.floor(i / 3);
    const x = PX + col * (cw + 0.1);
    const y = 2.05 + row * (ch + 0.12);
    const core = i < 8;
    box(s, { x, y, w: cw, h: ch, fill: core ? C.accentSoft : C.surface, line: core ? null : C.border, radius: 0.06 });
    text(s, `${String(i + 1).padStart(2, "0")} ${st}`, { x: x + 0.1, y, w: cw - 0.15, h: ch, fontFace: M, fontSize: 8.5, color: core ? C.accent : C.ink, valign: "middle" });
  });
  text(s, [
    { text: "Re-run with the same data: ", options: { color: C.muted } },
    { text: "every stage skipped, 0 rows written.", options: { bold: true, color: C.ink } },
  ], { x: PX, y: 4.85, w: 6, h: 0.3, fontSize: 12.5 });
  // Store cards.
  const cards = [
    ["MySQL 8.4", "System of record", "29 tables · audit columns · audit_log row for every change · soft delete only"],
    ["Qdrant", "Meaning search", "incident, fix, O*NET, ATLAS and disclosure vectors · cosine · 384-d"],
    ["Neo4j", "Relationships", "Incident, Entity, RiskDomain nodes · DEPLOYED, DEVELOPED, HARMED edges"],
  ];
  const w = (12.13 - 0.3 * 2) / 3;
  cards.forEach(([n, role, d], i) => {
    const x = 0.6 + i * (w + 0.3);
    box(s, { x, y: 5.65, w, h: 1.2, fill: C.surface, line: C.border, radius: 0.1 });
    iconDot(s, i === 0 ? "database" : i === 1 ? "scan-search" : "network", x + 0.2, 5.83, 0.5);
    text(s, n, { x: x + 0.85, y: 5.8, w: 1.6, h: 0.3, fontSize: 15, bold: true });
    text(s, role, { x: x + 2.3, y: 5.82, w: w - 2.45, h: 0.28, fontFace: M, fontSize: 9, color: C.accent, align: "right" });
    text(s, d, { x: x + 0.85, y: 6.14, w: w - 1.0, h: 0.62, fontSize: 10.5, color: C.muted });
  });
  s.addNotes(`[Speaker B · 4:40-5:30]
Data first. The sources page shows all 33 registered datasets and where each one is used; every chart carries its source's attribution line.
The ingest pipeline has 18 stages. Each stage records a fingerprint of its inputs; if the fingerprint has not changed, the stage is skipped. Rows are compared by content hash and written in batches of 1,000, so re-running with the same data writes zero rows. If a stage fails, the next run resumes there.
MySQL is the system of record: every table has audit columns, every change writes an audit_log row, and nothing is ever hard-deleted. Qdrant stores the vectors for meaning search. Neo4j stores who built, deployed or was harmed, so we can find related incidents.`);
}

/** Slide 9: four design decisions. */
async function slideDecisions() {
  const s = newSlide("light");
  chrome(s, { n: 9, section: 1, kicker: "02 · Design decisions", title: "Four rules keep the answers honest" });
  const cards = [
    ["quote", "The AI can only cite what it was shown", "Incident IDs in the prompt become a JSON-schema enum; a validator checks again.", "services/summary.py"],
    ["wifi-off", "It still works without an LLM", "No key, timeout or open circuit breaker → a deterministic template summary.", "llm/runner.py"],
    ["split", "Context never moves the score", "Vendor data, ratings and MITRE ATLAS sit beside the result, outside the formula.", "services/assessment.py"],
    ["history", "Nothing is ever hard-deleted", "Soft deletes plus an audit_log row for every insert, update and restore.", "db/audit.py"],
  ];
  const w = (12.13 - 0.35) / 2;
  const h = 2.3;
  cards.forEach(([ic, head, sub, file], i) => {
    const x = 0.6 + (i % 2) * (w + 0.35);
    const y = 1.75 + Math.floor(i / 2) * (h + 0.3);
    box(s, { x, y, w, h, fill: C.surface, line: C.border, radius: 0.12 });
    iconDot(s, ic, x + 0.35, y + 0.35, 0.8);
    text(s, head, { x: x + 1.45, y: y + 0.38, w: w - 1.75, h: 0.75, fontSize: 19, bold: true });
    text(s, sub, { x: x + 1.45, y: y + 1.15, w: w - 1.75, h: 0.65, fontSize: 13.5, color: C.muted });
    text(s, file, { x: x + 1.45, y: y + h - 0.42, w: w - 1.75, h: 0.24, fontFace: M, fontSize: 9, color: C.accent });
  });
  s.addNotes(`[Speaker B · 5:30-6:10]
Four design decisions we want to highlight.
One: early on the model cited incident numbers from memory that were not in the prompt. Now the allowed IDs are an enum in the JSON schema, so it physically cannot, and a validator checks again.
Two: every LLM call goes through one runner with timeouts, retries and a circuit breaker; if anything fails, a template writes the summary and the UI says so.
Three: extra context like vendor usage data never changes the score, so scores stay reproducible.
Four: data is never hard-deleted; every change is audited.`);
}

/** Slide 10: CI/CD and hosting. */
async function slideDeploy() {
  const s = newSlide("dark");
  chrome(s, { n: 10, section: 1, dark: true, kicker: "02 · Deployment", title: "Push to main, tested, live, with automatic rollback" });
  const card = (x, y, w, h, head, sub, ic) => {
    box(s, { x, y, w, h, fill: C.stage2, line: C.stageLine, radius: 0.1 });
    if (ic) icon(s, ic, x + 0.2, y + 0.2, 0.36, "glow");
    text(s, head, { x: x + (ic ? 0.7 : 0.2), y: y + 0.17, w: w - (ic ? 0.85 : 0.35), h: 0.4, fontSize: 13, bold: true, color: C.stageText, valign: "middle" });
    if (sub) text(s, sub, { x: x + 0.2, y: y + 0.66, w: w - 0.35, h: h - 0.75, fontSize: 10.5, color: C.stageMuted });
  };
  // Source and CI.
  card(0.6, 2.75, 1.9, 1.35, "git push", "to main on GitHub", "git-branch");
  card(3.0, 1.75, 2.8, 1.5, "GitHub Actions: test", "ruff check · ruff format · pytest (unit) · bash -n on deploy scripts", "check");
  card(3.0, 3.6, 2.8, 1.5, "GitHub Actions: deploy", "git archive → scp with a restricted key → riskradar-release <sha>", "rocket");
  arrow(s, 2.52, 3.2, 2.98, 2.5, { color: C.glow });
  arrow(s, 4.4, 3.27, 4.4, 3.58, { color: C.glow });
  // EC2 host.
  box(s, { x: 6.3, y: 1.75, w: 6.43, h: 3.35, fill: null, line: C.glow, lineW: 1, dash: "dash", radius: 0.12 });
  text(s, "AWS EC2 apps-1 · m7i-flex.large · 8 GB", { x: 6.55, y: 1.88, w: 6, h: 0.3, fontFace: M, fontSize: 10, bold: true, color: C.glow });
  card(6.55, 2.35, 1.85, 1.15, "nginx", "TLS · HSTS · 10 req/s per IP", "lock");
  card(8.65, 2.35, 1.9, 1.15, "uvicorn", "FastAPI under systemd, 1 GB cap", "server");
  card(10.8, 2.35, 1.7, 1.15, "MySQL", "8.4, native", "database");
  card(10.8, 3.7, 1.7, 1.15, "Qdrant · Neo4j", "docker compose", "boxes");
  card(6.55, 3.7, 4.0, 1.15, "api.riskradar.ryan-yan.site", "behind Cloudflare DNS", "globe");
  arrow(s, 8.42, 2.92, 8.63, 2.92, { color: C.glow });
  arrow(s, 10.57, 2.92, 10.78, 2.92, { color: C.glow });
  arrow(s, 10.57, 3.2, 10.78, 4.1, { color: C.glow });
  arrow(s, 5.82, 4.35, 6.28, 4.35, { color: C.glow });
  // Release steps.
  label(s, "riskradar-release on the host", 0.6, 5.5, 5, C.glow);
  const steps = ["new venv", "init-db", "switch symlink", "restart service", "poll /ready 90 s", "rollback if red"];
  const sw = (12.13 - 0.35 * 5) / 6;
  steps.forEach((st, i) => {
    const x = 0.6 + i * (sw + 0.35);
    const last = i === steps.length - 1;
    chip(s, st, x, 5.85, sw, { fill: C.stage2, color: last ? "F0A23B" : C.stageText, line: last ? "F0A23B" : C.stageLine, size: 10.5, h: 0.42 });
    if (!last) arrow(s, x + sw + 0.03, 6.06, x + sw + 0.32, 6.06, { color: C.stageMuted, w: 1 });
  });
  text(s, "Frontend: AWS Amplify builds frontend/ on every push and serves riskradar.ryan-yan.site with CSP and HSTS headers.", { x: 0.6, y: 6.5, w: 12.1, h: 0.3, fontSize: 11, color: C.stageMuted });
  s.addNotes(`[Speaker B · 6:10-6:40]
Deployment. A push to main triggers GitHub Actions: lint and the unit test suite first; only if they pass does the deploy job ship a git archive to our EC2 server over a restricted SSH key.
On the server, nginx terminates TLS and rate-limits, uvicorn runs FastAPI under systemd, MySQL runs natively, Qdrant and Neo4j in Docker.
The release script builds a fresh virtualenv, migrates the schema, switches a symlink, restarts, and polls the readiness endpoint for 90 seconds. If it does not come up healthy, it rolls back automatically.
The frontend is built and hosted by AWS Amplify.`);
}

/** Slide 11: OOP code walkthrough. */
async function slideOop() {
  const s = newSlide("light");
  chrome(s, { n: 11, section: 2, kicker: "03 · Code walkthrough · OOP", title: "A contract, an implementation, one place to wire them" });
  codeCard(s, {
    x: 0.6, y: 1.72, w: 5.85, h: 3.95, file: "src/risk_radar/ml/base.py",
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
    x: 6.88, y: 1.72, w: 5.85, h: 3.95, file: "src/risk_radar/container.py  (abridged)",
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
    ["SklearnRiskModel matches RiskModel by shape: no inheritance, easy to fake in tests.", 0.6],
    ["_lazy() builds each service once, behind a per-name lock (double-checked locking).", 6.88],
  ];
  notes.forEach(([t, x]) => {
    iconDot(s, "check", x, 5.95, 0.42, { fill: C.accent, color: "white" });
    text(s, t, { x: x + 0.6, y: 5.9, w: 5.2, h: 0.75, fontSize: 13.5, color: C.ink, valign: "middle" });
  });
  s.addNotes(`[Speaker B · 6:40-7:40]
Here is that design in real code. On the left, RiskModel is a Protocol: three members, no implementation. Our SklearnRiskModel satisfies it structurally, without inheriting from it, and so can any fake in a test.
On the right, the container property for the assessment service. It passes in the search, the model provider, the checklists and the LLM port, all as interfaces. _lazy creates the service once, on first use, using a per-name lock so two threads cannot build it twice.
Every class and function in the codebase has a one-line docstring; ruff enforces formatting and lint in CI.`);
}

/** Slide 12: pandas data processing code and cleaning results. */
async function slidePandas() {
  const s = newSlide("light");
  chrome(s, { n: 12, section: 2, kicker: "03 · Code walkthrough · Data processing", title: "pandas turns messy public data into clean tables" });
  codeCard(s, {
    x: 0.6, y: 1.72, w: 6.6, h: 3.7, file: "src/risk_radar/mitigations/reader.py  (abridged)", size: 10.5,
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
  // Before / after bars.
  const PX = 7.65;
  label(s, "Rows in → rows kept after cleaning", PX, 1.75, 5);
  const bars = [
    ["News reports", 8191, 7379],
    ["Mitigations", 2206, 2124],
    ["Incidents", 1834, 1832],
  ];
  const maxW = 3.55;
  bars.forEach(([name, raw, kept], i) => {
    const y = 2.15 + i * 1.02;
    text(s, name, { x: PX, y, w: 2.4, h: 0.28, fontSize: 13, bold: true });
    const rw = maxW * (raw / raw);
    const kw = maxW * (kept / raw);
    box(s, { x: PX, y: y + 0.36, w: rw, h: 0.2, fill: C.surface2, line: null, radius: 0.04 });
    box(s, { x: PX, y: y + 0.36, w: kw, h: 0.2, fill: C.accent, line: null, radius: 0.04 });
    text(s, `${raw.toLocaleString("en-US")} → ${kept.toLocaleString("en-US")}`, { x: PX + maxW + 0.15, y: y + 0.28, w: 1.4, h: 0.34, fontFace: M, fontSize: 11, bold: true, color: C.accent, valign: "middle" });
  });
  const rules = ["JSON-list repair", "duplicate chains", "company aliases", "date parsing", "orphan links dropped", "402 definitions repaired"];
  rules.forEach((r, i) => {
    const col = i % 2;
    const row = Math.floor(i / 2);
    chip(s, r, PX + col * 2.6, 5.2 + row * 0.44, 2.45, { fill: C.surface, color: C.ink, line: C.border, size: 9.5 });
  });
  text(s, "Every repair and drop is counted in a DataQualityReport and logged as a warning; bad input raises a typed error instead of failing silently.", { x: 0.6, y: 5.65, w: 6.6, h: 0.8, fontSize: 12.5, color: C.muted });
  s.addNotes(`[Speaker B · 7:40-8:20]
Data processing is pandas end to end. Readers load CSVs and the MIT Excel workbook as all-string frames, in chunks, skipping heavy columns we do not store.
This function is a typical cleaning rule: a boolean mask finds rows whose definition is blank but which have "additional information", moves that text over, and records how many rows it repaired in a data-quality report. 402 mitigations were fixed this way.
On the right: 8,191 raw report records become 7,379 clean ones; 2,206 mitigation rows become 2,124. Other rules repair malformed JSON lists, resolve duplicate chains, merge company aliases and parse dates.
Missing required columns raise a typed DataQualityError, so a broken download never loads silently.`);
}

/** Slide 13: classifier comparison and evaluation views. */
async function slideModel() {
  const s = newSlide("light");
  chrome(s, { n: 13, section: 2, kicker: "03 · Code walkthrough · Model", title: "Three classifiers compete; the best macro-F1 wins" });
  label(s, "Macro-F1, stratified 5-fold CV on 1,496 human labels", 0.6, 1.75, 6);
  const models = [["TF-IDF + logistic regression", 0.609, true], ["TF-IDF + linear SVM", 0.584, false], ["TF-IDF + naive Bayes", 0.565, false]];
  const maxW = 4.0;
  models.forEach(([n, v, win], i) => {
    const y = 2.2 + i * 1.0;
    text(s, n, { x: 0.6, y, w: 4.5, h: 0.3, fontSize: 14, bold: win, color: win ? C.ink : C.muted });
    box(s, { x: 0.6, y: y + 0.4, w: maxW, h: 0.32, fill: C.surface2, line: null, radius: 0.05 });
    box(s, { x: 0.6, y: y + 0.4, w: maxW * (v / 0.7), h: 0.32, fill: win ? C.accent : C.borderStrong, line: null, radius: 0.05 });
    text(s, v.toFixed(3), { x: 0.6 + maxW + 0.2, y: y + 0.36, w: 1.0, h: 0.4, fontFace: M, fontSize: 16, bold: true, color: win ? C.accent : C.muted, valign: "middle" });
    if (win) iconDot(s, "check", 0.6 + maxW + 1.2, y + 0.38, 0.36, { fill: C.accent, color: "white" });
  });
  text(s, "Bar scale 0 to 0.70", { x: 0.6, y: 5.1, w: 3, h: 0.24, fontSize: 10, color: C.muted });
  box(s, { x: 0.6, y: 5.6, w: 5.8, h: 1.15, fill: C.accentSoft, line: null, radius: 0.1 });
  text(s, [
    { text: "Model version = ", options: { color: C.ink } },
    { text: "hash(data, params, library versions)", options: { fontFace: M, bold: true, color: C.accent, breakLine: true } },
    { text: "Same data, same model; the API hot-swaps a new one.", options: { color: C.muted } },
  ], { x: 0.85, y: 5.6, w: 5.4, h: 1.15, fontSize: 13, valign: "middle", lineSpacingMultiple: 1.15 });
  await shot(s, "model-4.jpg", { x: 6.9, y: 1.72, w: 5.83, h: 2.6, valign: "top", alt: "Confusion matrix of the active classifier" });
  text(s, "Where it gets confused: rows are true risk types, columns are guesses", { x: 6.9, y: 4.4, w: 5.83, h: 0.28, fontSize: 11, color: C.muted });
  await shot(s, "model-5.jpg", { x: 6.9, y: 4.85, w: 5.83, h: 1.6, valign: "top", alt: "Per risk type scores" });
  s.addNotes(`[Speaker B · 8:20-9:00]
The classifier that produces half of each score. We train three scikit-learn candidates on TF-IDF features of the 1,496 incidents that people labeled with an MIT risk type, and evaluate them with stratified 5-fold cross-validation. We pick by macro-F1, because the 7 classes are imbalanced and we care about the small ones too. Logistic regression wins with 0.609.
On the right is the confusion matrix from our Model page: misuse is easy, social harm is the hardest.
The model version is a fingerprint of data, parameters and library versions, so retraining on the same data is skipped and results are reproducible.`);
}

/** Slide 14: test suite numbers, a parametrized test and the CI gate. */
async function slideTesting() {
  const s = newSlide("light");
  chrome(s, { n: 14, section: 2, kicker: "03 · Code walkthrough · Testing", title: "1,069 pytest cases guard every layer" });
  const stats = [["1,069", "pytest cases", "880 test functions, 107 unit files"], ["9", "integration suites", "real MySQL, Qdrant, Neo4j, test-only data"], ["258", "frontend tests", "vitest + Testing Library"]];
  stats.forEach(([num, head, sub], i) => {
    const y = 1.75 + i * 1.32;
    text(s, num, { x: 0.6, y, w: 2.3, h: 0.7, fontFace: M, fontSize: 36, bold: true, color: i === 0 ? C.accent : C.ink });
    text(s, head, { x: 0.6, y: y + 0.68, w: 3.6, h: 0.28, fontSize: 14, bold: true });
    text(s, sub, { x: 0.6, y: y + 0.95, w: 3.8, h: 0.28, fontSize: 11.5, color: C.muted });
  });
  codeCard(s, {
    x: 4.75, y: 1.72, w: 7.98, h: 3.6, file: "tests/unit/domain/test_domain_models.py  (case labels added)", size: 10,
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
  // CI gate.
  label(s, "CI gate before every deploy", 4.75, 5.62, 5);
  const ci = [["ruff check", 1.5], ["ruff format --check", 2.3], ["pytest -q", 1.5], ["deploy", 1.4]];
  let cx = 4.75;
  ci.forEach(([t, cw], i) => {
    chip(s, t, cx, 5.95, cw, { fill: i === 3 ? C.accent : C.surface, color: i === 3 ? "FFFFFF" : C.ink, line: i === 3 ? null : C.border, size: 10.5, h: 0.42 });
    if (i < 3) arrow(s, cx + cw + 0.03, 6.16, cx + cw + 0.29, 6.16, { color: C.borderStrong, w: 1 });
    cx += cw + 0.32;
  });
  text(s, "Unit tests use fakes from tests/, injected with container.override(); no network, deterministic.", { x: 4.75, y: 6.5, w: 8, h: 0.3, fontSize: 11.5, color: C.muted });
  s.addNotes(`[Speaker B · 9:00-9:40]
Testing. 1,069 pytest cases from 880 test functions cover normal, edge and invalid inputs. This example is typical: one parametrized test checks a normal label, a bare number, blank input, a missing value, and an unknown domain that must be rejected.
Unit tests use fakes injected through container.override, so they need no network and no database. Nine integration suites run against real MySQL, Qdrant and Neo4j, but only on throw-away test databases. The frontend adds 258 vitest tests.
CI runs ruff and the unit suite on every push, and the deploy only happens if they pass.`);
}

/** Slide 15: live demo storyboard. */
async function slideDemo() {
  const s = newSlide("dark");
  chrome(s, { n: 15, section: 3, dark: true, kicker: "04 · Live demo", title: "Live: check a hospital triage chatbot" });
  const steps = [
    ["home-filled.jpg", [0, 0, 1, 1], "Describe", "Paste one paragraph, press Check risks"],
    ["result-top.jpg", [0, 0, 1, 1], "Read", "Top risks, cited summary, closest incidents"],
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
  text(s, "no sign-up · about 15 s per check · works offline without an API key", { x: 6.2, y: 5.65, w: 6.3, h: 0.95, fontSize: 13, color: C.stageMuted, valign: "middle", align: "right" });
  s.addNotes(`[Speakers A + B · 9:40-14:00 · LIVE DEMO, about 4.5 minutes]
Speaker A drives steps 1-2, Speaker B drives steps 3-4. Open https://riskradar.ryan-yan.site in a second tab before the talk.
1 Describe (A, 45 s): click "Hospital triage chatbot" under the box, then Check risks. Point at the six steps lighting up on the rail and the progress panel.
2 Read (A, 1:30): AI summary over the star map; lines go to the closest incidents. Scroll: Top risks (each bar = model part + similar-incidents part), Summary cards with incident chips (click one), knowledge graph, attack chain if shown, What to do. Mention Export report.
3 Explore (B, 1:15): Trends page: change the year range, toggle a risk-type chip and "Include model guesses"; all charts update together. Optionally open Companies > OpenAI, or AI labs > usage map (switch the vendor measure).
4 Ask (B, 1:00): back on the result, "Ask about this", click "What should I fix first?". Show the cited incident chips and the Sources list in the answer.
Fallback if the network fails: slide 16 shows the same views as screenshots.`);
}

/** Slide 16: six interactive visualizations and their controls. */
async function slideViz() {
  const s = newSlide("light");
  chrome(s, { n: 16, section: 3, kicker: "04 · Visualizations", title: "Every chart answers one question, and you can steer it" });
  const tiles = [
    ["trends-stage.jpg", [0.3, 0.12, 1, 0.84], "Incidents per year", "filter years and risk types", true],
    ["trends-card-2.jpg", [0.38, 0.1, 1, 0.95], "Year × risk type heatmap", "toggle model guesses, chart or table", true],
    ["res-4.jpg", [0, 0.1, 0.72, 0.8], "How incidents connect", "hover a node to light its links", true],
    ["res-6.jpg", [0.12, 0.205, 0.88, 0.905], "From description to fixes", "wider band = higher risk score"],
    ["usage-0.jpg", [0, 0.08, 1, 0.78], "How people use AI", "switch vendor measure, search countries"],
    ["disc-0.jpg", [0, 0.2, 1, 0.84], "What vendors disclosed", "vendor chips, risk filter, search"],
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
  s.addNotes(`[Speaker B · backup during the demo, or 14:00 if time]
Six of our interactive visualizations, all ECharts or canvas, all on real data. Trends: year range and risk-type filters drive every chart on the page, and each chart can flip to a table for screen readers. The heatmap shows misuse exploding after 2023. The knowledge graph and the flow diagram explain one risk check. The AI labs pages show vendor-published usage data on a dot-matrix world map and 285 vendor-disclosed misuse cases, each with filters and search.`);
}

/** Slide 17: limitations and next steps. */
async function slideLimits() {
  const s = newSlide("light");
  chrome(s, { n: 17, section: 4, kicker: "05 · Limitations and next steps", title: "What the radar cannot see yet" });
  const colW = 5.85;
  label(s, "Limitations", 0.6, 1.75, 4, C.caution);
  label(s, "Next steps", 6.88, 1.75, 4, C.accent);
  const limits = [
    ["calendar-clock", "Dates mean “made public”", "Trends partly measure media attention."],
    ["languages", "Over 95% of reports are English", "Harm elsewhere is under-counted."],
    ["tags", "Labels are thin for 2026", "~30% labeled; classifier macro-F1 is 0.61."],
    ["triangle-alert", "Not a safety certificate", "A quiet result means no similar history, not no risk."],
  ];
  const next = [
    ["languages", "Add non-English incident sources", "e.g. full OECD AIM coverage, translated."],
    ["user-check", "Active learning for labels", "Send low-confidence predictions to human review."],
    ["server", "Scale past one API worker", "Move per-IP AI limits from memory to Redis."],
    ["history", "Saved checks with alerts", "Re-check when new matching incidents arrive."],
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
Limits. The incident dates record when something became public, so trends partly reflect media attention. Over 95% of reports are in English. Only about 30% of 2026 incidents have human labels, and our classifier's macro-F1 is 0.61, so we always show both halves of the score. And a quiet result means no similar history, not that a system is safe.
Next steps map to those limits: non-English sources, active learning that sends uncertain predictions to human labelers, moving the in-memory AI rate limits to Redis so we can run more than one API worker, and saved checks that alert you when a new matching incident appears.`);
}

/** Slide 18: thank you, Q&A, QR code. */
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
  text(s, "Data: AI Incident Database (CC BY-SA 4.0) · MIT AI Risk Repository and Mitigations (CC BY 4.0) · 31 more sources on /sources", { x: 0.8, y: 6.75, w: 11.9, h: 0.3, fontSize: 9.5, color: C.stageMuted });
  s.addNotes(`[Both · Q&A, 5 minutes]
Thank you. The QR code opens the live site; the code is on GitHub.
Likely questions:
- Why not let the LLM score risks? Scores must be reproducible and explainable; the LLM only writes the summary and can only cite what we retrieved.
- How accurate is it? Classifier macro-F1 0.609 on 7 classes; the other half of the score comes straight from the closest real incidents, and both halves are shown.
- Why three databases? Each does one job: relational truth with audit (MySQL), similarity search (Qdrant), relationships (Neo4j).
- What did AI tools do? Covered in the report: they helped write code and reviews; every output was checked by tests, linters and manual review in the browser.`);
}

(async () => {
  await slideTitle();
  await slideHook();
  await slideGap();
  await slideAnswer();
  await slideArchitecture();
  await slideFlow();
  await slideClasses();
  await slideData();
  await slideDecisions();
  await slideDeploy();
  await slideOop();
  await slidePandas();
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
