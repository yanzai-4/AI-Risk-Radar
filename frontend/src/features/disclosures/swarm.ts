// Deterministic beeswarm layout for the disclosure swarm stage: x from time, points stacked around their lane centre.

/** One case to place: stable id, time (any unit shared with from/to) and lane index. */
export interface SwarmItem {
  id: string;
  t: number;
  lane: number;
}

/** Placed case; `overflow` marks points that found no free slot and sit on top of a nearby placed point. */
export interface SwarmPoint {
  id: string;
  x: number;
  y: number;
  overflow: boolean;
}

/** Layout box: plot width, lane height, point radius, gap between points and the time range mapped to 0..width. */
export interface SwarmOptions {
  width: number;
  laneHeight: number;
  r: number;
  gap: number;
  from: number;
  to: number;
}

/**
 * Place every item at x = time and the free y nearest its lane centre, so no two points are closer than 2r + gap.
 * Offsets stay within laneHeight/2 - r - gap/2, so lanes never collide; items that cannot fit pile onto the
 * nearby placed points in turn (overflow: true), so a crowded day reads as a full, brighter column.
 */
export function layoutSwarm(items: readonly SwarmItem[], o: SwarmOptions): SwarmPoint[] {
  const span = o.to - o.from || 1;
  const d = 2 * o.r + o.gap;
  const limit = Math.max(0, o.laneHeight / 2 - o.r - o.gap / 2);
  const sorted = [...items].sort((a, b) => a.t - b.t || a.lane - b.lane || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  const placed = new Map<number, SwarmPoint[]>();
  const piled = new Map<string, number>();
  const out: SwarmPoint[] = [];
  for (const it of sorted) {
    const x = Math.max(0, Math.min(o.width, ((it.t - o.from) / span) * o.width));
    const cy = (it.lane + 0.5) * o.laneHeight;
    const lane = placed.get(it.lane) ?? [];
    placed.set(it.lane, lane);
    // Blocked offset intervals from earlier points in the lane that are horizontally within reach.
    const blocked: [number, number][] = [];
    for (let i = lane.length - 1; i >= 0 && x - lane[i].x < d; i--) {
      const h = Math.sqrt(d * d - (x - lane[i].x) ** 2);
      const dy = lane[i].y - cy;
      blocked.push([dy - h, dy + h]);
    }
    // Candidates: the centre, then every interval edge, nearest the centre first.
    const candidates = [0, ...blocked.flat()].sort((a, b) => Math.abs(a) - Math.abs(b) || a - b);
    const free = candidates.find((c) => Math.abs(c) <= limit + 1e-9 && blocked.every(([lo, hi]) => c <= lo + 1e-9 || c >= hi - 1e-9));
    if (free !== undefined) {
      const p = { id: it.id, x, y: cy + free, overflow: false };
      lane.push(p);
      out.push(p);
      continue;
    }
    // Overflow: sit on the near neighbours in turn, nearest the centre first.
    const near = lane.filter((q) => Math.abs(q.x - x) < d).sort((a, b) => Math.abs(a.y - cy) - Math.abs(b.y - cy) || a.y - b.y);
    const key = `${it.lane}:${Math.round(x)}`;
    const n = piled.get(key) ?? 0;
    piled.set(key, n + 1);
    out.push({ id: it.id, x, y: near.length ? near[n % near.length].y : cy, overflow: true });
  }
  return out;
}

/** Ids of the hit case's pile (same lane and time, id order) when any of them overflowed; else just the case; [] if unknown. */
export function pileOf(items: readonly (SwarmItem & { overflow: boolean })[], id: string): string[] {
  const hit = items.find((it) => it.id === id);
  if (!hit) return [];
  const group = items.filter((it) => it.lane === hit.lane && it.t === hit.t);
  return group.some((it) => it.overflow) ? group.map((it) => it.id).sort() : [id];
}
