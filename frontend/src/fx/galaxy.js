// Risk star map: every incident as a glowing point at its t-SNE position; a check flies in, links to its matches.
// opts: { map, check, flyIn, highlightDomain, highlightIds (number[]: light these incidents, dim the rest; without a
//   check the autopilot tours them), mode: 'full'|'focus', labels, onPick(id), onHover(id|null),
//   fit: 'contain' (default, whole map visible) | 'cover' (map fills the whole stage, edges cropped),
//   padding: { left, right, top, bottom } in CSS px: free area the camera centers in; labels stay inside it,
//   interactive: true (default) | false: no wheel zoom, drag pan or double-click reset; hover tooltips stay and clicks
//     on matches still call onPick,
//   autopilot: false (default) | true: after landing the camera tours stops in a loop (each match, the whole check,
//     the top-3 risk domains; without a check, the 7 domain territories), onStop(stop, index, total) fires per stop;
//     stop = {type:'incident', id} | {type:'check'} | {type:'domain', domain} }.
// opts.build (0-4, while a check runs on Assess): stars gather and settle in step with the phases (see "build-up").
// Instance: update(opts), setDomain(i), focusIncident(id), tourTo(stop) (go now, hold 8 s, then continue),
//   setAutopilot(on), stops (getter: current tour stop list, the same objects onStop reports), pause(), resume(),
//   destroy(). All opts work in update(). Pausing also pauses the tour.
import * as C from "../lib/risk";
import { getIncidentMap, rgb01 } from "./core";


const TAU = Math.PI * 2;
const ease = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : 1 - Math.pow(1 - x, 3));
const easeIO = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const FOCUS_ZOOM = 2.2;
const T_STREAM = 1.3; // particles converge
const T_CAM = 1.1; // camera eases in
const T_LINK = 0.18; // stagger per link
const LINK_DRAW = 0.7;

/** Soft glow sprite: crisp core plus wide additive halo. */
function sprite(rgba, size = 64, core = 0.18) {
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const g = c.getContext("2d");
  const r = size / 2;
  const grad = g.createRadialGradient(r, r, 0, r, r, r);
  const base = rgba.replace(/,[\d.]+\)$/, ",");
  grad.addColorStop(0, base + "1)");
  grad.addColorStop(core, base + "0.85)");
  grad.addColorStop(core * 1.8, base + "0.22)");
  grad.addColorStop(0.6, base + "0.05)");
  grad.addColorStop(1, base + "0)");
  g.fillStyle = grad;
  g.fillRect(0, 0, size, size);
  return c;
}

/** Assessment attached to check `k` of the map (checks carry their own `assessment`, see fx/galaxyData). */
function findAssessment(map, k) {
  return map.checks?.[k]?.assessment ?? null;
}

// ---- heavy precompute, shared across mounts and warmable in idle slices (warmGalaxy) ----
const NEB_S = 512;
const NEB_R = 11;
/** Cached work for one rows array: territories per domain, blurred density grids, canvases per palette key. */
let prep = null;
/** The precompute record for `rows` (a new map resets it). */
function prepFor(rows) {
  if (!prep || prep.rows !== rows) prep = { rows, terr: [null], grids: [], max: 0, canvases: null, key: "" };
  return prep;
}

/** Territory of domain `d`: median and 10-90% extent of the densest 60% of its points (outliers ignored). */
function territory(rows, d) {
  const pts = [];
  for (let i = 0; i < rows.length; i++) if (rows[i][3] === d) pts.push(i);
  if (pts.length < 5) return null;
  const dens = pts.map((i) => {
    let n = 0;
    for (const j of pts) { const dx = rows[i][1] - rows[j][1], dy = rows[i][2] - rows[j][2]; if (dx * dx + dy * dy < 0.0016) n++; }
    return [n, i];
  });
  dens.sort((a, b) => b[0] - a[0]);
  const core = dens.slice(0, Math.ceil(pts.length * 0.6)).map((p) => p[1]);
  const xs = core.map((i) => rows[i][1]).sort((a, b) => a - b), ys = core.map((i) => rows[i][2]).sort((a, b) => a - b);
  const q = (a, f) => a[Math.min(a.length - 1, Math.floor(a.length * f))];
  return { x: q(xs, 0.5), y: q(ys, 0.5), w: q(xs, 0.9) - q(xs, 0.1), h: q(ys, 0.9) - q(ys, 0.1) };
}

/** All 7 territories (index 1..7), computing the missing ones. */
function territories(rows) {
  const p = prepFor(rows);
  for (let d = 1; d <= 7; d++) if (p.terr[d] === undefined) p.terr[d] = territory(rows, d);
  return p.terr;
}

/** Blurred density grid of domain `d` (binned counts, triple box blur ≈ Gaussian). */
function densityGrid(rows, d) {
  const S = NEB_S, R = NEB_R;
  const a = new Float32Array(S * S);
  const tmp = new Float32Array(S * S);
  for (let i = 0; i < rows.length; i++) {
    if (rows[i][3] !== d) continue;
    a[Math.min(S - 1, (rows[i][2] * S) | 0) * S + Math.min(S - 1, (rows[i][1] * S) | 0)] += 1;
  }
  for (let pass = 0; pass < 3; pass++) {
    for (let y = 0; y < S; y++) {
      let acc = 0;
      for (let x = -R; x < S + R; x++) {
        if (x + R < S) acc += a[y * S + x + R] || 0;
        if (x - R - 1 >= 0) acc -= a[y * S + x - R - 1];
        if (x >= 0 && x < S) tmp[y * S + x] = acc / (2 * R + 1);
      }
    }
    for (let x = 0; x < S; x++) {
      let acc = 0;
      for (let y = -R; y < S + R; y++) {
        if (y + R < S) acc += tmp[(y + R) * S + x];
        if (y - R - 1 >= 0) acc -= tmp[(y - R - 1) * S + x];
        if (y >= 0 && y < S) a[y * S + x] = acc / (2 * R + 1);
      }
    }
  }
  return a;
}

