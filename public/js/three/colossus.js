// The valley of Colossus: wheat, crags, black bog and pine under a ring of mountains, a giant
// that never got up again, and the machines that did. Everything is made in code. The ground is
// one sheet, trees and wheat are drawn by the hundred in one go, and each piece is one mesh.
import { T, Stage, ease } from './stage.js';
import { Heap, col, place, shade } from './heap.js';
import { craft } from './craft.js';
import { cottage, cuts, land, near, noise, plant, smooth, step, strip, wild } from './land.js';
import { HOMES, MEETINGS, STATIONS } from '../colossus/data.js';
import { BOX, IDS, PLACE, S, STREAMS, at, corners, kindOf, seeded } from '../colossus/map.js';
import { PALE } from '../colossus/art.js';

const STEEL = 'metal:#5a565a';
const LIGHT = 'metal:#b9b2a8';
const BRASS = 'gold:#c49a55';
const LAMP = 'glow:#ffd98a';
const BONE = 'plaster:#ece0c8';
const WOOD = 'plank:#7a5337';
const SKIN = 'plain:#d8b190';

// ===================================================================== the walkers
// Each about 34 wide and 40 tall, feet on the ground, looking towards the reader (−y).
const eyes = (h, x, y, z, r = 1.7) => h.both((s) => h.ball(s * x, y, z, r, LAMP, undefined, undefined, 0));
const WALKERS = {
  reed(h, c) { // a heron
    h.both((s) => h.limb([[s * 5, 3, 21], [s * 7, 9, 11], [s * 6.5, 1, 1.5]], 1.7, STEEL).box(s * 6.5, -1.5, 1, 6, 9, 2, STEEL));
    h.ball(0, 4, 25, 9, c, [1, 1.45, 0.85], [0.18, 0, 0]);
    h.both((s) => h.ball(s * 8, 6, 25.5, 7, shade(c, 0.72), [0.32, 1.5, 0.8], [0.18, 0, 0]));
    h.box(0, 18, 26, 8, 9, 2.4, shade(c, 0.6), [0.35, 0, 0]);
    h.limb([[0, -6, 28], [0, -13, 34], [0, -8, 43]], 2.6, LIGHT);
    h.ball(0, -9.5, 45, 5, c, [0.9, 1.15, 0.9]);
    h.rod([0, -13, 45], [0, -27, 40], 2.3, 0.2, BRASS);
    h.rod([0, -5, 48], [0, 6, 50], 1.3, 0.2, shade(c, 0.6));
    eyes(h, 3.9, -12, 46);
    h.rod([0, 8, 31], [0, 8, 37], 1.8, 2.2, STEEL);
  },
  lamp(h, c) { // a beetle
    for (const [y0, y1] of [[-7, -15], [3, 3], [11, 20]]) h.both((s) => h.limb([[s * 9, y0, 9], [s * 17, y1 * 0.8, 13], [s * 21, y1, 0.5]], 1.5, STEEL));
    h.ball(0, 0, 8, 12, STEEL, [1, 1.3, 0.45]);
    h.both((s) => h.ball(s * 6, 4, 13, 10.5, c, [0.85, 1.35, 0.95], [0, s * 0.35, 0]));
    h.box(0, 4, 21.5, 1.6, 25, 4, shade(c, 0.45));
    h.ball(0, -14, 12, 8, shade(c, 0.6), [1.15, 0.7, 0.8]);
    h.ball(0, -20, 11, 5.5, STEEL, [1.2, 0.9, 0.8]);
    h.rod([0, -22, 14], [0, -31, 23], 1.9, 0.3, BRASS);
    h.both((s) => h.limb([[s * 3, -23, 13], [s * 8, -29, 16], [s * 11, -32, 21]], 0.8, STEEL));
    eyes(h, 4.6, -24, 12, 2);
  },
  high(h, c) { // a ram
    for (const y of [-6, 12]) h.both((s) => h.limb([[s * 6, y, 17], [s * 8.5, y + 2, 9], [s * 8, y, 1]], 2.2, STEEL).box(s * 8, y - 1, 1.2, 5.5, 6, 2.4, 'metal:#2f2b2c'));
    h.ball(0, 4, 23, 11, c, [0.95, 1.4, 0.88]);
    h.box(0, 4, 32.5, 7, 18, 3, shade(c, 0.7));
    h.ball(0, -14, 29, 7, shade(c, 0.86), [0.85, 1.05, 1.05]);
    h.box(0, -21, 25.5, 6, 6, 6, LIGHT, [0.35, 0, 0]);
    h.both((s) => { // horns that curl right round
      let last = null;
      for (let i = 0; i <= 7; i++) {
        const a = 1.9 - i * 0.72;
        const p = [s * (6.5 + i * 0.75), -14 - Math.cos(a) * 7, 29 + Math.sin(a) * 7];
        if (last) h.rod(last, p, 3 - i * 0.28, 2.75 - i * 0.28, 'bark:#8d7050', 6);
        last = p;
      }
    });
    eyes(h, 4.5, -19.5, 31);
    h.rod([0, 13, 31], [0, 14, 39], 2, 2.6, STEEL);
  },
  thorn(h, c) { // a stag
    for (const y of [-6, 11]) h.both((s) => h.limb([[s * 5, y, 19], [s * 6.5, y + 3, 10], [s * 6, y, 0.8]], 1.7, STEEL));
    h.ball(0, 3, 23, 9, c, [0.9, 1.5, 0.88]);
    h.both((s) => h.ball(s * 6.5, -4, 24, 6, shade(c, 0.72), [0.4, 1, 1]));
    h.rod([0, -9, 25], [0, -14, 35], 4.4, 3.2, shade(c, 0.86));
    h.ball(0, -16.5, 37, 5, c, [0.85, 1.2, 0.9]);
    h.rod([0, -19, 36.5], [0, -26, 34], 3, 1.7, LIGHT);
    h.both((s) => {
      h.limb([[s * 2.5, -14, 40], [s * 8, -12, 46], [s * 13, -13, 55]], 1.4, BONE);
      h.rod([s * 8, -12, 46], [s * 15, -14, 47], 1.1, 0.4, BONE).rod([s * 5, -13, 43], [s * 5, -16, 51], 1.1, 0.4, BONE).rod([s * 11, -12.6, 51], [s * 18, -14, 54], 1, 0.3, BONE);
    });
    eyes(h, 3.8, -19, 38.5, 1.5);
    h.rod([0, 10, 30], [0, 11, 37], 1.8, 2.3, STEEL);
  },
  ember(h, c) { // a boar
    for (const y of [-6, 13]) h.both((s) => h.limb([[s * 8, y, 14], [s * 11, y + 1, 7], [s * 10.5, y - 1, 1]], 2.8, STEEL).box(s * 10.5, y - 2, 1.4, 6.5, 7, 2.8, 'metal:#2f2b2c'));
    h.ball(0, 5, 19, 13, c, [1, 1.3, 0.88]);
    for (let i = 0; i < 6; i++) h.box(0, -9 + i * 5.2, 30.5 - Math.abs(i - 2) * 0.9, 3, 4, 6, shade(c, 0.5), [-0.3, 0, 0]);
    h.ball(0, -13, 19, 9.5, shade(c, 0.84), [1, 1, 0.95]);
    h.rod([0, -18, 17], [0, -28, 13.5], 5.6, 4.2, LIGHT, 8);
    h.ball(0, -28.5, 13.4, 4, 'plain:#7d5b52', [1, 0.4, 1]);
    h.both((s) => {
      h.rod([s * 4.5, -22, 12], [s * 9, -28, 13], 1.7, 1.4, BONE).rod([s * 9, -28, 13], [s * 10, -29, 21], 1.4, 0.2, BONE);
      h.rod([s * 6, -10, 26], [s * 10, -9, 34], 2.6, 0.3, shade(c, 0.55), 4);
    });
    eyes(h, 5.6, -20.5, 21.5, 1.9);
    h.both((s) => h.rod([s * 5, 15, 27], [s * 6, 17, 36], 1.9, 2.4, STEEL));
  },
  wind(h, c) { // a hare
    h.both((s) => {
      h.ball(s * 8, 9, 12, 8, shade(c, 0.8), [0.5, 1.15, 1.15], [0.4, 0, 0]);
      h.limb([[s * 9, 15, 9], [s * 10, 19, 4], [s * 9.5, 3, 1.4]], 1.8, STEEL);
      h.limb([[s * 5, -6, 15], [s * 6, -10, 8], [s * 5.5, -11, 1]], 1.6, STEEL).box(s * 5.5, -13, 1, 4, 7, 2, STEEL);
    });
    h.ball(0, 4, 18, 9.5, c, [0.9, 1.4, 0.92], [-0.35, 0, 0]);
    h.ball(0, 18, 15, 3.6, BONE, undefined, undefined, 0);
    h.ball(0, -10, 28, 6.8, c, [0.92, 1.1, 0.95]);
    h.ball(0, -16.5, 26, 3.2, LIGHT, undefined, undefined, 0);
    h.both((s) => h.ball(s * 3.6, -5, 42, 5, shade(c, 0.9), [0.55, 0.36, 2.3], [-0.25, s * 0.16, 0]).ball(s * 3.7, -6.6, 42, 3.4, 'plain:#d9b0a4', [0.5, 0.3, 2.4], [-0.25, s * 0.16, 0], 0));
    eyes(h, 4.4, -14.5, 29.5);
  },
};
/** Every nation's machines are armed the same way: a gun over the shoulders and the colours at the back. */
const MOUNT = { reed: [0, 5, 32], lamp: [0, 7, 25], high: [0, 6, 34], thorn: [0, 4, 31], ember: [0, 7, 31], wind: [0, 6, 27] };
const flagOf = (c) => `flag:#${col(c).getHexString()}`;
function arms(h, people, c, pale) {
  const [x, y, z] = MOUNT[people];
  h.rod([x, y, z - 3], [x, y, z + 1.5], 5.4, 4.6, STEEL, 8).box(x, y - 1, z + 3, 8.4, 7, 4.2, shade(c, 0.6));
  h.both((s) => h.rod([x + s * 2.3, y - 3, z + 3.4], [x + s * 2.3, y - 19, z + 5], 1.25, 1.05, 'metal:#2f2b2c', 7).rod([x + s * 2.3, y - 18, z + 4.9], [x + s * 2.3, y - 20.5, z + 5.2], 1.8, 1.8, STEEL, 7));
  h.box(x, y - 6, z + 4.6, 10.5, 1.3, 6.6, LIGHT, [0.16, 0, 0]).ball(x, y - 6.9, z + 6.2, 1.1, LAMP, undefined, undefined, 0);
  h.rod([x + 4, y + 7, z - 3], [x + 4, y + 9, z + 25], 0.7, 0.6, WOOD, 5).ball(x + 4, y + 9, z + 25.6, 1.2, BRASS, undefined, undefined, 0);
  h.box(x + 11, y + 8.8, z + 20.5, 13, 0.5, 8, flagOf(c)).box(x + 11, y + 8.4, z + 20.5, 13, 0.4, 2, pale ? 'flag:#5a4a3c' : 'flag:#ece0c8');
}
function leader(h, c, pale) {
  h.rod([0, 0, 0], [0, 0, 2.6], 11.5, 10.8, shade(c, 0.55), 16);
  h.rod([0, 0, 2.6], [0, 0, 21], 7.6, 3.2, c, 9);
  h.rod([0, 0, 17], [0, 0, 22], 5.4, 2.6, shade(c, 0.7), 9);
  h.both((s) => h.rod([s * 3.4, -1, 18], [s * 7, -5, 13], 1.9, 1.4, shade(c, 0.8)));
  h.ball(0, -0.6, 25.5, 4, SKIN);
  h.rod([0, 0, 27], [0, 0, 28], 6.2, 6, 'cloth:#33292b', 10).rod([0, 0, 28], [0, 0, 32], 3.8, 3.2, 'cloth:#33292b', 10);
  h.rod([8.4, -5, 2], [8.4, -5, 45], 0.95, 0.95, WOOD);
  h.box(17, -5, 38.5, 16, 0.6, 12, flagOf(c)).box(17, -5.5, 38.5, 16, 0.4, 2.6, pale ? 'flag:#5a4a3c' : 'flag:#ece0c8');
  h.ball(8.4, -5, 46, 1.9, BRASS, undefined, undefined, 0);
}
function worker(h) { // white: each one is tinted when it's put down
  h.rod([0, 0, 0], [0, 0, 1.6], 5.4, 5, '#ffffff', 10).rod([0, 0, 1.6], [0, 0, 9.5], 4.3, 1.9, '#ffffff', 10).ball(0, 0, 12, 3.4, '#ffffff');
}

