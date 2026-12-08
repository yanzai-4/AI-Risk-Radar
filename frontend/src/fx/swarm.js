// Effect "swarm": every vendor-disclosed case as one glowing glyph on its vendor's lane, x = publish date, stacked by a
// deterministic beeswarm so same-day cases never overlap. Shape = kind (glyphs.ts), color = vendor.
// opts: { items: [{ id, t, lane, shape, title, date, kindLabel, domainLabel, domain }], lanes: [{ vendor, label, color }],
// from, to (ms), onPick(ids) (one id, or every id of a hit pile of same-day cases), onHover(id | null), onClear() (Esc) };
// instance.highlightDomain(domain | null).
import { layoutSwarm, pileOf } from "../features/disclosures/swarm";
import { drawGlyph } from "../features/labs/glyphs";
import * as C from "../lib/risk";

const REVEAL = 1.2, DROP = 0.35, FADE = 0.18, DIM = 0.2;

/** Effect "swarm" definition: mount(el, opts, kit) returns the live instance. */
export const swarm = {
  mount(el, opts, kit) {
    let o = { items: [], lanes: [], from: 0, to: 1, ...opts };
    const box = kit.canvas();
    const { ctx } = box;
    const tip = document.createElement("div");
    tip.className = "fx-tip";
    el.appendChild(tip);
    el.tabIndex = 0;

    let pal, lay, flat = [], index = new Map(), pts = [], order = [], piles = [], sprites = [], still = null;
    let hover = -1, focus = -1;
    // Domain highlight cross-fades from `prevDim` to `dim` over FADE seconds.
    let dim = null, prevDim = null, fadeAt = -1, now = performance.now() / 1000;
    let revealed = kit.reduced();

    /** Read stage colors (text, lines, one color set per lane) from the tokens. */
    function readColors() {
      pal = {
        text: kit.color("--c-stage-text"), muted: kit.color("--c-stage-muted"), line: kit.color("--c-stage-line"),
        lanes: o.lanes.map((l) => [kit.color(l.color), kit.color(l.color, 0.35), kit.color(l.color, 0)]),
      };
      const mono = getComputedStyle(el).getPropertyValue("--f-mono").trim() || "monospace";
      pal.mono = (s, w = 500) => `${w} ${s}px ${mono}`;
    }

    /** One pre-rendered sprite per lane and shape: soft halo + crisp glyph (no live blur). */
    function buildSprites() {
      const R = Math.ceil(lay.r * 3);
      const S = R * 2 * box.dpr;
      sprites = pal.lanes.map(([c, halo, clear]) => {
        const by = {};
        for (const shape of ["circle", "diamond", "triangle"]) {
          const s = document.createElement("canvas");
          s.width = s.height = S;
          const g = s.getContext("2d");
          g.scale(box.dpr, box.dpr);
          const gr = g.createRadialGradient(R, R, 0, R, R, R);
          gr.addColorStop(0, halo);
          gr.addColorStop(1, clear);
          g.fillStyle = gr;
          g.fillRect(0, 0, R * 2, R * 2);
          g.fillStyle = c;
          drawGlyph(g, shape, R, R, shape === "triangle" ? lay.r * 1.2 : shape === "diamond" ? lay.r * 1.1 : lay.r);
          by[shape] = s;
        }
        return by;
      });
      lay.R = R;
    }

    /** Size lanes and radius to the box, run the beeswarm and order cases for the reveal and keyboard. */
    function layout() {
      const W = box.width, H = box.height;
      const narrow = W < 640;
      const pad = { l: narrow ? 10 : 132, r: narrow ? 12 : 24, t: 8, b: 30 };
      const lanes = Math.max(1, o.lanes.length);
      const laneH = (H - pad.t - pad.b) / lanes;
      // Phones put each lane's name in a strip at the top of the lane, above its points.
      const labelH = narrow ? 16 : 0;
      const dotH = laneH - labelH;
      const pw = Math.max(10, W - pad.l - pad.r);
      const src = o.items.map((it) => ({ id: it.id, t: it.t, lane: it.lane }));
      const r = Math.max(2.6, Math.min(narrow ? 3.2 : 4.2, dotH / 18));
      const placed = layoutSwarm(src, { width: pw, laneHeight: dotH, r, gap: 1, from: o.from, to: o.to });
      const byId = new Map(o.items.map((it) => [it.id, it]));
      pts = placed.map((p) => {
        const it = byId.get(p.id);
        return { ...p, x: p.x + pad.l, y: pad.t + it.lane * laneH + labelH + (p.y - it.lane * dotH), it };
      });
      flat = pts.map((p) => ({ id: p.id, t: p.it.t, lane: p.it.lane, overflow: p.overflow }));
      index = new Map(pts.map((p, i) => [p.id, i]));
      order = pts.map((_, i) => i).sort((a, b) => pts[a].it.t - pts[b].it.t || (pts[a].id < pts[b].id ? -1 : 1));
      const n = Math.max(1, order.length);
      order.forEach((pi, k) => { pts[pi].t0 = (k / n) * (REVEAL - DROP); pts[pi].k = k; });
      // Crowded days (cases piled past the lane height) get their total written beside the column.
      const day = new Map();
      for (const p of pts) {
        const key = `${p.it.lane}:${p.it.t}`;
        const g = day.get(key) ?? { n: 0, over: false, x: p.x, lane: p.it.lane };
        g.n++;
        g.over ||= p.overflow;
        day.set(key, g);
      }
      piles = [...day.values()].filter((g) => g.over);
      lay = { W, H, pad, laneH, pw, r, narrow };
      buildSprites();
      still = null;
    }

    const xOf = (t) => lay.pad.l + ((t - o.from) / (o.to - o.from || 1)) * lay.pw;
    const ease = (x) => 1 - Math.pow(1 - x, 3);
    // Piled (overflow) cases add only a faint layer so a crowded column does not bloom into a blob.
    const domAlpha = (p, d) => (p.overflow ? 0.18 : 1) * (d == null || p.it.domain === d ? 1 : DIM);

    /** Current opacity of a case while the domain highlight cross-fades. */
    function alphaOf(p) {
      const k = fadeAt < 0 ? 1 : Math.min(1, (now - fadeAt) / FADE);
      return domAlpha(p, prevDim) + (domAlpha(p, dim) - domAlpha(p, prevDim)) * k;
    }

    /** Blit a case's pre-rendered sprite at (x, y) with opacity a. */
    function sprite(p, x, y, a, scale = 1) {
      const s = sprites[p.it.lane]?.[p.it.shape] ?? sprites[p.it.lane]?.circle;
      if (!s) return;
      const R = lay.R * scale;
      ctx.globalAlpha = a;
      ctx.drawImage(s, x - R, y - R, R * 2, R * 2);
    }

    /** Lanes, lane labels and the time axis (years, plus quarters when there is room). */
    function chrome() {
      const { pad, laneH, W, H, narrow } = lay;
      ctx.globalAlpha = 1;
      ctx.lineWidth = 1;
      ctx.strokeStyle = pal.line;
      const base = H - pad.b;
      // Time grid: year lines full height, quarter ticks on the axis.
      const a = new Date(o.from), b = new Date(o.to);
      ctx.font = pal.mono(11);
      ctx.textBaseline = "top";
      ctx.textAlign = "center";
      const yearW = ((365.25 * 864e5) / (o.to - o.from || 1)) * lay.pw;
      const quarters = !narrow && yearW / 4 > 44;
      for (let y = a.getUTCFullYear(); y <= b.getUTCFullYear(); y++) {
        for (let q = 0; q < 4; q++) {
          const t = Date.UTC(y, q * 3, 1);
          if (t < o.from || t > o.to) continue;
          const x = Math.round(xOf(t)) + 0.5;
          if (q === 0) {
            ctx.strokeStyle = pal.line;
            ctx.beginPath();
            ctx.moveTo(x, pad.t);
            ctx.lineTo(x, base + 6);
            ctx.stroke();
            ctx.fillStyle = pal.text;
            ctx.font = pal.mono(11, 600);
            ctx.fillText(String(y), Math.max(16, Math.min(W - 16, x)), base + 10);
          } else if (quarters) {
            ctx.strokeStyle = pal.line;
            ctx.beginPath();
            ctx.moveTo(x, base);
            ctx.lineTo(x, base + 4);
            ctx.stroke();
            ctx.fillStyle = pal.muted;
            ctx.font = pal.mono(10);
            ctx.fillText(`Q${q + 1}`, x, base + 10);
          }
        }
      }
      ctx.strokeStyle = pal.line;
      ctx.beginPath();
      ctx.moveTo(pad.l, base + 0.5);
      ctx.lineTo(W - pad.r, base + 0.5);
      ctx.stroke();
      // Lane labels: left column on wide screens, above the lane on phones.
      const counts = o.lanes.map(() => 0);
      for (const it of o.items) counts[it.lane] = (counts[it.lane] ?? 0) + 1;
      o.lanes.forEach((l, i) => {
        const top = pad.t + i * laneH;
        if (i > 0) {
          ctx.strokeStyle = pal.line;
          ctx.setLineDash([2, 4]);
          ctx.beginPath();
          ctx.moveTo(narrow ? pad.l : 12, Math.round(top) + 0.5);
          ctx.lineTo(W - pad.r, Math.round(top) + 0.5);
          ctx.stroke();
          ctx.setLineDash([]);
        }
        const cy = narrow ? top + 9 : top + laneH / 2;
        const x0 = narrow ? pad.l : 14;
        ctx.fillStyle = pal.lanes[i][0];
        ctx.beginPath();
        ctx.arc(x0 + 4, cy, 3.5, 0, Math.PI * 2);
        ctx.fill();
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillStyle = pal.text;
        ctx.font = kit.font(narrow ? 11 : 13, 600);
        ctx.fillText(l.label, x0 + 14, cy);
        const lw = ctx.measureText(l.label).width;
        ctx.fillStyle = pal.muted;
        ctx.font = pal.mono(narrow ? 10 : 11);
        ctx.fillText(C.num(counts[i] ?? 0), x0 + 22 + lw, cy);
      });
      ctx.font = pal.mono(10);
      ctx.fillStyle = pal.muted;
      ctx.textBaseline = "top";
      for (const g of narrow ? [] : piles) {
        const x = g.x + lay.r + 4;
        ctx.textAlign = x + 20 > W - pad.r ? "right" : "left";
        ctx.fillText(C.num(g.n), ctx.textAlign === "right" ? g.x - lay.r - 4 : x, pad.t + g.lane * laneH + 3);
      }
    }

    /** Cache the settled swarm into an offscreen canvas. */
    function renderStill() {
      still = document.createElement("canvas");
      still.width = box.canvas.width;
      still.height = box.canvas.height;
      const sc = still.getContext("2d");
      sc.setTransform(box.dpr, 0, 0, box.dpr, 0, 0);
      for (const p of pts) {
        const s = sprites[p.it.lane]?.[p.it.shape] ?? sprites[p.it.lane]?.circle;
        if (!s) continue;
        sc.globalAlpha = domAlpha(p, dim);
        sc.drawImage(s, p.x - lay.R, p.y - lay.R, lay.R * 2, lay.R * 2);
      }
    }

    /** Outline ring and drop line for the hovered or focused case. */
    function ring(i) {
      if (i < 0 || !pts[i]) return;
      const p = pts[i];
      ctx.globalAlpha = 1;
      ctx.strokeStyle = pal.text;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(p.x, p.y, lay.r + 4, 0, Math.PI * 2);
      ctx.stroke();
      ctx.globalAlpha = 0.5;
      ctx.beginPath();
      ctx.moveTo(p.x + 0.5, p.y + lay.r + 5);
      ctx.lineTo(p.x + 0.5, lay.H - lay.pad.b);
      ctx.stroke();
    }

    /** Frame: chrome, then the reveal or the cached still, then the hover highlight. */
    function draw(t) {
      now = performance.now() / 1000;
      const T = kit.reduced() ? 1e9 : t;
      ctx.setTransform(box.dpr, 0, 0, box.dpr, 0, 0);
      ctx.clearRect(0, 0, lay.W, lay.H);
      chrome();
      const fading = fadeAt >= 0 && now - fadeAt < FADE;
      if (T >= REVEAL && !fading) {
        revealed = true;
        if (!still) renderStill();
        ctx.globalAlpha = 1;
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.drawImage(still, 0, 0);
        ctx.setTransform(box.dpr, 0, 0, box.dpr, 0, 0);
        L?.pause();
      } else {
        for (const p of pts) {
          const k = revealed ? 1 : (T - p.t0) / DROP;
          if (k <= 0) continue;
          if (k >= 1) { sprite(p, p.x, p.y, alphaOf(p)); continue; }
          const e = ease(k);
          sprite(p, p.x, p.y - (1 - e) * 28, alphaOf(p) * Math.min(1, k * 2.5), 1 + (1 - e) * 0.5);
        }
      }
      ctx.globalCompositeOperation = "lighter";
      const hi = hover >= 0 ? hover : focus;
      if (hi >= 0) sprite(pts[hi], pts[hi].x, pts[hi].y, 0.9, 1.5);
      ctx.globalCompositeOperation = "source-over";
      ring(hi);
      ctx.globalAlpha = 1;
    }

    /** Show the tooltip for case i (a pile summary when several cases share its spot); -1 hides it. */
    function showTip(i, single = false) {
      if (i < 0 || !pts[i]) { tip.removeAttribute("data-show"); return; }
      const p = pts[i], it = p.it;
      const lane = o.lanes[it.lane];
      const pile = single ? [i] : pileAt(i);
      const head = `<div style="color:${pal.muted}">${C.esc(lane?.label ?? "")} · ${C.esc(it.date)}</div>`;
      if (pile.length > 1) {
        const titles = pile.slice(0, 3).map((j) => `<div>${C.esc(pts[j].it.title)}</div>`).join("");
        const more = pile.length > 3 ? `<div style="color:${pal.muted}">${C.esc(C.t("disc.pile.more", { k: pile.length - 3 }))}</div>` : "";
        tip.innerHTML = `${head}<strong>${C.esc(C.t("disc.pile.tip", { n: C.num(pile.length), date: it.date }))}</strong>${titles}${more}`;
      } else {
        tip.innerHTML = `${head}<strong>${C.esc(it.title)}</strong><div>${C.esc(it.kindLabel)} · ${C.esc(it.domainLabel)}</div>`;
      }
      tip.style.maxWidth = `${Math.min(320, lay.W - 16)}px`;
      tip.setAttribute("data-show", "");
      const tw = tip.offsetWidth, th = tip.offsetHeight;
      tip.style.left = `${Math.max(4, Math.min(lay.W - tw - 4, p.x - tw / 2))}px`;
      const above = p.y - th - 14;
      tip.style.top = `${above >= 4 ? above : Math.max(4, Math.min(lay.H - th - 4, p.y + 14))}px`;
    }

    /** Indices of case i's pile when its day overflowed (pileOf), else [i]. */
    function pileAt(i) {
      return pileOf(flat, pts[i].id).map((id) => index.get(id));
    }

    /** Nearest case within reach of (x, y), or -1. */
    function hit(x, y) {
      let best = -1, bd = Math.max(8, lay.r * 2.2) ** 2;
      for (let i = 0; i < pts.length; i++) {
        const dd = (pts[i].x - x) ** 2 + (pts[i].y - y) ** 2;
        if (dd < bd) { bd = dd; best = i; }
      }
      return best;
    }

    /** Set the hovered case, update cursor, tooltip and onHover. */
    function setHover(i) {
      if (i === hover) return;
      hover = i;
      el.style.cursor = i >= 0 ? "pointer" : "";
      if (i >= 0) showTip(i);
      else showTip(focus, true);
      o.onHover?.(i >= 0 ? pts[i].id : null);
      L.redraw();
    }

    const onMove = (e) => {
      const r = el.getBoundingClientRect();
      setHover(hit(e.clientX - r.left, e.clientY - r.top));
    };
    const onLeave = () => setHover(-1);
    const onClick = (e) => {
      const r = el.getBoundingClientRect();
      const i = hit(e.clientX - r.left, e.clientY - r.top);
      if (i >= 0) o.onPick?.(pileAt(i).map((j) => pts[j].id));
    };
    const onKey = (e) => {
      if (!order.length) return;
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        e.preventDefault();
        const k = focus < 0 ? (e.key === "ArrowRight" ? 0 : order.length - 1) : Math.max(0, Math.min(order.length - 1, pts[focus].k + (e.key === "ArrowRight" ? 1 : -1)));
        focus = order[k];
        showTip(focus, true);
        L.redraw();
      } else if (e.key === "Enter" && focus >= 0) {
        e.preventDefault();
        o.onPick?.([pts[focus].id]);
      } else if (e.key === "Escape") {
        focus = -1;
        showTip(-1);
        highlightDomain(null);
        o.onClear?.();
      }
    };
    const onBlur = () => { focus = -1; showTip(hover); L.redraw(); };
    el.addEventListener("pointermove", onMove);
    el.addEventListener("pointerleave", onLeave);
    el.addEventListener("click", onClick);
    el.addEventListener("keydown", onKey);
    el.addEventListener("blur", onBlur);

    readColors();
    layout();
    let L = null;
    L = kit.loop(draw);
    const ro = new ResizeObserver(() => {
      const r = el.getBoundingClientRect();
      if (Math.abs(r.width - box.width) < 1 && Math.abs(r.height - box.height) < 1) return;
      box.resize(); layout(); showTip(-1); L.redraw();
    });
    ro.observe(el);

    /** Light up one MIT risk domain (others dimmed); null clears. */
    function highlightDomain(d) {
      const next = d ?? null;
      if (next === dim) return;
      prevDim = dim;
      dim = next;
      still = null;
      if (kit.reduced() || !revealed) { fadeAt = -1; prevDim = dim; L.redraw(); return; }
      fadeAt = performance.now() / 1000;
      now = fadeAt;
      L.resume();
    }

    return {
      highlightDomain,
      update(next = {}) {
        o = { ...o, ...next };
        readColors();
        layout();
        hover = focus = -1;
        showTip(-1);
        L.redraw();
      },
      pause: () => L.pause(),
      resume: () => L.resume(),
      destroy() {
        L.stop(); ro.disconnect();
        el.removeEventListener("pointermove", onMove);
        el.removeEventListener("pointerleave", onLeave);
        el.removeEventListener("click", onClick);
        el.removeEventListener("keydown", onKey);
        el.removeEventListener("blur", onBlur);
        box.canvas.remove(); tip.remove();
        el.style.cursor = "";
      },
    };
  },
};
