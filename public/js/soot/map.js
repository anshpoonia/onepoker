// Where everything stands in the valley, and the ways between. The flat map and the 3D one both read this, so they always line up.
import { BREWHOUSES, MARKETS, TOWNS, WAYS } from './data.js';

export const BOX = { w: 1000, h: 700 };
export const PLOT = { w: 50, pad: 40 }; // a plot's width, and how much of it is ground
export const SITES = { ...TOWNS, ...BREWHOUSES };
export const PLACES = { ...SITES, ...MARKETS };
export const isMarket = (p) => p in MARKETS;
export const townOf = (at) => at.split(':')[0];
export const nameOf = (p) => PLACES[p][0];
/** The middle of a place, on the line where its buildings stand. */
export const SPOT = Object.fromEntries(Object.entries(PLACES).map(([k, v]) => [k, [v[1], v[2]]]));
/** Every plot: {"add:0": [x of its middle, y of its front edge]}. */
export const PLOTS = Object.fromEntries(Object.entries(SITES).flatMap(([t, [, x, y, plots]]) => plots.map((_, i) => [`${t}:${i}`, [x + (i - (plots.length - 1) / 2) * PLOT.w, y]])));
export const kindsAt = (at) => SITES[townOf(at)][3][Number(at.split(':')[1])];

/** A steady pseudo-random number for a name, so scenery never jumps about. */
export function seeded(text) {
  let h = 2166136261;
  for (const c of text) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return () => {
    h = Math.imul(h ^ (h >>> 15), 2246822507);
    h = Math.imul(h ^ (h >>> 13), 3266489909);
    return ((h ^= h >>> 16) >>> 0) / 4294967296;
  };
}

/** What a place covers on the board: [left, top, right, bottom]. */
export function covers(p) {
  const [x, y] = SPOT[p];
  const half = isMarket(p) ? 54 : (SITES[p][3].length * PLOT.w) / 2 + 2;
  return [x - half, y - PLOT.pad - 2, x + half, y + 34];
}

const curve = (a, b, bend) => { // from a to b, bowing out a little to one side
  const [mx, my] = [(a[0] + b[0]) / 2 - (b[1] - a[1]) * bend, (a[1] + b[1]) / 2 + (b[0] - a[0]) * bend];
  return Array.from({ length: 25 }, (_, i) => { const t = i / 24; const u = 1 - t; return [u * u * a[0] + 2 * u * t * mx + t * t * b[0], u * u * a[1] + 2 * u * t * my + t * t * b[1]]; });
};
const BEND = { 'nor-hag': 0.1, 'nor-mos': -0.1, 'wit-orr': -0.1, 'kel-tar': 0.1, 'bra-tam': -0.08, 'orr-kel': 0.08, 'mal-sal': 0.05, 'fen-pik': -0.1, 'sal-tar': 0.12, 'dun-tam': 0.1 };
const waist = ([x, y]) => [x, y - 6]; // ways meet a place at the foot of its buildings
/** The line each way takes, as points. */
export const LINES = Object.fromEntries(Object.entries(WAYS).map(([w, [ends]]) => {
  const at = ends.map((p) => waist(SPOT[p]));
  const bend = BEND[w] ?? (seeded(w)() - 0.5) * 0.14;
  return [w, ends.length === 3 ? [...curve(at[0], at[1], -0.12), ...curve(at[1], at[2], -0.12).slice(1)] : curve(at[0], at[1], bend)];
}));

const inside = ([x, y], [l, t, r, b]) => x > l && x < r && y > t && y < b;
/** Where to put the button for a way: the middle of the longest stretch that isn't behind a sign. */
export const MIDDLE = Object.fromEntries(Object.entries(LINES).map(([w, pts]) => {
  const boxes = Object.keys(PLACES).map(covers);
  let best = [];
  let run = [];
  for (const q of pts) {
    if (boxes.some((b) => inside(q, b))) run = []; else { run.push(q); if (run.length > best.length) best = [...run]; }
  }
  return [w, (best.length ? best : pts)[Math.floor((best.length || pts.length) / 2)]];
}));
export const pathOf = (pts) => `M${pts.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join('L')}`;

/** The river, from the hills to the sea. */
export const RIVER = [[-60, 150], [40, 158], [150, 168], [258, 158], [352, 168], [470, 150], [520, 178], [506, 262], [464, 296], [446, 372], [470, 420], [520, 430], [536, 500], [540, 560], [556, 660], [640, 700], [760, 690], [900, 700], [1080, 690]];