// ===================================================================== buildings, goods, strangers
const roof = (h, x, y, z, w, d, up, color) => { // a gable, ridge along x
  const [a, b, e, f] = [[x - w / 2, y - d / 2, z], [x + w / 2, y - d / 2, z], [x + w / 2, y + d / 2, z], [x - w / 2, y + d / 2, z]];
  const [r, s] = [[x - w / 2, y, z + up], [x + w / 2, y, z + up]];
  h.tri(a, b, s, color); h.tri(a, s, r, color); h.tri(e, f, r, color); h.tri(e, r, s, color); h.tri(f, a, r, color); h.tri(b, e, s, color);
};
const BUILD = {
  bell(h, c) {
    h.box(0, 0, 11, 13, 12, 22, 'stone:#cbb896').box(0, 0, 22.7, 15, 14, 1.6, 'stone:#8d7a60');
    h.both((s) => h.both((t) => h.box(s * 5.4, t * 4.8, 28, 2.2, 2.2, 10, 'stone:#cbb896')));
    h.rod([0, 0, 25], [0, 0, 31], 4.4, 2, BRASS, 10);
    h.rod([0, 0, 33], [0, 0, 46], 10.8, 0.3, c, 4).ball(0, 0, 46.5, 1.4, BRASS, undefined, undefined, 0);
    h.box(0, -6.3, 5, 4.6, 0.8, 9, 'plank:#4c3425');
  },
  smithy(h, c) {
    h.box(0, 0, 7, 24, 15, 14, 'stone:#8f7f74');
    roof(h, 0, 0, 14, 26, 18, 9, c);
    h.box(8, 3, 20, 5.5, 5.5, 18, 'brick:#8a5a48').box(8, 3, 29.5, 6.8, 6.8, 1.8, 'stone:#4d4340');
    h.box(-4, -7.7, 6, 9, 0.8, 10, 'fire:#ff8a36').box(-4, -10.5, 3, 7, 3, 2.4, STEEL).box(-4, -10.5, 1.2, 3, 2.4, 2.4, WOOD);
  },
  mill(h, c) {
    h.rod([0, 0, 0], [0, 0, 25], 9.2, 5.8, 'plaster:#e2d4b8', 8).rod([0, 0, 25], [0, 0, 34], 7.2, 0.6, c, 8);
    h.box(0, -7.4, 5.5, 4.6, 2, 9, 'plank:#4c3425');
    h.rod([0, -4, 27], [0, -10, 27], 1.4, 1.4, WOOD).box(3.6, -7.2, 15, 2, 0.6, 2.6, LAMP);
  },
  depot(h, c) {
    for (let i = 0; i <= 8; i++) {
      const a = (Math.PI * i) / 8;
      h.box(Math.cos(a) * 11.5, 0, 6 + Math.sin(a) * 11.5, 5.4, 19, 3.6, i % 2 ? c : shade(c, 0.75), [0, Math.PI / 2 - a, 0]);
    }
    h.both((s) => h.box(s * 11.8, 0, 3, 3.6, 19, 6, 'stone:#8d8378'));
    h.box(0, 4, 8, 19, 1, 15, 'coal:#1c1514');
    h.both((s) => h.box(s * 4, -9, 0.9, 1.4, 20, 1.6, LIGHT));
    for (let i = 0; i < 5; i++) h.box(0, -17 + i * 4, 0.4, 13, 1.8, 0.8, WOOD);
  },
};
/** A windmill's sails, about their own axle. */
function sails(h) {
  for (let i = 0; i < 4; i++) {
    const a = 0.5 + (i * Math.PI) / 2;
    h.box(Math.cos(a) * 9.5, 0, Math.sin(a) * 9.5, 17, 0.9, 1.3, WOOD, [0, -a, 0]);
    h.box(Math.cos(a) * 11 - Math.sin(a) * 2.4, -0.2, Math.sin(a) * 11 + Math.cos(a) * 2.4, 13, 0.5, 4.4, 'cloth:#efe4cb', [0, -a, 0]);
  }
  h.ball(0, -0.6, 0, 1.8, BRASS);
}
const GOOD = {
  iron(h) { for (const [x, y, z] of [[-4.5, 1.5, 2], [4.5, 1.5, 2], [0, 0, 6]]) h.add(new T.CylinderGeometry(3.6, 5, 3.8, 4).rotateY(Math.PI / 4).rotateX(Math.PI / 2).scale(1.35, 0.85, 1), x ? 'metal:#93a4b0' : 'metal:#b7c5cd', place(x, y, z, [0, 0, 0])); },
  peat(h) { for (const [x, y, z, t] of [[-4, 1, 2, 0.2], [4.6, 0, 2, -0.25], [0, 0.5, 6, 0.1], [0.5, 0, 9.8, -0.4]]) h.box(x, y, z, 9, 7, 3.8, z > 5 ? 'earth:#6b4732' : 'earth:#523626', [0, 0, t]); },
  timber(h) { for (const [y, z] of [[-3.4, 2.8], [3.4, 2.8], [0, 7.6]]) { h.rod([-9, y, z], [9, y, z], 2.9, 2.9, 'bark:#96663f', 8); h.both((s) => h.rod([s * 9, y, z], [s * 9.4, y, z], 2.4, 2.4, 'plank:#e2bd8c', 8)); } },
  grain(h) {
    for (const [x, y, t] of [[-4.5, 1, -0.16], [4.5, 1, 0.16], [0, -2.5, 0]]) {
      h.rod([x, y, 0], [x + t * 6, y, 6], 3.6, 1.7, 'thatch:#c99b3e', 7).rod([x + t * 6, y, 6], [x + t * 12, y, 13], 1.7, 4.4, 'thatch:#e8c263', 7).rod([x + t * 5, y, 5.4], [x + t * 6.5, y, 7], 2.3, 2.3, 'cloth:#8a5b30', 7);
    }
  },
};
function stranger(h) { // a covered cart with a lantern out: somebody to talk to
  h.box(0, 0, 6, 17, 10, 3, WOOD);
  for (let i = 0; i <= 6; i++) { const a = (Math.PI * i) / 6; h.box(0, Math.cos(a) * 5.2, 7.5 + Math.sin(a) * 6.6, 15, 3.5, 1.6, i % 2 ? 'cloth:#f2e8d2' : 'cloth:#dccdb0', [Math.PI / 2 - a, 0, 0]); }
  h.both((s) => h.rod([s * 5.4, -5.4, 4], [s * 5.4, -6.6, 4], 4, 4, 'plank:#4c3425', 10).rod([s * 5.4, -6.6, 4], [s * 5.4, -7, 4], 1.3, 1.3, BRASS, 6));
  h.rod([9, -3, 7], [15, -3, 3.5], 0.9, 0.9, WOOD);
  h.rod([-9, -4, 6], [-9, -4, 17], 0.7, 0.7, WOOD).ball(-9, -5, 16, 2.6, LAMP, undefined, undefined, 0);
}

