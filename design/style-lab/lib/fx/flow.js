// Flow: data streaming from "your system" through the 7 risk types to the fixes for the top 3 (Sankey-style bands
// in SVG, particles on one canvas). Horizontal at >= 640px, vertical (top to bottom) below.
(function () {
  "use strict";
  Object.assign(window.STRINGS["en-US"], {
    "fx.flow.source": "Your system",
    "fx.flow.risks": "Risk types",
    "fx.flow.fixes": "Fixes for the top 3",
    "fx.flow.aria": "Flow from your system to 7 risk types. Top risk: {top}, score {score}. Fixes shown for the top 3: {fixes}.",
    "fx.flow.tip.score": "Score {score} of 100 · {level}",
    "fx.flow.tip.support": "{count} supporting incidents",
    "fx.flow.tip.domain": "Click to see this risk.",
    "fx.flow.tip.open": "Click to open the source.",
    "fx.flow.tip.source": "Your description feeds every risk score.",
    "fx.flow.actor": "For: {actor}",
  });

  const NS = "http://www.w3.org/2000/svg";
  const CSS = `
.fxf{position:absolute;inset:0;z-index:1;font-family:var(--f-ui)}
.fxf svg{position:absolute;inset:0;overflow:visible}
.fxf .b{transition:opacity var(--m-base,.2s) var(--e-ui,ease)}
.fxf .is-dim{opacity:.12!important}
.fxf .lb{position:absolute;color:var(--c-stage-text);font-size:12px;line-height:16px;white-space:nowrap;cursor:pointer;transition:opacity var(--m-base,.2s) var(--e-ui,ease)}
.fxf .lb.is-dim{opacity:.25!important}
.fxf .hd{position:absolute;color:var(--c-stage-muted);font-size:12px;font-weight:500;white-space:nowrap}
.fxf .src{white-space:normal;cursor:default;color:var(--c-stage-text);font-size:13px;line-height:18px;display:-webkit-box;-webkit-box-orient:vertical;overflow:hidden}
.fxf .rk{display:flex;gap:8px;align-items:center;overflow:hidden}
.fxf .rk .n{overflow:hidden;text-overflow:ellipsis}
.fxf .rk .s{font-family:var(--f-mono);color:var(--c-stage-text);font-variant-numeric:tabular-nums}
.fxf .rk .lv{display:inline-flex;gap:4px;align-items:center;color:var(--c-stage-muted);font-size:11px}
.fxf .lv svg{position:static;width:10px;height:10px}
.fxf .lv-high{color:var(--c-stage-critical)!important}
.fxf .num{text-align:center;color:var(--c-stage-muted);font-family:var(--f-mono);font-size:11px}
.fxf.is-v .fx b{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;line-height:15px}
.fxf .fx{box-sizing:border-box;padding:3px 8px 3px 20px;border:1px solid var(--c-stage-line);background:var(--c-stage-2);border-radius:5px;overflow:hidden;position:absolute}
.fxf .fx::before{content:"";position:absolute;left:8px;top:9px;width:6px;height:6px;border-radius:50%;background:var(--fc)}
.fxf .fx b{display:block;font-weight:500;overflow:hidden;text-overflow:ellipsis}
.fxf .fx i{display:block;font-style:normal;color:var(--c-stage-muted);font-size:11px;line-height:14px;overflow:hidden;text-overflow:ellipsis}
.fxf .lb.is-focus,.fxf .lb:focus-visible{outline:1px solid var(--c-glow);outline-offset:2px;border-radius:3px}
`;
  const LV_ICON = {
    high: '<svg viewBox="0 0 10 10"><path d="M5 .8 9.6 9.2H.4Z" fill="currentColor"/></svg>',
    elevated: '<svg viewBox="0 0 10 10"><path d="M5 1 9 5 5 9 1 5Z" fill="currentColor"/></svg>',
    low: '<svg viewBox="0 0 10 10"><circle cx="5" cy="5" r="3.4" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>',
  };

  const ease = (x) => 1 - Math.pow(1 - Math.min(1, Math.max(0, x)), 3);
  const smooth = (t) => t * t * (3 - 2 * t);

  /** Build the target geometry for an assessment. Links are [ap, as0, as1, bp, bs0, bs1] in flow/cross axes. */
  function layout(model, W, H, vertical) {
    const pad = 24;
    const g = {};
    const risks = model.risks;
    const sum = risks.reduce((a, r) => a + r.score, 0) || 1;
    if (!vertical) {
      const y0 = pad + 30, y1 = H - pad;
      const srcW = Math.max(140, Math.min(220, W * 0.17));
      const srcX = pad + srcW, riskX = W * 0.4, fixX = W * 0.665;
      const gap = 8, minH = 18, avail = y1 - y0 - gap * (risks.length - 1);
      let hs = risks.map((r) => Math.max(minH, (r.score / sum) * avail));
      const tot = hs.reduce((a, b) => a + b, 0);
      if (tot > avail) hs = hs.map((h) => h * (avail / tot));
      const total = hs.reduce((a, b) => a + b, 0);
      const cy = (y0 + y1) / 2;
      let sy = cy - total / 2, ry = y0 + (avail - total) / 2;
      g.src = { node: [srcX, sy, 6, total], label: [pad, y0, srcW - 16, y1 - y0] };
      g.hd0 = [pad, pad]; g.hd1 = [riskX, pad]; g.hd2 = [fixX, pad];
      risks.forEach((r, k) => {
        const h = hs[k];
        g[`r${r.i}`] = { node: [riskX, ry, 8, h], link: [srcX + 6, sy, sy + h, riskX, ry, ry + h], label: [riskX + 16, ry + h / 2 - 8, fixX - riskX - 40, 16] };
        r.geo = { y: ry, h };
        sy += h; ry += h + gap;
      });
      const groups = model.fixes;
      const n = groups.reduce((a, gr) => a + gr.items.length, 0);
      const ggap = 16, fgap = 6;
      const fh = Math.min(44, (y1 - y0 - ggap * (groups.length - 1) - fgap * (n - groups.length)) / Math.max(1, n));
      let fy = y0 + Math.max(0, (y1 - y0 - (n * fh + fgap * (n - groups.length) + ggap * (groups.length - 1))) / 2);
      groups.forEach((gr) => {
        const r = risks.find((x) => x.i === gr.i);
        const k = gr.items.length;
        const slice = (r.geo.h * 0.86) / k, s0 = r.geo.y + r.geo.h * 0.07;
        gr.items.forEach((m, j) => {
          const th = Math.max(2, slice - 2);
          const ty = fy + fh / 2 - th / 2;
          g[`f${gr.i}:${m.mitigation_id}`] = { node: [fixX, ty, 4, th], link: [riskX + 8, s0 + slice * j + 1, s0 + slice * j + 1 + th, fixX, ty, ty + th], label: [fixX + 10, fy, W - pad - fixX - 10, fh] };
          fy += fh + fgap;
        });
        fy += ggap - fgap;
      });
    } else {
      const x0 = pad, x1 = W - pad;
      const barY = pad + 52, riskY = barY + Math.max(90, H * 0.2), fixY = riskY + Math.max(90, H * 0.2);
      const gap = 4, minW = 14, avail = x1 - x0 - gap * (risks.length - 1);
      let ws = risks.map((r) => Math.max(minW, (r.score / sum) * avail));
      const tot = ws.reduce((a, b) => a + b, 0);
      if (tot > avail) ws = ws.map((w) => w * (avail / tot));
      const total = ws.reduce((a, b) => a + b, 0);
      let sx = (x0 + x1) / 2 - total / 2, rx = x0 + (avail - total) / 2;
      g.src = { node: [sx, barY, total, 6], label: [pad, pad, x1 - x0, 40] };
      risks.forEach((r, k) => {
        const w = ws[k];
        g[`r${r.i}`] = { node: [rx, riskY, w, 8], link: [barY + 6, sx, sx + w, riskY, rx, rx + w], label: [rx, riskY + 12, w, 16] };
        r.geo = { x: rx, w };
        sx += w; rx += w + gap;
      });
      const groups = model.fixes;
      const ch = Math.min(66, (H - pad - fixY - 12) / 3 - 6);
      const cgap = 10, colW = (x1 - x0 - cgap * (groups.length - 1)) / Math.max(1, groups.length);
      groups.forEach((gr, c) => {
        const r = risks.find((x) => x.i === gr.i);
        const k = gr.items.length;
        const cx = x0 + c * (colW + cgap);
        const slice = (r.geo.w * 0.86) / k, s0 = r.geo.x + r.geo.w * 0.07;
        const seg = (colW - 4 * (k - 1)) / k;
        gr.items.forEach((m, j) => {
          const fx = cx + j * (seg + 4);
          const th = Math.max(2, slice - 2);
          g[`f${gr.i}:${m.mitigation_id}`] = { node: [fx, fixY, seg, 4], link: [riskY + 8, s0 + slice * j + 1, s0 + slice * j + 1 + th, fixY, fx + seg / 2 - th / 2, fx + seg / 2 + th / 2], label: [cx, fixY + 12 + j * (ch + 6), colW, ch] };
        });
      });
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

  /** Normalise an assessment into risks (rank order) and fix groups for the top 3. */
  function modelOf(a) {
    const C = window.LabCore;
    const risks = C.rankedRisks(a).map((r) => ({ ...r, level: C.level(r.score) }));
    const fixes = risks.slice(0, 3).map((r) => ({ i: r.i, items: (a.mitigations?.[r.domain] || []).slice(0, 3) })).filter((g) => g.items.length);
    return { risks, fixes, description: a.request?.description || "" };
  }

  window.LabFx.register("flow", {
    mount(el, opts, kit) {
      const C = window.LabCore;
      const reduced = kit.reduced();
      const root = document.createElement("div");
      root.className = "fxf";
      const style = document.createElement("style");
      style.textContent = CSS;
      const svg = document.createElementNS(NS, "svg");
      const box = kit.canvas();
      box.canvas.style.zIndex = "2";
      box.canvas.style.pointerEvents = "none";
      const html = document.createElement("div");
      root.append(svg, html);
      el.append(style, root);
      const tip = document.createElement("div");
      tip.className = "fx-tip";
      el.appendChild(tip);
      el.tabIndex = 0;

      let model, vertical = false, W = 0, H = 0;
      let target = {}, cur = {}, dirty = true;
      let els = {}; // key -> {band, node, label, grad, d, kind, data}
      let colors = {};
      let particles = {};
      let revStart = null, rev = reduced ? 1 : 0, fixRev = 1;
      let focus = null, keyIdx = -1;

      function readColors() {
        colors = { glow: kit.color("--c-glow"), crit: kit.color("--c-stage-critical"), line: kit.color("--c-stage-line"), muted: kit.color("--c-stage-muted") };
        for (let i = 1; i <= 7; i++) colors[i] = kit.color(`--c-stage-series-${i}`);
      }
      const riskColor = (i) => colors[i];
      const partColor = (r) => (r.level === "high" ? colors.crit : colors[r.i]);

      function el2(tag, attrs, parent) {
        const n = document.createElementNS(NS, tag);
        for (const k in attrs) n.setAttribute(k, attrs[k]);
        parent.appendChild(n);
        return n;
      }

      /** (Re)create SVG + HTML elements for the current model; keeps cur geometry for animation. */
      function build() {
        root.classList.toggle("is-v", vertical);
        svg.textContent = "";
        html.textContent = "";
        els = {};
        const defs = el2("defs", {}, svg);
        const clip = el2("clipPath", { id: `fxf-clip-${uid}` }, defs);
        clipRect = el2("rect", { x: 0, y: 0, width: 0, height: 0 }, clip);
        const bands = el2("g", { "clip-path": `url(#fxf-clip-${uid})` }, svg);
        const nodes = el2("g", {}, svg);
        const grad = (key, from, to) => {
          const gr = el2("linearGradient", { id: `fxf-g-${uid}-${key.replace(":", "_")}`, x1: 0, y1: 0, x2: vertical ? 0 : 1, y2: vertical ? 1 : 0 }, defs);
          el2("stop", { offset: 0, "stop-color": from }, gr);
          el2("stop", { offset: 1, "stop-color": to }, gr);
          return `url(#${gr.id})`;
        };
        const label = (cls, inner, key) => {
          const d = document.createElement("div");
          d.className = `lb ${cls}`;
          d.innerHTML = inner;
          if (key) d.dataset.key = key;
          html.appendChild(d);
          return d;
        };
        // source
        els.src = { kind: "src", d: null, node: el2("rect", { rx: 3, fill: colors.glow, class: "b", "data-key": "src" }, nodes), label: label("src", C.esc(model.description), "src") };
        els.src.label.style.webkitLineClamp = vertical ? "2" : "8";
        if (!vertical) {
          ["fx.flow.source", "fx.flow.risks", "fx.flow.fixes"].forEach((k, n) => {
            const h = document.createElement("div");
            h.className = "hd";
            h.textContent = C.t(k);
            h.dataset.hd = n;
            html.appendChild(h);
          });
        }
        model.risks.forEach((r) => {
          const key = `r${r.i}`;
          const name = C.t(`domain.${r.i}.short`);
          const inner = vertical ? `<div class="num">${r.i}</div>` : `<span class="n">${C.esc(name)}</span><span class="s">${C.pct(r.score)}</span><span class="lv lv-${r.level}">${LV_ICON[r.level]}${C.esc(C.t(`results.level.${r.level}`))}</span>`;
          els[key] = {
            kind: "risk", d: r.i, data: r,
            band: el2("path", { fill: grad(key, colors.glow, riskColor(r.i)), "fill-opacity": 0.22, class: "b", "data-key": key }, bands),
            node: el2("rect", { rx: 2, fill: riskColor(r.i), class: "b", "data-key": key }, nodes),
            label: label(vertical ? "" : "rk", inner, key),
          };
          els[key].label.setAttribute("role", "button");
          els[key].label.setAttribute("aria-label", `${name}, ${C.pct(r.score)}, ${C.t(`results.level.${r.level}`)}`);
        });
        model.fixes.forEach((gr) => {
          gr.items.forEach((m, j) => {
            const key = `f${gr.i}:${m.mitigation_id}`;
            const lab = label("fx", `<b>${C.esc(m.name)}</b><i>${C.esc(C.t("fx.flow.actor", { actor: m.actor || "" }))}</i>`, key);
            lab.style.setProperty("--fc", riskColor(gr.i));
            lab.setAttribute("role", "link");
            lab.setAttribute("aria-label", m.name);
            els[key] = {
              kind: "fix", d: gr.i, data: m,
              band: el2("path", { fill: riskColor(gr.i), "fill-opacity": 0.16, class: "b", "data-key": key }, bands),
              node: el2("rect", { rx: 1.5, fill: riskColor(gr.i), class: "b", "data-key": key }, nodes),
              label: lab,
            };
          });
        });
        buildParticles();
        applyFocus();
      }
      let clipRect = null;
      const uid = Math.random().toString(36).slice(2, 8);

      function buildParticles() {
        const rnd = kit.rng(7);
        const old = particles;
        particles = {};
        const mk = (key, n, speed, color, trail) => {
          if (old[key] && old[key].list.length === n) { particles[key] = { ...old[key], speed, color, trail }; return; }
          const list = [];
          for (let k = 0; k < n; k++) list.push({ t: rnd(), o: (rnd() - 0.5) * 0.84, v: 0.75 + rnd() * 0.5 });
          particles[key] = { list, speed, color, trail };
        };
        model.risks.forEach((r) => mk(`r${r.i}`, Math.round(5 + r.score * 90), 0.16 + r.score * 0.9, partColor(r), r.level === "high" ? colors.crit : colors[r.i]));
        model.fixes.forEach((gr) => {
          const r = model.risks.find((x) => x.i === gr.i);
          gr.items.forEach((m, j) => mk(`f${gr.i}:${m.mitigation_id}`, Math.round(3 + r.score * 30), 0.14 + r.score * 0.7, partColor(r), colors[r.i]));
        });
      }

      function relayout(rebuildAll) {
        box.resize();
        W = box.width; H = box.height;
        const v = W < 640;
        const changed = v !== vertical;
        vertical = v;
        svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
        svg.setAttribute("width", W);
        svg.setAttribute("height", H);
        target = flatten(layout(model, W, H, vertical));
        if (rebuildAll || changed) build();
        for (const k in target) if (!cur[k] || cur[k].length !== target[k].length || changed) cur[k] = target[k].slice();
        for (const k in cur) if (!target[k]) delete cur[k];
        dirty = true;
      }
      function flatten(g) {
        const out = {};
        for (const k in g) {
          if (Array.isArray(g[k])) out[k] = g[k];
          else for (const f in g[k]) out[`${k}.${f}`] = g[k][f];
        }
        return out;
      }

      function writeGeometry() {
        for (const key in els) {
          const e = els[key];
          const n = cur[`${key}.node`];
          if (n) { e.node.setAttribute("x", n[0]); e.node.setAttribute("y", n[1]); e.node.setAttribute("width", Math.max(0, n[2])); e.node.setAttribute("height", Math.max(0, n[3])); }
          const L = cur[`${key}.link`];
          if (L && e.band) e.band.setAttribute("d", bandPath(L, vertical));
          const lb = cur[`${key}.label`];
          if (lb) {
            const s = e.label.style;
            s.left = `${lb[0]}px`; s.top = `${lb[1]}px`; s.width = `${Math.max(0, lb[2])}px`;
            if (e.kind === "src") { s.height = "auto"; s.maxHeight = `${lb[3]}px`; if (!vertical) s.top = `${lb[1] + lb[3] / 2 - e.label.offsetHeight / 2}px`; }
            if (e.kind === "fix") s.height = `${lb[3]}px`;
            if (e.kind === "fix") e.label.querySelector("i").style.display = lb[3] < 32 ? "none" : "";
            if (e.kind === "risk" && vertical) e.label.style.visibility = lb[2] < 12 ? "hidden" : "";
          }
        }
        html.querySelectorAll(".hd").forEach((h) => { const p = target[`hd${h.dataset.hd}`]; if (p) { h.style.left = `${p[0]}px`; h.style.top = `${p[1]}px`; } });
      }

      function writeReveal() {
        if (!clipRect) return;
        const r = ease(rev);
        clipRect.setAttribute("width", vertical ? W : W * r);
        clipRect.setAttribute("height", vertical ? H * r : H);
        for (const key in els) {
          const e = els[key];
          const n = cur[`${key}.node`];
          if (!n) continue;
          const pos = vertical ? n[1] / H : n[0] / W;
          const o = Math.min(1, Math.max(0, (r - pos + 0.08) / 0.12)) * (e.kind === "fix" ? fixRev : 1);
          e.label.style.opacity = o;
          e.node.style.opacity = o;
        }
        html.querySelectorAll(".hd").forEach((h) => (h.style.opacity = Math.min(1, r * 2)));
      }

      function step(dt) {
        if (!dirty) return;
        const k = reduced || dt === 0 ? 1 : 1 - Math.exp(-dt * 6);
        let moving = false;
        for (const key in target) {
          const a = cur[key], b = target[key];
          for (let j = 0; j < b.length; j++) {
            const d = b[j] - a[j];
            if (Math.abs(d) > 0.05) { a[j] += d * k; moving = true; } else a[j] = b[j];
          }
        }
        writeGeometry();
        dirty = moving;
      }

      function drawParticles(t, dt, alpha) {
        const ctx = box.ctx;
        ctx.clearRect(0, 0, W, H);
        if (alpha <= 0) return;
        ctx.globalCompositeOperation = "lighter";
        ctx.lineCap = "round";
        for (const key in particles) {
          const L = cur[`${key}.link`];
          if (!L) continue;
          const P = particles[key];
          const e = els[key];
          const dim = focus != null && !inFocus(e) ? 0.1 : 1;
          const a = alpha * dim * (e.kind === "fix" ? fixRev : 1);
          if (a <= 0.01) continue;
          const [ap, a0, a1, bp, b0, b1] = L;
          const m = (ap + bp) / 2, ac = (a0 + a1) / 2, bc = (b0 + b1) / 2, at = a1 - a0, bt = b1 - b0;
          const pos = (u, o) => {
            const iu = 1 - u;
            const p = iu * iu * iu * ap + 3 * iu * u * m + u * u * u * bp;
            const sm = smooth(u);
            const s = ac + (bc - ac) * sm + o * (at + (bt - at) * sm);
            return vertical ? [s, p] : [p, s];
          };
          const trail = Math.min(0.08, 18 / Math.max(1, Math.abs(bp - ap)) * 3);
          ctx.strokeStyle = P.trail;
          ctx.fillStyle = P.color;
          ctx.lineWidth = 1.3;
          for (const q of P.list) {
            q.t += dt * P.speed * q.v;
            if (q.t > 1) q.t -= 1;
            const u = q.t;
            const fade = Math.min(1, u / 0.08, (1 - u) / 0.08);
            if (fade <= 0) continue;
            const [x, y] = pos(u, q.o);
            const [px, py] = pos(Math.max(0, u - trail), q.o);
            ctx.globalAlpha = a * fade * 0.35;
            ctx.beginPath();
            ctx.moveTo(px, py);
            ctx.lineTo(x, y);
            ctx.stroke();
            ctx.globalAlpha = a * fade * 0.95;
            ctx.beginPath();
            ctx.arc(x, y, 1.5, 0, 6.2832);
            ctx.fill();
          }
        }
        ctx.globalAlpha = 1;
        ctx.globalCompositeOperation = "source-over";
      }

      let partAlpha = reduced ? 0 : 0;
      const loop = kit.loop((t, dt) => {
        if (reduced) { rev = 1; fixRev = 1; dirty = true; step(0); writeReveal(); box.ctx.clearRect(0, 0, W, H); return; }
        if (revStart == null) revStart = t;
        if (rev < 1) rev = Math.min(1, (t - revStart) / 0.8);
        if (fixRev < 1) fixRev = Math.min(1, fixRev + dt / 0.6);
        step(dt);
        writeReveal();
        if (rev >= 1) partAlpha = Math.min(1, partAlpha + dt / 0.5);
        drawParticles(t, dt, partAlpha);
      });
      const pauseBtn = kit.pauseButton(loop);

      // interaction
      const inFocus = (e) => focus === "src" || (e && (e.kind === "src" || e.d === focus));
      function applyFocus() {
        for (const key in els) {
          const e = els[key];
          const dim = focus != null && !inFocus(e);
          [e.band, e.node, e.label].forEach((n) => n && n.classList.toggle("is-dim", dim));
          if (e.band) e.band.setAttribute("fill-opacity", focus != null && !dim ? (e.kind === "fix" ? 0.32 : 0.42) : e.kind === "fix" ? 0.16 : 0.22);
        }
        if (loop.paused || reduced) drawParticles(0, 0, reduced ? 0 : partAlpha);
      }
      function tipFor(key) {
        const e = els[key];
        if (!e) return "";
        if (e.kind === "src") return `<b>${C.esc(C.t("fx.flow.source"))}</b><br>${C.esc(C.t("fx.flow.tip.source"))}`;
        if (e.kind === "risk") {
          const r = e.data;
          return `<b>${C.esc(C.t(`domain.${r.i}.full`))}</b><br>${C.esc(C.t("fx.flow.tip.score", { score: C.pct(r.score), level: C.t(`results.level.${r.level}`) }))}<br>${C.esc(C.t("fx.flow.tip.support", { count: r.supporting_incident_ids?.length || 0 }))}<br>${C.esc(C.t("fx.flow.tip.domain"))}`;
        }
        const m = e.data;
        return `<b>${C.esc(m.name)}</b><br>${C.esc(C.t("fx.flow.actor", { actor: m.actor || "" }))}<br>${C.esc(m.source_reference || "")}<br>${C.esc(C.t("fx.flow.tip.open"))}`;
      }
      function showTip(key, x, y) {
        tip.innerHTML = tipFor(key);
        tip.dataset.show = "";
        const r = el.getBoundingClientRect();
        const tw = tip.offsetWidth, th = tip.offsetHeight;
        tip.style.left = `${Math.min(r.width - tw - 8, Math.max(8, x + 14))}px`;
        tip.style.top = `${Math.min(r.height - th - 8, Math.max(8, y + 14))}px`;
      }
      function hideTip() { delete tip.dataset.show; }
      function setFocusKey(key) {
        const e = els[key];
        const f = e ? (e.kind === "src" ? "src" : e.d) : null;
        if (f !== focus) { focus = f; applyFocus(); }
      }
      const keyOf = (ev) => ev.target.closest?.("[data-key]")?.dataset.key || null;
      const onMove = (ev) => {
        const key = keyOf(ev);
        setFocusKey(key);
        if (key) { const r = el.getBoundingClientRect(); showTip(key, ev.clientX - r.left, ev.clientY - r.top); } else hideTip();
        el.style.cursor = key && key !== "src" ? "pointer" : "";
      };
      const onLeave = () => { setFocusKey(null); hideTip(); };
      function activate(key) {
        const e = els[key];
        if (!e) return;
        if (e.kind === "risk") opts.onDomain?.(e.d);
        if (e.kind === "fix") opts.onFix?.(e.data);
      }
      const onClick = (ev) => activate(keyOf(ev));
      const order = () => Object.keys(els).filter((k) => k !== "src");
      const onKey = (ev) => {
        const keys = order();
        if (["ArrowDown", "ArrowRight"].includes(ev.key)) keyIdx = (keyIdx + 1) % keys.length;
        else if (["ArrowUp", "ArrowLeft"].includes(ev.key)) keyIdx = (keyIdx - 1 + keys.length) % keys.length;
        else if (ev.key === "Enter" || ev.key === " ") { if (keyIdx >= 0) { activate(keys[keyIdx]); ev.preventDefault(); } return; }
        else if (ev.key === "Escape") { keyIdx = -1; onLeave(); html.querySelectorAll(".is-focus").forEach((n) => n.classList.remove("is-focus")); return; }
        else return;
        ev.preventDefault();
        const key = keys[keyIdx];
        html.querySelectorAll(".is-focus").forEach((n) => n.classList.remove("is-focus"));
        els[key].label.classList.add("is-focus");
        setFocusKey(key);
        const n = cur[`${key}.label`];
        showTip(key, n[0] + Math.min(n[2], 120), n[1] + 4);
      };
      const onBlur = () => { keyIdx = -1; html.querySelectorAll(".is-focus").forEach((n) => n.classList.remove("is-focus")); onLeave(); };
      root.addEventListener("pointermove", onMove);
      root.addEventListener("pointerleave", onLeave);
      root.addEventListener("click", onClick);
      el.addEventListener("keydown", onKey);
      el.addEventListener("blur", onBlur);

      function setAria() {
        const top = model.risks[0];
        el.setAttribute("aria-label", C.t("fx.flow.aria", { top: C.t(`domain.${top.i}.short`), score: C.pct(top.score), fixes: model.fixes.flatMap((g) => g.items.map((m) => m.name)).join(", ") }));
      }

      function setData(a, first) {
        const prevFix = model ? model.fixes.map((g) => g.items.map((m) => m.mitigation_id).join()).join("|") : "";
        model = modelOf(a);
        const nextFix = model.fixes.map((g) => g.items.map((m) => m.mitigation_id).join()).join("|");
        setAria();
        if (first) { relayout(true); return; }
        const fixChanged = prevFix !== nextFix;
        relayout(true);
        if (fixChanged && !reduced) fixRev = 0;
        if (reduced || loop.paused) { for (const k in target) cur[k] = target[k].slice(); dirty = true; step(0); writeReveal(); }
      }

      readColors();
      setData(opts.assessment, true);
      step(0);
      writeReveal();

      const ro = new ResizeObserver(() => {
        const r = el.getBoundingClientRect();
        if (Math.abs(r.width - W) < 1 && Math.abs(r.height - H) < 1) return;
        relayout(false);
        if (reduced || loop.paused) { step(0); writeReveal(); drawParticles(0, 0, reduced ? 0 : partAlpha); }
      });
      ro.observe(el);

      return {
        update(next = {}) {
          Object.assign(opts, next);
          readColors();
          setData(opts.assessment, false);
        },
        pause() { loop.pause(); },
        resume() { loop.resume(); },
        destroy() {
          loop.stop();
          ro.disconnect();
          root.removeEventListener("pointermove", onMove);
          root.removeEventListener("pointerleave", onLeave);
          root.removeEventListener("click", onClick);
          el.removeEventListener("keydown", onKey);
          el.removeEventListener("blur", onBlur);
          [style, root, tip, box.canvas, pauseBtn].forEach((n) => n.remove());
          el.removeAttribute("aria-label");
          el.removeAttribute("tabindex");
        },
      };
    },
  });
})();
