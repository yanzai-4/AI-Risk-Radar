// Lineage: every registry source (grouped by category) flowing into the product areas that use it. Sankey-style
// bands in SVG, glowing sprite particles on one canvas. Horizontal at >= 640px, vertical (top to bottom) below.
import * as C from "../lib/risk";

const NS = "http://www.w3.org/2000/svg";
const CSS = `
.fxl{position:absolute;inset:0;z-index:1;font-family:var(--f-ui)}
.fxl svg{position:absolute;inset:0;overflow:visible}
.fxl .b{transition:opacity var(--m-base,.18s) var(--e-ui,ease),fill-opacity var(--m-base,.18s) var(--e-ui,ease)}
.fxl .is-dim{opacity:.14!important}
.fxl .lb{position:absolute;color:var(--c-stage-text);font-size:12px;line-height:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:pointer;transition:opacity var(--m-base,.18s) var(--e-ui,ease),color var(--m-base,.18s) var(--e-ui,ease)}
.fxl .lb.is-dim{opacity:.3!important}
.fxl .lb.is-on{color:var(--c-glow)}
.fxl .sn{text-align:right}
.fxl .gp{position:absolute;color:var(--c-stage-muted);font-size:11px;line-height:13px;white-space:normal;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.fxl .hd{position:absolute;color:var(--c-stage-muted);font-size:12px;font-weight:500;white-space:nowrap}
.fxl .ar{white-space:normal;display:grid;gap:2px}
.fxl .ar b{font-weight:500;font-size:13px;line-height:16px}
.fxl .ar i{font-style:normal;color:var(--c-stage-muted);font-size:12px;line-height:15px;font-variant-numeric:tabular-nums}
.fxl.is-v .ar{text-align:center;gap:0}
.fxl.is-v .ar b{font-size:11px;line-height:13px;white-space:nowrap}
.fxl.is-v .ar i{font-size:11px;line-height:13px}
.fxl .cap{position:absolute;color:var(--c-stage-text);font-size:12px;line-height:16px;white-space:normal;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.fxl .cap i{font-style:normal;color:var(--c-stage-muted)}
.fxl .lb.is-focus,.fxl .lb:focus-visible{outline:1px solid var(--c-glow);outline-offset:2px;border-radius:3px}
`;

const ease = (x) => 1 - Math.pow(1 - Math.min(1, Math.max(0, x)), 3);
const smooth = (t) => t * t * (3 - 2 * t);

/** Flatten opts into ordered sources (with group), areas and per-node link lists. */
function modelOf(opts) {
  const sources = [];
  (opts.groups || []).forEach((g, gi) => g.sources.forEach((s) => sources.push({ id: s.id, name: s.name, group: gi })));
  const sIdx = new Map(sources.map((s, i) => [s.id, i]));
  const areas = (opts.areas || []).map((a, i) => ({ id: a.id, label: a.label, i }));
  const aIdx = new Map(areas.map((a) => [a.id, a.i]));
  const links = (opts.links || []).filter(([s, a]) => sIdx.has(s) && aIdx.has(a)).map(([s, a]) => ({ s: sIdx.get(s), a: aIdx.get(a), key: `${s}>${a}` }));
  sources.forEach((s, i) => (s.links = links.filter((l) => l.s === i)));
  areas.forEach((a) => (a.links = links.filter((l) => l.a === a.i)));
  return { groups: opts.groups || [], sources, areas, links };
}

