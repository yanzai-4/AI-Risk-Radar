// Shared runtime for the animated visualisations (galaxy, radar, flow, reasoning, stream, graph, field, ticker).
// Each effect registers once and is mounted on an element; the lab destroys every instance before re-rendering.
(function () {
  "use strict";
  const registry = {};
  const live = new Set();
  const probe = document.createElement("canvas").getContext("2d", { willReadFrequently: true });

  /** Register an effect: def.mount(el, opts, kit) returns an instance with optional update/pause/resume/destroy. */
  function register(name, def) {
    registry[name] = def;
  }

  /** Mount a registered effect on `el`; returns the instance (also tracked for disposal). */
  function mount(name, el, opts = {}) {
    if (!el || !registry[name]) return null;
    const inst = registry[name].mount(el, opts, kit(el)) || {};
    inst.__name = name;
    live.add(inst);
    return inst;
  }

  /** Destroy every live effect instance (called by the lab before each render). */
  function disposeAll() {
    for (const inst of live) inst.destroy?.();
    live.clear();
  }

  /** True when motion should rest (OS setting or the lab's reduced-motion switch). */
  function reduced(el) {
    return matchMedia("(prefers-reduced-motion: reduce)").matches || el?.closest?.('[data-motion="reduced"]') != null;
  }

  /** Resolve a CSS custom property (even color-mix) to an rgba() string usable by canvas and WebGL. */
  function color(el, name, alpha = 1) {
    const raw = getComputedStyle(el).getPropertyValue(name).trim();
    if (!raw) return `rgba(0,0,0,${alpha})`;
    const span = document.createElement("span");
    span.style.color = raw;
    el.appendChild(span);
    const resolved = getComputedStyle(span).color;
    span.remove();
    probe.clearRect(0, 0, 1, 1);
    probe.fillStyle = resolved;
    probe.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = probe.getImageData(0, 0, 1, 1).data;
    return `rgba(${r},${g},${b},${((a / 255) * alpha).toFixed(3)})`;
  }

  /** Same as color() but returns [r, g, b] in 0..1 for shaders. */
  function rgb01(el, name) {
    const m = /rgba\((\d+),(\d+),(\d+)/.exec(color(el, name));
    return m ? [m[1] / 255, m[2] / 255, m[3] / 255] : [0, 0, 0];
  }

  /** Read the font family the element renders with (for canvas text). */
  function font(el, size = 12, weight = 500) {
    return `${weight} ${size}px ${getComputedStyle(el).fontFamily}`;
  }

  /** Create a HiDPI canvas filling `el`; returns {canvas, ctx, width, height, resize()}. */
  function canvas(el, { webgl = false } = {}) {
    const c = document.createElement("canvas");
    c.className = "fx-canvas";
    el.appendChild(c);
    const ctx = webgl ? c.getContext("webgl", { premultipliedAlpha: false, antialias: true }) : c.getContext("2d");
    const box = { canvas: c, ctx, width: 0, height: 0, dpr: 1 };
    box.resize = () => {
      const r = el.getBoundingClientRect();
      box.dpr = Math.min(window.devicePixelRatio || 1, 2);
      box.width = Math.max(1, r.width);
      box.height = Math.max(1, r.height);
      c.width = Math.round(box.width * box.dpr);
      c.height = Math.round(box.height * box.dpr);
      c.style.width = `${box.width}px`;
      c.style.height = `${box.height}px`;
      if (!webgl) ctx.setTransform(box.dpr, 0, 0, box.dpr, 0, 0);
    };
    box.resize();
    return box;
  }

  /**
   * Animation loop for `el`: calls draw(t, dt) every frame while the element is on screen, the tab is visible,
   * the user has not paused it and motion is allowed. Under reduced motion it draws one still frame.
   */
  function loop(el, draw) {
    let raf = 0;
    let last = 0;
    let onScreen = true;
    let paused = false;
    const t0 = performance.now();
    const frame = (now) => {
      raf = 0;
      const dt = Math.min(64, now - (last || now));
      last = now;
      draw((now - t0) / 1000, dt / 1000);
      schedule();
    };
    const schedule = () => {
      if (!raf && onScreen && !paused && !document.hidden && !reduced(el)) raf = requestAnimationFrame(frame);
    };
    const io = new IntersectionObserver(([e]) => {
      onScreen = e.isIntersecting;
      schedule();
    });
    io.observe(el);
    const vis = () => schedule();
    document.addEventListener("visibilitychange", vis);
    draw(0, 0);
    schedule();
    return {
      pause() { paused = true; if (raf) cancelAnimationFrame(raf); raf = 0; },
      resume() { paused = false; last = 0; schedule(); },
      get paused() { return paused; },
      redraw() { draw((performance.now() - t0) / 1000, 0); },
      stop() { if (raf) cancelAnimationFrame(raf); io.disconnect(); document.removeEventListener("visibilitychange", vis); },
    };
  }

  /** Add the standard pause/play button to a continuously animated stage (bottom-right corner). */
  function pauseButton(el, target) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "fx-pause";
    const set = () => {
      const p = target.paused;
      b.setAttribute("aria-label", p ? "Play animation" : "Pause animation");
      b.dataset.tip = p ? "Play animation" : "Pause animation";
      b.innerHTML = `<i data-lucide="${p ? "play" : "pause"}" class="ic" aria-hidden="true"></i>`;
      window.lucide?.createIcons({ icons: window.lucide.icons, root: b });
    };
    b.addEventListener("click", () => {
      target.paused ? target.resume() : target.pause();
      set();
      // Lets layered effects follow this control: el.addEventListener("fx-pause", (e) => e.detail.paused ...).
      el.dispatchEvent(new CustomEvent("fx-pause", { detail: { paused: target.paused } }));
    });
    set();
    if (reduced(el)) b.hidden = true;
    el.appendChild(b);
    return b;
  }

  /** Seeded pseudo-random generator so every load draws the same picture. */
  function rng(seed = 1) {
    let s = seed >>> 0 || 1;
    return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
  }

  /** Toolkit handed to every effect's mount(). */
  function kit(el) {
    return { color: (n, a) => color(el, n, a), rgb01: (n) => rgb01(el, n), font: (s, w) => font(el, s, w), canvas: (o) => canvas(el, o), loop: (d) => loop(el, d), pauseButton: (t) => pauseButton(el, t), reduced: () => reduced(el), rng };
  }

  window.LabFx = { register, mount, disposeAll, reduced, color, rgb01, font, canvas, loop, pauseButton, rng, get names() { return Object.keys(registry); } };
})();
