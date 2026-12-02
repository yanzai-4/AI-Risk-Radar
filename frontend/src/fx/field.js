// Effect "field": ambient risk terrain for hero backgrounds. A WebGL fragment shader draws slowly flowing contour
// lines (or a dot matrix) of a noise height field; intensity 0..1 raises speed and line density and warms the peaks
// toward caution (and, at >= 0.8, a faint critical). opts: { intensity, kind: "contour" | "dots", controls = true
// (false: no pause button; drive instance.pause()/resume() from another effect's control), static (true: one crisp
// contour frame, no loop or pause button, redrawn only on resize/update; no dots even without WebGL), dense (true: the
// static look, i.e. dense edge-to-edge clearly visible lines, but animated with the pause button) }; update({intensity}).
// Technique (domain-warped fbm, screen-space iso-line coverage) adapted from taste-skill's contour-lines and
// dot-terrain effects, MIT License, Leonxlnx/taste-skill.
import * as C from "../lib/risk";


const VERT = "attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}";
const FRAG = `
#ifdef GL_OES_standard_derivatives
#extension GL_OES_standard_derivatives : enable
#endif
precision highp float;
uniform vec2 u_res; uniform float u_t, u_i, u_dpr, u_kind, u_static;
uniform vec3 u_line, u_glow, u_warm, u_crit;
float h21(vec2 p){ p=fract(p*vec2(123.34,456.21)); p+=dot(p,p+45.32); return fract(p.x*p.y); }
float vn(vec2 p){ vec2 i=floor(p), f=fract(p); vec2 u=f*f*(3.-2.*f);
return mix(mix(h21(i),h21(i+vec2(1,0)),u.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),u.x),u.y); }
float fbm(vec2 p){ float s=0., a=.5; mat2 r=mat2(.8,.6,-.6,.8); for(int k=0;k<4;k++){ s+=a*vn(p); p=r*p*2.03+11.7; a*=.5; } return s; }
float height(vec2 fc){
// Static: broad terrain with a fixed physical scale so phones and desktops show the same map density.
vec2 p = u_static > .5 ? fc / (720. * u_dpr) : fc / (u_res.y * 0.42);
vec2 w = vec2(fbm(p*.7+vec2(u_t*.6,3.1)), fbm(p*.7+vec2(-1.7,u_t*.5)));
return (fbm(p + 1.6*w + vec2(u_t*.25,-u_t*.18)) - .22) / .5;
}
void main(){
vec2 fc = gl_FragCoord.xy;
vec2 uv = fc / u_res;
// Edge fade measured against the short side so portrait (phone) stages keep their contour.
float m = min(u_res.x, u_res.y);
float edge = u_static > .5 ? 1. : smoothstep(0., .18, min(min(uv.x,1.-uv.x)*u_res.x, min(uv.y,1.-uv.y)*u_res.y)/m);
float hgt = height(fc);
float peak = smoothstep(.68, .9, hgt);
vec3 col; float a;
if (u_kind < .5) {
  // Static hero: dense topographic map (about 2.5x the levels), even coverage, crisp 1px lines.
  float levels = u_static > .5 ? mix(40., 52., u_i) : mix(18., 30., u_i);
  float f = hgt * levels;
#ifdef GL_OES_standard_derivatives
  float gw = max(fwidth(f), 1e-4);
#else
  float gw = max(length(vec2(height(fc+vec2(1,0)), height(fc+vec2(0,1))) - hgt) * levels, 1e-4);
#endif
  float idx = floor(f + .5);
  float d = abs(f - idx) / gw;
  bool major = mod(idx, 4.) < .5;
  float w = u_static > .5 ? (major ? 1.6 : 1.3) * u_dpr : (major ? 1.35 : .8) * u_dpr;
  float cov = clamp(w*.5 + .5 - d, 0., 1.);
  // Lines too close together (steep slopes) fade instead of turning into moire.
  cov *= u_static > .5 ? smoothstep(5., 2.5, gw / u_dpr) : smoothstep(.9, .25, gw);
  col = major ? u_glow : u_line;
  a = cov * (u_static > .5 ? (major ? .8 : .62) : (major ? .7 : .34));
  float hot = peak * smoothstep(.15, .9, u_i);
  col = mix(col, u_warm, hot);
  a = mix(a, cov * .75, hot * .8);
  float crit = smoothstep(.86, .97, hgt) * smoothstep(.78, .95, u_i);
  col = mix(col, u_crit, crit * .85);
} else {
  float s = 8. * u_dpr;
  vec2 cell = floor(fc / s) * s + s * .5;
  float hc = clamp(height(cell), 0., 1.);
  float r = (.7 + 1.1 * hc) * u_dpr * (1. + .2*u_i);
  float cov = clamp(r + .5 - length(fc - cell), 0., 1.);
  float pk = smoothstep(.68, .9, hc);
  col = mix(u_line, u_glow, smoothstep(.35, .7, hc));
  a = cov * mix(.24, .55, smoothstep(0., 1., hc));
  col = mix(col, u_warm, pk * smoothstep(.15, .9, u_i));
  col = mix(col, u_crit, smoothstep(.86, .97, hc) * smoothstep(.78, .95, u_i) * .85);
}
gl_FragColor = vec4(col, a * edge);
}`;

