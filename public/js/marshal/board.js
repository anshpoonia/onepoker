// What the browser works out for itself about Marshal's board: shapes, borders,
// the chances in a battle, and which cards make a set. No drawing here, so it can
// be tested without a page.
import { CONTINENTS, LANDS, LINES, REGIONS } from './map.js';

export { CONTINENTS, LAKES, LANDS, LANES, LINES, REGIONS, SIGNS, SIZE } from './map.js';

export const IDS = Object.keys(LANDS);
export const nameOf = (r) => LANDS[r][0];
export const contOf = (r) => LANDS[r][1];
export const near = (r) => LANDS[r][2];
export const members = (c) => IDS.filter((r) => LANDS[r][1] === c);
export const at = (r) => REGIONS[r].at;

/** Every outline of a territory, each as [x, y, x, y, …]: the mainland first, then islands. */
export function rings(r) {
  const { loop, isles } = REGIONS[r];
  const out = [];
  if (loop.length) {
    const ring = [];
    for (const part of loop) {
      const back = part[0] === '-';
      const line = LINES[back ? part.slice(1) : part];
      const n = line.length / 2;
      for (let i = 0; i < n - 1; i++) { // the last point is the next line's first
        const k = back ? n - 1 - i : i;
        ring.push(line[k * 2], line[k * 2 + 1]);
      }
    }
    out.push(ring);
  }
  return out.concat(isles);
}

export const pathOf = (pts, close = true) => {
  let d = `M${pts[0]} ${pts[1]}`;
  for (let i = 2; i < pts.length; i += 2) d += `L${pts[i]} ${pts[i + 1]}`;
  return close ? `${d}Z` : d;
};
export const shapeOf = (r) => rings(r).map((p) => pathOf(p)).join('');

/** Borders on land: between continents (true) or inside one (false). */
export function borders(between) {
  return Object.entries(LINES).filter(([k]) => k[0] === '_').filter(([k]) => {
    const [a, b] = k.slice(1).split('_');
    return (contOf(a) !== contOf(b)) === between;
  }).map(([, line]) => pathOf(line, false)).join('');
}

/** The box around a territory's biggest piece: [x, y, width, height]. */
export function boxOf(r) {
  const xs = [];
  const ys = [];
  for (const ring of rings(r)) for (let i = 0; i < ring.length; i += 2) { xs.push(ring[i]); ys.push(ring[i + 1]); }
  const x = Math.min(...xs);
  const y = Math.min(...ys);
  return [x, y, Math.max(...xs) - x, Math.max(...ys) - y];
}

// ------------------------------------------------------------------ battles
// ROLL[attack dice][defence dice][k]: chance that the attacker loses k of the armies at stake.
const ROLL = {};
for (let x = 1; x <= 3; x++) {
  ROLL[x] = {};
  for (let y = 1; y <= 2; y++) {
    const pairs = Math.min(x, y);
    const tally = Array(pairs + 1).fill(0);
    const all = 6 ** (x + y);
    for (let i = 0; i < all; i++) {
      const dice = [];
      for (let k = 0, v = i; k < x + y; k++, v = Math.floor(v / 6)) dice.push(v % 6);
      const a = dice.slice(0, x).sort((p, q) => q - p);
      const d = dice.slice(x).sort((p, q) => q - p);
      let lost = 0;
      for (let k = 0; k < pairs; k++) if (a[k] <= d[k]) lost++;
      tally[lost]++;
    }
    ROLL[x][y] = tally.map((t) => t / all);
  }
}

const LIMIT = 250; // exact up to here; anything bigger is scaled down first
const seen = new Map();
/** The chance that `a` armies take a territory from `d` when they attack to the end. */
export function odds(a, d) {
  const k = Math.max(1, a / LIMIT, d / LIMIT);
  if (k > 1) return odds(Math.max(1, Math.round(a / k)), Math.max(1, Math.round(d / k)));
  if (d <= 0) return 1;
  if (a <= 1) return 0;
  const key = a * 1000 + d;
  let p = seen.get(key);
  if (p === undefined) {
    const x = Math.min(3, a - 1);
    const y = Math.min(2, d);
    const pairs = Math.min(x, y);
    p = ROLL[x][y].reduce((sum, chance, lost) => sum + chance * odds(a - lost, d - (pairs - lost)), 0);
    seen.set(key, p);
  }
  return p;
}

// ------------------------------------------------------------------ cards
/** hand: [[card, kind], …]. Three alike, one of each, or anything with a wild card. */
export function isSet(cards) {
  if (cards.length !== 3) return false;
  const kinds = cards.map(([, kind]) => kind).filter((k) => k !== 'wild');
  return kinds.length < 3 || new Set(kinds).size !== 2;
}

/** The three cards most worth trading, or null: worth most, then land we hold, then keeping wild cards. */
export function bestSet(hand, isMine = () => false, worth = () => 0) {
  let best = null;
  let top = -Infinity;
  for (let a = 0; a < hand.length; a++) {
    for (let b = a + 1; b < hand.length; b++) {
      for (let c = b + 1; c < hand.length; c++) {
        const set = [hand[a], hand[b], hand[c]];
        if (!isSet(set)) continue;
        const score = worth(set) * 10 + (set.some(([id]) => isMine(id)) ? 2 : 0) - set.filter(([, k]) => k === 'wild').length;
        if (score > top) { top = score; best = set.map(([id]) => id); }
      }
    }
  }
  return best;
}

/** What a set pays when values are fixed (they usually rise instead). */
export function fixedValue(cards) {
  const kinds = cards.map(([, k]) => k).filter((k) => k !== 'wild');
  return new Set(kinds).size === kinds.length ? 10 : { foot: 4, horse: 6, cannon: 8 }[kinds[0]];
}

/** Everywhere armies in `from` may move at the end of a turn. */
export function reach(from, owner, linked) {
  const mine = owner(from);
  const got = new Set();
  const todo = [from];
  while (todo.length) {
    for (const n of near(todo.pop())) {
      if (n === from || got.has(n) || owner(n) !== mine) continue;
      got.add(n);
      if (linked) todo.push(n);
    }
    if (!linked) break;
  }
  return got;
}

/** Is a colour so light that marks on it have to be dark? */
export function pale(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  return r * 0.299 + g * 0.587 + b * 0.114 > 165;
}

// ------------------------------------------------------------------ words
export function missionText(m, who) {
  if (!m) return '';
  if (m.kind === 'hunt') return `Knock ${who(m.target)} out of the game yourself`;
  if (m.kind === 'wide') return m.each > 1 ? `Hold ${m.count} territories with at least ${m.each} armies in each` : `Hold ${m.count} territories, anywhere`;
  const names = m.continents.map((c) => (c === '*' ? 'one more continent of your choice' : CONTINENTS[c][0]));
  return `Hold all of ${names.slice(0, -1).join(', ')} and ${names.at(-1)}`;
}

/** How far along a mission is: [[label, have, need], …] */
export function missionProgress(m, pid, map) {
  const mine = IDS.filter((r) => map[r][0] === pid);
  if (!m || m.kind === 'hunt') return [];
  if (m.kind === 'wide') return [['Territories', Math.min(m.count, mine.filter((r) => map[r][1] >= m.each).length), m.count]];
  return m.continents.filter((c) => c !== '*').map((c) => [CONTINENTS[c][0], mine.filter((r) => contOf(r) === c).length, members(c).length]);
}