/** Grid of domain `d`, cached (and the running max for the tone curve). */
function gridFor(rows, d) {
  const p = prepFor(rows);
  if (!p.grids[d]) {
    p.grids[d] = densityGrid(rows, d);
    for (const v of p.grids[d]) if (v > p.max) p.max = v;
  }
  return p.grids[d];
}

/** Paint domain `d`'s grid into a canvas in color [r, g, b] (soft tone curve, faded borders). */
function nebulaCanvas(a, max, [r, g, b]) {
  const S = NEB_S;
  const c = document.createElement("canvas");
  c.width = c.height = S;
  const cx = c.getContext("2d");
  const img = cx.createImageData(S, S);
  for (let j = 0; j < a.length; j++) {
    // Fade to zero toward the image border so the nebula never ends in a visible straight edge.
    const px = j % S, py = (j / S) | 0;
    const e = Math.min(px, S - 1 - px, py, S - 1 - py) / (S * 0.08);
    const win = e >= 1 ? 1 : e * e * (3 - 2 * e);
    const v = Math.pow(a[j] / max, 0.6) * 0.22 * win;
    img.data[j * 4] = r * 255;
    img.data[j * 4 + 1] = g * 255;
    img.data[j * 4 + 2] = b * 255;
    img.data[j * 4 + 3] = v * 255;
  }
  cx.putImageData(img, 0, 0);
  return c;
}

/** The 7 nebula canvases for `rows` in the colors `rgb(name)` returns, cached per palette; `only` builds one domain. */
function nebulaCanvases(rows, rgb, only) {
  const p = prepFor(rows);
  for (let d = 1; d <= 7; d++) gridFor(rows, d);
  const cols = Array.from({ length: 7 }, (_, k) => rgb(`--c-stage-series-${k + 1}`));
  const key = cols.join("|");
  if (p.key !== key || !p.canvases) {
    p.canvases = [];
    p.key = key;
  }
  for (let d = 1; d <= 7; d++) if ((only == null || only === d) && !p.canvases[d - 1]) p.canvases[d - 1] = nebulaCanvas(p.grids[d], p.max, cols[d - 1]);
  return p.canvases;
}

/**
 * Do the galaxy's heavy setup for `map` ahead of time, one small step per idle slot (`schedule` runs a callback when
 * the browser is idle and returns a cancel function), so a later mount is cheap. Returns a cancel function.
 */
export function warmGalaxy(map, schedule) {
  const rows = map.rows;
  const rgb = (name) => rgb01(document.documentElement, name);
  const steps = [];
  for (let d = 1; d <= 7; d++)
    steps.push(
      () => {
        const p = prepFor(rows);
        if (p.terr[d] === undefined) p.terr[d] = territory(rows, d);
      },
      () => gridFor(rows, d),
    );
  for (let d = 1; d <= 7; d++) steps.push(() => nebulaCanvases(rows, rgb, d));
  let cancel = () => {};
  const next = (k) => {
    if (k >= steps.length) return;
    cancel = schedule(() => {
      steps[k]();
      next(k + 1);
    });
  };
  next(0);
  return () => cancel();
}

