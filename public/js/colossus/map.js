// Where everything on the Colossus map goes, in map units (y grows downwards, as on
// the page). The flat map and the 3D one both read these, so they always line up.
import { HEXES, HOMES, RIVERS } from './data.js';

export const S = 62; // centre of a hex to its corner
const R3 = Math.sqrt(3);
export const spotOf = ([q, r]) => [S * R3 * (q + r / 2), S * 1.5 * r];

const AT = {};
for (const [h, [, q, r]] of Object.entries(HEXES)) AT[h] = spotOf([q, r]);
for (const [h, at] of Object.entries(HOMES)) AT[h] = spotOf(at);
export const IDS = Object.keys(HEXES);
export const at = (h) => AT[h];
export const kindOf = (h) => HEXES[h]?.[0];
export const nameOf = (h) => HEXES[h]?.[3] || 'home';

const xs = Object.values(AT).map((p) => p[0]);
const ys = Object.values(AT).map((p) => p[1]);
export const BOX = { x: Math.min(...xs) - S * 0.92, y: Math.min(...ys) - S * 1.05, w: 0, h: 0 };
BOX.w = Math.max(...xs) + S * 0.92 - BOX.x;
BOX.h = Math.max(...ys) + S * 1.05 - BOX.y;

/** The six corners, starting at the top and going clockwise. */
export const corners = ([x, y], s = S) => Array.from({ length: 6 }, (_, i) => {
  const a = (Math.PI / 3) * i - Math.PI / 2;
  return [x + s * Math.cos(a), y + s * Math.sin(a)];
});
export const hexPath = (p, s) => `M${corners(p, s).map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join('L')}Z`;

/** The side two neighbouring hexes share, as two corners. */
export function sideOf(a, b) {
  const near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < 1;
  const other = corners(at(b));
  return corners(at(a)).filter((p) => other.some((q) => near(p, q)));
}

/** Rivers as chains of corners, so they can be drawn as long smooth strokes. */
export const STREAMS = (() => {
  const key = ([x, y]) => `${Math.round(x)},${Math.round(y)}`;
  const spots = new Map();
  const ways = new Map();
  for (const [a, b] of RIVERS) {
    const [p, q] = sideOf(a, b);
    for (const [m, n] of [[p, q], [q, p]]) {
      spots.set(key(m), m);
      if (!ways.has(key(m))) ways.set(key(m), new Set());
      ways.get(key(m)).add(key(n));
    }
  }
  const out = [];
  const take = (a, b) => { ways.get(a).delete(b); ways.get(b).delete(a); };
  const starts = () => [...ways].filter(([, s]) => s.size % 2).concat([...ways].filter(([, s]) => s.size));
  for (let s = starts(); s.length; s = starts()) {
    let k = s[0][0];
    const run = [k];
    while (ways.get(k).size) {
      const n = [...ways.get(k)][0];
      take(k, n);
      run.push(n);
      k = n;
    }
    out.push(run.map((x) => spots.get(x)));
  }
  return out;
})();

/** A steady pseudo-random number for a hex, so scenery never jumps about. */
export function seeded(text) {
  let h = 2166136261;
  for (const c of text) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return () => {
    h = Math.imul(h ^ (h >>> 15), 2246822507);
    h = Math.imul(h ^ (h >>> 13), 3266489909);
    return ((h ^= h >>> 16) >>> 0) / 4294967296;
  };
}

/** Where a hex's contents stand, relative to its centre: a building, a stranger, pieces, goods. */
export const PLACE = { building: [-27, -22], stranger: [25, -24], goods: 31, pieces: 7 };

/** Spread the pieces on a hex: leader and walkers side by side, workers in front as one group. */
export function standing(big, workers, goods) {
  const out = { big: [], workers: null };
  const n = big.length;
  const wide = n > 1 ? Math.min(34, 74 / (n - 1)) : 0;
  const groups = n + (workers ? 1 : 0);
  if (!groups) return out;
  if (!n) { out.workers = [0, goods ? -1 : PLACE.pieces]; return out; }
  const y = goods ? -3 : 3;
  if (workers) {
    const step = Math.min(33, 80 / n);
    big.forEach((_, i) => out.big.push([(i - n / 2) * step + 1, y - (i % 2) * 7]));
    out.workers = [(n / 2) * step + 2, y + 7];
  } else big.forEach((_, i) => out.big.push([(i - (n - 1) / 2) * wide, y - (i % 2) * 7]));
  return out;
}
