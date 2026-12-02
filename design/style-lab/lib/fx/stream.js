// Effect "stream": incidents pour in over time. One light point per incident falls from the top in a gentle arc and
// settles into its year column, so the columns grow into a stacked bar chart made of points (real counts from
// DEMO_DATA.trend.rows, all label sources). opts: { trend, from, to, domain, onYear(year) }; instance.highlightDomain(i).
(function () {
  "use strict";
  Object.assign(window.STRINGS["en-US"], {
    "fx.stream.aria": "Stacked chart of {n} incidents by year from {from} to {to}; the most were in {peak} ({peakN}).",
    "fx.stream.partial": "{year} is not complete",
    "fx.stream.total": "{n} incidents",
    "fx.stream.unlabeled": "Not labeled",
  });

  window.LabFx.register("stream", {
    mount(el, opts, kit) {
      const C = window.LabCore;
      const reduced = kit.reduced();
      let o = { from: 2012, to: 2026, domain: null, ...opts };
      const box = kit.canvas();
      const { ctx } = box;
      const tip = document.createElement("div");
      tip.className = "fx-tip";
      el.appendChild(tip);
      el.tabIndex = 0;

      let pal, years, parts, lay, sprites, still, focus = -1, hover = -1, dim = o.domain;
      const STEP = 0.2, SPREAD = 0.5, FLIGHT = 0.85;

      function readColors() {
        pal = {
          text: kit.color("--c-stage-text"), muted: kit.color("--c-stage-muted"), line: kit.color("--c-stage-line"),
          glow: kit.color("--c-glow"), band: kit.color("--c-stage-text", 0.04),
          dom: [kit.color("--c-stage-unlabeled")].concat([1, 2, 3, 4, 5, 6, 7].map((i) => kit.color(`--c-stage-series-${i}`))),
        };
        const mono = getComputedStyle(el).getPropertyValue("--f-mono").trim() || "monospace";
        pal.mono = (s) => `500 ${s}px ${mono}`;
        // One crisp sprite per domain: bright core, thin halo (no blur mush).
        sprites = pal.dom.map((c) => {
          const s = document.createElement("canvas");
          const R = 16;
          s.width = s.height = R * 2;
          const g = s.getContext("2d");
          const gr = g.createRadialGradient(R, R, 0, R, R, R);
          gr.addColorStop(0, c);
          gr.addColorStop(0.28, c);
          gr.addColorStop(0.36, c.replace(/[\d.]+\)$/, "0.22)"));
          gr.addColorStop(1, c.replace(/[\d.]+\)$/, "0)"));
          g.fillStyle = gr;
          g.fillRect(0, 0, R * 2, R * 2);
          return s;
        });
      }

      function buildData() {
        const rows = (o.trend || window.DEMO_DATA.trend).rows;
        years = [];
        for (let y = o.from; y <= o.to; y++) years.push({ year: y, total: 0, by: new Array(8).fill(0) });
        for (const r of rows) {
          const y = years[Number(r.period) - o.from];
          if (!y) continue;
          const d = C.domainIndex(r.risk_domain);
          y.by[d] += r.count;
          y.total += r.count;
        }
        const end = (o.trend || window.DEMO_DATA.trend).partial_period_end;
        const py = end ? Number(end.slice(0, 4)) : null;
        for (const y of years) y.partial = y.year === py;
      }

      function layout() {
        const W = box.width, H = box.height;
        const pad = { l: 28, r: 28, t: 64, b: 44 };
        const colW = (W - pad.l - pad.r) / years.length;
        const barW = colW * 0.64;
        const plotH = H - pad.t - pad.b;
        const max = Math.max(1, ...years.map((y) => y.total));
        let cell = 12;
        for (; cell > 1.5; cell -= 0.25) {
          const cols = Math.max(1, Math.floor(barW / cell));
          if (Math.ceil(max / cols) * cell <= plotH) break;
        }
        const cols = Math.max(1, Math.floor(barW / cell));
        lay = { W, H, pad, colW, barW: cols * cell, cell, cols, base: H - pad.b, r: Math.max(1.1, cell * 0.36) };
        const rand = kit.rng(7);
        parts = [];
        years.forEach((y, yi) => {
          const x0 = pad.l + yi * colW + (colW - lay.barW) / 2;
          y.x0 = x0;
          y.h = Math.ceil(y.total / cols) * cell;
          let k = 0;
          for (let d = 1; d <= 7; d++) addParts(d);
          addParts(0);
          function addParts(d) {
            for (let n = 0; n < y.by[d]; n++, k++) {
              const tx = x0 + (k % cols) * cell + cell / 2;
              const ty = lay.base - Math.floor(k / cols) * cell - cell / 2;
              const sx = tx + (rand() - 0.5) * W * 0.35;
              parts.push({
                d, yi, tx, ty, sx, sy: -10 - rand() * 40,
                cx: (sx + tx) / 2 + (rand() - 0.5) * 120, cy: Math.min(ty, lay.pad.t) - rand() * 60,
                t0: yi * STEP + (k / Math.max(1, y.total)) * SPREAD + rand() * 0.08, top: Math.floor(k / cols) === Math.floor((y.total - 1) / cols),
              });
            }
          }
        });
        lay.end = Math.max(...parts.map((p) => p.t0)) + FLIGHT;
        still = null;
        const peak = years.reduce((a, b) => (b.total > a.total ? b : a));
        el.setAttribute("aria-label", C.t("fx.stream.aria", { n: C.num(years.reduce((s, y) => s + y.total, 0)), from: o.from, to: o.to, peak: peak.year, peakN: C.num(peak.total) }));
      }

      const ease = (x) => 1 - Math.pow(1 - x, 3);

      function dot(p, x, y, a, scale = 1) {
        const R = lay.r * 2.8 * scale;
        ctx.globalAlpha = a;
        ctx.drawImage(sprites[p.d], x - R, y - R, R * 2, R * 2);
      }

      function chrome(revealed) {
        const { pad, colW, base, W } = lay;
        ctx.globalAlpha = 1;
        ctx.strokeStyle = pal.line;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(pad.l, base + 0.5);
        ctx.lineTo(W - pad.r, base + 0.5);
        ctx.stroke();
        ctx.font = pal.mono(11);
        ctx.textAlign = "center";
        ctx.textBaseline = "top";
        years.forEach((y, yi) => {
          const cx = pad.l + yi * colW + colW / 2;
          const on = yi === hover || yi === focus;
          ctx.fillStyle = on ? pal.text : pal.muted;
          ctx.fillText(String(y.year), cx, base + 12);
          if (revealed[yi] > 0) {
            ctx.globalAlpha = revealed[yi];
            ctx.fillStyle = on ? pal.text : pal.muted;
            ctx.textBaseline = "bottom";
            ctx.fillText(C.num(y.total), cx, base - y.h - 8);
            ctx.textBaseline = "top";
            ctx.globalAlpha = 1;
          }
          if (y.partial && revealed[yi] > 0) {
            ctx.globalAlpha = revealed[yi];
            ctx.setLineDash([3, 3]);
            ctx.strokeStyle = pal.muted;
            ctx.strokeRect(y.x0 - 4.5, base - y.h - 4.5, lay.barW + 9, y.h + 4);
            ctx.setLineDash([]);
            ctx.globalAlpha = 1;
          }
        });
        const py = years.find((y) => y.partial);
        if (py) {
          ctx.font = kit.font(12, 500);
          ctx.textAlign = "right";
          ctx.textBaseline = "middle";
          const label = C.t("fx.stream.partial", { year: py.year });
          const tw = ctx.measureText(label).width;
          ctx.fillStyle = pal.muted;
          ctx.fillText(label, W - pad.r, 28);
          ctx.setLineDash([3, 3]);
          ctx.strokeStyle = pal.muted;
          ctx.strokeRect(W - pad.r - tw - 24.5, 22.5, 14, 11);
          ctx.setLineDash([]);
        }
      }

      function bandFor(yi) {
        if (yi < 0) return;
        ctx.globalAlpha = 1;
        ctx.fillStyle = pal.band;
        ctx.fillRect(lay.pad.l + yi * lay.colW + 2, lay.pad.t - 24, lay.colW - 4, lay.base - lay.pad.t + 24);
      }

      function alphaOf(p) {
        return dim == null || dim === p.d ? 1 : 0.16;
      }

      function renderStill() {
        still = document.createElement("canvas");
        still.width = box.canvas.width;
        still.height = box.canvas.height;
        const sc = still.getContext("2d");
        sc.setTransform(box.dpr, 0, 0, box.dpr, 0, 0);
        for (const p of parts) {
          const R = lay.r * 2.8;
          sc.globalAlpha = alphaOf(p);
          sc.drawImage(sprites[p.d], p.tx - R, p.ty - R, R * 2, R * 2);
        }
      }

      let shimmer = [];
      const srand = kit.rng(11);
      function draw(t, dt) {
        const T = reduced ? 1e9 : t;
        ctx.setTransform(box.dpr, 0, 0, box.dpr, 0, 0);
        ctx.clearRect(0, 0, lay.W, lay.H);
        bandFor(hover >= 0 ? hover : focus);
        const revealed = years.map((y, yi) => Math.max(0, Math.min(1, (T - (yi * STEP + SPREAD + FLIGHT)) / 0.4)));
        if (T >= lay.end) {
          if (!still) renderStill();
          ctx.globalAlpha = 1;
          ctx.setTransform(1, 0, 0, 1, 0, 0);
          ctx.drawImage(still, 0, 0);
          ctx.setTransform(box.dpr, 0, 0, box.dpr, 0, 0);
          if (!reduced) {
            // Idle: now and then a top point flares as if a fresh report just landed.
            if (srand() < dt * 6) {
              const tops = parts.filter((p) => p.top);
              shimmer.push({ p: tops[Math.floor(srand() * tops.length)], t: t });
            }
            shimmer = shimmer.filter((s) => t - s.t < 1.2);
            ctx.globalCompositeOperation = "lighter";
            for (const s of shimmer) {
              const k = (t - s.t) / 1.2;
              dot(s.p, s.p.tx, s.p.ty, alphaOf(s.p) * Math.sin(k * Math.PI) * 0.9, 1 + Math.sin(k * Math.PI) * 0.9);
            }
            ctx.globalCompositeOperation = "source-over";
          }
        } else {
          for (const p of parts) {
            const k = (T - p.t0) / FLIGHT;
            if (k <= 0) continue;
            if (k >= 1) { dot(p, p.tx, p.ty, alphaOf(p)); continue; }
            const e = ease(k), u = 1 - e;
            const x = u * u * p.sx + 2 * u * e * p.cx + e * e * p.tx;
            const y = u * u * p.sy + 2 * u * e * p.cy + e * e * p.ty;
            dot(p, x, y, alphaOf(p) * Math.min(1, k * 3), 1 + (1 - k) * 0.6);
          }
        }
        chrome(revealed);
      }

      function showTip(yi, x, y) {
        if (yi < 0) { tip.removeAttribute("data-show"); return; }
        const yr = years[yi];
        const rowsHtml = [1, 2, 3, 4, 5, 6, 7, 0].filter((d) => yr.by[d]).map((d) => `<div style="display:flex;gap:8px;justify-content:space-between"><span><span style="display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:6px;background:${pal.dom[d]}"></span>${C.esc(d ? C.t(`domain.${d}.short`) : C.t("fx.stream.unlabeled"))}</span><span style="font-variant-numeric:tabular-nums">${C.num(yr.by[d])}</span></div>`).join("");
        tip.innerHTML = `<strong>${yr.year}</strong> · ${C.esc(C.t("fx.stream.total", { n: C.num(yr.total) }))}${yr.partial ? `<div>${C.esc(C.t("fx.stream.partial", { year: yr.year }))}</div>` : ""}${rowsHtml}`;
        tip.setAttribute("data-show", "");
        const tw = tip.offsetWidth, th = tip.offsetHeight;
        tip.style.left = `${Math.max(4, Math.min(lay.W - tw - 4, x - tw / 2))}px`;
        tip.style.top = `${Math.max(4, y - th - 12)}px`;
      }

      const colAt = (x) => {
        const i = Math.floor((x - lay.pad.l) / lay.colW);
        return i >= 0 && i < years.length ? i : -1;
      };
      const colCenter = (yi) => lay.pad.l + yi * lay.colW + lay.colW / 2;
      const onMove = (e) => {
        const r = el.getBoundingClientRect();
        const yi = colAt(e.clientX - r.left);
        if (yi !== hover) { hover = yi; L.redraw(); }
        el.style.cursor = yi >= 0 ? "pointer" : "";
        showTip(yi, colCenter(Math.max(0, yi)), lay.base - (yi >= 0 ? years[yi].h : 0) - 28);
      };
      const onLeave = () => { hover = -1; showTip(-1); L.redraw(); };
      const onClick = (e) => {
        const yi = colAt(e.clientX - el.getBoundingClientRect().left);
        if (yi >= 0) o.onYear?.(years[yi].year);
      };
      const onKey = (e) => {
        if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
          e.preventDefault();
          focus = focus < 0 ? (e.key === "ArrowRight" ? 0 : years.length - 1) : Math.max(0, Math.min(years.length - 1, focus + (e.key === "ArrowRight" ? 1 : -1)));
          showTip(focus, colCenter(focus), lay.base - years[focus].h - 28);
          L.redraw();
        } else if ((e.key === "Enter" || e.key === " ") && focus >= 0) {
          e.preventDefault();
          o.onYear?.(years[focus].year);
        } else if (e.key === "Escape") {
          focus = -1; showTip(-1); L.redraw();
        }
      };
      const onBlur = () => { focus = -1; showTip(-1); L.redraw(); };
      el.addEventListener("pointermove", onMove);
      el.addEventListener("pointerleave", onLeave);
      el.addEventListener("click", onClick);
      el.addEventListener("keydown", onKey);
      el.addEventListener("blur", onBlur);

      readColors();
      buildData();
      layout();
      const L = kit.loop(draw);
      const btn = kit.pauseButton(L);
      const ro = new ResizeObserver(() => {
        if (Math.abs(el.getBoundingClientRect().width - box.width) < 1 && Math.abs(el.getBoundingClientRect().height - box.height) < 1) return;
        box.resize(); layout(); L.redraw();
      });
      ro.observe(el);

      function highlightDomain(i) {
        dim = i == null || i < 0 ? null : i;
        still = null;
        L.redraw();
      }

      return {
        highlightDomain,
        update(next = {}) {
          o = { ...o, ...next };
          readColors();
          if (next.trend || next.from || next.to) { buildData(); layout(); }
          if ("domain" in next) dim = next.domain;
          still = null;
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
          box.canvas.remove(); tip.remove(); btn.remove();
          el.removeAttribute("aria-label");
          el.style.cursor = "";
        },
      };
    },
  });
})();