/** Geometry: node rects, label boxes and link slices [ap, a0, a1, bp, b0, b1] in flow/cross axes. */
function layout(m, W, H, vertical) {
  const g = { src: [], area: [], link: {}, group: [], srcLabel: [], areaLabel: [], areaAlign: [], hd: [] };
  const N = m.sources.length, G = m.groups.length, L = Math.max(1, m.links.length);
  if (!N) return g;
  if (!vertical) {
    const pad = 20, y0 = pad + 26, y1 = H - pad;
    const groupW = Math.max(84, Math.min(110, W * 0.1)), areaLabW = Math.max(120, Math.min(170, W * 0.15));
    // Name column grows with the stage but always leaves ~180 px for the bands.
    const nameW = Math.max(150, Math.min(420, W * 0.46, W - 2 * pad - groupW - areaLabW - 19 - 180));
    const srcX = pad + groupW + nameW, areaX = W - pad - areaLabW - 14;
    const ggap = 7, rowH = (y1 - y0 - ggap * (G - 1)) / N;
    let y = y0, prev = -1;
    m.sources.forEach((s, i) => {
      if (s.group !== prev && prev >= 0) y += ggap;
      if (s.group !== prev) g.group.push([pad, y + rowH / 2 - 7, groupW - 12, 28]);
      prev = s.group;
      const nh = Math.max(3, rowH * 0.7), ny = y + (rowH - nh) / 2;
      g.src[i] = [srcX, ny, 5, nh];
      g.srcLabel[i] = [pad + groupW, y + rowH / 2 - 7, nameW - 12, 14];
      const k = s.links.length || 1;
      s.links.forEach((l, j) => (l.sa = [ny + (nh / k) * j, ny + (nh / k) * (j + 1)]));
      y += rowH;
    });
    const agap = 16, slice = Math.min(12, (y1 - y0 - agap * (m.areas.length - 1)) / L);
    const total = slice * m.links.length + agap * (m.areas.length - 1);
    let ay = (y0 + y1) / 2 - total / 2;
    m.areas.forEach((a) => {
      const h = Math.max(4, slice * a.links.length);
      g.area[a.i] = [areaX, ay, 7, h];
      g.areaLabel[a.i] = [areaX + 16, ay + h / 2 - 16, areaLabW, 32];
      a.links.forEach((l, j) => (l.ba = [ay + (h / Math.max(1, a.links.length)) * j, ay + (h / Math.max(1, a.links.length)) * (j + 1)]));
      ay += h + agap;
    });
    m.links.forEach((l) => (g.link[l.key] = [srcX + 5, l.sa[0], l.sa[1], areaX, l.ba[0], l.ba[1]]));
    g.hd = [[pad, pad], [areaX + 16, pad]];
  } else {
    const pad = 14, x0 = pad, x1 = W - pad, top = pad + 40;
    const ggap = 5, colW = (x1 - x0 - ggap * (G - 1)) / N;
    let x = x0, prev = -1;
    m.sources.forEach((s, i) => {
      if (s.group !== prev && prev >= 0) x += ggap;
      prev = s.group;
      const nw = Math.max(2, colW * 0.72), nx = x + (colW - nw) / 2;
      g.src[i] = [nx, top, nw, 10];
      const k = s.links.length || 1;
      s.links.forEach((l, j) => (l.sa = [nx + (nw / k) * j, nx + (nw / k) * (j + 1)]));
      x += colW;
    });
    const areaY = H - pad - 66, agap = 8;
    const unit = (x1 - x0 - agap * (m.areas.length - 1)) / m.areas.length;
    m.areas.forEach((a) => {
      const ax = x0 + a.i * (unit + agap);
      const k = Math.max(1, a.links.length), bw = Math.min(unit, Math.max(10, k * 2.6)), bx = ax + (unit - bw) / 2;
      g.area[a.i] = [bx, areaY, bw, 7];
      // End labels align to their node's outer edge so they stay inside the stage without drifting off the node.
      const lw = unit * 2.6, last = m.areas.length - 1;
      const lx = a.i === 0 ? bx : a.i === last ? bx + bw - lw : ax + unit / 2 - lw / 2;
      g.areaLabel[a.i] = [lx, areaY + 12 + (a.i % 2) * 28, lw, 28];
      g.areaAlign[a.i] = a.i === 0 ? "left" : a.i === last ? "right" : "center";
      a.links.forEach((l, j) => (l.ba = [bx + (bw / k) * j, bx + (bw / k) * (j + 1)]));
    });
    m.links.forEach((l) => (g.link[l.key] = [top + 10, l.sa[0], l.sa[1], areaY, l.ba[0], l.ba[1]]));
  }
  return g;
}

/** Band path between two slices along the flow axis. */
function bandPath(L, vertical) {
  const [ap, a0, a1, bp, b0, b1] = L;
  const m = (ap + bp) / 2;
  const P = vertical ? (p, s) => `${s.toFixed(1)},${p.toFixed(1)}` : (p, s) => `${p.toFixed(1)},${s.toFixed(1)}`;
  return `M${P(ap, a0)}C${P(m, a0)} ${P(m, b0)} ${P(bp, b0)}L${P(bp, b1)}C${P(m, b1)} ${P(m, a1)} ${P(ap, a1)}Z`;
}