// ===================================================================== the country
const PI = Math.PI;
const RIM = S * 0.866; // from the middle of a hex to its side
const CELLS = [...IDS.map((id) => [id, kindOf(id), ...at(id)]), ...Object.keys(HOMES).map((id) => [id, 'home', ...at(id)])];
const across = (dx, dy) => Math.max(Math.abs(dx), Math.abs(dx) * 0.5 + Math.abs(dy) * 0.866);
/** Which hex a spot is in (or nearest to), and how far inside its edge that is. */
const cellAt = (x, y) => { let best = null; let m = 1e9; for (const c of CELLS) { const d = across(x - c[2], y - c[3]); if (d < m) { m = d; best = c; } } return [best, RIM - m]; };
const inner = (x, y, m = 0) => across(x, y) < RIM - m;
const RIVERS = STREAMS.map((r) => smooth(r, 7));
const RIVER = RIVERS.flat();
const MID = [BOX.x + BOX.w / 2, BOX.y + BOX.h / 2];
const busy = (dx, dy) => (dx / 40) ** 2 + ((dy - PLACE.pieces + 2) / 25) ** 2; // less than 1 where pieces stand

/** How high the country is at a spot of the map. Level wherever a piece may stand, and along every border. */
function height(x, y) {
  const [c, e] = cellAt(x, y);
  const river = near(RIVER, x, y);
  const bed = river < 13 ? -5.5 * step(12.5, 4.5, river) : 0;
  if (e < 0) { // outside: foothills, and mountains to the north
    const up = (MID[1] - y) / (BOX.h / 2);
    const side = Math.abs(x - MID[0]) / (BOX.w / 2);
    const tall = 26 + 210 * step(0.55, 1.5, up) + 120 * step(0.9, 1.7, side) * step(-1.2, 0.3, up);
    return step(8, 330, -e) * tall * (0.15 + 1.35 * wild(x * 1.35 + 60, y * 1.35)) + step(4, 50, -e) * 8 * noise(x / 26, y / 26) + bed;
  }
  const lift = step(3, 19, e) * step(0.95, 1.7, busy(x - c[2], y - c[3]));
  const n = noise(x / 15, y / 15);
  if (c[1] === 'lake') return -7 * step(1, 13, e + (n - 0.5) * 7);
  return { hills: 17, woods: 6, field: 1.6, bog: 2.4, village: 2, heart: 5, home: 0 }[c[1]] * lift * (0.3 + n) + bed;
}

