// Risk star map: every incident as a glowing point at its t-SNE position; a check flies in, links to its matches.
// opts: { map, check, flyIn, highlightDomain, mode: 'full'|'focus', labels, onPick(id), onHover(id|null),
//   fit: 'contain' (default, whole map visible) | 'cover' (map fills the whole stage, edges cropped),
//   padding: { left, right, top, bottom } in CSS px: free area the camera centers in; labels stay inside it }.
// All opts work in update().
(function () {
  "use strict";
  Object.assign(window.STRINGS["en-US"], {
    "fx.galaxy.method": "Map made from real text embeddings. Your system is placed among its closest matches.",
    "fx.galaxy.aria": "Star map of {count} incidents.",
    "fx.galaxy.ariaCheck": "Star map of {count} incidents; your system is closest to {ids}. Use arrow keys to step through them, Enter to open.",
    "fx.galaxy.nolabel": "No label yet",
    "fx.galaxy.you": "Your system",
  });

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

  function findAssessment(map, k) {
    const D = window.DEMO_DATA;
    if (!D || !map.checks[k]) return null;
    const all = [...(D.assessments || []), D.rerun].filter(Boolean);
    const id = map.checks[k].id;
    return all.find((a) => (a.id || a.assessment_id) === id) || (k === 3 ? D.rerun : D.assessments?.[k]) || null;
  }

  window.LabFx.register("galaxy", {
    mount(el, opts, kit) {
      const C = window.LabCore;
      let o = { check: null, flyIn: true, highlightDomain: 0, mode: "full", labels: true, ...opts };
      const map = o.map || window.INCIDENT_MAP;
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

      const box = kit.canvas();
      const ctx = box.ctx;
      el.tabIndex = 0;
      el.style.cursor = "grab";
      const tip = document.createElement("div");
      tip.className = "fx-tip";
      el.appendChild(tip);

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
        if (key !== nebulaKey) { nebulaKey = key; nebula = buildNebula(); }
      }
      let nebulaKey = "";

      /** Per-domain density field: binned counts, triple box blur (≈ Gaussian), soft tone curve; one canvas per domain. */
      function buildNebula() {
        const S = 512;
        const R = 11;
        const grids = [];
        let max = 0;
        const tmp = new Float32Array(S * S);
        const blur = (a) => {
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
        };
        for (let d = 1; d <= 7; d++) {
          const a = new Float32Array(S * S);
          for (let i = 0; i < N; i++) {
            if (rows[i][3] !== d) continue;
            a[Math.min(S - 1, (rows[i][2] * S) | 0) * S + Math.min(S - 1, (rows[i][1] * S) | 0)] += 1;
          }
          blur(a);
          for (let j = 0; j < a.length; j++) if (a[j] > max) max = a[j];
          grids.push(a);
        }
        return grids.map((a, k) => {
          const [r, g, b] = kit.rgb01(`--c-stage-series-${k + 1}`);
          const c = document.createElement("canvas");
          c.width = c.height = S;
          const cx = c.getContext("2d");
          const img = cx.createImageData(S, S);
          for (let j = 0; j < a.length; j++) {
            const v = Math.pow(a[j] / max, 0.6) * 0.22;
            img.data[j * 4] = r * 255;
            img.data[j * 4 + 1] = g * 255;
            img.data[j * 4 + 2] = b * 255;
            img.data[j * 4 + 3] = v * 255;
          }
          cx.putImageData(img, 0, 0);
          return c;
        });
      }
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
      function setDomain(i) {
        o.highlightDomain = i || 0;
        for (let d = 0; d < 8; d++) dimT[d] = !o.highlightDomain || d === o.highlightDomain ? 1 : 0.15;
        if (kit.reduced()) dimA.set(dimT);
        loop.redraw();
      }

      // ---- check state ----
      let chk = null; // {k, x, y, from:{x,y}|null, t0, neigh:[idx], crit:domain|0}
      let clock = 0;
      const stream = Array.from({ length: 46 }, () => ({ y: rnd(), d: rnd() * 0.5, c: rnd() * 2 - 1, s: 0.6 + rnd() * 1.4 }));
      let focusN = -1;

      function setCheck(k, glide) {
        if (k == null || !map.checks[k]) {
          chk = null;
          focusN = -1;
          if (!userCam) Object.assign(camT, { x: 0.5, y: 0.5, z: 1 });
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
        focusN = -1;
        userCam = false;
        if (o.mode === "focus" || o.flyIn) {
          // zoom toward ~2.2x but never so far that a match (plus its label room) leaves the stage
          let z = FOCUS_ZOOM;
          for (const i of chk.neigh) {
            const dx = Math.abs(rows[i][1] - c.x), dy = Math.abs(rows[i][2] - c.y);
            if (dx) z = Math.min(z, (aw() / 2 - 180) / (dx * base()));
            if (dy) z = Math.min(z, (ah() / 2 - 40) / (dy * base()));
          }
          Object.assign(camT, { x: c.x, y: c.y, z: Math.max(1, z) });
        }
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
        const tries = [[10, -9], [10, -30], [10, 12], [-w - 10, -9], [-w - 10, -30], [-w - 10, 12]];
        let r = null;
        for (const [dx, dy] of tries) {
          const c = { x: x + dx, y: y + dy, w, h };
          const p = P();
          if (c.x < p.left + 4 || c.x + w > box.width - p.right - 4 || c.y < p.top + 4 || c.y + h > box.height - p.bottom - 4) continue;
          if (!placed.some((p) => c.x < p.x + p.w && c.x + c.w > p.x && c.y < p.y + p.h && c.y + c.h > p.y)) { r = c; break; }
        }
        if (!r) return;
        placed.push(r);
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

      function draw(t, dt) {
        clock = t;
        const red = kit.reduced();
        const k = red ? 1 : 1 - Math.pow(0.002, dt);
        for (let d = 0; d < 8; d++) dimA[d] += (dimT[d] - dimA[d]) * (red ? 1 : 1 - Math.pow(0.02, dt));
        // camera starts easing once the point has arrived
        if (!chk || age() >= tArrive() * 0.75 || chk.from) {
          if (chk && chk.from && !userCam) { camT.x = curX(); camT.y = curY(); clampCam(camT); }
          cam.x += (camT.x - cam.x) * k;
          cam.y += (camT.y - cam.y) * k;
          cam.z += (camT.z - cam.z) * k;
        }
        const W = box.width, H = box.height, B = base() * cam.z;
        ctx.globalCompositeOperation = "source-over";
        ctx.clearRect(0, 0, W, H);
        ctx.globalCompositeOperation = "lighter";

        // nebula
        const ox = sx(0), oy = sy(0);
        for (let d = 1; d <= 7; d++) {
          ctx.imageSmoothingEnabled = true;
          ctx.imageSmoothingQuality = "high";
          ctx.globalAlpha = 0.9 * dimA[d];
          ctx.drawImage(nebula[d - 1], ox, oy, B, B);
        }

        // stars: fade the field a bit while the check is in focus so links read
        const ctxFade = chk ? 1 - 0.35 * ease((age() - tLinks()) / 1.2) : 1;
        const zs = Math.sqrt(cam.z);
        for (let i = 0; i < N; i++) {
          const x = ox + rows[i][1] * B, y = oy + rows[i][2] * B;
          if (x < -20 || y < -20 || x > W + 20 || y > H + 20) continue;
          const d = rows[i][3];
          const tw = red ? 0.85 : 0.72 + 0.28 * Math.sin(t * speed[i] + phase[i]);
          const rec = recency[i];
          ctx.globalAlpha = (d ? 0.55 + 0.45 * rec : 0.38) * tw * dimA[d] * ctxFade;
          const s = (d ? 7 + 5 * rec : 6) * zs;
          ctx.drawImage(pal.sprites[d], x - s / 2, y - s / 2, s, s);
        }

        if (chk) drawCheck(t, red);
        ctx.globalAlpha = 1;
        ctx.globalCompositeOperation = "source-over";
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
        const placed = [];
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
            if (q <= 0 || (chk.from && a < 1.2)) continue;
            ctx.globalAlpha = Math.min(1, q);
            const title = rows[i][5].length > 26 ? rows[i][5].slice(0, 25).trim() + "…" : rows[i][5];
            const isCrit = chk.crit && rows[i][3] === chk.crit;
            drawLabel(sx(rows[i][1]), sy(rows[i][2]), `#${rows[i][0]} ${title}`, isCrit ? pal.crit : pal.series[rows[i][3]], placed);
          }
          ctx.globalAlpha = 1;
        }
      }

      const loop = kit.loop(draw);
      const pauseBtn = kit.pauseButton(loop);
      setDomain(o.highlightDomain);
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
        tip.innerHTML = `<strong>#${r[0]}</strong> ${C.esc(r[5])}<br><span style="opacity:.75">${r[4] || ""} · ${C.esc(dom)}</span>`;
        tip.setAttribute("data-show", "");
        const tw = tip.offsetWidth, th = tip.offsetHeight;
        tip.style.left = `${clamp(mx + 14, 4, box.width - tw - 4)}px`;
        tip.style.top = `${clamp(my + 14 + th > box.height ? my - th - 10 : my + 14, 4, box.height - th - 4)}px`;
      }
      const local = (e) => { const r = el.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
      let drag = null;
      const onDown = (e) => {
        if (e.button !== 0 || e.target.closest(".fx-pause")) return;
        const [mx, my] = local(e);
        drag = { mx, my, x: cam.x, y: cam.y, moved: false };
        el.setPointerCapture(e.pointerId);
      };
      const onMove = (e) => {
        const [mx, my] = local(e);
        if (drag) {
          if (Math.abs(mx - drag.mx) + Math.abs(my - drag.my) > 3) drag.moved = true;
          if (drag.moved) {
            el.style.cursor = "grabbing";
            userCam = true;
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
        el.style.cursor = i >= 0 ? "pointer" : "grab";
        showTip(i, mx, my);
      };
      const onUp = (e) => {
        if (drag && !drag.moved) {
          const [mx, my] = local(e);
          const i = nearest(mx, my);
          if (i >= 0) o.onPick?.(rows[i][0]);
        }
        drag = null;
        el.style.cursor = "grab";
      };
      const onLeave = () => { showTip(-1); if (hover >= 0) { hover = -1; o.onHover?.(null); } };
      const onWheel = (e) => {
        e.preventDefault();
        userCam = true;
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
        userCam = true;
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
          readPalette();
          if ("highlightDomain" in next) setDomain(o.highlightDomain);
          if ("check" in next && next.check !== prev) setCheck(o.check, prev != null);
          else if (("fit" in next || "padding" in next || "mode" in next) && chk && !userCam) {
            const keep = chk; // re-aim the camera without replaying the fly-in
            setCheck(o.check, false);
            Object.assign(chk, { t0: keep.t0, fly: keep.fly, from: keep.from });
          } else clampCam(camT);
          loop.redraw();
        },
        setDomain,
        focusIncident: (id) => focusIncident(id, false),
        pause: () => loop.pause(),
        resume: () => loop.resume(),
        destroy() {
          loop.stop();
          ro.disconnect();
          for (const [n, f] of L) el.removeEventListener(n, f);
          el.removeEventListener("wheel", onWheel);
          box.canvas.remove();
          tip.remove();
          pauseBtn.remove();
          el.removeAttribute("aria-label");
          el.removeAttribute("role");
          el.removeAttribute("tabindex");
          el.style.cursor = "";
        },
      };
    },
  });
})();
