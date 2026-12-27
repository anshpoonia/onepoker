// Where everything stands in the city and on the stair, and the little sums the table needs.
// The flat map and the 3D one both read these, so they always line up.
import { GORGE, HIRE, CAMPS, STAIRS, LEDGES } from './data.js';

// ------------------------------------------------------------------ the city, seen from across the gorge
export const BOX = { x: 0, y: 0, w: 1000, h: 524 };
const row = (ids, y, from, to, sag = 0) => Object.fromEntries(ids.map((id, i) => {
  const t = ids.length > 1 ? i / (ids.length - 1) : 0.5;
  return [id, [from + (to - from) * t, y + sag * (1 - (2 * t - 1) ** 2)]];
}));
/** The foot of each building; its sign hangs just below. */
export const SPOT = {
  ...row(Object.keys(CAMPS), 92, 86, 914, 5), ...row(Object.keys(LEDGES), 264, 74, 926, 5), ...row(Object.keys(GORGE), 440, 160, 840, 4),
};
export const SITES = Object.keys(SPOT);
export const isCamp = (id) => id in CAMPS;
export const inGorge = (id) => id in GORGE;
/** How high each part of the city stands above the gorge, and where the mist lies on each of the five mornings. */
export const LEVEL = { camp: 84, ledge: 42, gorge: 0 };
export const MIST = [70, 56, 38, 20, 5];
export const levelOf = (id) => LEVEL[isCamp(id) ? 'camp' : inGorge(id) ? 'gorge' : 'ledge'];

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

// ------------------------------------------------------------------ the stair
export const WELL = { w: 320, h: 564 };
const TOP = 31;
const GAP = 51;
export const stepY = (n) => TOP + n * GAP;
/** Where a stair's landings go: {landing: [x, y]}, with "" for the head of the stair. */
export function landings(stair) {
  const by = {};
  for (const [id, [n]] of Object.entries(STAIRS[stair].landings)) (by[n] ||= []).push(id);
  const out = { '': [WELL.w / 2, stepY(0)] };
  for (const [n, ids] of Object.entries(by)) ids.forEach((id, i) => { out[id] = [WELL.w / 2 + (i - (ids.length - 1) / 2) * (ids.length > 2 ? 62 : 74), stepY(+n)]; });
  return out;
}
/** [from, to] for every way down. */
export const waysOf = (stair) => Object.entries(STAIRS[stair].ways).flatMap(([from, tos]) => tos.map((t) => [from, t]));

// ------------------------------------------------------------------ travel
/** Which symbols are still missing. Rope and mule do for boots; the balloon does for anything. (The server decides; this is for the display.) */
export function short(need, have) {
  const count = (s, k) => s.split(k).length - 1;
  const left = { B: Math.max(0, count(need, 'B') - count(have, 'B')) };
  let bells = Math.max(0, count(have, 'B') - count(need, 'B'));
  let spare = count(have, 'f');
  for (const k of 'rb') {
    const gap = count(need, k) - count(have, k);
    spare += Math.max(0, -gap);
    const use = Math.min(Math.max(0, gap), bells);
    bells -= use;
    left[k] = Math.max(0, gap) - use;
  }
  left.f = Math.max(0, count(need, 'f') - spare - bells);
  return [...'frbB'].map((k) => k.repeat(left[k])).join('');
}
export const hire = (s) => HIRE * s.length;