const TONES = { field: '#c6a955', hills: '#8e8a72', woods: '#5f7646', bog: '#665f46', village: '#a89c6c', lake: '#8b8a6c', heart: '#6d5a49', home: '#8b9463', wild: '#647a49' };
const tone = Object.fromEntries(Object.entries({ ...TONES, straw: '#d3bb72', green: '#87955a', rock: '#8f867b', scree: '#a0968a', snow: '#eef0f0', bank: '#9b8d69', lane: '#b7a07a', ash: '#4d423b', moss: '#5b6544' }).map(([k, v]) => [k, new T.Color(v)]));
function paint(x, y, z, c) {
  const [u, v] = [noise(x / 17, y / 17), noise(x / 17 + 40, y / 17)];
  const [cell, e] = cellAt(x + (u - 0.5) * 13, y + (v - 0.5) * 13); // borders wander a little, as they do
  const n = noise(x / 34 + 7, y / 34);
  const kind = e < 0 ? 'wild' : cell[1];
  let made = 'grass';
  c.copy(tone[kind]);
  if (kind === 'wild') {
    c.lerp(tone.green, n * 0.6);
    const w = wild(x * 0.7, y * 0.7 + 300);
    if (w > 0.56) c.lerp(tone.straw, Math.min(0.55, (w - 0.56) * 4)); else if (w < 0.42) c.lerp(tone.woods, Math.min(0.8, (0.42 - w) * 6));
    if (z > 46) c.lerp(tone.scree, Math.min(1, (z - 46) / 34));
    if (z > 62) made = 'rock';
    if (z > 128 + n * 40) { c.copy(tone.snow); made = 'snow'; }
  } else if (kind === 'field') { if (e < 6) c.copy(tone.green); else { made = 'rows'; c.lerp(tone.straw, n); } }
  else if (kind === 'hills') { if (z > 5 || n > 0.56) { made = 'rock'; c.lerp(tone.rock, 0.8); } }
  else if (kind === 'bog') { c.lerp(tone.moss, n); made = n > 0.6 ? 'grass' : 'earth'; }
  else if (kind === 'village') { if (n > 0.42 && e > 9) { c.copy(tone.lane); made = 'earth'; } }
  else if (kind === 'lake') made = 'sand';
  else if (kind === 'heart') { c.lerp(tone.ash, step(30, 8, Math.hypot(x - cell[2], y - cell[3] + 12)) * 0.9); made = 'earth'; }
  const river = near(RIVER, x, y);
  if (river < 14) { c.lerp(tone.bank, step(14, 8, river)); if (river < 10) made = 'sand'; }
  return made;
}

/** Spots round the edge of a hex that never get in the way of a piece, a cart or a building. */
function rims(id, rnd, n, room, margin, gap = 1.5) {
  const taken = [[0, PLACE.pieces - 4, 33, 19], [0, PLACE.goods, 34, 11]];
  if (kindOf(id) !== 'lake') taken.push([PLACE.building[0], PLACE.building[1], 13, 12]);
  if (MEETINGS.includes(id)) taken.push([PLACE.stranger[0], PLACE.stranger[1], 13, 11]);
  if (STATIONS.includes(id)) taken.push([0, -40, 15, 13]);
  const out = [];
  const [cx, cy] = at(id);
  for (let tries = 0; out.length < n && tries < 420; tries++) {
    const [x, y] = [(rnd() - 0.5) * 2 * S, (rnd() - 0.5) * 2 * S];
    if (!inner(x, y, margin) || taken.some(([bx, by, rx, ry]) => ((x - bx) / (rx + room * 0.6)) ** 2 + ((y - by) / (ry + room * 0.6)) ** 2 < 1)) continue;
    if (out.some(([u, v]) => Math.hypot(u - x, v - y) < room * gap) || near(RIVER, cx + x, cy + y) < 13) continue;
    out.push([x, y]);
  }
  return out.sort((p, q) => p[1] - q[1]);
}

