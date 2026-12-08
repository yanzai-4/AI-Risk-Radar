// Small SVG gauges for light cards and stages: ring, half gauge, dot scale and split bar. Fill animates once on entry.
import { useEffect, useRef, useState, type JSX, type ReactNode } from "react";
import { arcPath, unit } from "./gaugeGeometry";

/** True once the element has entered the viewport (immediately when IntersectionObserver is missing). */
function useSeen<T extends Element>(): [React.RefObject<T | null>, boolean] {
  const ref = useRef<T | null>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") {
      setSeen(true);
      return;
    }
    const io = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) {
        setSeen(true);
        io.disconnect();
      }
    });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return [ref, seen];
}

/** Stroke props that draw `len` of a path of total length 100 (pathLength) once `seen`. */
const dash = (len: number, seen: boolean) => ({
  pathLength: 100,
  strokeDasharray: 100,
  strokeDashoffset: seen ? 100 - len * 100 : 100,
  className: "labs-gauge-fill",
});

/** Ring gauge: track + arc filled to `value` (0..1) in `color`, `children` centered (e.g. a grade or a percent). */
export function Ring(props: { value: number; color: string; size?: number; stroke?: number; label: string; children?: ReactNode }): JSX.Element {
  const { value, color, size = 64, stroke = 6, label, children } = props;
  const [ref, seen] = useSeen<HTMLSpanElement>();
  const c = size / 2;
  const r = c - stroke / 2;
  return (
    <span ref={ref} className="labs-gauge labs-ring" style={{ width: size, height: size }}>
      <svg role="img" aria-label={label} width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
        <circle cx={c} cy={c} r={r} fill="none" stroke="currentColor" strokeOpacity={0.12} strokeWidth={stroke} />
        <circle
          cx={c}
          cy={c}
          r={r}
          fill="none"
          stroke={color}
          strokeWidth={stroke}
          strokeLinecap="round"
          transform={`rotate(-90 ${c} ${c})`}
          {...dash(unit(value), seen)}
        />
      </svg>
      {children != null && <span className="labs-ring-center">{children}</span>}
    </span>
  );
}

/** Half-circle gauge from 0 to `max` with the value written in the middle. */
export function HalfGauge(props: { value: number; max: number; color: string; size?: number; label: string; format?: (v: number) => string }): JSX.Element {
  const { value, max, color, size = 96, label, format = String } = props;
  const [ref, seen] = useSeen<HTMLSpanElement>();
  const stroke = Math.max(4, size / 12);
  const c = size / 2;
  const r = c - stroke / 2;
  const d = arcPath(c, c, r, -Math.PI / 2, Math.PI / 2);
  return (
    <span ref={ref} className="labs-gauge labs-half">
      <svg role="img" aria-label={label} width={size} height={c + stroke} viewBox={`0 0 ${size} ${c + stroke}`}>
        <path d={d} fill="none" stroke="currentColor" strokeOpacity={0.12} strokeWidth={stroke} strokeLinecap="round" />
        <path d={d} fill="none" stroke={color} strokeWidth={stroke} strokeLinecap="round" {...dash(unit(max > 0 ? value / max : 0), seen)} />
        <text x={c} y={c} textAnchor="middle" className="labs-half-value">
          {format(value)}
        </text>
      </svg>
    </span>
  );
}

/** Row of `max` dots, the first round(value) filled (e.g. autonomy 1–5). */
export function DotScale({ value, max = 5, color, label }: { value: number; max?: number; color: string; label: string }): JSX.Element {
  const on = Math.round(unit(value / max) * max);
  const gap = 12;
  return (
    <svg role="img" aria-label={label} className="labs-gauge labs-dots" width={max * gap} height={gap} viewBox={`0 0 ${max * gap} ${gap}`}>
      {Array.from({ length: max }, (_, i) => (
        <circle key={i} cx={i * gap + gap / 2} cy={gap / 2} r={4} fill={i < on ? color : "currentColor"} fillOpacity={i < on ? 1 : 0.15} />
      ))}
    </svg>
  );
}

/** Horizontal split bar of parts (values are shares that sum to <= 100); each part titled for hover. */
export function SplitBar({ parts, label }: { parts: { value: number; color: string; label: string }[]; label: string }): JSX.Element {
  const [ref, seen] = useSeen<SVGSVGElement>();
  const starts = parts.map((_, i) => parts.slice(0, i).reduce((a, p) => a + Math.max(0, p.value), 0));
  return (
    <svg ref={ref} role="img" aria-label={label} className="labs-gauge labs-split" width="100%" height={10} viewBox="0 0 100 10" preserveAspectRatio="none">
      <rect width={100} height={10} rx={2} fill="currentColor" fillOpacity={0.1} />
      {parts.map((p, i) => {
        const x = Math.min(100, starts[i]);
        const w = Math.max(0, Math.min(p.value, 100 - x));
        return (
          <rect key={p.label} x={x} width={seen ? w : 0} height={10} fill={p.color} className="labs-split-part">
            <title>{p.label}</title>
          </rect>
        );
      })}
    </svg>
  );
}