/** Effect "galaxy" definition: mount(el, opts, kit) returns the live instance. */
export const galaxy = {
  mount(el, opts, kit) {
    let o = { check: null, flyIn: true, highlightDomain: 0, mode: "full", labels: true, ...opts };
    // Arriving from a check (fly-in, not already landed): reveal the map instead of showing it fully drawn at once.
    const introOn = !!o.flyIn && !o.landed;
    const map = o.map || getIncidentMap();
    const rows = map.rows;
    const N = rows.length;
    const byId = new Map();
    let yMin = 1e9, yMax = -1e9;
    for (let i = 0; i < N; i++) {
      byId.set(rows[i][0], i);
      if (rows[i][4]) { yMin = Math.min(yMin, rows[i][4]); yMax = Math.max(yMax, rows[i][4]); }
    }
    const rnd = kit.rng(11);
    const phase = new Float32Array(N).map(() => rnd() * TAU);
    const speed = new Float32Array(N).map(() => 0.6 + rnd() * 1.1);
    const recency = new Float32Array(N).map((_, i) => (rows[i][4] ? (rows[i][4] - yMin) / Math.max(1, yMax - yMin) : 0.3));

    const terr = territories(rows);

    const box = kit.canvas();
    const ctx = box.ctx;
    el.tabIndex = 0;
    // Tooltip and callout share one stage-token skin (inline: fx.css is shared, this keeps the change local).
    const skin = (n) =>
      Object.assign(n.style, {
        background: "color-mix(in oklab, var(--c-stage-2) 92%, transparent)",
        color: "var(--c-stage-text)",
        border: "1px solid var(--c-stage-line)",
        borderRadius: "8px",
        boxShadow: "0 8px 24px color-mix(in oklab, var(--c-stage) 70%, transparent)",
        padding: "8px 10px",
      });
    const tip = document.createElement("div");
    tip.className = "fx-tip";
    skin(tip);
    el.appendChild(tip);
    const card = document.createElement("div");
    card.className = "fx-tip";
    skin(card);
    Object.assign(card.style, { width: "250px", maxWidth: "250px" });
    el.appendChild(card);
    const muted = "color:var(--c-stage-muted)";

    // ---- palette (re-read on update) ----
    let pal;
    let nebula = null;
    function readPalette() {
      const series = [kit.color("--c-stage-unlabeled")];
      for (let d = 1; d <= 7; d++) series.push(kit.color(`--c-stage-series-${d}`));
      pal = {
        series,
        sprites: series.map((c) => sprite(c)),
        glow: kit.color("--c-glow"),
        glowSprite: sprite(kit.color("--c-glow"), 96, 0.12),
        crit: kit.color("--c-stage-critical"),
        critSprite: sprite(kit.color("--c-stage-critical"), 64),
        text: kit.color("--c-stage-text"),
        muted: kit.color("--c-stage-muted"),
        line: kit.color("--c-stage-line"),
        stage: kit.color("--c-stage", 0.78),
        glowA: (a) => pal.glow.replace(/,[\d.]+\)$/, `,${a})`),
        critA: (a) => pal.crit.replace(/,[\d.]+\)$/, `,${a})`),
      };
      const key = series.join();
      if (key !== nebulaKey) {
        nebulaKey = key;
        // Shared across mounts for the same rows + palette, so Results reuses the map the Assess stage just built.
        nebula = buildNebula();
      }
    }
    let nebulaKey = "";

    /** Nebula canvases for the current palette (shared precompute; see nebulaCanvases). */
    const buildNebula = () => nebulaCanvases(rows, (name) => kit.rgb01(name));
    readPalette();

    // ---- camera: world (0..1) -> screen, uniform scale ----
    const cam = { x: 0.5, y: 0.5, z: 1 };
    const camT = { x: 0.5, y: 0.5, z: 1 };
    let userCam = false; // user moved the camera: stop auto-following
    const pad = 28;
    const P = () => ({ left: 0, right: 0, top: 0, bottom: 0, ...(o.padding || {}) });
    const aw = () => Math.max(80, box.width - P().left - P().right);
    const ah = () => Math.max(80, box.height - P().top - P().bottom);
    const pcx = () => P().left + aw() / 2;
    const pcy = () => P().top + ah() / 2;
    // contain fits the map in the padded area (focus overscans a little); cover fills the whole stage
    const base = () =>
      o.fit === "cover" ? Math.max(box.width, box.height) : o.mode === "focus" ? Math.min(aw(), ah() * 1.3) : Math.min(aw(), ah()) - pad * 2;
    const sx = (x) => pcx() + (x - cam.x) * base() * cam.z;
    const sy = (y) => pcy() + (y - cam.y) * base() * cam.z;
    const wx = (px) => cam.x + (px - pcx()) / (base() * cam.z);
    const wy = (py) => cam.y + (py - pcy()) / (base() * cam.z);
    function clampCam(c) {
      c.z = clamp(c.z, 1, 10);
      const B = base() * c.z;
      const lx = pcx() / B, hx = (box.width - pcx()) / B, ly = pcy() / B, hy = (box.height - pcy()) / B;
      c.x = lx + hx >= 1 ? 0.5 : clamp(c.x, lx, 1 - hx);
      c.y = ly + hy >= 1 ? 0.5 : clamp(c.y, ly, 1 - hy);
    }

    // ---- domain focus ----
    const dimA = new Float32Array(8).fill(1);
    const dimT = new Float32Array(8).fill(1);
    let tourDomain = 0; // domain the autopilot is showing (overrides highlightDomain while there)
    function applyDim() {
      const d = tourDomain || o.highlightDomain;
      // opts.glow {domain: 0..1}: light several territories by weight (Assess scoring phase); the rest stay calm.
      const glow = !tourDomain && o.glow;
      for (let k = 0; k < 8; k++) dimT[k] = glow ? (glow[k] != null ? 0.6 + 0.9 * glow[k] : 0.45) : !d || k === d ? 1 : tourDomain ? 0.25 : 0.15;
      if (kit.reduced()) dimA.set(dimT);
    }
    // ---- incident highlight (opts.highlightIds) ----
    let hl = new Set();
    function setHighlight(ids) {
      hl = new Set((ids || []).filter((id) => byId.has(id)));
      if (tour.on) resetTour();
      loop.redraw();
    }
    function setDomain(i) {
      o.highlightDomain = i || 0;
      applyDim();
      loop.redraw();
    }

    // ---- check state ----
    let chk = null; // {k, x, y, from:{x,y}|null, t0, neigh:[idx], crit:domain|0}
    // ---- build-up while a check runs (opts.build: 0 reading, 1 numbers, 2 searching, 3 scoring, 4 summary) ----
    // Stars start scattered and faint, drift into place at 1, a scan ripple runs at 2 until the check lands.
    const scat = Array.from({ length: rows.length }, () => [rnd(), rnd(), rnd()]);
    let buildAt = [];
    /** Seconds since build level `n` started (-1 when not reached; Infinity when not building). */
    const since = (n) => (o.build == null ? Infinity : buildAt[n] == null ? -1 : clock - buildAt[n]);
    let clock = 0;
    const stream = Array.from({ length: 46 }, () => ({ y: rnd(), d: rnd() * 0.5, c: rnd() * 2 - 1, s: 0.6 + rnd() * 1.4 }));
    let focusN = -1;

    // ---- autopilot tour (own clock: advances only while frames run, so pause also pauses the tour) ----
    const T_TRAVEL = 1.6;
    let tourClock = 0;
    let tween = null; // {from, to, t0, dur}
    const tour = { on: !!o.autopilot, stops: [], idx: -1, next: 1.5, cur: null, t0: 0, to: null };
    function resetTour() {
      Object.assign(tour, { idx: -1, cur: null, next: tourClock + 1.5, to: null, stops: [] });
      tween = null;
      if (tourDomain) { tourDomain = 0; applyDim(); }
      showCard(null);
    }
    function buildStops() {
      if (!chk && hl.size) return [...hl].slice(0, 12).map((id) => ({ type: "incident", id }));
      if (!chk) return [1, 2, 3, 4, 5, 6, 7].filter((d) => terr[d]).map((domain) => ({ type: "domain", domain }));
      const a = findAssessment(map, chk.k);
      const doms = a ? C.rankedRisks(a).filter((r) => r.i && terr[r.i]).slice(0, 3).map((r) => r.i) : [];
      return [...chk.neigh.map((i) => ({ type: "incident", id: rows[i][0] })), { type: "check" }, ...doms.map((domain) => ({ type: "domain", domain }))];
    }
    const sameStop = (a, b) => a.type === b.type && a.id === b.id && a.domain === b.domain;
    function stopCam(s) {
      if (s.type === "incident") { const i = byId.get(s.id); return { x: rows[i][1], y: rows[i][2], z: 3 }; }
      if (s.type === "check") return checkCam();
      const t = terr[s.domain];
      const z = Math.min(aw() / ((t.w + 0.06) * base()), ah() / ((t.h + 0.06) * base()));
      return { x: t.x, y: t.y, z: clamp(z, 1, chk ? 4 : 1.7) };
    }
    const dwell = (s) => (s.type === "incident" ? T_TRAVEL + 3.5 : s.type === "check" ? T_TRAVEL + 3 : chk ? T_TRAVEL + 3.5 : 3 + 4);
    function goStop(s, hold) {
      const to = stopCam(s);
      clampCam(to);
      const red = kit.reduced();
      tween = red ? null : { from: { ...cam }, to, t0: tourClock, dur: chk ? T_TRAVEL : 3 };
      Object.assign(camT, to);
      if (red) Object.assign(cam, to);
      userCam = false;
      Object.assign(tour, { cur: s, t0: tourClock, to, next: tourClock + (hold ? 8 : dwell(s)) });
      focusN = s.type === "incident" && chk ? chk.neigh.indexOf(byId.get(s.id)) : -1;
      tourDomain = s.type === "domain" ? s.domain : 0;
      applyDim();
      showCard(s.type === "incident" ? byId.get(s.id) : null);
      o.onStop?.(s, tour.idx, tour.stops.length);
      loop.redraw();
    }
    function tourTick() {
      if (!tour.on || kit.reduced() || tourClock < tour.next) return;
      if (chk && age() < tLinks() + chk.neigh.length * T_LINK + LINK_DRAW + 1.2) return; // let the landing finish
      tour.stops = buildStops();
      if (!tour.stops.length) return;
      tour.idx = (tour.idx + 1) % tour.stops.length;
      goStop(tour.stops[tour.idx], false);
    }
    function tourTo(s) {
      tour.stops = buildStops();
      const k = tour.stops.findIndex((x) => sameStop(x, s));
      if (k >= 0) tour.idx = k;
      goStop(s, true);
    }
    function setAutopilot(on) {
      tour.on = !!on;
      o.autopilot = tour.on;
      if (!tour.on) { resetTour(); if (chk) Object.assign(camT, checkCam()); clampCam(camT); }
      else tour.next = tourClock + 1.5;
      loop.redraw();
    }
    const holdTour = () => { if (tour.on) tour.next = tourClock + 8; tween = null; };

    /** Camera that frames the check: toward ~2.2x but never so far that a match (plus label room) leaves the area. */
    function checkCam() {
      let z = FOCUS_ZOOM;
      for (const i of chk.neigh) {
        const dx = Math.abs(rows[i][1] - chk.x), dy = Math.abs(rows[i][2] - chk.y);
        if (dx) z = Math.min(z, (aw() / 2 - 180) / (dx * base()));
        if (dy) z = Math.min(z, (ah() / 2 - 40) / (dy * base()));
      }
      return { x: chk.x, y: chk.y, z: Math.max(1, z) };
    }

    function setCheck(k, glide) {
      if (k == null || !map.checks[k]) {
        chk = null;
        focusN = -1;
        if (!userCam) Object.assign(camT, { x: 0.5, y: 0.5, z: 1 });
        resetTour();
        aria();
        return;
      }
      const c = map.checks[k];
      const a = findAssessment(map, k);
      const top = a ? C.rankedRisks(a)[0] : null;
      const crit = top && C.level(top.score) === "high" ? top.i : 0;
      const from = glide && chk ? { x: curX(), y: curY() } : null;
      // opts.landed: start already arrived (camera at the target, links drawn), e.g. right after a fly-in elsewhere.
      chk = { k, x: c.x, y: c.y, from, t0: o.landed && !glide ? clock - 1e3 : clock, neigh: c.neighbours.map((id) => byId.get(id)).filter((i) => i != null), crit, fly: !from && o.flyIn && !o.landed };
      const sims = a ? a.similar_incidents : [];
      chk.score = new Map(sims.map((s) => [s.incident.incident_id, s.score]));
      focusN = -1;
      userCam = false;
      resetTour();
      if (o.mode === "focus" || o.flyIn) Object.assign(camT, checkCam());
      clampCam(camT);
      if (kit.reduced() || (o.landed && !glide)) Object.assign(cam, camT);
      aria();
    }
    // stage timings relative to chk.t0
    const tArrive = () => (chk.from ? 1.2 : chk.fly ? T_STREAM : 0);
    const tLinks = () => tArrive() + (chk.from ? 0.1 : chk.fly ? T_CAM * 0.7 : 0);
    const age = () => (kit.reduced() ? 1e9 : clock - chk.t0);
    const curX = () => (chk.from ? chk.from.x + (chk.x - chk.from.x) * easeIO(age() / 1.2) : chk.x);
    const curY = () => (chk.from ? chk.from.y + (chk.y - chk.from.y) * easeIO(age() / 1.2) : chk.y);

    // ---- callout card for the toured incident ----
    let cardI = -1;
    function showCard(i) {
      cardI = i == null ? -1 : i;
      if (cardI < 0) { card.removeAttribute("data-show"); return; }
      const r = rows[cardI];
      const dom = r[3] ? C.t(`domain.${r[3]}.short`) : C.t("fx.galaxy.nolabel");
      const sc = chk?.score.get(r[0]);
      const dot = `<span style="display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:6px;background:var(${r[3] ? `--c-stage-series-${r[3]}` : "--c-stage-unlabeled"})"></span>`;
      card.innerHTML =
        `<div style="display:flex;justify-content:space-between;gap:8px;${muted};font-variant-numeric:tabular-nums"><span>#${r[0]}</span>${sc != null ? `<span style="color:var(--c-glow)">${C.esc(C.t("fx.galaxy.match", { pct: C.pct(sc) }))}</span>` : ""}</div>` +
        `<div style="font-weight:600;margin:3px 0 4px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden">${C.esc(r[5])}</div>` +
        `<div style="${muted}">${dot}${r[4] || ""} · ${C.esc(dom)}</div>`;
    }
    /** Position the card beside its star inside the padded area; returns the star and card rects for the leader. */
    function placeCard() {
      if (cardI < 0) return null;
      const shown = kit.reduced() || !tween || tourClock - tour.t0 > T_TRAVEL * 0.85;
      if (!shown) { card.removeAttribute("data-show"); return null; }
      const p = P();
      const x0 = sx(rows[cardI][1]), y0 = sy(rows[cardI][2]);
      const w = card.offsetWidth, h = card.offsetHeight;
      let x = x0 + 46;
      if (x + w > box.width - p.right - 8) x = x0 - 46 - w;
      const y = clamp(y0 - h - 26, p.top + 8, box.height - p.bottom - h - 8);
      card.style.left = `${x}px`;
      card.style.top = `${y}px`;
      card.setAttribute("data-show", "");
      return { x0, y0, r: { x, y, w, h } };
    }

    function aria() {
      const count = C.num ? C.num(N) : N;
      el.setAttribute("role", "img");
      el.setAttribute("aria-label", chk ? C.t("fx.galaxy.ariaCheck", { count, ids: chk.neigh.map((i) => `#${rows[i][0]}`).join(", ") }) : C.t("fx.galaxy.aria", { count }));
    }

    // ---- drawing ----
    function drawLabel(x, y, text, color, placed) {
      ctx.font = kit.font(11, 500);
      const w = ctx.measureText(text).width + 12;
      const h = 18;
      const p = P();
      const fits = (c) =>
        c.x >= p.left + 4 && c.x + w <= box.width - p.right - 4 && c.y >= p.top + 4 && c.y + h <= box.height - p.bottom - 4 &&
        !placed.some((q) => c.x < q.x + q.w + 2 && c.x + c.w + 2 > q.x && c.y < q.y + q.h + 2 && c.y + c.h + 2 > q.y);
      const tries = [[10, -9], [10, -30], [10, 12], [-w - 10, -9], [-w - 10, -30], [-w - 10, 12]];
      let r = null;
      let leader = false;
      for (const [dx, dy] of tries) {
        const c = { x: x + dx, y: y + dy, w, h };
        if (fits(c)) { r = c; break; }
      }
      // crowded: search outward rings and connect with a short leader line
      for (let rad = 40; !r && rad <= 240; rad += 20) {
        for (let k = 0; k < 16; k++) {
          const a = (k / 16) * TAU + 0.2;
          const cx = x + Math.cos(a) * rad, cy = y + Math.sin(a) * rad;
          const c = { x: Math.cos(a) >= 0 ? cx : cx - w, y: cy - h / 2, w, h };
          if (fits(c)) { r = c; leader = true; break; }
        }
      }
      if (!r) return;
      placed.push(r);
      if (leader) {
        ctx.save();
        ctx.globalAlpha *= 0.7;
        ctx.strokeStyle = color;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x, y);
        ctx.lineTo(clamp(x, r.x, r.x + r.w), clamp(y, r.y, r.y + r.h));
        ctx.stroke();
        ctx.restore();
      }
      ctx.fillStyle = pal.stage;
      ctx.strokeStyle = color;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.roundRect(r.x, r.y, r.w, r.h, 4);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = pal.text;
      ctx.textBaseline = "middle";
      ctx.fillText(text, r.x + 6, r.y + h / 2 + 0.5);
    }

    let labelA = 1; // build-up fade for the territory labels
    /** Faint domain names at each territory's density center; fade out when zoomed in, bright for the toured one. */
    function drawTerritories() {
      const fade = clamp((2.4 - cam.z) / 1, 0, 1);
      ctx.font = kit.font(12, 500);
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.lineJoin = "round";
      const p = P();
      const taken = [];
      const order = [tourDomain, 1, 2, 3, 4, 5, 6, 7].filter((d, k, arr) => d && arr.indexOf(d) === k);
      for (const d of order) {
        if (!terr[d]) continue;
        const on = d === tourDomain;
        const a = on ? 0.95 : 0.5 * fade * dimA[d];
        if (a < 0.02) continue;
        const x = sx(terr[d].x), y = sy(terr[d].y);
        if (x < p.left + 40 || x > box.width - p.right - 40 || y < p.top + 12 || y > box.height - p.bottom - 12) continue;
        const text = C.t(`domain.${d}.short`);
        const hw = ctx.measureText(text).width / 2 + 8;
        if (taken.some((q) => Math.abs(q.x - x) < q.hw + hw && Math.abs(q.y - y) < 18)) continue;
        taken.push({ x, y, hw });
        ctx.globalAlpha = a * labelA;
        ctx.strokeStyle = pal.stage;
        ctx.lineWidth = 4;
        ctx.strokeText(text, x, y);
        ctx.fillStyle = on ? pal.text : pal.series[d];
        ctx.fillText(text, x, y);
      }
      ctx.textAlign = "start";
    }

    let placed = [];
    function draw(t, dt) {
      clock = t;
      tourClock += dt;
      const red = kit.reduced();
      const k = red ? 1 : 1 - Math.pow(introOn && t < 2.5 ? 0.02 : 0.002, dt); // gentler camera during the arrival
      for (let d = 0; d < 8; d++) dimA[d] += (dimT[d] - dimA[d]) * (red ? 1 : 1 - Math.pow(0.02, dt));
      tourTick();
      if (tween) {
        // autopilot glide: eased position, zoom eased in log space so it feels constant-speed
        const q = easeIO((tourClock - tween.t0) / tween.dur);
        const f = tween.from, to = tween.to;
        cam.x = f.x + (to.x - f.x) * q;
        cam.y = f.y + (to.y - f.y) * q;
        cam.z = f.z * Math.pow(to.z / f.z, q);
        if (q >= 1) tween = null;
      } else if (!chk || age() >= tArrive() * 0.75 || chk.from) {
        // camera starts easing once the point has arrived
        if (chk && chk.from && !userCam) { camT.x = curX(); camT.y = curY(); clampCam(camT); }
        if (!chk && tour.on && tour.to) {
          // wide tour without a check: gentle drift around the territory
          camT.x = tour.to.x + 0.012 * Math.sin(tourClock * 0.21);
          camT.y = tour.to.y + 0.009 * Math.cos(tourClock * 0.17);
          clampCam(camT);
        }
        cam.x += (camT.x - cam.x) * k;
        cam.y += (camT.y - cam.y) * k;
        cam.z += (camT.z - cam.z) * k;
      }
      const W = box.width, H = box.height, B = base() * cam.z;
      ctx.globalCompositeOperation = "source-over";
      ctx.clearRect(0, 0, W, H);
      ctx.globalCompositeOperation = "lighter";

      // intro (fly-in arrivals): haze fades in over ~0.7 s, stars fade/scale in staggered by distance from the check
      const intro = red || !introOn ? 1 : ease(t / 0.7);
      const b0 = red ? Infinity : since(0), b1 = red ? Infinity : since(1);
      const settle = b1 < 0 ? 0 : ease(b1 / 1.6); // labels + haze arrive with the stars
      const cx0 = chk ? chk.x : 0.5, cy0 = chk ? chk.y : 0.5;
      // nebula
      const ox = sx(0), oy = sy(0);
      for (let d = 1; d <= 7; d++) {
        ctx.imageSmoothingEnabled = true;
        ctx.imageSmoothingQuality = "high";
        ctx.globalAlpha = Math.min(1, 0.9 * dimA[d] * intro * settle);
        ctx.drawImage(nebula[d - 1], ox, oy, B, B);
      }

      // stars: fade the field a bit while the check is in focus so links read
      const ctxFade = chk ? 1 - 0.35 * ease((age() - tLinks()) / 1.2) : 1;
      const zs = Math.sqrt(cam.z);
      for (let i = 0; i < N; i++) {
        let x = ox + rows[i][1] * B, y = oy + rows[i][2] * B, grow = 1;
        if (b0 !== Infinity) {
          // building: scattered faint subset while reading, then every star drifts to its place (staggered)
          const [rx, ry, rz] = scat[i];
          const show = b1 < 0 ? (rz < 0.3 ? ease((b0 - rz * 2) / 0.8) * 0.45 : 0) : 1;
          if (show <= 0) continue;
          const q = b1 < 0 ? 0 : easeIO((b1 - rz * 0.6) / 1.2);
          const fx = rx * W + 6 * Math.sin(t * 0.4 + rz * 9), fy = ry * H + 6 * Math.cos(t * 0.3 + rz * 7);
          x = fx + (x - fx) * q;
          y = fy + (y - fy) * q;
          grow = show * (0.6 + 0.4 * q);
        }
        if (x < -20 || y < -20 || x > W + 20 || y > H + 20) continue;
        const d = rows[i][3];
        const tw = red ? 0.85 : 0.72 + 0.28 * Math.sin(t * speed[i] + phase[i]);
        const rec = recency[i];
        const lit = hl.size ? hl.has(rows[i][0]) : false;
        const hlA = hl.size ? (lit ? 1.6 : 0.15) : 1;
        const born = intro >= 1 ? 1 : ease((t - 0.08 - Math.hypot(rows[i][1] - cx0, rows[i][2] - cy0) * 0.9) / 0.45);
        if (born <= 0) continue;
        ctx.globalAlpha = Math.min(1, (d ? 0.55 + 0.45 * rec : 0.38) * tw * (lit ? 1 : dimA[d]) * ctxFade * hlA * born * grow);
        const s = (d ? 7 + 5 * rec : 6) * zs * (lit ? 1.7 : 1) * (0.5 + 0.5 * born);
        ctx.drawImage(pal.sprites[d], x - s / 2, y - s / 2, s, s);
      }

      ctx.globalCompositeOperation = "source-over";
      labelA = settle;
      if (settle > 0) drawTerritories();
      const b2 = red ? -1 : since(2);
      if (b2 >= 0 && !chk) {
        // scanning ripple at the map center until the answer places "your system"
        const cx = pcx(), cy = P().top + (H - P().top - P().bottom) / 2;
        ctx.strokeStyle = pal.glow;
        ctx.lineWidth = 1.2;
        for (let r = 0; r < 3; r++) {
          const ph = ((b2 * 0.6 + r / 3) % 1);
          ctx.globalAlpha = 0.5 * (1 - ph);
          ctx.beginPath();
          ctx.arc(cx, cy, 8 + ph * 90, 0, TAU);
          ctx.stroke();
        }
        ctx.globalAlpha = 1;
      }
      ctx.globalCompositeOperation = "lighter";
      placed = [];
      const cardAt = placeCard();
      if (cardAt) placed.push(cardAt.r);
      if (chk) drawCheck(t, red);
      ctx.globalCompositeOperation = "source-over";
      if (cardAt) {
        // leader from the star to the callout's nearest edge
        const { x0, y0, r } = cardAt;
        const tx = clamp(x0, r.x, r.x + r.w), ty = clamp(y0, r.y + 8, r.y + r.h - 8);
        ctx.globalAlpha = 0.85;
        ctx.strokeStyle = pal.glow;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.arc(x0, y0, 13, 0, TAU);
        ctx.moveTo(x0 + ((tx - x0) * 13) / Math.hypot(tx - x0, ty - y0), y0 + ((ty - y0) * 13) / Math.hypot(tx - x0, ty - y0));
        ctx.lineTo(tx, ty);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }

    function drawCheck(t, red) {
      const a = age();
      const px = sx(curX()), py = sy(curY());
      // incoming stream from the left edge (where the input lives)
      if (chk.fly && a < tArrive() + 0.3) {
        for (const p of stream) {
          const q = (a - p.d) / (tArrive() - p.d);
          if (q <= 0 || q >= 1.05) continue;
          const e = ease(Math.min(1, q));
          const x0 = -10, y0 = p.y * box.height;
          const cx = box.width * 0.35, cy = y0 + p.c * box.height * 0.2;
          const u = 1 - e;
          const x = u * u * x0 + 2 * u * e * cx + e * e * px;
          const y = u * u * y0 + 2 * u * e * cy + e * e * py;
          ctx.globalAlpha = 0.9 * Math.min(1, q * 3) * (q > 1 ? 0 : 1);
          const s = 10 * p.s;
          ctx.drawImage(pal.glowSprite, x - s / 2, y - s / 2, s, s);
          // short trail
          const e2 = ease(Math.max(0, q - 0.06)), u2 = 1 - e2;
          ctx.strokeStyle = pal.glowA(0.35);
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(u2 * u2 * x0 + 2 * u2 * e2 * cx + e2 * e2 * px, u2 * u2 * y0 + 2 * u2 * e2 * cy + e2 * e2 * py);
          ctx.lineTo(x, y);
          ctx.stroke();
        }
      }
      const arrived = ease((a - tArrive() * 0.85) / 0.4);
      // links + pulses
      const lt = a - tLinks();
      if (!chk.from || a > 1.2) {
        chk.neigh.forEach((i, n) => {
          const q = red ? 1 : ease((lt - n * T_LINK) / LINK_DRAW);
          if (q <= 0) return;
          const isCrit = chk.crit && rows[i][3] === chk.crit;
          const nx = sx(rows[i][1]), ny = sy(rows[i][2]);
          const lx = px + (nx - px) * q, ly = py + (ny - py) * q;
          const grad = ctx.createLinearGradient(px, py, nx, ny);
          const colA = isCrit ? pal.critA : pal.glowA;
          grad.addColorStop(0, colA(0.75));
          grad.addColorStop(1, colA(n === focusN ? 0.9 : 0.35));
          ctx.globalAlpha = 1;
          ctx.strokeStyle = grad;
          ctx.lineWidth = n === focusN ? 1.6 : 1;
          ctx.beginPath();
          ctx.moveTo(px, py);
          ctx.lineTo(lx, ly);
          ctx.stroke();
          if (q < 1) return;
          // pulses travelling from the check outwards
          if (!red) {
            for (let j = 0; j < 2; j++) {
              const f = ((t * 0.55 + n * 0.137 + j * 0.5) % 1);
              const fx = px + (nx - px) * f, fy = py + (ny - py) * f;
              ctx.globalAlpha = Math.sin(f * Math.PI);
              ctx.drawImage(isCrit ? pal.critSprite : pal.glowSprite, fx - 6, fy - 6, 12, 12);
            }
          }
          // neighbour pulse
          const beat = red ? 0.6 : 0.5 + 0.5 * Math.sin(t * 3 + n);
          const s = 16 + 10 * beat;
          ctx.globalAlpha = 0.85;
          ctx.drawImage(isCrit ? pal.critSprite : pal.sprites[rows[i][3]], nx - s / 2, ny - s / 2, s, s);
          ctx.globalAlpha = 0.5 + 0.4 * beat;
          ctx.strokeStyle = isCrit ? pal.crit : pal.glow;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.arc(nx, ny, 5 + 3 * beat, 0, TAU);
          ctx.stroke();
          if (n === focusN) {
            ctx.globalAlpha = 1;
            ctx.lineWidth = 1.5;
            ctx.beginPath();
            ctx.arc(nx, ny, 11, 0, TAU);
            ctx.stroke();
          }
        });
      }
      // the check itself
      if (arrived > 0 || chk.from) {
        const g = chk.from ? 1 : arrived;
        const beat = red ? 0.5 : 0.5 + 0.5 * Math.sin(t * 2.2);
        ctx.globalAlpha = g;
        const s = 42 + 10 * beat;
        ctx.drawImage(pal.glowSprite, px - s / 2, py - s / 2, s, s);
        if (!red) {
          const ring = (t * 0.6) % 1;
          ctx.globalAlpha = g * (1 - ring) * 0.7;
          ctx.strokeStyle = pal.glow;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.arc(px, py, 8 + ring * 34, 0, TAU);
          ctx.stroke();
        }
      }
      // labels (normal compositing)
      if (o.labels) {
        ctx.globalCompositeOperation = "source-over";
        ctx.globalAlpha = 1;
        if (arrived > 0.5 || chk.from) drawLabel(px, py, C.t("fx.galaxy.you"), pal.glow, placed);
        const order = chk.neigh.map((i, n) => n).sort((x, y) => (x === focusN ? -1 : y === focusN ? 1 : x - y));
        for (const n of order) {
          const i = chk.neigh[n];
          const q = red ? 1 : (lt - n * T_LINK - LINK_DRAW) / 0.3;
          if (q <= 0 || (chk.from && a < 1.2) || i === cardI) continue;
          ctx.globalAlpha = Math.min(1, q);
          const title = rows[i][5].length > 26 ? rows[i][5].slice(0, 25).trim() + "…" : rows[i][5];
          const isCrit = chk.crit && rows[i][3] === chk.crit;
          drawLabel(sx(rows[i][1]), sy(rows[i][2]), `#${rows[i][0]} ${title}`, isCrit ? pal.crit : pal.series[rows[i][3]], placed);
        }
        ctx.globalAlpha = 1;
      }
    }

    const loop = kit.loop(draw);
    setDomain(o.highlightDomain);
    if (o.highlightIds) setHighlight(o.highlightIds);
    setCheck(o.check, false);
    loop.redraw();

    // ---- interaction ----
    let hover = -1;
    function nearest(mx, my) {
      let best = -1, bd = 100;
      for (let i = 0; i < N; i++) {
        if (dimA[rows[i][3]] < 0.5) continue;
        const dx = sx(rows[i][1]) - mx, dy = sy(rows[i][2]) - my;
        const d = dx * dx + dy * dy;
        if (d < bd) { bd = d; best = i; }
      }
      return best;
    }
    function showTip(i, mx, my) {
      if (i < 0) { tip.removeAttribute("data-show"); return; }
      const r = rows[i];
      const dom = r[3] ? C.t(`domain.${r[3]}.short`) : C.t("fx.galaxy.nolabel");
      tip.innerHTML = `<div style="${muted}">#${r[0]}</div><div style="font-weight:600;margin:2px 0 3px">${C.esc(r[5])}</div><div style="${muted}">${r[4] || ""} · ${C.esc(dom)}</div>`;
      tip.setAttribute("data-show", "");
      const tw = tip.offsetWidth, th = tip.offsetHeight;
      tip.style.left = `${clamp(mx + 14, 4, box.width - tw - 4)}px`;
      tip.style.top = `${clamp(my + 14 + th > box.height ? my - th - 10 : my + 14, 4, box.height - th - 4)}px`;
    }
    const idle = () => (o.interactive === false ? "default" : "grab");
    const pickable = (i) => i >= 0 && (o.interactive !== false || (chk && chk.neigh.includes(i)));
    el.style.cursor = idle();
    const local = (e) => { const r = el.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    let drag = null;
    const onDown = (e) => {
      if (e.button !== 0) return;
      const [mx, my] = local(e);
      drag = { mx, my, x: cam.x, y: cam.y, moved: false };
      el.setPointerCapture(e.pointerId);
    };
    const onMove = (e) => {
      const [mx, my] = local(e);
      if (drag && o.interactive !== false) {
        if (Math.abs(mx - drag.mx) + Math.abs(my - drag.my) > 3) drag.moved = true;
        if (drag.moved) {
          el.style.cursor = "grabbing";
          userCam = true;
          holdTour();
          const B = base() * cam.z;
          camT.x = drag.x - (mx - drag.mx) / B;
          camT.y = drag.y - (my - drag.my) / B;
          camT.z = cam.z;
          clampCam(camT);
          Object.assign(cam, camT);
          showTip(-1);
          loop.redraw();
          return;
        }
      }
      const i = nearest(mx, my);
      if (i !== hover) { hover = i; o.onHover?.(i < 0 ? null : rows[i][0]); }
      el.style.cursor = pickable(i) ? "pointer" : idle();
      showTip(i, mx, my);
    };
    const onUp = (e) => {
      if (drag && !drag.moved) {
        const [mx, my] = local(e);
        const i = nearest(mx, my);
        if (pickable(i)) o.onPick?.(rows[i][0]);
      }
      drag = null;
      el.style.cursor = idle();
    };
    const onLeave = () => { showTip(-1); if (hover >= 0) { hover = -1; o.onHover?.(null); } };
    const onWheel = (e) => {
      if (o.interactive === false) return;
      e.preventDefault();
      userCam = true;
      holdTour();
      const [mx, my] = local(e);
      const ax = wx(mx), ay = wy(my);
      cam.z = clamp(cam.z * Math.exp(-e.deltaY * 0.0015), 1, 10);
      const B = base() * cam.z;
      cam.x = ax - (mx - pcx()) / B;
      cam.y = ay - (my - pcy()) / B;
      clampCam(cam);
      Object.assign(camT, cam);
      showTip(-1);
      loop.redraw();
    };
    const onDbl = () => {
      if (o.interactive === false) return;
      userCam = true;
      holdTour();
      Object.assign(camT, { x: 0.5, y: 0.5, z: 1 });
      if (kit.reduced()) Object.assign(cam, camT);
      loop.redraw();
    };
    const onKey = (e) => {
      if (!chk || !chk.neigh.length) return;
      const n = chk.neigh.length;
      if (["ArrowRight", "ArrowDown"].includes(e.key)) focusN = (focusN + 1) % n;
      else if (["ArrowLeft", "ArrowUp"].includes(e.key)) focusN = (focusN - 1 + n) % n;
      else if (e.key === "Enter" && focusN >= 0) { o.onPick?.(rows[chk.neigh[focusN]][0]); return; }
      else return;
      e.preventDefault();
      holdTour();
      const i = chk.neigh[focusN];
      const x = sx(rows[i][1]), y = sy(rows[i][2]);
      if (x < 40 || y < 40 || x > box.width - 40 || y > box.height - 40) focusIncident(rows[i][0], true);
      showTip(i, x, y);
      loop.redraw();
    };
    function focusIncident(id, keepIndex) {
      const i = byId.get(id);
      if (i == null) return;
      if (!keepIndex && chk) { const n = chk.neigh.indexOf(i); if (n >= 0) focusN = n; }
      userCam = true;
      holdTour();
      Object.assign(camT, { x: rows[i][1], y: rows[i][2], z: Math.max(cam.z, FOCUS_ZOOM) });
      clampCam(camT);
      if (kit.reduced()) Object.assign(cam, camT);
      loop.redraw();
    }
    const ro = new ResizeObserver(() => { box.resize(); clampCam(camT); loop.redraw(); });
    ro.observe(el);
    const L = [["pointerdown", onDown], ["pointermove", onMove], ["pointerup", onUp], ["pointerleave", onLeave], ["dblclick", onDbl], ["keydown", onKey]];
    for (const [n, f] of L) el.addEventListener(n, f);
    el.addEventListener("wheel", onWheel, { passive: false });

    return {
      update(next = {}) {
        const prev = o.check;
        o = { ...o, ...next };
        if ("autopilot" in next && !!next.autopilot !== tour.on) setAutopilot(next.autopilot);
        if ("interactive" in next) el.style.cursor = idle();
        readPalette();
        if ("highlightDomain" in next || "glow" in next) setDomain(o.highlightDomain);
        if ("highlightIds" in next) setHighlight(o.highlightIds);
        if ("build" in next && next.build != null) for (let n = 0; n <= next.build; n++) buildAt[n] ??= clock;
        if ("check" in next && next.check !== prev) setCheck(o.check, prev != null);
        else if (("fit" in next || "padding" in next || "mode" in next) && chk && !userCam) {
          const keep = chk; // re-aim the camera without replaying the fly-in
          setCheck(o.check, false);
          Object.assign(chk, { t0: keep.t0, fly: keep.fly, from: keep.from });
        } else clampCam(camT);
        loop.redraw();
      },
      setDomain,
      setHighlight,
      focusIncident: (id) => focusIncident(id, false),
      tourTo,
      setAutopilot,
      get stops() {
        if (!tour.stops.length) tour.stops = buildStops();
        return tour.stops;
      },
      pause: () => loop.pause(),
      resume: () => loop.resume(),
      destroy() {
        loop.stop();
        ro.disconnect();
        for (const [n, f] of L) el.removeEventListener(n, f);
        el.removeEventListener("wheel", onWheel);
        box.canvas.remove();
        tip.remove();
        card.remove();
        el.removeAttribute("aria-label");
        el.removeAttribute("role");
        el.removeAttribute("tabindex");
        el.style.cursor = "";
      },
    };
  },
};