/** Effect "field" definition: mount(el, opts, kit) returns the live instance. */
export const field = {
  mount(el, opts, kit) {
    let o = { intensity: 0.3, kind: "contour", ...opts };
    let cur = o.intensity, target = o.intensity, phase = 0;
    const box = kit.canvas({ webgl: true });
    let gl = box.ctx, prog, U = {}, cols, cpu = null;
    const label = () => el.setAttribute("aria-label", C.t("fx.field.aria", { n: Math.round(target * 100) }));
    label();

    function readColors() {
      cols = { line: kit.rgb01("--c-stage-text"), glow: kit.rgb01("--c-glow"), warm: kit.rgb01("--c-stage-caution"), crit: kit.rgb01("--c-stage-critical") };
      if (cpu) cpu.css = { line: kit.color("--c-stage-text"), glow: kit.color("--c-glow"), warm: kit.color("--c-stage-caution"), crit: kit.color("--c-stage-critical") };
    }

    function initGL() {
      if (!gl) return false;
      gl.getExtension("OES_standard_derivatives");
      const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return gl.getShaderParameter(s, gl.COMPILE_STATUS) ? s : null; };
      const v = sh(gl.VERTEX_SHADER, VERT), f = sh(gl.FRAGMENT_SHADER, FRAG);
      if (!v || !f) return false;
      prog = gl.createProgram();
      gl.attachShader(prog, v); gl.attachShader(prog, f); gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return false;
      gl.useProgram(prog);
      const buf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
      const loc = gl.getAttribLocation(prog, "p");
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
      for (const n of ["u_res", "u_t", "u_i", "u_dpr", "u_kind", "u_static", "u_line", "u_glow", "u_warm", "u_crit"]) U[n] = gl.getUniformLocation(prog, n);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      return true;
    }

    // Canvas2D fallback: the dot-matrix terrain from a cheap JS value noise.
    function initCPU() {
      box.canvas.remove();
      const b2 = kit.canvas();
      cpu = { box: b2 };
      const hash = (x, y) => { const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return s - Math.floor(s); };
      const vn = (x, y) => { const ix = Math.floor(x), iy = Math.floor(y), fx = x - ix, fy = y - iy, ux = fx * fx * (3 - 2 * fx), uy = fy * fy * (3 - 2 * fy);
        const a = hash(ix, iy), b = hash(ix + 1, iy), c = hash(ix, iy + 1), d = hash(ix + 1, iy + 1);
        return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy; };
      cpu.h = (x, y, t) => { let s = 0, a = 0.5, f = 1; for (let k = 0; k < 3; k++) { s += a * vn(x * f + t * 0.4, y * f - t * 0.3); f *= 2; a *= 0.5; } return s / 0.875; };
    }

    const still = !!o.static;
    const dense = still || !!o.dense; // dense look (shader u_static) with or without motion
    const reduced = kit.reduced() || still;
    if (!initGL()) initCPU();
    readColors();

    function draw(t, dt) {
      cur += (target - cur) * (reduced ? 1 : 1 - Math.exp(-dt * 3.5));
      phase += dt * (0.05 + cur * 0.16);
      const tt = reduced ? 4.2 : phase + 4.2;
      if (!cpu) {
        gl.viewport(0, 0, box.canvas.width, box.canvas.height);
        gl.clearColor(0, 0, 0, 0);
        gl.clear(gl.COLOR_BUFFER_BIT);
        gl.uniform2f(U.u_res, box.canvas.width, box.canvas.height);
        gl.uniform1f(U.u_t, tt);
        gl.uniform1f(U.u_i, cur);
        gl.uniform1f(U.u_dpr, box.dpr);
        gl.uniform1f(U.u_kind, o.kind === "dots" ? 1 : 0);
        gl.uniform1f(U.u_static, dense ? 1 : 0);
        gl.uniform3fv(U.u_line, cols.line); gl.uniform3fv(U.u_glow, cols.glow);
        gl.uniform3fv(U.u_warm, cols.warm); gl.uniform3fv(U.u_crit, cols.crit);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        return;
      }
      const b = cpu.box, ctx = b.ctx, s = 10, sc = b.height * 0.42 / 1.6;
      ctx.clearRect(0, 0, b.width, b.height);
      if (dense) return; // the CPU fallback only knows dots; a contour hero stays plain instead
      for (let y = s / 2; y < b.height; y += s) {
        for (let x = s / 2; x < b.width; x += s) {
          const h = cpu.h(x / sc, y / sc, tt);
          const hot = h > 0.62 && cur > 0.15;
          ctx.globalAlpha = 0.14 + 0.36 * h;
          ctx.fillStyle = hot ? (h > 0.75 && cur >= 0.8 ? cpu.css.crit : cpu.css.warm) : h > 0.5 ? cpu.css.glow : cpu.css.line;
          ctx.beginPath();
          ctx.arc(x, y, 0.7 + 1.1 * h, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      ctx.globalAlpha = 1;
    }

    // Static: draw once now and on demand; no animation frames, observers or pause control.
    const L = still
      ? { pause() {}, resume() {}, stop() {}, redraw: () => draw(0, 0), paused: true }
      : kit.loop(draw);
    if (dense) el.classList.add("fx-static"); // full layer opacity: the dense map sets its own line alpha
    if (still) L.redraw();
    const btn = still || o.controls === false ? null : kit.pauseButton(L);
    const ro = new ResizeObserver(() => { (cpu ? cpu.box : box).resize(); L.redraw(); });
    ro.observe(el);

    return {
      update(next = {}) {
        o = { ...o, ...next };
        if (next.intensity != null) target = Math.max(0, Math.min(1, next.intensity));
        if (reduced) cur = target;
        readColors();
        label();
        L.redraw();
      },
      pause: () => L.pause(),
      resume: () => L.resume(),
      destroy() {
        L.stop(); ro.disconnect();
        gl?.getExtension("WEBGL_lose_context")?.loseContext();
        box.canvas.remove(); cpu?.box.canvas.remove(); btn?.remove();
        el.classList.remove("fx-static");
        el.removeAttribute("aria-label");
      },
    };
  },
};
