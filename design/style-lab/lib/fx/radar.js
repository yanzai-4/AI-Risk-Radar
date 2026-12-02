// Risk radar: a circular scope with one sector per MIT risk domain, risk wedges, a rotating sweep beam and
// phosphor blips for the similar incidents. Classic script; registers the "radar" effect with window.LabFx.
// Encoding: radius means risk score only (wedges). Similar incidents sit in an outer "evidence" band just outside
// the outermost ring, in their domain's sector; match strength is blip size + brightness (closest = biggest).
// opts: { risks, similar, onPick(id), onDomain(i), onHover(i | null), mode: "check" | "overview", caption, size }
//   mode "check" (default): risk levels, threshold rings, red/amber edges, "Rank N", center = top risk + level.
//   mode "overview": neutral; risks[].score is a share (0..1) shown as "NN%", no levels or ranks,
//   center shows opts.caption; pass similar: [] for no blips.
// instance: update({risks, similar}), highlight(domain | null, {tip}) lights a sector like keyboard focus
//   (tooltip only with {tip: true}), pause(), resume(), destroy().
(function () {
  "use strict";
  Object.assign(window.STRINGS["en-US"], {
    "fx.radar.aria": "Risk radar of seven risk domains. Top risk: {name}, score {score}, {level}. Closest incidents: {ids}.",
    "fx.radar.aria.overview": "Radar of seven risk domains. {caption}. Largest: {name}, {share}%.",
    "fx.radar.share": "{share}% of incidents",
    "fx.radar.top": "Top risk",
    "fx.radar.rank": "Rank {rank}",
    "fx.radar.match": "{match}% match",
    "fx.radar.unlabeled": "No domain label",
  });

  const TAU = Math.PI * 2;
  const N = 7;
  const SWEEP = 6; // seconds per beam turn
  // Sectors are fixed by domain number (1..7 clockwise from 12 o'clock), never by rank, so a re-run with an
  // edited description shows which wedge grew in place; the ranking is printed in each label instead.
  const sectorStart = (d) => -Math.PI / 2 + ((d - 1) * TAU) / N;
  const sectorMid = (d) => sectorStart(d) + Math.PI / N;
  const ease = (x) => 1 - Math.pow(1 - Math.min(1, Math.max(0, x)), 3);
  const wrap = (a) => ((a % TAU) + TAU) % TAU;

  window.LabFx.register("radar", {
    mount(el, opts, kit) {
      const C = window.LabCore;
      const t = C.t;
      const reduced = kit.reduced();
      const overview = opts.mode === "overview";
      // Overview is neutral: every sector reads as "low" so no level color, pulse or red blip appears.
      const lvOf = (score) => (overview ? "low" : C.level(score));
      const box = kit.canvas();
      const ctx = box.ctx;
      const tip = document.createElement("div");
      tip.className = "fx-tip";
      el.appendChild(tip);
      const hadTab = el.getAttribute("tabindex");
      el.setAttribute("tabindex", "0");
      el.setAttribute("role", "img");

      let col = {};
      const readColors = () => {
        col = {
          line: kit.color("--c-stage-line"),
          text: kit.color("--c-stage-text"),
          muted: kit.color("--c-stage-muted"),
          stage: kit.color("--c-stage"),
          stage2: kit.color("--c-stage-2"),
          glow: kit.color("--c-glow"),
          beam: kit.color("--c-glow", 0.85),
          crit: kit.color("--c-stage-critical"),
          caution: kit.color("--c-stage-caution"),
          unl: kit.color("--c-stage-unlabeled"),
          series: [],
        };
        for (let d = 1; d <= N; d++) {
          col.series[d] = {
            solid: kit.color(`--c-stage-series-${d}`),
            a: [0.06, 0.14, 0.24, 0.5].map((a) => kit.color(`--c-stage-series-${d}`, a)),
          };
        }
        col.critA = [0.25, 0.6].map((a) => kit.color("--c-stage-critical", a));
        col.glowTrail = [0.0, 0.04, 0.22].map((a) => kit.color("--c-glow", a));
        col.stageA = kit.color("--c-stage", 0.92);
      };

      // --- data state ------------------------------------------------------------------------------------
      let time = 0;
      const sectors = []; // index by domain number
      for (let d = 1; d <= N; d++) sectors[d] = { d, from: 0, to: 0, score: 0, rank: 0, r: null, delay: 0, start: 0, dur: 0.45 };
      let blips = [];
      let maxScore = 0.01;
      let maxFrom = 0.01;
      let maxT0 = 0;

      function setRisks(risks, morph) {
        const byD = {};
        for (const r of risks) if (r.i >= 1 && r.i <= N) byD[r.i] = r;
        maxFrom = shownMax();
        maxT0 = time;
        maxScore = Math.max(0.01, ...risks.map((r) => r.score));
        for (let d = 1; d <= N; d++) {
          const s = sectors[d];
          const r = byD[d];
          s.from = morph ? shown(s) : 0;
          s.to = r ? r.score : 0;
          s.rank = r ? r.rank : 0;
          s.r = r || null;
          s.start = time;
          s.delay = morph ? 0 : ((s.rank || N) - 1) * 0.075;
          s.dur = morph ? 0.8 : 0.45;
        }
      }
      function setSimilar(similar) {
        const scores = similar.map((s) => s.score);
        const lo = Math.min(...scores);
        const hi = Math.max(...scores);
        blips = similar.map((s) => {
          const rand = kit.rng(s.incident_id * 2654435761);
          rand();
          const d = s.i >= 1 && s.i <= N ? s.i : 0;
          const a = d ? sectorStart(d) + (TAU / N) * (0.18 + 0.64 * rand()) : rand() * TAU;
          const norm = hi > lo ? (s.score - lo) / (hi - lo) : 1;
          // rf: 0 = closest match; it sets blip size and brightness, never radius (radius means score only).
          return { id: s.incident_id, title: s.title, match: s.score, d, a: wrap(a), rf: 1 - norm, j: rand(), hit: -99 };
        });
      }
      const prog = (s) => (reduced ? 1 : ease((time - s.start - s.delay) / s.dur));
      const shown = (s) => s.from + (s.to - s.from) * prog(s);
      const shownMax = () => (reduced ? maxScore : maxFrom + (maxScore - maxFrom) * ease((time - maxT0) / 0.8));

      // --- layout ------------------------------------------------------------------------------------------
      let L = {};
      function layout() {
        const W = box.width;
        const H = box.height;
        const small = Math.min(W, H) < 520;
        const fs = small ? 10 : 12;
        const big = small ? 13 : 16;
        ctx.font = kit.font(fs, 500);
        const labels = [];
        for (let d = 1; d <= N; d++) {
          const name = t(`domain.${d}.short`);
          let lines = [name];
          if (small && ctx.measureText(name).width > 70) {
            const w = name.split(" ");
            const cut = Math.ceil(w.length / 2);
            lines = [w.slice(0, cut).join(" "), w.slice(cut).join(" ")];
          }
          const nameW = Math.max(...lines.map((l) => ctx.measureText(l).width));
          ctx.font = kit.font(fs - 1, 500);
          const rankW = ctx.measureText(t("fx.radar.rank", { rank: N })).width;
          ctx.font = kit.font(big, 600);
          const line1W = big * 1.1 + 12 + ctx.measureText("00").width + rankW;
          ctx.font = kit.font(fs, 500);
          const lw = Math.max(nameW, line1W);
          labels[d] = { lines, w: lw, h: big + 4 + lines.length * (fs + 2) };
        }
        const band = small ? 14 : 20;
        const gap = band + (small ? 8 : 12);
        const pad = 14;
        let R = Math.min(W, H) / 2 - pad;
        for (let d = 1; d <= N; d++) {
          const a = sectorMid(d);
          const c = Math.abs(Math.cos(a));
          const s = Math.abs(Math.sin(a));
          const lb = labels[d];
          const hx = c > 0.25 ? lb.w : lb.w / 2;
          const hy = s > 0.5 ? lb.h : lb.h / 2;
          if (c > 0.01) R = Math.min(R, (W / 2 - pad - hx) / c - gap);
          if (s > 0.01) R = Math.min(R, (H / 2 - pad - hy) / s - gap);
        }
        R = Math.max(40, R);
        L = { W, H, cx: W / 2, cy: H / 2, R, r0: R * 0.26, rMax: R * 0.85, fs, big, gap, band, labels, small };
      }
      const scoreR = (score, mx) => L.r0 + (L.rMax - L.r0) * Math.min(1.12, score / mx);
      // Blips sit in the outer evidence band (R+4 .. R+band), with a small seeded radial offset against overlap.
      const blipR = (b) => L.R + 4 + L.band * (0.3 + 0.4 * b.j);
      const blipSize = (b) => (L.small ? 1.6 : 2) + (1 - b.rf) * (L.small ? 2.2 : 3);
      const blipLum = (b) => 0.35 + 0.65 * (1 - b.rf);

      // --- drawing -----------------------------------------------------------------------------------------
      let hover = { sector: 0, blip: null };
      let focusD = 0;
      let beamPrev = 0;

      function wedgePath(d, r1) {
        const a0 = sectorStart(d) + 0.012;
        const a1 = a0 + TAU / N - 0.024;
        ctx.beginPath();
        ctx.arc(L.cx, L.cy, L.r0, a0, a1);
        ctx.arc(L.cx, L.cy, Math.max(L.r0, r1), a1, a0, true);
        ctx.closePath();
      }

      function draw(_t, dt) {
        time += dt;
        const { cx, cy, R, r0 } = L;
        ctx.clearRect(0, 0, L.W, L.H);

        // scope disc
        const bg = ctx.createRadialGradient(cx, cy, r0, cx, cy, R);
        bg.addColorStop(0, col.stage2);
        bg.addColorStop(1, col.stage);
        ctx.fillStyle = bg;
        ctx.beginPath();
        ctx.arc(cx, cy, R, 0, TAU);
        ctx.fill();

        // range rings and sector spokes
        ctx.lineWidth = 1;
        ctx.strokeStyle = col.line;
        for (let k = 1; k <= 4; k++) {
          ctx.beginPath();
          ctx.arc(cx, cy, r0 + ((R - r0) * k) / 4, 0, TAU);
          ctx.stroke();
        }
        ctx.beginPath();
        ctx.arc(cx, cy, r0, 0, TAU);
        ctx.stroke();
        for (let d = 1; d <= N; d++) {
          const a = sectorStart(d);
          ctx.beginPath();
          ctx.moveTo(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0);
          ctx.lineTo(cx + Math.cos(a) * (R + 4), cy + Math.sin(a) * (R + 4));
          ctx.stroke();
        }
        // evidence band: a faint outer track holding the blips
        ctx.beginPath();
        ctx.arc(cx, cy, R + 4 + L.band, 0, TAU);
        ctx.stroke();
        // tick marks on the outer ring
        ctx.beginPath();
        for (let k = 0; k < 84; k++) {
          const a = (k * TAU) / 84;
          const len = k % 12 === 0 ? 0 : k % 3 === 0 ? 5 : 2.5;
          ctx.moveTo(cx + Math.cos(a) * R, cy + Math.sin(a) * R);
          ctx.lineTo(cx + Math.cos(a) * (R - len), cy + Math.sin(a) * (R - len));
        }
        ctx.stroke();

        const mx = shownMax();
        // threshold rings (Elevated 12, High 25) on the score scale, dashed; none in overview mode
        ctx.setLineDash([2, 4]);
        for (const [v, c] of overview ? [] : [[0.12, col.caution], [0.25, col.crit]]) {
          const rr = scoreR(v, mx);
          if (rr > R) continue;
          ctx.strokeStyle = c;
          ctx.globalAlpha = 0.35;
          ctx.beginPath();
          ctx.arc(cx, cy, rr, 0, TAU);
          ctx.stroke();
          ctx.globalAlpha = 0.7;
          ctx.fillStyle = c;
          ctx.font = kit.font(9, 500);
          ctx.textAlign = "left";
          ctx.textBaseline = "middle";
          ctx.fillText(String(Math.round(v * 100)), cx + 3, cy - rr - 5);
        }
        ctx.globalAlpha = 1;
        ctx.setLineDash([]);

        // wedges
        const pulse = reduced ? 0.6 : 0.5 + 0.5 * Math.sin((time * TAU) / 2.4);
        for (let d = 1; d <= N; d++) {
          const s = sectors[d];
          const sc = shown(s);
          const r1 = scoreR(sc, mx);
          const lv = lvOf(sc);
          const hot = hover.sector === d || focusD === d;
          const S = col.series[d];
          const g = ctx.createRadialGradient(cx, cy, r0, cx, cy, Math.max(r0 + 1, r1));
          g.addColorStop(0, S.a[0]);
          g.addColorStop(1, hot ? S.a[3] : S.a[2]);
          wedgePath(d, r1);
          ctx.fillStyle = g;
          ctx.fill();
          if (hot) {
            ctx.strokeStyle = S.a[2];
            wedgePath(d, R);
            ctx.stroke();
          }
          // bright outer edge
          const a0 = sectorStart(d) + 0.012;
          const a1 = a0 + TAU / N - 0.024;
          ctx.beginPath();
          ctx.arc(cx, cy, r1, a0, a1);
          if (lv === "high") {
            ctx.save();
            ctx.shadowColor = col.crit;
            ctx.shadowBlur = 6 + 10 * pulse;
            ctx.strokeStyle = col.crit;
            ctx.lineWidth = 2;
            ctx.stroke();
            ctx.restore();
            ctx.strokeStyle = col.critA[0];
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.arc(cx, cy, r1 + 4 + 3 * pulse, a0, a1);
            ctx.globalAlpha = 1 - pulse * 0.7;
            ctx.stroke();
            ctx.globalAlpha = 1;
          } else {
            ctx.strokeStyle = lv === "elevated" ? col.caution : S.solid;
            ctx.lineWidth = lv === "elevated" ? 1.75 : 1.25;
            ctx.stroke();
          }
          ctx.lineWidth = 1;
        }

        // sweep beam + trail
        const beam = wrap((time * TAU) / SWEEP - Math.PI / 2);
        if (!reduced) {
          const trail = (40 * Math.PI) / 180;
          const cg = ctx.createConicGradient(beam - trail, cx, cy);
          const f = trail / TAU;
          cg.addColorStop(0, col.glowTrail[0]);
          cg.addColorStop(f * 0.6, col.glowTrail[1]);
          cg.addColorStop(f, col.glowTrail[2]);
          cg.addColorStop(Math.min(1, f + 0.0005), col.glowTrail[0]);
          cg.addColorStop(1, col.glowTrail[0]);
          ctx.fillStyle = cg;
          ctx.beginPath();
          ctx.arc(cx, cy, R, 0, TAU);
          ctx.arc(cx, cy, r0, 0, TAU, true);
          ctx.fill("evenodd");
          ctx.save();
          ctx.shadowColor = col.glow;
          ctx.shadowBlur = 8;
          ctx.strokeStyle = col.glow;
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.moveTo(cx + Math.cos(beam) * r0, cy + Math.sin(beam) * r0);
          ctx.lineTo(cx + Math.cos(beam) * (R + 4 + L.band), cy + Math.sin(beam) * (R + 4 + L.band));
          ctx.stroke();
          ctx.restore();
          // light blips the beam passed this frame
          const span = wrap(beam - beamPrev);
          if (dt > 0 && span < Math.PI) for (const b of blips) if (wrap(b.a - beamPrev) <= span) b.hit = time;
        }
        beamPrev = beam;

        // blips: phosphor flash on beam pass, faint persistent dot afterwards
        for (const b of blips) {
          const r = blipR(b);
          const sz = blipSize(b);
          const lum = blipLum(b);
          const x = cx + Math.cos(b.a) * r;
          const y = cy + Math.sin(b.a) * r;
          const e = reduced ? 0.55 : Math.exp(-(time - b.hit) / 1.4);
          const c = b.d && lvOf(sectors[b.d].to) === "high" ? col.crit : b.d ? col.series[b.d].solid : col.unl;
          const on = hover.blip === b;
          ctx.fillStyle = c;
          ctx.globalAlpha = (0.1 + 0.3 * e) * lum;
          ctx.beginPath();
          ctx.arc(x, y, sz * 1.6 + 7 * e, 0, TAU);
          ctx.fill();
          ctx.globalAlpha = on ? 1 : lum * (0.55 + 0.45 * e);
          ctx.beginPath();
          ctx.arc(x, y, on ? sz + 1 : sz, 0, TAU);
          ctx.fill();
          ctx.globalAlpha = 1;
          if (on) {
            ctx.strokeStyle = col.text;
            ctx.beginPath();
            ctx.arc(x, y, sz + 5, 0, TAU);
            ctx.stroke();
          }
        }

        // center readout
        ctx.fillStyle = col.stageA;
        ctx.beginPath();
        ctx.arc(cx, cy, r0 - 1, 0, TAU);
        ctx.fill();
        const top = topRisk();
        if (top) {
          const lv = lvOf(top.score);
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          if (!overview && r0 >= 40) {
            ctx.fillStyle = col.muted;
            ctx.font = kit.font(L.small ? 8 : 10, 500);
            ctx.fillText(t("fx.radar.top").toUpperCase(), cx, cy - r0 * 0.38);
          }
          let nfs = L.small ? 11 : 13;
          const name = overview ? opts.caption || "" : t(`domain.${top.i}.short`);
          ctx.font = kit.font(nfs, 600);
          while (nfs > 8 && ctx.measureText(name).width > r0 * 1.8) ctx.font = kit.font(--nfs, 600);
          ctx.fillStyle = col.text;
          ctx.fillText(name, cx, cy);
          if (!overview) {
            ctx.font = kit.font(L.small ? 9 : 11, 600);
            ctx.fillStyle = lv === "high" ? col.crit : lv === "elevated" ? col.caution : col.muted;
            ctx.fillText(t(`results.level.${lv}`), cx, cy + r0 * 0.38);
          }
        }

        // labels outside the ring
        for (let d = 1; d <= N; d++) drawLabel(d);
      }

      function drawLabel(d) {
        const s = sectors[d];
        const lb = L.labels[d];
        const a = sectorMid(d);
        const c = Math.cos(a);
        const sn = Math.sin(a);
        let x = L.cx + c * (L.R + L.gap);
        let y = L.cy + sn * (L.R + L.gap);
        const align = c > 0.25 ? "left" : c < -0.25 ? "right" : "center";
        let top = sn < -0.5 ? y - lb.h : sn > 0.5 ? y : y - lb.h / 2;
        const left0 = align === "left" ? x : align === "right" ? x - lb.w : x - lb.w / 2;
        const left = Math.min(L.W - 8 - lb.w, Math.max(8, left0));
        const hot = hover.sector === d || focusD === d;
        const sc = shown(s);
        const lv = lvOf(sc);
        // line 1: route bullet + score + rank
        const br = L.big * 0.55;
        const scoreTxt = `${Math.round(sc * 100)}${overview ? "%" : ""}`;
        ctx.font = kit.font(L.big, 600);
        const sw = ctx.measureText(scoreTxt).width;
        ctx.font = kit.font(L.fs - 1, 500);
        const rankTxt = s.rank && !overview ? t("fx.radar.rank", { rank: s.rank }) : "";
        const rw = ctx.measureText(rankTxt).width;
        const line1 = br * 2 + 6 + sw + 6 + rw;
        const lx = align === "left" ? left : align === "right" ? left + lb.w - line1 : left + (lb.w - line1) / 2;
        const ly = top + L.big / 2 + 1;
        ctx.fillStyle = col.series[d].solid;
        ctx.beginPath();
        ctx.arc(lx + br, ly, br, 0, TAU);
        ctx.fill();
        ctx.fillStyle = col.stage;
        ctx.font = kit.font(Math.round(br * 1.25), 700);
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(String(d), lx + br, ly + 0.5);
        ctx.textAlign = "left";
        ctx.font = kit.font(L.big, 600);
        ctx.fillStyle = lv === "high" ? col.crit : lv === "elevated" ? col.caution : col.text;
        ctx.fillText(scoreTxt, lx + br * 2 + 6, ly);
        ctx.font = kit.font(L.fs - 1, 500);
        ctx.fillStyle = col.muted;
        ctx.fillText(rankTxt, lx + br * 2 + 12 + sw, ly + 1);
        // name lines
        ctx.font = kit.font(L.fs, 500);
        ctx.fillStyle = hot ? col.text : col.muted;
        ctx.textAlign = align;
        const nx = align === "left" ? left : align === "right" ? left + lb.w : left + lb.w / 2;
        lb.lines.forEach((ln, k) => ctx.fillText(ln, nx, top + L.big + 4 + (L.fs + 2) * k + L.fs / 2));
        lb.box = { x: left - 4, y: top - 4, w: lb.w + 8, h: lb.h + 8 };
      }

      const topRisk = () => {
        let best = null;
        for (let d = 1; d <= N; d++) if (sectors[d].r && (!best || sectors[d].rank < best.rank)) best = { ...sectors[d].r, score: sectors[d].to };
        return best;
      };

      // --- interaction -------------------------------------------------------------------------------------
      function pick(mx, my) {
        const dx = mx - L.cx;
        const dy = my - L.cy;
        for (const b of blips) {
          const r = blipR(b);
          if (Math.hypot(L.cx + Math.cos(b.a) * r - mx, L.cy + Math.sin(b.a) * r - my) < 8) return { blip: b, sector: 0 };
        }
        const r = Math.hypot(dx, dy);
        if (r >= L.r0 && r <= L.R + L.gap) return { blip: null, sector: Math.floor(wrap(Math.atan2(dy, dx) + Math.PI / 2) / (TAU / N)) + 1 };
        for (let d = 1; d <= N; d++) {
          const bx = L.labels[d].box;
          if (bx && mx >= bx.x && mx <= bx.x + bx.w && my >= bx.y && my <= bx.y + bx.h) return { blip: null, sector: d };
        }
        return { blip: null, sector: 0 };
      }
      function sectorTip(d) {
        const s = sectors[d];
        const r = s.r;
        const head = `<strong>${C.esc(t(`domain.${d}.full`))}</strong><br>`;
        if (overview) return `${head}${C.esc(t("fx.radar.share", { share: C.pct(s.to) }))}`;
        const lv = C.level(s.to);
        const body = r ? C.esc(t("results.score.tip", { model: C.pct(r.classifier_probability), share: C.pct(r.neighbour_share) })) : "";
        return `${head}${C.esc(t(`results.level.${lv}`))} · ${C.esc(t("results.score"))} ${Math.round(s.to * 100)}<br>${body}`;
      }
      let lastHover = 0;
      const emitHover = () => {
        if (hover.sector !== lastHover) opts.onHover?.((lastHover = hover.sector) || null);
      };
      function showTip(html, x, y) {
        tip.innerHTML = html;
        tip.dataset.show = "";
        const w = tip.offsetWidth;
        const h = tip.offsetHeight;
        tip.style.left = `${Math.min(L.W - w - 6, Math.max(6, x + 14))}px`;
        tip.style.top = `${Math.min(L.H - h - 6, Math.max(6, y + 14))}px`;
      }
      const hideTip = () => delete tip.dataset.show;
      const refresh = () => {
        if (reduced || loop.paused) loop.redraw();
      };
      function onMove(e) {
        const rect = el.getBoundingClientRect();
        const x = e.clientX - rect.left;
        const y = e.clientY - rect.top;
        hover = pick(x, y);
        el.style.cursor = hover.blip || hover.sector ? "pointer" : "";
        if (hover.blip) {
          const b = hover.blip;
          showTip(`<strong>#${b.id}</strong> ${C.esc(b.title)}<br>${C.esc(t("fx.radar.match", { match: C.pct(b.match) }))}${b.d ? "" : `<br>${C.esc(t("fx.radar.unlabeled"))}`}`, x, y);
        } else if (hover.sector) showTip(sectorTip(hover.sector), x, y);
        else hideTip();
        emitHover();
        refresh();
      }
      function onLeave() {
        hover = { sector: 0, blip: null };
        el.style.cursor = "";
        hideTip();
        emitHover();
        refresh();
      }
      function onClick(e) {
        const rect = el.getBoundingClientRect();
        const h = pick(e.clientX - rect.left, e.clientY - rect.top);
        if (h.blip) opts.onPick?.(h.blip.id);
        else if (h.sector) opts.onDomain?.(h.sector);
      }
      function focusTip() {
        const bx = L.labels[focusD].box;
        if (bx) showTip(sectorTip(focusD), bx.x - 14, bx.y + bx.h - 10);
      }
      function onKey(e) {
        if (e.target.closest(".fx-pause")) return;
        if (["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp"].includes(e.key)) {
          e.preventDefault();
          const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : -1;
          focusD = focusD ? ((focusD - 1 + step + N) % N) + 1 : 1;
          focusTip();
          refresh();
        } else if (e.key === "Enter" && focusD) {
          e.preventDefault();
          opts.onDomain?.(focusD);
        } else if (e.key === "Escape") {
          focusD = 0;
          hideTip();
          refresh();
        }
      }
      function onBlur() {
        focusD = 0;
        hideTip();
        refresh();
      }

      function setAria() {
        const top = topRisk();
        const ids = [...blips].sort((a, b) => a.rf - b.rf).slice(0, 3).map((b) => `#${b.id}`).join(", ");
        if (top && overview) el.setAttribute("aria-label", t("fx.radar.aria.overview", { caption: opts.caption || "", name: t(`domain.${top.i}.short`), share: C.pct(top.score) }));
        else if (top) el.setAttribute("aria-label", t("fx.radar.aria", { name: t(`domain.${top.i}.short`), score: Math.round(top.score * 100), level: t(`results.level.${C.level(top.score)}`), ids }));
      }

      readColors();
      layout();
      setRisks(opts.risks || [], false);
      setSimilar(opts.similar || []);
      setAria();
      const loop = kit.loop(draw);
      const pauseBtn = kit.pauseButton(loop);
      const ro = new ResizeObserver(() => {
        box.resize();
        layout();
        loop.redraw();
      });
      ro.observe(el);
      el.addEventListener("pointermove", onMove);
      el.addEventListener("pointerleave", onLeave);
      el.addEventListener("click", onClick);
      el.addEventListener("keydown", onKey);
      el.addEventListener("blur", onBlur);

      return {
        update({ risks, similar } = {}) {
          readColors();
          if (risks) setRisks(risks, true);
          if (similar) setSimilar(similar);
          setAria();
          if (reduced || loop.paused) loop.redraw();
        },
        highlight(d, { tip: withTip = false } = {}) {
          focusD = d >= 1 && d <= N ? d : 0;
          if (focusD && withTip) focusTip();
          else hideTip();
          refresh();
        },
        pause: () => loop.pause(),
        resume: () => loop.resume(),
        destroy() {
          loop.stop();
          ro.disconnect();
          el.removeEventListener("pointermove", onMove);
          el.removeEventListener("pointerleave", onLeave);
          el.removeEventListener("click", onClick);
          el.removeEventListener("keydown", onKey);
          el.removeEventListener("blur", onBlur);
          box.canvas.remove();
          tip.remove();
          pauseBtn.remove();
          el.removeAttribute("aria-label");
          el.removeAttribute("role");
          el.style.cursor = "";
          if (hadTab === null) el.removeAttribute("tabindex");
          else el.setAttribute("tabindex", hadTab);
        },
      };
    },
  });
})();
