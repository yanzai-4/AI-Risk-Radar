// Renders the deck's raster assets: backgrounds in the app's "stage" style, icons, QR code and
// logo. Output goes to assets/build/ (PNG only, because Google Slides cannot import SVG or WebP
// inside a .pptx). The live-site screenshots in assets/screens/ are already slide-ready JPEGs.
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { contours } from "d3-contour";

const require = createRequire(import.meta.url);
const sharp = require("sharp");
const QRCode = require("qrcode");

const ROOT = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"));
const OUT = path.join(ROOT, "assets", "build");
fs.mkdirSync(path.join(OUT, "icons"), { recursive: true });

// Slide canvas is 13.333 x 7.5 in; backgrounds are rendered at 200 px per inch.
const BW = 2667;
const BH = 1500;

// Frost Teal stage colors, mirrored from frontend/src/design/colors.css.
const STAGE = "#07171f";
const STAGE_SERIES = ["#7ea6ff", "#3fd0c0", "#f3c64f", "#f48fbf", "#8fdc7a", "#ffb27a", "#a9b8d4"];
const STAGE_UNLABELED = "#3a4454";

/** Deterministic pseudo-random generator so every build gives identical art. */
function mulberry32(seed) {
  let a = seed;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Smooth height field built from a sum of random sine waves (looks like the app's contour field). */
function heightField(w, h, seed) {
  const rnd = mulberry32(seed);
  const waves = Array.from({ length: 9 }, () => ({
    fx: (rnd() * 2 - 1) * 0.05,
    fy: (rnd() * 2 - 1) * 0.05,
    ph: rnd() * Math.PI * 2,
    amp: 0.4 + rnd(),
  }));
  const values = new Float64Array(w * h);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      let v = 0;
      for (const wv of waves) v += wv.amp * Math.sin(x * wv.fx * 3 + y * wv.fy * 3 + wv.ph);
      values[y * w + x] = v;
    }
  }
  return values;
}

/** Contour lines of the height field as one SVG path string, scaled to the background size. */
function contourPaths(seed, levels, opacity) {
  const gw = 240;
  const gh = 135;
  const values = heightField(gw, gh, seed);
  const sx = BW / (gw - 1);
  const sy = BH / (gh - 1);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const thresholds = Array.from({ length: levels }, (_, i) => min + ((i + 1) * (max - min)) / (levels + 1));
  const polys = contours().size([gw, gh]).thresholds(thresholds)(Array.from(values));
  let d = "";
  for (const mp of polys) {
    for (const poly of mp.coordinates) {
      for (const ring of poly) {
        d += ring.map(([x, y], i) => `${i ? "L" : "M"}${(x * sx).toFixed(1)},${(y * sy).toFixed(1)}`).join("") + "Z";
      }
    }
  }
  return `<path d="${d}" fill="none" stroke="#ffffff" stroke-opacity="${opacity}" stroke-width="1.6"/>`;
}

/** Dots of the real t-SNE incident map, colored by MIT risk domain like the app's galaxy. */
function galaxyDots(map, box, rScale) {
  const rnd = mulberry32(11);
  let s = "";
  for (const [, x, y, domain] of map.rows) {
    const color = domain ? STAGE_SERIES[domain - 1] : STAGE_UNLABELED;
    const cx = box.x + x * box.w;
    const cy = box.y + (1 - y) * box.h;
    const r = (2.2 + rnd() * 2.2) * rScale;
    s += `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${(r * 3.2).toFixed(1)}" fill="${color}" fill-opacity="0.07"/>`;
    s += `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${r.toFixed(1)}" fill="${color}" fill-opacity="${(0.55 + rnd() * 0.45).toFixed(2)}"/>`;
  }
  return s;
}

/** Writes one SVG string as a PNG of the background size. */
async function svgToPng(svg, file, width = BW, height = BH) {
  await sharp(Buffer.from(svg), { density: 72 }).resize(width, height).png({ compressionLevel: 9 }).toFile(path.join(OUT, file));
}

