// Effect "backdrop": the app-wide light-page background. Sparse faint dot/dash streams drift along gentle curves at
// different speeds; now and then a brighter packet travels one line. ~20 fps, pauses when the tab is hidden or a dark
// stage/drawer covers most of the viewport; reduced motion draws one still frame. Colors: --c-bg-flow* tokens.
import type { FxDef, FxKit } from "./core";

interface Stream { y: number; amp: number; k: number; phase: number; speed: number; gap: number; dash: boolean; tone: 0 | 1 }
interface Packet { s: number; line: number; speed: number }

/** Frame budget (ms): slow drift reads smooth at ~20 fps and keeps the layer under ~2% CPU. */
const FRAME_MS = 50;

/** Mount the backdrop on `el` (a fixed, full-viewport host). */
function mount(_el: HTMLElement, _opts: Record<string, unknown>, kit: FxKit) {
  const box = kit.canvas();
  const ctx = box.ctx as CanvasRenderingContext2D | null;
  if (!ctx) return;
  const rand = kit.rng(7);
  let ink: [string, string, string] = ["", "", ""];
  const readColors = () => (ink = [kit.color("--c-bg-flow"), kit.color("--c-bg-flow-2"), kit.color("--c-bg-packet")]);
  readColors();
  let streams: Stream[] = [];
  const packets: Packet[] = [];
  /** Lay out streams for the current size (one per ~55 px of height). */
  const layout = () => {
    const n = Math.max(8, Math.round(box.height / 55));
    streams = Array.from({ length: n }, (_, j) => ({
      y: ((j + 0.5 + (rand() - 0.5) * 0.6) / n) * box.height,
      amp: 18 + rand() * 46,
      k: (0.6 + rand() * 1.4) / Math.max(600, box.width),
      phase: rand() * Math.PI * 2,
      speed: 8 + rand() * 22,
      gap: 9 + rand() * 12,
      dash: rand() < 0.4,
      tone: rand() < 0.65 ? 0 : 1,
    }));
  };
  layout();
  /** Y of stream `s` at x, with a slow drift over time. */
  const yAt = (s: Stream, x: number, t: number) => s.y + s.amp * Math.sin(x * s.k * Math.PI * 2 + s.phase + t * 0.05);
  let last = -Infinity;
  /** Draw one frame at time t (seconds). */
  const draw = (t: number) => {
    ctx.clearRect(0, 0, box.width, box.height);
    for (const s of streams) {
      ctx.fillStyle = ink[s.tone];
      ctx.strokeStyle = ink[s.tone];
      ctx.lineWidth = 1;
      const off = (t * s.speed) % s.gap;
      ctx.beginPath();
      for (let x = -s.gap + off; x < box.width + s.gap; x += s.gap) {
        const y = yAt(s, x, t);
        if (s.dash) {
          ctx.moveTo(x, y);
          ctx.lineTo(x + 5, yAt(s, x + 5, t));
        } else ctx.rect(x - 0.75, y - 0.75, 1.5, 1.5);
      }
      if (s.dash) ctx.stroke();
      else ctx.fill();
    }
    for (const p of packets) {
      const s = streams[p.line];
      if (!s) continue;
      for (let k = 0; k < 6; k++) {
        const x = p.s - k * 6;
        ctx.globalAlpha = 1 - k / 6;
        ctx.fillStyle = ink[2];
        ctx.beginPath();
        ctx.arc(x, yAt(s, x, t), k ? 1.2 : 2, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    }
  };
  const motion = kit.loop((t, dt) => {
    for (const p of packets) p.s += p.speed * dt;
    for (let j = packets.length - 1; j >= 0; j--) if (packets[j].s > box.width + 60) packets.splice(j, 1);
    if (packets.length < 3 && rand() < dt * 0.4) packets.push({ s: -40, line: Math.floor(rand() * streams.length), speed: 90 + rand() * 80 });
    const now = t * 1000;
    if (dt && now - last < FRAME_MS) return;
    last = now;
    draw(t);
  });
  // Covered by a dark stage or an open drawer: nothing shows through, so stop drawing.
  let raf = 0;
  /** Pause while stages/drawers cover most of the viewport. */
  const check = () => {
    raf = 0;
    const vh = window.innerHeight;
    if (document.querySelector(".rr-drawer[data-state='open'], [role='dialog'][data-state='open']")) return motion.pause();
    let covered = 0;
    for (const s of document.querySelectorAll<HTMLElement>(".fx-stage")) {
      const r = s.getBoundingClientRect();
      if (r.width < window.innerWidth * 0.6) continue;
      covered += Math.max(0, Math.min(vh, r.bottom) - Math.max(0, r.top));
    }
    if (covered > vh * 0.7) motion.pause();
    else if (motion.paused) motion.resume();
  };
  const queue = () => {
    if (!raf) raf = requestAnimationFrame(check);
  };
  const onResize = () => {
    box.resize();
    layout();
    motion.redraw();
    queue();
  };
  const mo = new MutationObserver(queue);
  mo.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-state"] });
  window.addEventListener("scroll", queue, { passive: true });
  window.addEventListener("resize", onResize);
  queue();
  return {
    /** Re-read colors (theme change). */
    update() {
      readColors();
      motion.redraw();
    },
    destroy() {
      motion.stop();
      mo.disconnect();
      cancelAnimationFrame(raf);
      window.removeEventListener("scroll", queue);
      window.removeEventListener("resize", onResize);
      box.canvas.remove();
    },
  };
}

/** Effect "backdrop" definition. */
export const backdrop: FxDef = { mount };