const HOUSE = [['plaster:#eadcc0', 'thatch:#b08d52'], ['plaster:#e2cfae', 'slate:#9a5a44'], ['stone:#b9ab93', 'slate:#7d5a50'], ['plaster:#efe4cc', 'slate:#86604c']];
function mine(h) { // a way into the hill, and a cart
  h.both((s) => h.box(s * 4.6, 0, 5, 1.6, 2, 10, WOOD)).box(0, 0, 10.6, 12, 2.4, 1.6, WOOD).box(0, 1.4, 5, 8.4, 1, 10, 'coal:#120e0d');
  h.both((s) => h.box(s * 2, -7, 0.8, 0.7, 15, 0.8, LIGHT)); for (let i = 0; i < 5; i++) h.box(0, -13 + i * 3.4, 0.3, 6.6, 1.2, 0.6, WOOD);
  h.box(0, -8, 3.6, 5.4, 6.4, 3.4, STEEL).ball(-0.8, -8.6, 5.6, 1.9, 'metal:#93a4b0', undefined, undefined, 0).ball(1.2, -7, 5.6, 1.7, 'metal:#b7c5cd', undefined, undefined, 0);
  h.rod([5.8, -1.4, 11], [5.8, -2.6, 11], 0.3, 0.3, STEEL).ball(5.8, -3, 9.8, 1.1, LAMP);
}
const DETAIL = { // what isn't simply planted
  hills(h, id, cx, cy, rnd) { const [q] = rims(id, rnd, 1, 9, 14); if (q) { const m = new Heap(); mine(m); h.put(m, place(cx + q[0], -cy - q[1], height(cx + q[0], cy + q[1]) - 0.5, [0, 0, (rnd() - 0.5) * 0.5])); } },
  field(h, id, cx, cy, rnd) {
    for (const [x, y] of rims(id, rnd, 3, 8, 13)) { const z = height(cx + x, cy + y); h.rod([cx + x - 3, -cy - y, z + 3], [cx + x + 3, -cy - y, z + 3], 3.3, 3.3, 'thatch:#d2ac52', 14).rod([cx + x - 3.05, -cy - y, z + 3], [cx + x + 3.05, -cy - y, z + 3], 2, 2, 'thatch:#b98f3c', 14); }
  },
  bog(h, id, cx, cy, rnd) {
    for (const [x, y] of rims(id, rnd, 3, 7, 12)) { const z = height(cx + x, cy + y); for (let i = 0; i < 3; i++) h.box(cx + x, -cy - y, z + 1.2 + i * 2.4, 9 - i * 1.6, 6.4 - i, 2.3, i % 2 ? 'earth:#5d3f2c' : 'earth:#4b3223', [0, 0, i * 0.5]); }
    for (const [x, y] of rims(id, rnd, 2, 7, 12)) { const z = height(cx + x, cy + y); h.limb([[cx + x, -cy - y, z], [cx + x + 1, -cy - y, z + 9], [cx + x + 4, -cy - y, z + 16]], 1.1, 'bark:#5d5148').rod([cx + x + 1, -cy - y, z + 8], [cx + x - 5, -cy - y + 1, z + 14], 0.7, 0.2, 'bark:#5d5148', 5); }
  },
  village(h, id, cx, cy, rnd, smoke) {
    rims(id, rnd, 6, 10, 14, 1.35).forEach(([x, y], i) => {
      const [wall_, roof_] = HOUSE[Math.floor(rnd() * 4)];
      const k = 1.16 + rnd() * 0.3;
      const turn = (rnd() - 0.5) * 0.7;
      const z = height(cx + x, cy + y) - 0.4;
      h.put(cottage(k, wall_, roof_), place(cx + x, -cy - y, z, [0, 0, turn]));
      if (i % 2 === 0) smoke.push([cx + x + Math.cos(turn) * 3.1 * k, -cy - y + Math.sin(turn) * 3.1 * k, z + 12 * k]);
    });
  },
  lake(h, id, cx, cy, rnd) {
    for (const [x, y] of rims(id, rnd, 3, 8, 16)) { h.add(new T.CircleGeometry(3 + rnd() * 1.4, 12), 'leaf:#64853f', place(cx + x, -cy - y, -0.55, [0, 0, rnd() * 6])); h.ball(cx + x + 0.6, -cy - y, 0.1, 0.9, 'plain:#f3dfe4', [1, 1, 0.7]); }
  },
  heart(h, id, cx, cy) { colossus(h, cx, -cy + 15); },
};

/** The giant itself, on its side where it fell, half under the earth. */
function colossus(h, x, y) {
  const rust = ['plate:#94603f', 'plate:#7f5038', 'plate:#a27049', 'plate:#6f4937'];
  const P = (dx, dy, dz) => [x + dx, y + dy, dz];
  const hull = new T.IcosahedronGeometry(27, 2);
  const p = hull.attributes.position;
  for (let i = 0; i < p.count; i += 3) { // plate by plate
    const f = [0, 1, 2].map((j) => [p.getX(i + j) * 1.2, p.getY(i + j) * 0.86, p.getZ(i + j) * 0.98]);
    const v = f.map(([a, b, c]) => [x + a * 0.985 - c * 0.17, y + b, 11 + a * 0.17 + c * 0.985]);
    const g = Math.abs(f[0][0] + f[1][0] + f[2][0]);
    h.tri(...v, shade(g < 13 ? 'plate:#59443a' : rust[(i / 3) % 4], 0.92 + ((i * 7) % 5) * 0.04));
  }
  hull.dispose();
  h.rod(P(9, -19, 21), P(10, -27, 20), 9.5, 8.4, STEEL, 12).rod(P(10, -26.5, 20), P(10.1, -28.2, 19.8), 6.6, 6.2, LAMP, 12); // the eye, still lit
  h.rod(P(-13, -17, 24), P(-14, -23, 23.5), 5.4, 4.6, STEEL, 10).rod(P(-14, -23, 23.5), P(-14, -23.8, 23.4), 3.4, 3.2, 'coal:#2a2020', 10);
  const leg = (pts, r) => { for (let i = 1; i < pts.length; i++) h.rod(P(...pts[i - 1]), P(...pts[i]), r, r * 0.8, rust[i % 4], 8); pts.slice(1, -1).forEach((q) => h.ball(...P(...q), r * 1.35, STEEL)); };
  leg([[-22, -4, 20], [-39, -10, 33], [-46, -22, 0]], 5.2);
  leg([[24, 8, 22], [38, 14, 44], [48, 4, 58]], 5);
  h.both((s) => h.rod(P(48, 4, 58), P(52 + s * 3, -2 + s * 5, 65), 2.6, 0.5, LIGHT, 5));
  leg([[14, 16, 24], [22, 26, 34], [12, 34, 1]], 4.4);
  h.rod(P(-9, 8, 34), P(-13, 11, 53), 4.6, 5.6, STEEL, 9).rod(P(3, 11, 35), P(5, 15, 47), 3.6, 4.4, STEEL, 9);
  for (const [dx, dy, r] of [[-30, -14, 10], [-16, -24, 9], [2, -27, 8], [22, -24, 9], [33, -9, 10], [30, 12, 9], [-32, 8, 9]]) h.ball(...P(dx, dy, -1), r, shade('earth:#6f5a45', 0.9 + (r % 3) * 0.08), [1.3, 0.9, 0.55]);
  for (const [dx, dy, dz, r] of [[-4, -10, 36, 6], [15, 4, 36, 7], [-24, 3, 26, 5]]) h.ball(...P(dx, dy, dz), r, 'grass:#61744a', [1.3, 1, 0.35], [0, dx * 0.02, 0]);
}

