// One-shot "data flow" burst: short dashes stream from some page areas into others along gentle curves (cards
// dissolving up into the stage when a check starts, data streaming back down when sections expand). Fixed canvas
// over the page for ~1 s, then removed. Reduced motion: nothing (the plain collapse/fade carries the change).
import { MOTION } from "../design/tokens";
import { reduced } from "./core";

interface Dash { x0: number; y0: number; x1: number; y1: number; cx: number; cy: number; t0: number; dur: number; tone: number; len: number }

/** Random point inside rect `r`. */
const pick = (r: DOMRect): [number, number] => [r.left + Math.random() * r.width, r.top + Math.random() * r.height];

/** Stream ~one dash per 1,600 px² (capped) from random points in `from` rects to random points in `to` rects. */
export function flowBurst(from: DOMRect[], to: DOMRect[]): void {
  const src = from.filter((r) => r.width > 4 && r.height > 4 && r.bottom > 0 && r.top < window.innerHeight);
  const dst = to.filter((r) => r.width > 4 && r.height > 4);
  if (reduced() || !src.length || !dst.length) return;
  const root = getComputedStyle(document.documentElement);
  const tones = [root.getPropertyValue("--c-accent").trim(), root.getPropertyValue("--c-stage-series-2").trim()];
  const area = src.reduce((s, r) => s + r.width * Math.min(r.height, window.innerHeight), 0);
  const n = Math.max(40, Math.min(260, Math.round(area / 1600)));
  const page = MOTION.page;
  const dashes: Dash[] = Array.from({ length: n }, () => {
    const [x0, y0] = pick(src[Math.floor(Math.random() * src.length)]);
    const [x1, y1] = pick(dst[Math.floor(Math.random() * dst.length)]);
    return {
      x0, y0, x1, y1,
      cx: (x0 + x1) / 2 + (Math.random() - 0.5) * 220,
      cy: (y0 + y1) / 2 + (Math.random() - 0.5) * 80,
      t0: Math.random() * page * 0.45,
      dur: page * (1 + Math.random() * 0.5),
      tone: Math.random() < 0.7 ? 0 : 1,
      len: 4 + Math.random() * 7,
    };
  });
  const c = document.createElement("canvas");
  c.className = "fx-burst";
  c.setAttribute("aria-hidden", "true");
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const W = window.innerWidth, H = window.innerHeight;
  c.width = Math.round(W * dpr);
  c.height = Math.round(H * dpr);
  document.body.appendChild(c);
  const ctx = c.getContext("2d");
  if (!ctx) return c.remove();
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.lineCap = "round";
  const end = Math.max(...dashes.map((d) => d.t0 + d.dur));
  const start = performance.now();
  /** Point on dash `d`'s quadratic curve at q. */
  const at = (d: Dash, q: number): [number, number] => {
    const u = 1 - q;
    return [u * u * d.x0 + 2 * u * q * d.cx + q * q * d.x1, u * u * d.y0 + 2 * u * q * d.cy + q * q * d.y1];
  };
  const frame = (now: number) => {
    const t = now - start;
    ctx.clearRect(0, 0, W, H);
    for (const d of dashes) {
      const p = (t - d.t0) / d.dur;
      if (p <= 0 || p >= 1) continue;
      const q = p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
      const [x, y] = at(d, q);
      const [bx, by] = at(d, Math.max(0, q - d.len / 400));
      ctx.globalAlpha = 0.7 * Math.sin(Math.PI * p);
      ctx.strokeStyle = tones[d.tone];
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.moveTo(bx, by);
      ctx.lineTo(x, y);
      ctx.stroke();
    }
    if (t < end) requestAnimationFrame(frame);
    else c.remove();
  };
  requestAnimationFrame(frame);
}
