// Effect "worlddots": a dot-matrix world map (Equal Earth) colored by one country measure. Each land cell of the
// world-dots grid is one dot; tiny countries without a cell are one larger dot at their label point.
// opts: { dots, values: { iso2: { bin: 0..5 | null, top } }, color: "--c-stage-series-N", names: { iso2: name },
//         format: { iso2: text }, order: [iso2 by rank], onPick(iso2), onHover(iso2 | null) }.
// instance: update(opts) (colors blend in 360 ms), highlight(iso2 | null) (others dim to 35%), destroy().
import { esc } from "../lib/risk";
import { fitBox } from "./geo";

const BINS = 6;
const BLEND_MS = 360;
const REVEAL_MS = 900;
const DIM = 0.35;

/** Parse "rgba(r,g,b,a)" from kit.color into [r, g, b]. */
const rgbOf = (s) => {
  const m = /rgba?\((\d+),\s*(\d+),\s*(\d+)/.exec(s);
  return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : [0, 0, 0];
};

/** Linear mix of two [r, g, b] colors. */
const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];

/** Ease for the color blend and the reveal sweep. */
const ease = (t) => 1 - Math.pow(1 - Math.min(1, Math.max(0, t)), 3);

/** Effect "worlddots" definition: mount(el, opts, kit) returns the live instance. */
export const worlddots = {
  mount(el, opts, kit) {
    let o = { ...opts };
    const box = kit.canvas();
    const { ctx } = box;
    const tip = document.createElement("div");
    tip.className = "fx-tip";
    el.appendChild(tip);
    el.tabIndex = 0;

    // Countries: index 0 = no country (unassigned cells); 1.. = ISO codes of the dots file.
    const g = o.dots.grid;
    const isos = [""].concat(Object.keys(o.dots.countries).sort(), Object.keys(o.dots.points).filter((k) => !o.dots.countries[k]).sort());
    /** True when country index c has a geography row (a name): only those take hover, click and keyboard focus. */
    const live = (c) => c > 0 && o.names?.[isos[c]] != null;
    const idxOf = new Map(isos.map((k, i) => [k, i]));
    const cellCountry = [];
    const cellIds = [];
    for (const c of o.dots.unassigned) { cellIds.push(c); cellCountry.push(0); }
    for (const [iso, cells] of Object.entries(o.dots.countries)) for (const c of cells) { cellIds.push(c); cellCountry.push(idxOf.get(iso)); }
    const pointIsos = Object.keys(o.dots.points).filter((k) => idxOf.has(k));
    const byCountry = isos.map(() => []);
    for (let i = 0; i < cellIds.length; i++) byCountry[cellCountry[i]].push(i);

    let pal, lay, focus = null, hl = null, hover = null;
    const cur = isos.map(() => [0, 0, 0]);
    let from = null, target = null, blendT0 = 0;
    let top = new Set();
    let revealT0 = kit.reduced() ? -1 : performance.now();

    /** Read stage colors and build the glow sprite. */
    function readColors() {
      const glowColor = kit.color(o.color || "--c-stage-series-1");
      pal = {
        none: rgbOf(kit.color("--c-stage-unlabeled")),
        base: rgbOf(kit.color("--c-stage-2")),
        series: rgbOf(glowColor),
        text: kit.color("--c-stage-text"),
      };
      const s = document.createElement("canvas");
      const R = 16;
      s.width = s.height = R * 2;
      const sg = s.getContext("2d");
      const gr = sg.createRadialGradient(R, R, 0, R, R, R);
      const [r, gg, b] = pal.series;
      gr.addColorStop(0, `rgba(${r},${gg},${b},0.55)`);
      gr.addColorStop(0.4, `rgba(${r},${gg},${b},0.18)`);
      gr.addColorStop(1, `rgba(${r},${gg},${b},0)`);
      sg.fillStyle = gr;
      sg.fillRect(0, 0, R * 2, R * 2);
      pal.sprite = s;
    }

    /** Target color of every country for the current values. */
    function targets() {
      top = new Set();
      return isos.map((iso) => {
        const v = iso ? o.values?.[iso] : null;
        if (!v || v.bin == null) return pal.none;
        if (v.top) top.add(idxOf.get(iso));
        // Six steps from a dim tint to the full vendor color.
        return mix(mix(pal.base, pal.none, 0.5), pal.series, 0.28 + (0.72 * v.bin) / (BINS - 1));
      });
    }

    /** Project all dots, size them and build the O(1) hover lookup grid. */
    function layout() {
      const W = box.width, H = box.height;
      const f = fitBox(W, H, 8);
      const spacing = f.k * g.step * (Math.PI / 180);
      const r = Math.max(0.7, spacing * 0.36);
      const xs = new Float32Array(cellIds.length), ys = new Float32Array(cellIds.length);
      cellIds.forEach((c, i) => {
        const row = Math.floor(c / g.cols), col = c % g.cols;
        const [x, y] = f.project(g.lon0 + (col + 0.5) * g.step, g.lat0 - (row + 0.5) * g.step);
        xs[i] = x; ys[i] = y;
      });
      const pts = pointIsos.map((iso) => {
        const [lon, lat] = o.dots.points[iso];
        const [x, y] = f.project(lon, lat);
        return { c: idxOf.get(iso), x, y };
      });
      // Hover grid: each bin holds the country whose dot covers it. Label points take their own bin plus empty bins around
      // it, so small states stay reachable without stealing hover from the land around them (Italy around San Marino).
      const bin = Math.max(3, Math.round(spacing));
      const gw = Math.ceil(W / bin) + 1, gh = Math.ceil(H / bin) + 1;
      const hit = new Int16Array(gw * gh).fill(-1);
      const put = (x, y, c, rad, soft = false) => {
        const x0 = Math.max(0, Math.floor((x - rad) / bin)), x1 = Math.min(gw - 1, Math.floor((x + rad) / bin));
        const y0 = Math.max(0, Math.floor((y - rad) / bin)), y1 = Math.min(gh - 1, Math.floor((y + rad) / bin));
        for (let yy = y0; yy <= y1; yy++) for (let xx = x0; xx <= x1; xx++) if (!soft || hit[yy * gw + xx] < 0) hit[yy * gw + xx] = c;
      };
      for (let i = 0; i < cellIds.length; i++) if (live(cellCountry[i])) put(xs[i], ys[i], cellCountry[i], spacing / 2);
      for (const p of pts) if (live(p.c)) { put(p.x, p.y, p.c, Math.max(spacing, r * 4), true); put(p.x, p.y, p.c, 0); }
      // Anchor per country (mean of its dots) for the keyboard tooltip.
      const sum = isos.map(() => [0, 0, 0]);
      for (let i = 0; i < cellIds.length; i++) { const s = sum[cellCountry[i]]; s[0] += xs[i]; s[1] += ys[i]; s[2]++; }
      for (const p of pts) { const s = sum[p.c]; s[0] += p.x; s[1] += p.y; s[2]++; }
      const anchor = sum.map((s) => (s[2] ? [s[0] / s[2], s[1] / s[2]] : null));
      lay = { W, H, xs, ys, pts, r, bin, gw, gh, hit, anchor, minX: f.project(-180, 0)[0], maxX: f.project(180, 0)[0] };
    }

    /** Draw one frame; returns true while something is still animating. */
    function render(now) {
      const blend = target && from ? ease((now - blendT0) / BLEND_MS) : 1;
      for (let i = 0; i < isos.length; i++) cur[i] = from && target ? mix(from[i], target[i], blend) : target[i];
      const rev = revealT0 < 0 ? 1 : (now - revealT0) / REVEAL_MS;
      const sweep = lay.minX + (lay.maxX - lay.minX + 60) * ease(rev);
      const { W, H, xs, ys, r, pts } = lay;
      ctx.clearRect(0, 0, W, H);
      const alphaOf = (c, x) => {
        const a = hl != null && c !== hl ? DIM : 1;
        return rev >= 1 ? a : a * Math.max(0, Math.min(1, (sweep - x) / 60));
      };
      // Glow under the top countries' dots.
      const sr = r * 5;
      for (let i = 0; i < cellIds.length; i++) {
        const c = cellCountry[i];
        if (!top.has(c)) continue;
        ctx.globalAlpha = alphaOf(c, xs[i]) * 0.7;
        if (ctx.globalAlpha > 0) ctx.drawImage(pal.sprite, xs[i] - sr, ys[i] - sr, sr * 2, sr * 2);
      }
      for (const p of pts) {
        if (!top.has(p.c)) continue;
        ctx.globalAlpha = alphaOf(p.c, p.x);
        if (ctx.globalAlpha > 0) ctx.drawImage(pal.sprite, p.x - sr * 1.6, p.y - sr * 1.6, sr * 3.2, sr * 3.2);
      }
      // Dots, one fill per (country, alpha band): batching keeps ~7.5k dots cheap.
      const hov = hover != null ? hover : focus != null ? focus : null;
      for (let c = 0; c < isos.length; c++) {
        const list = byCountry[c];
        if (!list.length) continue;
        const [cr, cg, cb] = cur[c];
        ctx.fillStyle = `rgb(${cr | 0},${cg | 0},${cb | 0})`;
        const rr = c === hov && c ? r * 1.25 : r;
        if (rev >= 1) {
          ctx.globalAlpha = alphaOf(c, 0);
          ctx.beginPath();
          for (const i of list) { ctx.moveTo(xs[i] + rr, ys[i]); ctx.arc(xs[i], ys[i], rr, 0, Math.PI * 2); }
          ctx.fill();
        } else {
          // Reveal: dots well behind the sweep front are fully lit (one path); only the ~60 px fade band goes dot by dot.
          ctx.globalAlpha = alphaOf(c, -Infinity);
          ctx.beginPath();
          for (const i of list) if (sweep - xs[i] >= 60) { ctx.moveTo(xs[i] + rr, ys[i]); ctx.arc(xs[i], ys[i], rr, 0, Math.PI * 2); }
          ctx.fill();
          for (const i of list) {
            if (sweep - xs[i] >= 60) continue;
            const a = alphaOf(c, xs[i]);
            if (a <= 0) continue;
            ctx.globalAlpha = a;
            ctx.beginPath();
            ctx.arc(xs[i], ys[i], rr, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      }
      // Label points: one dot twice the radius, with a thin ring so small states read as places.
      for (const p of pts) {
        const a = alphaOf(p.c, p.x);
        if (a <= 0) continue;
        const [cr, cg, cb] = cur[p.c];
        ctx.globalAlpha = a;
        ctx.fillStyle = `rgb(${cr | 0},${cg | 0},${cb | 0})`;
        ctx.beginPath();
        ctx.arc(p.x, p.y, r * 2, 0, Math.PI * 2);
        ctx.fill();
        ctx.globalAlpha = a * 0.5;
        ctx.strokeStyle = `rgb(${cr | 0},${cg | 0},${cb | 0})`;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.arc(p.x, p.y, r * 2 + 2, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
      // Locator ring around the highlighted country so small states can be found on the map.
      const ring = hl != null && byCountry[hl].length < 60 ? lay.anchor[hl] : null;
      if (ring && rev >= 1) {
        ctx.strokeStyle = pal.text;
        ctx.globalAlpha = 0.85;
        ctx.lineWidth = 1.25;
        ctx.beginPath();
        ctx.arc(ring[0], ring[1], Math.max(9, r * 7), 0, Math.PI * 2);
        ctx.stroke();
        ctx.globalAlpha = 1;
      }
      if (rev >= 1) revealT0 = -1;
      if (blend >= 1) from = null;
      return rev < 1 || blend < 1;
    }

    let busy = true;
    readColors();
    target = targets();
    layout();
    // The loop idles (paused) once nothing animates; kick() resumes it.
    let loop = null;
    loop = kit.loop(() => {
      if (busy) busy = render(performance.now());
      if (!busy) loop?.pause();
    });
    if (!busy) loop.pause();
    /** Request frames until the current animation settles (one still frame under reduced motion). */
    const kick = () => {
      busy = true;
      if (kit.reduced()) { revealT0 = -1; from = null; render(performance.now()); busy = false; }
      else { loop.resume(); loop.redraw(); }
    };

    let tipC = 0;
    /** Show the tooltip for country index c at (x, y). */
    function showTip(c, x, y) {
      if (!c) { tip.removeAttribute("data-show"); tipC = 0; return; }
      if (c !== tipC) {
        tipC = c;
        const iso = isos[c];
        const name = o.names?.[iso] ?? iso;
        const val = o.format?.[iso];
        tip.innerHTML = `<strong>${esc(name)}</strong>${val ? `<div style="font-variant-numeric:tabular-nums">${esc(val)}</div>` : ""}`;
      }
      tip.setAttribute("data-show", "");
      const tw = tip.offsetWidth, th = tip.offsetHeight;
      tip.style.left = `${Math.max(4, Math.min(lay.W - tw - 4, x - tw / 2))}px`;
      tip.style.top = `${Math.max(4, Math.min(lay.H - th - 4, y - th - 12 < 4 ? y + 14 : y - th - 12))}px`;
    }

    /** Country index under a canvas point (0 = none). */
    const hitAt = (x, y) => {
      const bx = Math.floor(x / lay.bin), by = Math.floor(y / lay.bin);
      if (bx < 0 || by < 0 || bx >= lay.gw || by >= lay.gh) return 0;
      const c = lay.hit[by * lay.gw + bx];
      return c > 0 ? c : 0;
    };

    const onMove = (e) => {
      const rc = box.canvas.getBoundingClientRect();
      const x = e.clientX - rc.left, y = e.clientY - rc.top;
      const c = hitAt(x, y) || null;
      el.style.cursor = c ? "pointer" : "";
      showTip(c, x, y);
      if (c !== hover) { hover = c; o.onHover?.(c ? isos[c] : null); kick(); }
    };
    const onLeave = () => {
      tip.removeAttribute("data-show");
      if (hover != null) { hover = null; o.onHover?.(null); kick(); }
    };
    const onClick = (e) => {
      const rc = box.canvas.getBoundingClientRect();
      const c = hitAt(e.clientX - rc.left, e.clientY - rc.top);
      if (c) o.onPick?.(isos[c]);
    };
    /** Move the keyboard focus to a country by rank and show it. */
    const focusIso = (iso) => {
      const c = iso ? idxOf.get(iso) : null;
      focus = c ?? null;
      hl = focus;
      const a = focus != null ? lay.anchor[focus] : null;
      if (a) showTip(focus, a[0], a[1]);
      else tip.removeAttribute("data-show");
      kick();
    };
    const onKey = (e) => {
      const order = (o.order || []).filter((k) => idxOf.has(k));
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        if (!order.length) return;
        e.preventDefault();
        const at = focus != null ? order.indexOf(isos[focus]) : -1;
        const next = at < 0 ? (e.key === "ArrowRight" ? 0 : order.length - 1) : (at + (e.key === "ArrowRight" ? 1 : -1) + order.length) % order.length;
        focusIso(order[next]);
        o.onHover?.(order[next]);
      } else if (e.key === "Enter" && focus != null) {
        e.preventDefault();
        o.onPick?.(isos[focus]);
      } else if (e.key === "Escape") {
        focus = null; hl = null;
        tip.removeAttribute("data-show");
        o.onHover?.(null);
        kick();
      }
    };
    const onBlur = () => { if (focus != null) { focus = null; hl = null; tip.removeAttribute("data-show"); o.onHover?.(null); kick(); } };

    el.addEventListener("pointermove", onMove);
    el.addEventListener("pointerleave", onLeave);
    el.addEventListener("click", onClick);
    el.addEventListener("keydown", onKey);
    el.addEventListener("blur", onBlur);
    const ro = new ResizeObserver(() => {
      box.resize();
      layout();
      kick();
    });
    ro.observe(el);

    return {
      /** Swap values/measure color; colors blend over 360 ms (instant under reduced motion). */
      update(next) {
        const colorChanged = next.color && next.color !== o.color;
        o = { ...o, ...next };
        const now = performance.now();
        if (target) {
          // Blend from whatever is on screen right now.
          const shown = cur.map((x, i) => (x && x.length ? x : target[i]));
          from = shown.map((x) => [...x]);
        }
        if (colorChanged) readColors();
        target = targets();
        tipC = 0;
        blendT0 = now;
        kick();
      },
      /** Highlight one country (others dim to 35%); null clears. */
      highlight(iso) {
        const c = iso ? idxOf.get(iso) : undefined;
        hl = c ?? null;
        kick();
      },
      /** Remove the canvas, tooltip and listeners. */
      destroy() {
        loop.stop();
        ro.disconnect();
        el.removeEventListener("pointermove", onMove);
        el.removeEventListener("pointerleave", onLeave);
        el.removeEventListener("click", onClick);
        el.removeEventListener("keydown", onKey);
        el.removeEventListener("blur", onBlur);
        el.style.cursor = "";
        box.canvas.remove();
        tip.remove();
      },
    };
  },
};