function station(h, cx, cy) {
  const y = -cy + 38;
  for (let i = 0; i <= 8; i++) { const a = (PI * i) / 8; h.box(cx + Math.cos(a) * 11, y + 1, 5 + Math.sin(a) * 10, 4.6, 9, 3.2, i % 2 ? 'stone:#b3a796' : 'stone:#988c7c', [0, PI / 2 - a, 0]); }
  h.both((s) => h.box(cx + s * 11, y + 1, 2, 4, 9, 6, 'stone:#988c7c'));
  h.box(cx, y + 5, 6, 18, 1, 14, 'coal:#120e0d');
  h.both((s) => h.box(cx + s * 4, y - 7, 1.6, 1.1, 17, 1.1, LIGHT));
  for (let i = 0; i < 5; i++) h.box(cx, y - 14 + i * 3.6, 0.7, 12, 1.7, 0.9, WOOD);
  h.rod([cx + 15, y - 6, 0], [cx + 15, y - 6, 17], 0.6, 0.5, STEEL, 8).box(cx + 15, y - 6, 18, 2.4, 2.4, 3, LAMP).box(cx + 15, y - 6, 20, 3.4, 3.4, 0.8, STEEL);
}

// ===================================================================== the view
const DAY = ['alpine', 'golden', 'dusk'];
export class View extends Stage {
  constructor(host, opts) {
    super(host, { bleed: true, breeze: true, mood: 'alpine', ...opts });
    this.world = new T.Group();
    this.scene.add(this.world);
    this.paintwork = craft({ envMapIntensity: 1, damp: 0.6 });
    this.earth = craft({ envMapIntensity: 0.35, clouds: 0.32, damp: 0 });
    this.scenery = craft({ envMapIntensity: 0.5, clouds: 0.28 });
    this.wet = craft({ envMapIntensity: 1.25, clouds: 0.18, damp: 0 });
    this.shapes = new Map();
    this.standing = new Map();
    this.turning = [];
    this._country();
    this.homes = null;
    const h = new Heap(true);
    worker(h);
    this.crowd = new T.InstancedMesh(h.geometry(), this.paintwork, 60);
    this.crowd.castShadow = this.crowd.receiveShadow = true;
    this.crowd.frustumCulled = false;
    this.crowd.count = 0;
    this.crowd.setColorAt(0, new T.Color(1, 1, 1));
    this.ring = new T.Mesh(new T.TorusGeometry(18, 1.4, 8, 40), new T.MeshBasicMaterial({ color: new T.Color('#ffe0a0').multiplyScalar(2.2) }));
    this.ring.visible = false;
    this.world.add(this.crowd, this.ring);
  }

  _country() {
    const many = this.level > 2 ? 1 : this.level > 1 ? 0.7 : 0.4;
    const [x0, x1, y0, y1] = [BOX.x, BOX.x + BOX.w, BOX.y, BOX.y + BOX.h];
    this.world.add(land(cuts(x0 - 900, x1 + 900, x0 - 40, x1 + 40, 5.5, 40), cuts(y0 - 760, y1 + 520, y0 - 60, y1 + 30, 5.5, 36), height, paint, this.earth));
    const water = new Heap();
    const bits = new Heap();
    const smoke = [];
    const grow = { farfir: [], faroak: [], fir: [], oak: [], pine: [], bush: [], wheat: [], reeds: [], crag: [], rock: [] };
    const put = (kind, x, y, k, rnd) => grow[kind].push([x, y, k, rnd() * 6.3, 0.9 + rnd() * 0.25]);
    const mist = [];
    for (const id of IDS) {
      const [cx, cy] = at(id);
      const kind = kindOf(id);
      const rnd = seeded(id);
      const each = (n, room, margin, fn, gap) => rims(id, rnd, Math.round(n), room, margin, gap).forEach(([x, y], i) => fn(cx + x, cy + y, i));
      DETAIL[kind]?.(bits, id, cx, cy, rnd, smoke);
      if (STATIONS.includes(id)) station(bits, cx, cy);
      if (kind === 'woods') each(34 * many, 4.4, 8, (x, y, i) => put(i % 5 === 4 ? 'oak' : i % 4 === 2 ? 'pine' : 'fir', x, y, 0.66 + rnd() * 0.44, rnd), 1.3);
      if (kind === 'hills') { each(5, 10, 14, (x, y) => put('crag', x, y, 0.8 + rnd() * 0.7, rnd), 1.3); each(8 * many, 5, 9, (x, y, i) => put(i % 3 ? 'rock' : 'fir', x, y, 0.5 + rnd() * 0.3, rnd)); }
      if (kind === 'field') for (let v = -50; v <= 50; v += 6.4) for (let u = -50; u <= 50; u += many > 0.9 ? 4.6 : 7.5) { // in rows, where nothing else goes
        const [x, y] = [u * 0.86 - v * 0.52 + (rnd() - 0.5) * 1.6, u * 0.52 + v * 0.86 + (rnd() - 0.5) * 1.6];
        const free = inner(x, y, 11) && busy(x, y) > 1.15 && Math.abs(y - PLACE.goods) + Math.abs(x) * 0.3 > 17 && Math.hypot(x - PLACE.building[0], y - PLACE.building[1]) > 17 && !(MEETINGS.includes(id) && Math.hypot(x - PLACE.stranger[0], y - PLACE.stranger[1]) < 16) && !(STATIONS.includes(id) && Math.hypot(x, y + 40) < 20);
        if (free && near(RIVER, cx + x, cy + y) > 13) put('wheat', cx + x, cy + y, 1 + rnd() * 0.3, rnd);
      }
      if (kind === 'bog') { each(16 * many, 5, 9, (x, y) => put('reeds', x, y, 0.8 + rnd() * 0.4, rnd)); for (const [a, b] of [[-24, 16], [26, -4], [0, -34], [18, 30]]) water.add(new T.CircleGeometry(8 + rnd() * 6, 18), 'water:#37483d', place(cx + a, -cy - b, 0.45, [0, 0, rnd()], [1.3, 0.75, 1])); mist.push([cx - 14, -cy + 8, 5], [cx + 20, -cy - 12, 5]); }
      if (kind === 'lake') { const hex = new T.CircleGeometry(S, 6, PI / 6); water.add(hex, 'water:#3b7284', place(cx, -cy, -1, [0, 0, 0])); each(7 * many, 6, 4, (x, y) => put('reeds', x, y, 0.8 + rnd() * 0.4, rnd)); }
      if (kind === 'village') each(5, 5, 8, (x, y, i) => put(i % 2 ? 'bush' : 'oak', x, y, 0.5 + rnd() * 0.25, rnd));
      if (kind === 'heart') each(6, 6, 8, (x, y) => put('rock', x, y, 0.6 + rnd() * 0.5, rnd));
    }
    for (const r of RIVERS) strip(water, r, 0, 17, -1.6, 'water:#447a8b');
    // the country beyond
    const rnd = seeded('beyond');
    for (let i = 0; i < 5200 * many; i++) {
      const [x, y] = [x0 - 520 + rnd() * (BOX.w + 1040), y0 - 430 + rnd() * (BOX.h + 640)];
      const e = cellAt(x, y)[1];
      if (e > -12 || noise(x / 66 + 20, y / 66) < 0.44 || near(RIVER, x, y) < 16) continue;
      const z = height(x, y);
      if (z > 92) { if (rnd() < 0.1) put('crag', x, y, 1 + rnd(), rnd); continue; }
      put(z > 34 || noise(x / 90, y / 90 + 8) > 0.5 ? 'farfir' : 'faroak', x, y, 0.7 + rnd() * 0.6, rnd);
    }
    for (const [kind, spots] of Object.entries(grow)) plant(this.world, this.scenery, kind, spots, height);
    const w = new T.Mesh(water.geometry(), this.wet);
    const b = new T.Mesh(bits.geometry(), this.scenery);
    w.receiveShadow = b.castShadow = b.receiveShadow = true;
    this.world.add(w, b);
    if (smoke.length) this.air('smoke', smoke, { each: 6, life: 7, size: 3, grow: 3, drift: [2.4, 1.2, 4.6], scatter: 3, color: '#cfc8c0', alpha: 0.4 }, this.world);
    if (mist.length) this.air('steam', mist, { each: 5, life: 16, size: 21, grow: 1.7, drift: [1.2, 0.3, 0.25], scatter: 18, color: '#cfd6cc', alpha: 0.13 }, this.world);
    const far = Array.from({ length: 9 }, (_, i) => [x0 - 200 + i * (BOX.w + 400) / 8, -(y0 - 190 - (i % 3) * 60), 50 + (i % 2) * 30]);
    this.air('steam', far, { each: 3, life: 40, size: 120, grow: 1.5, drift: [3, 0, 0], scatter: 30, color: '#e6ecf0', alpha: 0.2 }, this.world);
    const [hx, hy] = at('e5');
    this.air('smoke', [[hx - 13, -hy + 26, 54], [hx + 5, -hy + 30, 48]], { each: 9, life: 9, size: 6, grow: 3.4, drift: [4, 2, 7], scatter: 5, color: '#4c4542', alpha: 0.55 }, this.world);
    this.air('ember', { box: [hx - 30, -hy - 10, 6, hx + 30, -hy + 34, 40], n: 26 }, { life: 4, size: 1.3, drift: [2, 1, 9], scatter: 8, color: '#ff9a4a', power: 3, alpha: 0.9 }, this.world);
    this.air('mote', { box: [x0, -y1, 14, x1, -y0, 90], n: 80 }, { size: 1.3, scatter: 26, color: '#fff0cc', power: 1.5, alpha: 0.4 }, this.world);
  }

