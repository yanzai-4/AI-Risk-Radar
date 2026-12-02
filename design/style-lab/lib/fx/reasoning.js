// Reasoning: a step console that replays the real backend pipeline of a check (tokens, embedding, vector search,
// scoring, LLM summary) with a live visual per step. Also exports LabFx.typewriter and LabFx.scramble.
(function () {
  "use strict";
  Object.assign(window.STRINGS["en-US"], {
    "fx.reasoning.title": "Checking your system",
    "fx.reasoning.done": "Check finished",
    "fx.reasoning.s1": "Reading your description",
    "fx.reasoning.s2": "Turning words into numbers",
    "fx.reasoning.s3": "Searching 1,832 incidents",
    "fx.reasoning.s4": "Scoring 7 risk types",
    "fx.reasoning.s5": "Writing the summary",
    "fx.reasoning.tokens": "{count} tokens",
    "fx.reasoning.vector": "384 numbers per text",
    "fx.reasoning.vectorDone": "384 numbers",
    "fx.reasoning.scanned": "of {total} incidents compared",
    "fx.reasoning.matches": "{count} close matches",
    "fx.reasoning.match": "{pct}% match",
    "fx.reasoning.top": "Top: {name}, {score}",
    "fx.reasoning.seconds": "{s} s",
    "fx.reasoning.aria": "AI check steps: read {tokens} tokens, made 384 numbers, searched 1,832 incidents and found {matches} close matches, scored 7 risk types (top: {top}), wrote the summary: {headline}",
  });

  const CSS = `
.fxr{position:absolute;inset:0;z-index:1;display:flex;flex-direction:column;gap:14px;padding:22px 26px;font-family:var(--f-ui);color:var(--c-stage-text);overflow:hidden}
.fxr-h{display:flex;justify-content:space-between;align-items:baseline;gap:12px;font-size:15px;font-weight:600}
.fxr-h .tm,.fxr .mono{font-family:var(--f-mono);font-variant-numeric:tabular-nums}
.fxr-h .tm{font-size:12px;font-weight:400;color:var(--c-stage-muted)}
.fxr ol{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px;min-height:0;flex:1}
.fxr li{border:1px solid var(--c-stage-line);border-radius:8px;background:color-mix(in oklab,var(--c-stage-2) 70%,transparent);transition:border-color .3s}
.fxr li.on{border-color:color-mix(in oklab,var(--c-glow) 45%,transparent);display:flex;flex-direction:column}
.fxr li.wait{opacity:.45}
.fxr .row{display:flex;align-items:center;gap:10px;padding:8px 12px;font-size:13px;min-width:0}
.fxr .row .lbl{flex:none}
.fxr .row .meta{margin-left:auto;color:var(--c-stage-muted);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.fxr .ico{flex:none;width:16px;height:16px;display:grid;place-items:center;color:var(--c-stage-muted)}
.fxr .ico svg{width:14px;height:14px}
.fxr li.ok .ico{color:var(--c-glow)}
.fxr li.on .ico i{width:8px;height:8px;border-radius:50%;background:var(--c-glow);box-shadow:0 0 10px var(--c-glow)}
.fxr .body{padding:4px 14px 14px 38px;display:flex;flex-direction:column;gap:10px;overflow:hidden}
.fxr .txt{font-size:15px;line-height:1.5;max-width:70ch}
.fxr .chips{display:flex;flex-wrap:wrap;gap:5px}
.fxr .chip{font-family:var(--f-mono);font-size:12px;padding:2px 6px;border-radius:4px;border:1px solid color-mix(in oklab,var(--c-glow) 40%,transparent);background:color-mix(in oklab,var(--c-glow) 10%,transparent);animation:fxr-in .25s ease-out both}
.fxr .chip:nth-child(3n+2){border-color:color-mix(in oklab,var(--c-stage-series-2) 45%,transparent);background:color-mix(in oklab,var(--c-stage-series-2) 10%,transparent)}
.fxr .cap{font-size:12px;color:var(--c-stage-muted)}
.fxr canvas{width:100%;height:150px;display:block}
.fxr .big{font-family:var(--f-mono);font-size:34px;font-weight:500;line-height:1}
.fxr .flick{font-size:12px;color:var(--c-stage-muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;height:16px}
.fxr .mt{min-height:118px;align-content:start;display:grid;grid-template-columns:52px 1fr auto;gap:2px 12px;font-size:13px;align-items:center}
.fxr .mt > *{animation:fxr-in .3s ease-out both;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fxr .mt .id{font-family:var(--f-mono);color:var(--c-stage-muted);font-size:12px}
.fxr .mt .pc{font-family:var(--f-mono);color:var(--c-glow)}
.fxr .bars{display:grid;grid-template-columns:minmax(120px,180px) 1fr 34px;gap:7px 12px;align-items:center;font-size:13px}
.fxr .track{height:8px;border-radius:4px;background:var(--c-stage-line);overflow:hidden}
.fxr .fill{height:100%;border-radius:4px;transform-origin:left;transform:scaleX(0)}
.fxr .caret{display:inline-block;width:.55em;height:1.05em;vertical-align:-.15em;margin-left:2px;background:var(--c-glow)}
@keyframes fxr-in{from{opacity:0;transform:translateY(4px)}}
`;
  const CHECK = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m3 8.5 3.2 3L13 4.5"/></svg>';
  const DOT = '<svg viewBox="0 0 16 16"><circle cx="8" cy="8" r="3.5" fill="none" stroke="currentColor" stroke-width="1.3"/></svg>';
  const WEIGHTS = [0.14, 0.15, 0.27, 0.17, 0.27];
  const ease = (x) => 1 - Math.pow(1 - Math.min(1, Math.max(0, x)), 3);
  const clamp01 = (x) => Math.min(1, Math.max(0, x));
  const tokenize = (s) => String(s || "").match(/[\p{L}\p{N}'’-]+|[^\s\p{L}\p{N}]/gu) || [];

  /** Type `text` into `el` token by token with a caret; returns {cancel, done}. */
  function typewriter(el, text, { cps = 45 } = {}) {
    const toks = String(text).match(/\S+\s*/g) || [];
    el.textContent = "";
    if (window.LabFx.reduced(el)) { el.textContent = text; return { cancel() {}, done: Promise.resolve() }; }
    const span = document.createElement("span");
    const caret = document.createElement("span");
    caret.className = "caret";
    caret.style.cssText = "display:inline-block;width:.55em;height:1.05em;vertical-align:-.15em;margin-left:2px;background:currentColor";
    el.append(span, caret);
    let raf = 0, k = 0, acc = 0, last = 0, resolve;
    const done = new Promise((r) => (resolve = r));
    const frame = (now) => {
      acc += Math.min(64, now - (last || now)) / 1000;
      last = now;
      while (k < toks.length && acc >= toks[k].length / cps) { acc -= toks[k].length / cps; span.textContent += toks[k++]; }
      if (k >= toks.length) { caret.remove(); resolve(); return; }
      raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
    return { cancel() { cancelAnimationFrame(raf); el.textContent = text; resolve(); }, done };
  }

  /** Count `el` up to `toNumber` with scrambling low digits; returns {cancel, done}. */
  function scramble(el, toNumber, { ms = 900, format = (n) => window.LabCore.num(n) } = {}) {
    if (window.LabFx.reduced(el)) { el.textContent = format(toNumber); return { cancel() {}, done: Promise.resolve() }; }
    let raf = 0, t0 = 0, resolve;
    const done = new Promise((r) => (resolve = r));
    const frame = (now) => {
      t0 = t0 || now;
      const p = clamp01((now - t0) / ms);
      const v = Math.round(toNumber * ease(p));
      const jitter = p < 1 ? Math.floor(Math.random() * Math.max(1, Math.abs(toNumber) * 0.08 * (1 - p))) : 0;
      el.textContent = format(Math.min(toNumber, v + jitter));
      if (p >= 1) { el.textContent = format(toNumber); resolve(); return; }
      raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
    return { cancel() { cancelAnimationFrame(raf); el.textContent = format(toNumber); resolve(); }, done };
  }
  window.LabFx.typewriter = typewriter;
  window.LabFx.scramble = scramble;

  window.LabFx.register("reasoning", {
    mount(el, opts, kit) {
      const C = window.LabCore;
      const reduced = kit.reduced();
      const style = document.createElement("style");
      style.textContent = CSS;
      const root = document.createElement("div");
      root.className = "fxr";
      root.setAttribute("aria-live", "polite");
      el.append(style, root);
      el.tabIndex = 0;

      let colors, data, steps, clock, doneFired, list, head, timer;

      function readColors() {
        colors = { glow: kit.rgb01("--c-glow"), teal: kit.rgb01("--c-stage-series-2"), crit: kit.color("--c-stage-critical"), line: kit.color("--c-stage-line") };
        for (let i = 1; i <= 7; i++) colors[i] = kit.color(`--c-stage-series-${i}`);
      }

      function prepare() {
        const a = opts.assessment;
        const description = opts.description ?? a.request?.description ?? "";
        const risks = C.rankedRisks(a);
        const sim = C.similar(a);
        const titles = (window.INCIDENT_MAP?.rows || []).map((r) => r[5]).filter(Boolean);
        const rnd = kit.rng(384);
        const vec = Array.from({ length: 384 }, () => (rnd() + rnd() + rnd() - 1.5) / 1.5);
        data = { description, tokens: tokenize(description), risks, sim, titles: titles.length ? titles : sim.map((s) => s.title), headline: a.summary?.headline || "", vec };
        const top = risks[0];
        el.setAttribute("aria-label", C.t("fx.reasoning.aria", { tokens: data.tokens.length, matches: sim.length, top: top ? `${C.t(`domain.${top.i}.short`)} ${C.pct(top.score)}` : "", headline: data.headline }));
      }

      function build() {
        root.textContent = "";
        head = document.createElement("div");
        head.className = "fxr-h";
        head.innerHTML = `<span class="tt"></span><span class="tm"></span>`;
        timer = head.querySelector(".tm");
        list = document.createElement("ol");
        root.append(head, list);
        const total = opts.duration ?? 6000;
        let at = 0;
        steps = WEIGHTS.map((w, k) => {
          const li = document.createElement("li");
          li.className = "wait";
          li.innerHTML = `<div class="row"><span class="ico">${DOT}</span><span class="lbl">${C.esc(C.t(`fx.reasoning.s${k + 1}`))}</span><span class="meta"></span></div>`;
          list.appendChild(li);
          const s = { li, start: at / 1000, dur: (w * total) / 1000, state: "wait", k };
          at += w * total;
          return s;
        });
        head.querySelector(".tt").textContent = C.t("fx.reasoning.title");
        clock = 0;
        doneFired = false;
      }

      // ---- step visuals: open(body) builds DOM, frame(p, t) updates, result() gives the collapsed meta text
      const V = [
        {
          open(b, s) {
            b.innerHTML = `<div class="txt"></div><div class="chips"></div><div class="cap mono"></div>`;
            s.txt = b.children[0]; s.chips = b.children[1]; s.cap = b.children[2]; s.shown = 0;
          },
          frame(p, s) {
            const d = data.description;
            if (p < 0.4) { s.txt.textContent = d.slice(0, Math.ceil((p / 0.4) * d.length)); return; }
            s.txt.textContent = d;
            const n = Math.min(data.tokens.length, Math.ceil(((p - 0.4) / 0.5) * data.tokens.length));
            while (s.shown < n) {
              const c = document.createElement("span");
              c.className = "chip";
              c.textContent = data.tokens[s.shown++];
              s.chips.appendChild(c);
            }
            s.cap.textContent = C.t("fx.reasoning.tokens", { count: s.shown });
          },
          result: () => C.t("fx.reasoning.tokens", { count: data.tokens.length }),
        },
        {
          open(b, s) {
            b.innerHTML = `<canvas></canvas><div class="cap"></div>`;
            s.cv = b.children[0]; s.cap = b.children[1];
            s.cap.textContent = C.t("fx.reasoning.vector");
          },
          frame(p, s, t) {
            const cv = s.cv, dpr = Math.min(window.devicePixelRatio || 1, 2);
            const w = cv.clientWidth, h = cv.clientHeight;
            if (!w || !h) return;
            if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
            const ctx = cv.getContext("2d");
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
            ctx.clearRect(0, 0, w, h);
            const cols = 48, rows = 8, gap = 2;
            const cw = (w - gap * (cols - 1)) / cols, ch = Math.min(18, (h - gap * (rows - 1)) / rows);
            const filled = Math.floor(ease(p / 0.9) * 384);
            const g = colors.glow, te = colors.teal;
            for (let k = 0; k < 384; k++) {
              const c = Math.floor(k / rows), r = k % rows;
              const x = c * (cw + gap), y = r * (ch + gap);
              if (k >= filled) {
                ctx.fillStyle = colors.line;
              } else {
                const v = data.vec[k];
                const col = v >= 0 ? g : te;
                const age = Math.min(1, (filled - k) / 24);
                const shimmer = p < 1 && !reduced ? 0.18 * Math.sin(t * 7 + k * 1.7) * (1 - p * 0.6) : 0;
                const a = clamp01((0.18 + 0.82 * Math.min(1, Math.abs(v))) * (0.4 + 0.6 * age) + shimmer);
                ctx.fillStyle = `rgba(${(col[0] * 255) | 0},${(col[1] * 255) | 0},${(col[2] * 255) | 0},${a.toFixed(3)})`;
              }
              ctx.fillRect(x, y, cw, ch);
            }
          },
          result: () => C.t("fx.reasoning.vectorDone"),
        },
        {
          open(b, s) {
            b.innerHTML = `<div style="display:flex;align-items:baseline;gap:10px"><span class="big"></span><span class="cap"></span></div><div class="flick"></div><div class="mt"></div>`;
            s.big = b.querySelector(".big"); s.flick = b.querySelector(".flick"); s.mt = b.querySelector(".mt");
            s.cap = b.querySelector(".cap");
            s.cap.textContent = C.t("fx.reasoning.scanned", { total: C.num(1832) });
            s.locked = 0; s.rows = [];
          },
          frame(p, s, t) {
            const scan = ease(p / 0.7);
            s.big.textContent = C.num(Math.round(scan * 1832));
            const ts = data.titles;
            s.flick.textContent = p < 0.72 && ts.length ? ts[Math.floor(t * 14 * 7.3) % ts.length] : "";
            const show = data.sim.slice(0, 5);
            const n = Math.min(show.length, Math.floor(clamp01((p - 0.45) / 0.5) * show.length + (p >= 0.95 ? show.length : 0)));
            while (s.locked < n) {
              const m = show[s.locked++];
              const cells = [`#${m.incident_id}`, m.title, ""].map((txt, j) => {
                const d = document.createElement("span");
                d.className = ["id", "", "pc"][j];
                d.textContent = txt;
                s.mt.appendChild(d);
                return d;
              });
              s.rows.push({ el: cells[2], to: C.pct(m.score), at: p });
            }
            for (const r of s.rows) {
              const q = clamp01((p - r.at) / 0.12);
              const v = q >= 1 ? r.to : Math.round(r.to * ease(q) + (1 - q) * Math.floor(((t * 97) % 1) * 20));
              r.el.textContent = C.t("fx.reasoning.match", { pct: Math.min(99, v) });
            }
          },
          result: () => C.t("fx.reasoning.matches", { count: data.sim.length }),
        },
        {
          open(b, s) {
            const g = document.createElement("div");
            g.className = "bars";
            const max = Math.max(...data.risks.map((r) => r.score)) * 1.15 || 1;
            s.items = data.risks.map((r) => {
              const lab = document.createElement("span");
              lab.textContent = C.t(`domain.${r.i}.short`);
              const tr = document.createElement("span");
              tr.className = "track";
              const f = document.createElement("span");
              f.className = "fill";
              f.style.display = "block";
              f.style.background = C.level(r.score) === "high" ? colors.crit : colors[r.i];
              tr.appendChild(f);
              const n = document.createElement("span");
              n.className = "mono";
              n.style.textAlign = "right";
              g.append(lab, tr, n);
              return { f, n, v: r.score / max, s: r.score };
            });
            b.appendChild(g);
          },
          frame(p, s) {
            s.items.forEach((it, k) => {
              const q = ease((p - k * 0.06) / 0.6);
              it.f.style.transform = `scaleX(${(it.v * q).toFixed(4)})`;
              it.n.textContent = C.pct(it.s * q);
            });
          },
          result: () => {
            const r = data.risks[0];
            return r ? C.t("fx.reasoning.top", { name: C.t(`domain.${r.i}.short`), score: C.pct(r.score) }) : "";
          },
        },
        {
          open(b, s) {
            b.innerHTML = `<div class="txt"><span></span><span class="caret"></span></div>`;
            s.out = b.querySelector("span"); s.caret = b.querySelector(".caret");
            s.toks = data.headline.match(/\S+\s*/g) || [];
          },
          frame(p, s, t) {
            const n = Math.ceil(clamp01((p - 0.08) / 0.85) * s.toks.length);
            s.out.textContent = s.toks.slice(0, n).join("");
            s.caret.style.opacity = n < s.toks.length || Math.floor(t * 2.5) % 2 ? 1 : 0;
          },
          result: () => data.headline,
        },
      ];

      function setState(s, state) {
        s.state = state;
        s.li.className = state === "on" ? "on" : state === "ok" ? "ok" : "wait";
        const ico = s.li.querySelector(".ico");
        if (state === "on") {
          ico.innerHTML = "<i></i>";
          const b = document.createElement("div");
          b.className = "body";
          s.li.appendChild(b);
          s.body = b;
          V[s.k].open(b, s);
        } else if (state === "ok") {
          ico.innerHTML = CHECK;
          s.body?.remove();
          s.body = null;
          s.li.querySelector(".meta").textContent = `${V[s.k].result()}  ·  ${C.t("fx.reasoning.seconds", { s: (s.start + s.dur).toFixed(1) })}`;
        }
      }

      function frame(t, dt) {
        if (doneFired) return;
        clock += reduced ? 1e9 : dt;
        for (const s of steps) {
          if (clock >= s.start && s.state === "wait") setState(s, "on");
          if (s.state === "on") {
            const p = clamp01((clock - s.start) / s.dur);
            V[s.k].frame(p, s, clock);
            if (p >= 1) setState(s, "ok");
          }
        }
        const end = steps[steps.length - 1];
        timer.textContent = C.t("fx.reasoning.seconds", { s: Math.min(clock, end.start + end.dur).toFixed(1) });
        if (end.state === "ok") {
          doneFired = true;
          head.querySelector(".tt").textContent = C.t("fx.reasoning.done");
          const cb = opts.onDone;
          if (cb) queueMicrotask(() => cb());
        }
      }

      readColors();
      prepare();
      build();
      const loop = kit.loop((t, dt) => frame(t, dt));
      const pauseBtn = kit.pauseButton(loop);

      return {
        update(next = {}) {
          Object.assign(opts, next);
          readColors();
          prepare();
          build();
          if (reduced || loop.paused) loop.redraw();
        },
        pause() { loop.pause(); },
        resume() { loop.resume(); },
        destroy() {
          loop.stop();
          [style, root, pauseBtn].forEach((n) => n.remove());
          el.removeAttribute("aria-label");
          el.removeAttribute("tabindex");
        },
      };
    },
  });
})();
