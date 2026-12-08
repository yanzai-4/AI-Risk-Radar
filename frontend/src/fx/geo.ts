// Equal Earth map projection (Šavrič, Patterson, Jenny 2018) and a fit of the drawn world extent into a canvas.

const A1 = 1.340264;
const A2 = -0.081106;
const A3 = 0.000893;
const A4 = 0.003796;
const M = Math.sqrt(3) / 2;
const RAD = Math.PI / 180;

/** Project lon/lat (degrees) to Equal Earth plane coordinates [x, y] (unit sphere, y up). */
export function equalEarth(lon: number, lat: number): [number, number] {
  const th = Math.asin(M * Math.sin(lat * RAD));
  const t2 = th * th;
  const t6 = t2 * t2 * t2;
  const x = (lon * RAD * Math.cos(th)) / (M * (A1 + 3 * A2 * t2 + t6 * (7 * A3 + 9 * A4 * t2)));
  const y = th * (A1 + A2 * t2 + t6 * (A3 + A4 * t2));
  return [x, y];
}

/** Scale/offset that fits the [-180, 180] x [-60, 90] world into a width x height canvas with `pad` px margins. */
export function fitBox(width: number, height: number, pad: number) {
  const xMax = equalEarth(180, 0)[0];
  const yTop = equalEarth(0, 90)[1];
  const yBot = equalEarth(0, -60)[1];
  const k = Math.max(0, Math.min((width - 2 * pad) / (2 * xMax), (height - 2 * pad) / (yTop - yBot)));
  const tx = width / 2;
  const ty = (height - k * (yTop - yBot)) / 2 + k * yTop;
  return {
    k,
    tx,
    ty,
    /** Screen [x, y] of a lon/lat point. */
    project(lon: number, lat: number): [number, number] {
      const [x, y] = equalEarth(lon, lat);
      return [tx + k * x, ty - k * y];
    },
  };
}