  /** Each nation's camp: a paved hex behind a low wall, with a tower and its colours at every corner. */
  _homes(on, colours) {
    if (this.homes) this.drop(this.homes);
    const h = new Heap();
    for (const [id, spot] of Object.entries(HOMES)) {
      if (!spot) continue;
      const [cx, cy] = at(id);
      const c = on[id] ? colours[on[id]] : '#6b625a';
      const lid = (r, z0, z1, color) => h.add(new T.CylinderGeometry(r, r, z1 - z0, 6).rotateX(PI / 2), color, place(cx, -cy, (z0 + z1) / 2, [0, 0, 0]));
      lid(S * 0.88, -8, 0.2, 'stone:#8c8172');
      if (!on[id]) { for (const [x, y] of corners([cx, cy], S * 0.8)) h.box(x, -y, 2, 5, 5, 5, 'stone:#7c7266', [0, 0, x]); continue; }
      lid(S * 0.8, 0.2, 0.6, shade(`paving:${c}`, 0.8));
      const pts = corners([cx, cy], S * 0.82);
      pts.forEach(([x, y], i) => {
        const [u, v] = pts[(i + 1) % 6];
        const l = Math.hypot(u - x, v - y);
        const turn = Math.atan2(-(v - y), u - x);
        if (i !== 2 && i !== 3) h.box((x + u) / 2, -(y + v) / 2, 3, l, 2.6, 6, 'stone:#a39786', [0, 0, turn]); // the side facing you is open
        h.rod([x, -y, 0], [x, -y, 15], 4.6, 3.9, 'stone:#b0a392', 12).rod([x, -y, 15], [x, -y, 17], 5, 5, 'stone:#988c7c', 12).rod([x, -y, 17], [x, -y, 24], 5.2, 0.3, `slate:${c}`, 12);
        h.rod([x, -y, 23], [x, -y, 33], 0.4, 0.4, WOOD, 6).box(x, -y - 4.05, 9, 1.4, 0.3, 2.4, LAMP);
        const f = new Heap(); f.box(5, 0, 0, 9, 0.4, 5, `flag:${c}`); h.put(f, place(x, -y, 30, [0, 0, 0]));
      });
    }
    this.homes = new T.Mesh(h.geometry(), this.paintwork);
    this.homes.castShadow = this.homes.receiveShadow = true;
    this.world.add(this.homes);
  }

  _shape(key, make) {
    if (!this.shapes.has(key)) {
      const h = new Heap(true);
      make(h);
      const g = h.geometry();
      g.userData.shared = true; // many pieces, one shape; freed with the view
      this.shapes.set(key, g);
    }
    return this.shapes.get(key);
  }

  _piece(key, shape, make) {
    let m = this.standing.get(key);
    if (m && m.shape !== shape) { m.mesh.removeFromParent(); m = null; }
    if (!m) {
      m = { shape, mesh: new T.Mesh(this._shape(shape, make), this.paintwork) };
      m.mesh.castShadow = m.mesh.receiveShadow = true;
      this.world.add(m.mesh);
      this.standing.set(key, m);
    }
    m.used = true;
    return m.mesh;
  }

