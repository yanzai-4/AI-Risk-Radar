// Product mark: seven ring segments (the seven MIT risk domains) around one dot (your system).

/** Point on a circle at `deg` degrees (0 = up, clockwise). */
function pt(cx: number, cy: number, r: number, deg: number): string {
  const a = ((deg - 90) * Math.PI) / 180;
  return `${(cx + r * Math.cos(a)).toFixed(2)} ${(cy + r * Math.sin(a)).toFixed(2)}`;
}

/** The product mark as inline SVG; `lit` is the lit segment (0-6) or -1, `tile` draws the accent square; `filled`
 * (0-7, splash progress) lights that many segments instead and tags them for CSS (.mark-seg, .is-on, --k). */
export function Mark({ size = 22, lit = 1, tile = true, broken = false, filled }: { size?: number; lit?: number; tile?: boolean; broken?: boolean; filled?: number }) {
  const c = 32;
  const r = 19;
  const span = 360 / 7;
  const gap = 11;
  const ink = tile ? "var(--c-accent-ink)" : "var(--c-accent)";
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" fill="none" aria-hidden="true">
      {tile && <rect width="64" height="64" rx="15" fill="var(--c-accent)" />}
      <g strokeLinecap="butt">
        {Array.from({ length: 7 }, (_, k) => {
          const a0 = k * span + gap / 2;
          const on = filled != null ? k < filled : k === lit;
          return (
            <path
              key={k}
              d={`M ${pt(c, c, r, a0)} A ${r} ${r} 0 0 1 ${pt(c, c, r, a0 + span - gap)}`}
              stroke={ink}
              strokeOpacity={on ? 1 : 0.38}
              strokeWidth={on ? 9 : 7}
              strokeDasharray={broken && k === 4 ? "3 4" : undefined}
              className={filled != null ? `mark-seg${on ? " is-on" : ""}` : undefined}
              style={filled != null ? { ["--k" as string]: k } : undefined}
            />
          );
        })}
      </g>
      <circle cx={c} cy={c} r="5.5" fill={ink} />
    </svg>
  );
}