/** Renders the three slide backgrounds: incident galaxy, contour stage and light dot grid. */
async function backgrounds() {
  const map = JSON.parse(fs.readFileSync(path.join(ROOT, "assets", "incident-map.json"), "utf8"));
  const svgOpen = `<svg xmlns="http://www.w3.org/2000/svg" width="${BW}" height="${BH}" viewBox="0 0 ${BW} ${BH}">`;
  const vignette = `<defs>
      <radialGradient id="glow" cx="0.72" cy="0.48" r="0.6"><stop offset="0" stop-color="#0d7480" stop-opacity="0.28"/><stop offset="1" stop-color="#0d7480" stop-opacity="0"/></radialGradient>
      <linearGradient id="fadeL" x1="0" x2="1"><stop offset="0" stop-color="${STAGE}" stop-opacity="0.96"/><stop offset="0.42" stop-color="${STAGE}" stop-opacity="0.55"/><stop offset="0.7" stop-color="${STAGE}" stop-opacity="0"/></linearGradient>
    </defs>`;

  // Title / closing: contour field + the real incident galaxy, faded on the left for the title text.
  const galaxy =
    svgOpen + vignette +
    `<rect width="${BW}" height="${BH}" fill="${STAGE}"/>` +
    `<rect width="${BW}" height="${BH}" fill="url(#glow)"/>` +
    contourPaths(7, 22, 0.06) +
    galaxyDots(map, { x: BW * 0.36, y: BH * 0.06, w: BW * 0.6, h: BH * 0.88 }, 1.15) +
    `<rect width="${BW}" height="${BH}" fill="url(#fadeL)"/></svg>`;
  await svgToPng(galaxy, "bg-galaxy.png");

  // Section / content stage slides: contour field only, very quiet.
  const stage =
    svgOpen +
    `<defs><radialGradient id="g2" cx="0.85" cy="0.1" r="0.8"><stop offset="0" stop-color="#0d7480" stop-opacity="0.22"/><stop offset="1" stop-color="#0d7480" stop-opacity="0"/></radialGradient></defs>` +
    `<rect width="${BW}" height="${BH}" fill="${STAGE}"/><rect width="${BW}" height="${BH}" fill="url(#g2)"/>` +
    contourPaths(3, 18, 0.05) + `</svg>`;
  await svgToPng(stage, "bg-stage.png");

  // Light content slides: the app's barely visible dot grid on the Frost Teal page color.
  let dots = "";
  for (let y = 30; y < BH; y += 44) for (let x = 30; x < BW; x += 44) dots += `<circle cx="${x}" cy="${y}" r="2.1" fill="#8a979e" fill-opacity="0.16"/>`;
  const light = svgOpen + `<rect width="${BW}" height="${BH}" fill="#f7f9fa"/>` + dots + `</svg>`;
  await svgToPng(light, "bg-light.png");
}

// lucide icons (the frontend uses lucide-react), rasterized in the colors the deck needs.
const ICONS = [
  "quote", "list-checks", "search", "layers", "briefcase", "scale", "graduation-cap", "gauge",
  "file-search", "message-square-quote", "shield-check", "database", "workflow", "pen-line", "binary",
  "scan-search", "boxes", "network", "wifi-off", "split", "history", "git-branch", "check", "rocket",
  "lock", "server", "globe", "mouse-pointer-click", "calendar-clock", "languages", "tags",
  "triangle-alert", "user-check", "users", "plug", "message-circle", "chart-column", "brain", "sparkles",
  "memory-stick", "building-2",
];
const ICON_COLORS = { teal: "#0d7480", glow: "#86c5cc", white: "#eef2f8", warn: "#a35a00" };

/** Rasterizes every icon in every deck color as a 256 px PNG. */
async function icons() {
  for (const name of ICONS) {
    const file = require.resolve(`lucide-static/icons/${name}.svg`);
    const raw = fs.readFileSync(file, "utf8").replace(/<!--.*?-->/s, "");
    for (const [cname, color] of Object.entries(ICON_COLORS)) {
      const svg = raw.replace('width="24"', 'width="256"').replace('height="24"', 'height="256"').replaceAll("currentColor", color);
      await sharp(Buffer.from(svg)).png().toFile(path.join(OUT, "icons", `${name}-${cname}.png`));
    }
  }
}

/** Writes the QR code that opens the live site. */
async function qr() {
  await QRCode.toFile(path.join(OUT, "qr-site.png"), "https://riskradar.ryan-yan.site", {
    width: 800, margin: 1, color: { dark: "#07171fff", light: "#ffffffff" }, errorCorrectionLevel: "M",
  });
}

/** Rasterizes the app's favicon as the deck logo. */
async function logo() {
  const svg = fs.readFileSync(path.join(ROOT, "..", "frontend", "public", "favicon.svg"));
  await sharp(svg, { density: 1200 }).resize(512, 512).png().toFile(path.join(OUT, "logo.png"));
}

await Promise.all([backgrounds(), icons(), qr(), logo()]);
console.log("assets written to", OUT);