  sync(d) {
    if (!d?.view) return;
    this.setLens(d.tilt, d.distance);
    this.resize();
    const { k, x, y } = d.view;
    this.world.scale.setScalar(k);
    this.world.position.set(x - d.box.x * k - this.w / 2, this.h / 2 - y + d.box.y * k, 0);
    const homes = JSON.stringify(d.homes);
    if (homes !== this.seenHomes) { this.seenHomes = homes; this._homes(d.homes, d.colours); }
    if (this.post) Object.assign(this.post.look, { reach: 15 * k + 6, sharp: this.far * 0.36 });
    const mood = DAY[d.late > 4 ? 2 : d.late > 2 ? 1 : 0];
    if (mood !== this.day) { this.setMood(mood, this.day ? 3500 : 0); this.day = mood; this.paintwork.knobs.uGlow.value = this.scenery.knobs.uGlow.value = { alpine: 1, golden: 1.4, dusk: 3.2 }[mood]; }
    if (d.things !== this.things) { this.things = d.things; this._stand(d); }
    this._mark(d);
    this.draw();
  }

  _stand(d) {
    const t = d.things;
    for (const m of this.standing.values()) m.used = false;
    this.walking = d.slide !== this.slid ? d.slide : null;
    this.slid = d.slide;
    if (t) {
      const c = d.colours;
      for (const u of t.units) {
        const kind = u.u === 'L' ? 'leader' : 'walker';
        const mesh = this._piece(u.key, `${kind}-${u.people}`, (h) => (kind === 'leader' ? leader(h, `cloth:${c[u.people]}`, PALE[u.people]) : (WALKERS[u.people](h, `plate:${c[u.people]}`), arms(h, u.people, `plate:${c[u.people]}`, PALE[u.people]))));
        mesh.scale.setScalar(u.k * (kind === 'leader' ? 1.3 : 1.2));
        mesh.userData.home = [u.x, -u.y - 13 * u.k];
        mesh.position.set(u.x, -u.y - 13 * u.k, 0.5);
        if (this.walking && this.walking.pid === u.pid && this.walking.units.includes(u.u)) this._walk(mesh, this.walking);
      }
      this.turning = [];
      const steam = [];
      for (const u of t.units) if (u.u !== 'L') { const [mx, my, mz] = MOUNT[u.people]; steam.push([u.x + mx, -u.y - 13 * u.k + my * 1.2 + 8, mz * 1.2 * u.k + 6]); }
      for (const b of t.buildings) {
        this._piece(`b-${b.h}`, `${b.kind}-${b.people}`, (h) => BUILD[b.kind](h, `slate:${c[b.people]}`)).position.set(b.x, -b.y - 9, 0.5);
        if (b.kind === 'mill') { const m = this._piece(`s-${b.h}`, 'sails', sails); m.position.set(b.x, -b.y - 19, 27.5); this.turning.push(m); }
        if (b.kind === 'smithy') steam.push([b.x + 8, -b.y - 6, 32]);
      }
      const puff = JSON.stringify(steam);
      if (puff !== this.puff) { this.puff = puff; if (this.steam) this.drop(this.steam); this.steam = steam.length ? this.air('steam', steam, { each: 4, life: 3.4, size: 2.4, grow: 2.8, drift: [2, 1, 7], scatter: 2, color: '#e9e4dc', alpha: 0.42 }, this.world) : null; }
      for (const g of t.goods) { const m = this._piece(`g-${g.h}-${g.good}`, g.good, GOOD[g.good]); m.position.set(g.x, -g.y - 3, 1); m.scale.setScalar(g.n > 3 ? 1.32 : 1.15); }
      for (const h of t.tokens) this._piece(`t-${h}`, 'stranger', stranger).position.set(at(h)[0] + PLACE.stranger[0], -at(h)[1] - PLACE.stranger[1] - 5, 0.5);
    }
    for (const [key, m] of this.standing) if (!m.used) { m.mesh.removeFromParent(); this.standing.delete(key); }
    this._crowds(d);
  }

  tick(now) {
    const dt = Math.min(0.1, (now - (this.then || now)) / 1000);
    this.then = now;
    if (this.breezy) for (const m of this.turning) m.rotation.y += dt * 0.7;
  }

  _walk(mesh, s) {
    const [x, y] = mesh.userData.home;
    this.move(500, (n) => { const e = ease(n); mesh.position.set(x + s.dx * (1 - e), y - s.dy * (1 - e), 0.5 + Math.abs(Math.sin(n * Math.PI * 3)) * 5 * (1 - n)); });
  }

  _crowds(d) {
    const list = [];
    for (const c of d.things?.crowds || []) {
      const s = this.walking && this.walking.pid === c.pid ? this.walking.units.filter((u) => c.units.includes(u)).length : 0;
      for (let i = 0; i < c.n; i++) {
        const deep = Math.floor(i / 3); // rows of three, one behind the other
        const across = Math.min(3, c.n - deep * 3);
        list.push({ x: c.x + ((i % 3) - (across - 1) / 2) * 12.5 * c.k + (deep % 2) * 4, y: -c.y - 9 + deep * 9.5 * c.k, k: c.k, tone: d.colours[c.people], walk: i < s });
      }
    }
    const m = new T.Matrix4();
    const put = (e, hop) => list.slice(0, 60).forEach((w, i) => {
      const far = w.walk ? 1 - e : 0;
      m.compose(new T.Vector3(w.x + (this.walking?.dx || 0) * far, w.y - (this.walking?.dy || 0) * far, 0.5 + (w.walk ? hop : 0)), new T.Quaternion(), new T.Vector3(w.k, w.k, w.k).multiplyScalar(1.5));
      this.crowd.setMatrixAt(i, m);
      this.crowd.instanceMatrix.needsUpdate = true;
    });
    this.crowd.count = Math.min(60, list.length);
    list.slice(0, 60).forEach((w, i) => this.crowd.setColorAt(i, col(w.tone)));
    this.crowd.instanceColor.needsUpdate = true;
    if (this.march) this.moves.delete(this.march);
    this.march = null;
    if (list.some((w) => w.walk)) this.march = this.move(500, (n) => put(ease(n), Math.abs(Math.sin(n * Math.PI * 4)) * 4 * (1 - n)));
    else put(1, 0);
  }

  _mark(d) { // a ring under whatever is about to move
    const u = d.sel && (d.things?.units.find((x) => x.key === d.sel) || d.things?.crowds.find((x) => x.key === d.sel));
    this.ring.visible = !!u;
    if (u) { this.ring.position.set(u.x, -u.y - 12 * u.k, 2); this.ring.scale.setScalar(u.k); }
  }

  dispose() {
    super.dispose();
    for (const g of this.shapes.values()) g.dispose();
    for (const m of [this.paintwork, this.earth, this.scenery, this.wet]) m.dispose();
  }
}
/** For the shelf on the front page: one nation's machine, armed. */
export const machine = (h, people, c) => { const k = c.includes(':') ? c : `plate:${c}`; WALKERS[people](h, k); arms(h, people, k, false); };
