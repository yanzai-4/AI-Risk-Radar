// Product mark: seven ring segments (the seven MIT risk domains) around one dot (your system); one segment is lit.
// Used for the favicon, the app icon and the error pages. Colors come from the palette's accent pair.
(function () {
  "use strict";

  /** Point on a circle at `deg` degrees (0 = up, clockwise). */
  function pt(cx, cy, r, deg) {
    const a = ((deg - 90) * Math.PI) / 180;
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)].map((v) => v.toFixed(2)).join(" ");
  }

  /** Return the mark as an SVG string. `lit` is the lit segment (0-6) or -1 for none; `tile` draws the rounded square. */
  function svg({ accent, ink, size = 64, lit = 1, tile = true, dim = 0.38, broken = false } = {}) {
    const c = 32;
    const r = 19;
    const span = 360 / 7;
    const gap = 11;
    let arcs = "";
    for (let k = 0; k < 7; k++) {
      const a0 = k * span + gap / 2;
      const a1 = a0 + span - gap;
      const on = k === lit;
      const dash = broken && k === 4 ? ' stroke-dasharray="3 4"' : "";
      arcs += `<path d="M ${pt(c, c, r, a0)} A ${r} ${r} 0 0 1 ${pt(c, c, r, a1)}" stroke="${ink}" stroke-opacity="${on ? 1 : dim}" stroke-width="${on ? 9 : 7}"${dash}/>`;
    }
    const bg = tile ? `<rect width="64" height="64" rx="15" fill="${accent}"/>` : "";
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 64 64" fill="none" role="img" aria-label="AI Risk Radar">${bg}<g stroke-linecap="butt">${arcs}</g><circle cx="${c}" cy="${c}" r="5.5" fill="${ink}"/></svg>`;
  }

  window.LabMark = { svg };
})();