/** Effect "lineage" definition: mount(el, opts, kit) returns the live instance. */
export const lineage = {
  mount(el, opts, kit) {
    let reduced = kit.reduced();
    const uid = Math.random().toString(36).slice(2, 8);
    const root = document.createElement("div");
    root.className = "fxl";
    const style = document.createElement("style");
    style.textContent = CSS;
    const svg = document.createElementNS(NS, "svg");
    const html = document.createElement("div");
    root.append(svg, html);
    const box = kit.canvas();
    box.canvas.style.zIndex = "2";
    box.canvas.style.pointerEvents = "none";
    el.append(style, root);
    const tip = document.createElement("div");
    tip.className = "fx-tip";
    el.appendChild(tip);
    el.tabIndex = 0;

    let model, geo, vertical = false, W = 0, H = 0;
    let pal, sprites, clipRect = null;
    let bands = {}, srcEls = [], areaEls = [], cap = null;
    let particles = [];
    let rev = reduced ? 1 : 0, revStart = null, partAlpha = reduced ? 1 : 0;
    let focus = null; // { kind: "s" | "a", i }
    let pinned = null; // focus set from outside (highlightSource / highlightArea)
    let keyIdx = -1;
    let loop = null;

    /** Read stage colors and pre-render one glow sprite per area color. */
    function readColors() {
      pal = { glow: kit.color("--c-glow"), area: [] };
      for (let i = 1; i <= 7; i++) pal.area.push(kit.color(`--c-stage-series-${i}`));
      sprites = pal.area.map((c) => {
        const s = document.createElement("canvas");
        const R = 12;
        s.width = s.height = R * 2;
        const g = s.getContext("2d");
        const gr = g.createRadialGradient(R, R, 0, R, R, R);
        gr.addColorStop(0, c);
        gr.addColorStop(0.22, c);
        gr.addColorStop(0.34, c.replace(/[\d.]+\)$/, "0.25)"));
        gr.addColorStop(1, c.replace(/[\d.]+\)$/, "0)"));
        g.fillStyle = gr;
        g.fillRect(0, 0, R * 2, R * 2);
        return s;
      });
    }
    const areaColor = (i) => pal.area[i % pal.area.length];

    /** Create an SVG element with attributes under parent. */
    function svgEl(tag, attrs, parent) {
      const n = document.createElementNS(NS, tag);
      for (const k in attrs) n.setAttribute(k, attrs[k]);
      parent.appendChild(n);
      return n;
    }
    /** Create an absolutely placed HTML label. */
    function div(cls, inner, data) {
      const d = document.createElement("div");
      d.className = cls;
      d.innerHTML = inner;
      for (const k in data || {}) d.dataset[k] = data[k];
      html.appendChild(d);
      return d;
    }

    /** (Re)create SVG bands/nodes and HTML labels for the current model and orientation. */
    function build() {
      root.classList.toggle("is-v", vertical);
      svg.textContent = "";
      html.textContent = "";
      bands = {};
      const defs = svgEl("defs", {}, svg);
      const clip = svgEl("clipPath", { id: `fxl-clip-${uid}` }, defs);
      clipRect = svgEl("rect", { x: 0, y: 0, width: 0, height: 0 }, clip);
      const bandG = svgEl("g", { "clip-path": `url(#fxl-clip-${uid})` }, svg);
      const nodeG = svgEl("g", {}, svg);
      model.areas.forEach((a) => {
        const gr = svgEl("linearGradient", { id: `fxl-g-${uid}-${a.i}`, x1: 0, y1: 0, x2: vertical ? 0 : 1, y2: vertical ? 1 : 0 }, defs);
        svgEl("stop", { offset: 0, "stop-color": pal.glow, "stop-opacity": 0.55 }, gr);
        svgEl("stop", { offset: 1, "stop-color": areaColor(a.i) }, gr);
      });
      model.links.forEach((l) => {
        bands[l.key] = { l, el: svgEl("path", { fill: `url(#fxl-g-${uid}-${l.a})`, "fill-opacity": 0.2, class: "b", "data-s": l.s }, bandG) };
      });
      srcEls = model.sources.map((s, i) => ({
        node: svgEl("rect", { rx: 1.5, fill: pal.glow, class: "b", "data-s": i }, nodeG),
        label: vertical ? null : div("lb sn", C.esc(s.name), { s: i }),
      }));
      areaEls = model.areas.map((a) => ({
        node: svgEl("rect", { rx: 2, fill: areaColor(a.i), class: "b", "data-a": a.i }, nodeG),
        label: div("lb ar", `<b>${C.esc(a.label)}</b><i>${C.esc(C.t("fx.lineage.count", { n: a.links.length }))}</i>`, { a: a.i }),
      }));
      areaEls.forEach((e, i) => {
        e.label.setAttribute("role", "button");
        e.label.setAttribute("aria-label", `${model.areas[i].label}, ${C.t("fx.lineage.count", { n: model.areas[i].links.length })}`);
      });
      srcEls.forEach((e, i) => {
        if (!e.label) return;
        e.label.setAttribute("role", "link");
        e.label.setAttribute("aria-label", model.sources[i].name);
      });
      if (!vertical) {
        model.groups.forEach((g) => div("gp", C.esc(g.label)));
        [C.t("fx.lineage.sources"), C.t("fx.lineage.areas")].forEach((txt) => div("hd", C.esc(txt)));
        cap = null;
      } else {
        cap = div("cap", "");
      }
      buildParticles();
      writeGeometry();
      applyFocus();
    }

    /** Particles per band: proportional to the number of areas its source feeds. */
    function buildParticles() {
      const rnd = kit.rng(11);
      particles = model.links.map((l) => {
        const n = 2 * model.sources[l.s].links.length;
        const list = [];
        for (let k = 0; k < n; k++) list.push({ t: rnd(), o: (rnd() - 0.5) * 0.7, v: 0.7 + rnd() * 0.6 });
        return { l, list };
      });
    }

    /** Recompute geometry for the current size; rebuild when the orientation flips. */
    function relayout(force) {
      box.resize();
      W = box.width;
      H = box.height;
      const v = W < 640;
      const flipped = v !== vertical;
      vertical = v;
      svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
      svg.setAttribute("width", W);
      svg.setAttribute("height", H);
      geo = layout(model, W, H, vertical);
      if (force || flipped) build();
      else writeGeometry();
    }

    /** Place a box [x, y, w, h] on an HTML label. */
    function place(n, b, h = true) {
      if (!n || !b) return;
      n.style.left = `${b[0]}px`;
      n.style.top = `${b[1]}px`;
      n.style.width = `${Math.max(0, b[2])}px`;
      if (h) n.style.height = `${b[3]}px`;
    }
    /** Write rects, band paths and label positions from `geo`. */
    function writeGeometry() {
      const rect = (n, r) => { n.setAttribute("x", r[0]); n.setAttribute("y", r[1]); n.setAttribute("width", r[2]); n.setAttribute("height", r[3]); };
      srcEls.forEach((e, i) => { rect(e.node, geo.src[i]); place(e.label, geo.srcLabel[i]); });
      areaEls.forEach((e, i) => {
        rect(e.node, geo.area[i]);
        place(e.label, geo.areaLabel[i], false);
        e.label.style.textAlign = geo.areaAlign[i] || "";
      });
      for (const k in bands) bands[k].el.setAttribute("d", bandPath(geo.link[k], vertical));
      html.querySelectorAll(".gp").forEach((n, i) => place(n, geo.group[i]));
      html.querySelectorAll(".hd").forEach((n, i) => { const p = geo.hd[i]; if (p) { n.style.left = `${p[0]}px`; n.style.top = `${p[1]}px`; } });
      if (cap) place(cap, [14, 8, W - 28, 32]);
    }

    /** Grow bands from the flow start (left or top) and fade nodes/labels in as the edge passes them. */
    function writeReveal() {
      if (!clipRect) return;
      const r = ease(rev);
      clipRect.setAttribute("width", vertical ? W : W * r);
      clipRect.setAttribute("height", vertical ? H * r : H);
      const fade = (n, pos) => n && (n.style.opacity = Math.min(1, Math.max(0, (r - pos + 0.1) / 0.12)));
      srcEls.forEach((e, i) => { const p = vertical ? 0 : geo.src[i][0] / W; fade(e.node, p); fade(e.label, p); });
      areaEls.forEach((e, i) => { const p = vertical ? geo.area[i][1] / H : geo.area[i][0] / W; fade(e.node, p); fade(e.label, p); });
      html.querySelectorAll(".gp,.hd").forEach((n) => (n.style.opacity = Math.min(1, r * 2)));
    }

    /** True when link l is inside the current focus. */
    const lit = (l) => !focus || (focus.kind === "s" ? l.s === focus.i : l.a === focus.i);
    /** Apply dimming to bands, nodes and labels for the current focus. */
    function applyFocus() {
      for (const k in bands) {
        const on = lit(bands[k].l);
        bands[k].el.classList.toggle("is-dim", !on);
        bands[k].el.setAttribute("fill-opacity", focus && on ? 0.5 : 0.2);
      }
      const srcOn = (i) => !focus || (focus.kind === "s" ? focus.i === i : model.sources[i].links.some((l) => l.a === focus.i));
      const areaOn = (i) => !focus || (focus.kind === "a" ? focus.i === i : model.sources[focus.i].links.some((l) => l.a === i));
      srcEls.forEach((e, i) => {
        const on = srcOn(i);
        e.node.classList.toggle("is-dim", !on);
        e.label?.classList.toggle("is-dim", !on);
        e.label?.classList.toggle("is-on", !!focus && focus.kind === "s" && focus.i === i);
      });
      areaEls.forEach((e, i) => {
        const on = areaOn(i);
        e.node.classList.toggle("is-dim", !on);
        e.label.classList.toggle("is-dim", !on);
        e.label.setAttribute("aria-pressed", String(pinned?.kind === "a" && pinned.i === i));
      });
      if (cap) {
        const s = focus?.kind === "s" ? model.sources[focus.i] : null;
        const a = focus?.kind === "a" ? model.areas[focus.i] : null;
        const hint = matchMedia("(hover: none)").matches ? "fx.lineage.hint" : "fx.lineage.hintClick";
        cap.innerHTML = s ? `${C.esc(s.name)} <i>· ${C.esc(model.groups[s.group].label)}</i>` : a ? `${C.esc(a.label)} <i>· ${C.esc(C.t("fx.lineage.count", { n: a.links.length }))}</i>` : `<i>${C.esc(C.t(hint))}</i>`;
      }
      if (reduced || loop?.paused) drawParticles(0);
    }
    /** Set focus (null clears) and notify the page for source hovers. */
    function setFocus(f, notify) {
      if (f?.kind === focus?.kind && f?.i === focus?.i) return;
      focus = f;
      applyFocus();
      if (notify) opts.onHover?.(f?.kind === "s" ? model.sources[f.i].id : null);
    }

    /** Draw particles along every band (static positions under reduced motion). */
    function drawParticles(dt) {
      const ctx = box.ctx;
      ctx.clearRect(0, 0, W, H);
      if (partAlpha <= 0) return;
      ctx.globalCompositeOperation = "lighter";
      for (const P of particles) {
        const L = geo.link[P.l.key];
        if (!L) continue;
        const a = partAlpha * (lit(P.l) ? (focus ? 1 : 0.8) : 0.08);
        const [ap, a0, a1, bp, b0, b1] = L;
        const m = (ap + bp) / 2, ac = (a0 + a1) / 2, bc = (b0 + b1) / 2, at = a1 - a0, bt = b1 - b0;
        const spr = sprites[P.l.a % sprites.length];
        const speed = 0.16 + 0.025 * P.list.length;
        for (const q of P.list) {
          q.t += dt * speed * q.v;
          if (q.t > 1) q.t -= 1;
          const u = q.t, iu = 1 - u;
          const fade = Math.min(1, u / 0.08, (1 - u) / 0.08);
          if (fade <= 0) continue;
          const p = iu * iu * iu * ap + 3 * iu * u * m + u * u * u * bp;
          const sm = smooth(u);
          const s = ac + (bc - ac) * sm + q.o * (at + (bt - at) * sm);
          const [x, y] = vertical ? [s, p] : [p, s];
          ctx.globalAlpha = a * fade;
          ctx.drawImage(spr, x - 6, y - 6, 12, 12);
        }
      }
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = "source-over";
    }

    /** Reveal length in seconds from the --m-reveal token (fallback 600 ms). */
    const revealS = (parseFloat(getComputedStyle(el).getPropertyValue("--m-reveal")) || 600) / 1000;
    /** Frame: reveal once, then fade particles in and stream them. */
    const frame = (t, dt) => {
      reduced = kit.reduced();
      if (reduced) { rev = 1; partAlpha = 1; writeReveal(); drawParticles(0); return; }
      if (revStart == null) revStart = t;
      if (rev < 1) { rev = Math.min(1, (t - revStart) / revealS); writeReveal(); }
      if (rev >= 1 && partAlpha < 1) partAlpha = Math.min(1, partAlpha + dt / 0.5);
      drawParticles(dt);
    };

    // interaction
    /** Focus target under a pointer event. */
    const hit = (ev) => {
      const n = ev.target.closest?.("[data-s],[data-a]");
      if (!n) return null;
      return n.dataset.s != null ? { kind: "s", i: Number(n.dataset.s) } : { kind: "a", i: Number(n.dataset.a) };
    };
    /** Tooltip HTML for a focus target. */
    function tipFor(f) {
      if (f.kind === "s") {
        const s = model.sources[f.i];
        const names = s.links.map((l) => model.areas[l.a].label).join(", ");
        return `<b>${C.esc(s.name)}</b><br>${C.esc(model.groups[s.group].label)}<br>${C.esc(C.t("fx.lineage.tipSource", { areas: names }))}<br>${C.esc(C.t(touch ? "fx.lineage.tipTap" : "fx.lineage.tipOpen"))}`;
      }
      const a = model.areas[f.i];
      return `<b>${C.esc(a.label)}</b><br>${C.esc(C.t("fx.lineage.count", { n: a.links.length }))}`;
    }
    /** Show the tooltip near (x, y) in host coordinates, clamped inside. */
    function showTip(f, x, y) {
      tip.innerHTML = tipFor(f);
      tip.dataset.show = "";
      const tw = tip.offsetWidth, th = tip.offsetHeight;
      tip.style.left = `${Math.min(W - tw - 8, Math.max(8, x + 14))}px`;
      tip.style.top = `${Math.min(H - th - 8, Math.max(8, y + 14))}px`;
    }
    const hideTip = () => delete tip.dataset.show;
    /** Nearest source column under x in the vertical layout (thin nodes are hard to hit). */
    function nearSource(x, y) {
      if (!vertical || y > geo.src[0][1] + 40 || y < geo.src[0][1] - 24) return null;
      let best = -1, d = Infinity;
      geo.src.forEach((r, i) => { const dd = Math.abs(r[0] + r[2] / 2 - x); if (dd < d) { d = dd; best = i; } });
      return best >= 0 && d < 12 ? { kind: "s", i: best } : null;
    }
    let touch = false, tapped = -1;
    const onDown = (ev) => { touch = ev.pointerType === "touch"; };
    const onMove = (ev) => {
      if (ev.pointerType === "touch") return;
      const r = el.getBoundingClientRect();
      const x = ev.clientX - r.left, y = ev.clientY - r.top;
      const f = hit(ev) || nearSource(x, y);
      setFocus(f || pinned, true);
      if (f) showTip(f, x, y);
      else hideTip();
      el.style.cursor = f ? "pointer" : "";
    };
    const onLeave = (ev) => {
      if (ev?.pointerType === "touch") return;
      setFocus(pinned, true);
      hideTip();
      el.style.cursor = "";
    };
    /** Pin or unpin an area's flows (click, tap or Enter on an area). */
    const toggleArea = (f) => {
      pinned = pinned?.kind === "a" && pinned.i === f.i ? null : f;
      setFocus(pinned, true);
      applyFocus();
    };
    const onClick = (ev) => {
      const r = el.getBoundingClientRect();
      const x = ev.clientX - r.left, y = ev.clientY - r.top;
      const f = hit(ev) || nearSource(x, y);
      if (f?.kind === "s") {
        // Touch has no hover: the first tap shows the name, a second tap on the same source opens its card.
        if (touch && tapped !== f.i) {
          tapped = f.i;
          pinned = f;
          setFocus(f, true);
          showTip(f, x, y);
          return;
        }
        tapped = -1;
        opts.onPick?.(model.sources[f.i].id);
      } else if (f) {
        tapped = -1;
        toggleArea(f);
        if (touch) showTip(f, x, y);
      } else if (touch) {
        tapped = -1;
        pinned = null;
        setFocus(null, true);
        hideTip();
      }
    };
    /** Keyboard order: sources then areas. */
    const items = () => [...model.sources.map((_, i) => ({ kind: "s", i })), ...model.areas.map((a) => ({ kind: "a", i: a.i }))];
    const clearKeyFocus = () => html.querySelectorAll(".is-focus").forEach((n) => n.classList.remove("is-focus"));
    const onKey = (ev) => {
      const list = items();
      if (!list.length) return;
      if (ev.key === "ArrowRight" || ev.key === "ArrowDown") keyIdx = (keyIdx + 1) % list.length;
      else if (ev.key === "ArrowLeft" || ev.key === "ArrowUp") keyIdx = (keyIdx - 1 + list.length) % list.length;
      else if (ev.key === "Enter" || ev.key === " ") {
        const f = list[keyIdx];
        if (!f) return;
        ev.preventDefault();
        if (f.kind === "s") opts.onPick?.(model.sources[f.i].id);
        else toggleArea(f);
        return;
      } else if (ev.key === "Escape") { keyIdx = -1; tapped = -1; clearKeyFocus(); pinned = null; onLeave(); return; }
      else return;
      ev.preventDefault();
      const f = list[keyIdx];
      clearKeyFocus();
      const lab = f.kind === "s" ? srcEls[f.i].label : areaEls[f.i].label;
      lab?.classList.add("is-focus");
      setFocus(f, true);
      const b = f.kind === "s" ? geo.src[f.i] : geo.area[f.i];
      showTip(f, b[0] + (vertical ? 0 : b[2]), b[1] + b[3] / 2);
    };
    const onBlur = () => { keyIdx = -1; clearKeyFocus(); onLeave(); };
    root.addEventListener("pointermove", onMove);
    root.addEventListener("pointerleave", onLeave);
    root.addEventListener("click", onClick);
    root.addEventListener("pointerdown", onDown);
    el.addEventListener("keydown", onKey);
    el.addEventListener("blur", onBlur);

    /** Load opts into the model and lay it out. */
    function setData() {
      model = modelOf(opts);
      focus = null;
      pinned = null;
      relayout(true);
      writeReveal();
    }

    readColors();
    setData();
    loop = kit.loop(frame);

    const ro = new ResizeObserver(() => {
      const r = el.getBoundingClientRect();
      if (Math.abs(r.width - W) < 1 && Math.abs(r.height - H) < 1) return;
      relayout(false);
      writeReveal();
      if (reduced || loop.paused) drawParticles(0);
    });
    ro.observe(el);

    /** Pin a focus from outside; null clears. */
    const pin = (f) => { pinned = f; tapped = -1; setFocus(f, false); applyFocus(); };

    return {
      update(next = {}) {
        opts = { ...opts, ...next };
        readColors();
        setData();
        if (reduced || loop.paused) drawParticles(0);
      },
      highlightSource(id) {
        const i = id == null ? -1 : model.sources.findIndex((s) => s.id === id);
        pin(i >= 0 ? { kind: "s", i } : null);
      },
      highlightArea(id) {
        const a = id == null ? undefined : model.areas.find((x) => x.id === id);
        pin(a ? { kind: "a", i: a.i } : null);
      },
      pause() { loop.pause(); },
      resume() { loop.resume(); },
      destroy() {
        loop.stop();
        ro.disconnect();
        root.removeEventListener("pointermove", onMove);
        root.removeEventListener("pointerleave", onLeave);
        root.removeEventListener("click", onClick);
        root.removeEventListener("pointerdown", onDown);
        el.removeEventListener("keydown", onKey);
        el.removeEventListener("blur", onBlur);
        [style, root, tip, box.canvas].forEach((n) => n.remove());
        el.style.cursor = "";
      },
    };
  },
};
