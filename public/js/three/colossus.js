// The valley of Colossus: low-poly country on a dark table, a giant that never got up
// again, and the machines that did. Everything is made in code. The ground is one mesh,
// each piece is one mesh, and nothing is drawn unless something moves.
import { T, Stage, ease } from './stage.js';
import { Heap, col, place, shade } from './heap.js';
import { HEART, HOMES, MEETINGS, STATIONS } from '../colossus/data.js';
import { IDS, PLACE, S, STREAMS, at, corners, kindOf, seeded } from '../colossus/map.js';
import { PALE } from '../colossus/art.js';

const STEEL = '#4a4648';
const LIGHT = '#a39c92';
const BRASS = '#c49a55';
const LAMP = '#ffe2a0';
const BONE = '#ece0c8';
const WOOD = '#7a5337';
const SKIN = '#d8b190';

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
    for (const y of [-6, 12]) h.both((s) => h.limb([[s * 6, y, 17], [s * 8.5, y + 2, 9], [s * 8, y, 1]], 2.2, STEEL).box(s * 8, y - 1, 1.2, 5.5, 6, 2.4, '#2f2b2c'));
    h.ball(0, 4, 23, 11, c, [0.95, 1.4, 0.88]);
    h.box(0, 4, 32.5, 7, 18, 3, shade(c, 0.7));
    h.ball(0, -14, 29, 7, shade(c, 0.86), [0.85, 1.05, 1.05]);
    h.box(0, -21, 25.5, 6, 6, 6, LIGHT, [0.35, 0, 0]);
    h.both((s) => { // horns that curl right round
      let last = null;
      for (let i = 0; i <= 7; i++) {
        const a = 1.9 - i * 0.72;
        const p = [s * (6.5 + i * 0.75), -14 - Math.cos(a) * 7, 29 + Math.sin(a) * 7];
        if (last) h.rod(last, p, 3 - i * 0.28, 2.75 - i * 0.28, '#8d7050', 6);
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
    for (const y of [-6, 13]) h.both((s) => h.limb([[s * 8, y, 14], [s * 11, y + 1, 7], [s * 10.5, y - 1, 1]], 2.8, STEEL).box(s * 10.5, y - 2, 1.4, 6.5, 7, 2.8, '#2f2b2c'));
    h.ball(0, 5, 19, 13, c, [1, 1.3, 0.88]);
    for (let i = 0; i < 6; i++) h.box(0, -9 + i * 5.2, 30.5 - Math.abs(i - 2) * 0.9, 3, 4, 6, shade(c, 0.5), [-0.3, 0, 0]);
    h.ball(0, -13, 19, 9.5, shade(c, 0.84), [1, 1, 0.95]);
    h.rod([0, -18, 17], [0, -28, 13.5], 5.6, 4.2, LIGHT, 8);
    h.ball(0, -28.5, 13.4, 4, '#7d5b52', [1, 0.4, 1]);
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
    h.both((s) => h.ball(s * 3.6, -5, 42, 5, shade(c, 0.9), [0.55, 0.36, 2.3], [-0.25, s * 0.16, 0]).ball(s * 3.7, -6.6, 42, 3.4, '#d9b0a4', [0.5, 0.3, 2.4], [-0.25, s * 0.16, 0], 0));
    eyes(h, 4.4, -14.5, 29.5);
  },
};
/** Every nation's machines are armed the same way: a gun over the shoulders and the colours at the back. */
const MOUNT = { reed: [0, 5, 32], lamp: [0, 7, 25], high: [0, 6, 34], thorn: [0, 4, 31], ember: [0, 7, 31], wind: [0, 6, 27] };
function arms(h, people, c, pale) {
  const [x, y, z] = MOUNT[people];
  h.rod([x, y, z - 3], [x, y, z + 1.5], 5.4, 4.6, STEEL, 8).box(x, y - 1, z + 3, 8.4, 7, 4.2, shade(c, 0.6));
  h.both((s) => h.rod([x + s * 2.3, y - 3, z + 3.4], [x + s * 2.3, y - 19, z + 5], 1.25, 1.05, '#2f2b2c', 7).rod([x + s * 2.3, y - 18, z + 4.9], [x + s * 2.3, y - 20.5, z + 5.2], 1.8, 1.8, STEEL, 7));
  h.box(x, y - 6, z + 4.6, 10.5, 1.3, 6.6, LIGHT, [0.16, 0, 0]).ball(x, y - 6.9, z + 6.2, 1.1, LAMP, undefined, undefined, 0);
  h.rod([x + 4, y + 7, z - 3], [x + 4, y + 9, z + 25], 0.7, 0.6, WOOD, 5).ball(x + 4, y + 9, z + 25.6, 1.2, BRASS, undefined, undefined, 0);
  h.box(x + 11, y + 8.8, z + 20.5, 13, 0.8, 8, c).box(x + 11, y + 8.2, z + 20.5, 13, 0.5, 2, pale ? '#5a4a3c' : BONE);
}
function leader(h, c, pale) {
  h.rod([0, 0, 0], [0, 0, 2.6], 11.5, 10.8, shade(c, 0.55), 16);
  h.rod([0, 0, 2.6], [0, 0, 21], 7.6, 3.2, c, 9);
  h.rod([0, 0, 17], [0, 0, 22], 5.4, 2.6, shade(c, 0.7), 9);
  h.both((s) => h.rod([s * 3.4, -1, 18], [s * 7, -5, 13], 1.9, 1.4, shade(c, 0.8)));
  h.ball(0, -0.6, 25.5, 4, SKIN);
  h.rod([0, 0, 27], [0, 0, 28], 6.2, 6, '#33292b', 10).rod([0, 0, 28], [0, 0, 32], 3.8, 3.2, '#33292b', 10);
  h.rod([8.4, -5, 2], [8.4, -5, 45], 0.95, 0.95, WOOD);
  h.box(17, -5, 38.5, 16, 1.2, 12, c).box(17, -5.8, 38.5, 16, 0.5, 2.6, pale ? '#5a4a3c' : BONE);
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
    h.box(0, 0, 11, 13, 12, 22, '#cbb896').box(0, 0, 22.7, 15, 14, 1.6, '#8d7a60');
    h.both((s) => h.both((t) => h.box(s * 5.4, t * 4.8, 28, 2.2, 2.2, 10, '#cbb896')));
    h.rod([0, 0, 25], [0, 0, 31], 4.4, 2, BRASS, 10);
    h.rod([0, 0, 33], [0, 0, 46], 10.8, 0.3, c, 4).ball(0, 0, 46.5, 1.4, BRASS, undefined, undefined, 0);
    h.box(0, -6.3, 5, 4.6, 0.8, 9, '#4c3425');
  },
  smithy(h, c) {
    h.box(0, 0, 7, 24, 15, 14, '#8f7f74');
    roof(h, 0, 0, 14, 26, 18, 9, c);
    h.box(8, 3, 20, 5.5, 5.5, 18, '#6b5d56').box(8, 3, 29.5, 6.8, 6.8, 1.8, '#4d4340');
    h.box(-4, -7.7, 6, 9, 0.8, 10, '#e08a3e').box(-4, -10.5, 3, 7, 3, 2.4, STEEL).box(-4, -10.5, 1.2, 3, 2.4, 2.4, WOOD);
  },
  mill(h, c) {
    h.rod([0, 0, 0], [0, 0, 25], 9.2, 5.8, '#d9cbb0', 8).rod([0, 0, 25], [0, 0, 34], 7.2, 0.6, c, 8);
    h.box(0, -7.4, 5.5, 4.6, 2, 9, '#4c3425');
    h.rod([0, -4, 27], [0, -10, 27], 1.4, 1.4, WOOD);
    for (let i = 0; i < 4; i++) {
      const a = 0.5 + (i * Math.PI) / 2;
      h.box(Math.cos(a) * 9.5, -10, 27 + Math.sin(a) * 9.5, 17, 0.9, 1.3, WOOD, [0, -a, 0]);
      h.box(Math.cos(a) * 11 - Math.sin(a) * 2.4, -10.2, 27 + Math.sin(a) * 11 + Math.cos(a) * 2.4, 13, 0.6, 4.4, '#efe4cb', [0, -a, 0]);
    }
  },
  depot(h, c) {
    for (let i = 0; i <= 8; i++) {
      const a = (Math.PI * i) / 8;
      h.box(Math.cos(a) * 11.5, 0, 6 + Math.sin(a) * 11.5, 5.4, 19, 3.6, i % 2 ? c : shade(c, 0.75), [0, Math.PI / 2 - a, 0]);
    }
    h.both((s) => h.box(s * 11.8, 0, 3, 3.6, 19, 6, '#8d8378'));
    h.box(0, 4, 8, 19, 1, 15, '#1c1514');
    h.both((s) => h.box(s * 4, -9, 0.9, 1.4, 20, 1.6, LIGHT));
    for (let i = 0; i < 5; i++) h.box(0, -17 + i * 4, 0.4, 13, 1.8, 0.8, WOOD);
  },
};
const GOOD = {
  iron(h) { for (const [x, y, z] of [[-4.5, 1.5, 2], [4.5, 1.5, 2], [0, 0, 6]]) h.add(new T.CylinderGeometry(3.6, 5, 3.8, 4).rotateY(Math.PI / 4).rotateX(Math.PI / 2).scale(1.35, 0.85, 1), x ? '#93a4b0' : '#b7c5cd', place(x, y, z, [0, 0, 0])); },
  peat(h) { for (const [x, y, z, t] of [[-4, 1, 2, 0.2], [4.6, 0, 2, -0.25], [0, 0.5, 6, 0.1], [0.5, 0, 9.8, -0.4]]) h.box(x, y, z, 9, 7, 3.8, z > 5 ? '#6b4732' : '#523626', [0, 0, t]); },
  timber(h) { for (const [y, z] of [[-3.4, 2.8], [3.4, 2.8], [0, 7.6]]) { h.rod([-9, y, z], [9, y, z], 2.9, 2.9, '#96663f', 8); h.both((s) => h.rod([s * 9, y, z], [s * 9.4, y, z], 2.4, 2.4, '#e2bd8c', 8)); } },
  grain(h) {
    for (const [x, y, t] of [[-4.5, 1, -0.16], [4.5, 1, 0.16], [0, -2.5, 0]]) {
      h.rod([x, y, 0], [x + t * 6, y, 6], 3.6, 1.7, '#c99b3e', 7).rod([x + t * 6, y, 6], [x + t * 12, y, 13], 1.7, 4.4, '#e8c263', 7).rod([x + t * 5, y, 5.4], [x + t * 6.5, y, 7], 2.3, 2.3, '#8a5b30', 7);
    }
  },
};
function stranger(h) { // a covered cart with a lantern out: somebody to talk to
  h.box(0, 0, 6, 17, 10, 3, WOOD);
  for (let i = 0; i <= 6; i++) { const a = (Math.PI * i) / 6; h.box(0, Math.cos(a) * 5.2, 7.5 + Math.sin(a) * 6.6, 15, 3.5, 1.6, i % 2 ? '#f2e8d2' : '#dccdb0', [Math.PI / 2 - a, 0, 0]); }
  h.both((s) => h.rod([s * 5.4, -5.4, 4], [s * 5.4, -6.6, 4], 4, 4, '#4c3425', 10).rod([s * 5.4, -6.6, 4], [s * 5.4, -7, 4], 1.3, 1.3, BRASS, 6));
  h.rod([9, -3, 7], [15, -3, 3.5], 0.9, 0.9, WOOD);
  h.rod([-9, -4, 6], [-9, -4, 17], 0.7, 0.7, WOOD).ball(-9, -5, 16, 2.6, LAMP, undefined, undefined, 0);
}

// ===================================================================== the country
const GROUND = {
  field: ['#c2a55c', '#b4974f', '#cdb26a'], hills: ['#8f8479', '#81766c', '#9b9084'], woods: ['#64784c', '#586b42', '#708455'], bog: ['#75684a', '#675b41', '#5f5a3d'],
  village: ['#b59370', '#a98662', '#bda07c'], lake: ['#5d8390', '#557a88', '#668c98'], heart: ['#7f6a54', '#72604c', '#8b755d'],
};
const inner = (x, y, m = 0) => Math.abs(x) < S * 0.866 - m && Math.abs(x) * 0.5 + Math.abs(y) * 0.866 < S * 0.866 - m;

function tile(h, [cx, cy], kind, rnd) {
  const N = 4;
  const c = corners([0, 0], S - 0.7).map(([x, y]) => [x, -y]);
  const [a, b] = [c[0], c[1]];
  const inside = (i, j) => Math.max(Math.abs(i), Math.abs(j), Math.abs(i + j)) <= N;
  const pts = {};
  const spot = (i, j) => (pts[`${i},${j}`] ||= (() => {
    const rim = Math.max(Math.abs(i), Math.abs(j), Math.abs(i + j)) === N;
    const wob = rim || kind === 'lake' ? 0 : 5;
    return [cx + (a[0] * i + b[0] * j) / N + (rnd() - 0.5) * wob, -cy + (a[1] * i + b[1] * j) / N + (rnd() - 0.5) * wob, rim ? 0 : kind === 'lake' ? rnd() * 0.5 : rnd() * 1.5];
  })());
  const tones = GROUND[kind];
  const tone = () => shade(tones[Math.floor(rnd() * 3)], 0.95 + rnd() * 0.1);
  const ccw = (p, q, r) => ((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]) > 0 ? h.tri(p, q, r, tone()) : h.tri(p, r, q, tone()));
  for (let i = -N; i <= N; i++) for (let j = -N; j <= N; j++) {
    if (inside(i + 1, j) && inside(i, j + 1)) {
      if (inside(i, j)) ccw(spot(i, j), spot(i + 1, j), spot(i, j + 1));
      if (inside(i + 1, j + 1)) ccw(spot(i + 1, j), spot(i + 1, j + 1), spot(i, j + 1));
    }
  }
  const D = 10;
  c.forEach(([x, y], i) => {
    const [u, v] = c[(i + 1) % 6];
    const side = shade('#5b4535', 0.8 + (i % 2) * 0.25);
    h.tri([cx + x, y - cy, 0], [cx + x, y - cy, -D], [cx + u, v - cy, -D], side);
    h.tri([cx + x, y - cy, 0], [cx + u, v - cy, -D], [cx + u, v - cy, 0], side);
  });
}

/** Spots round the edge of a hex that never get in the way of a piece, a cart or a building. */
function rims(id, rnd, n, room, margin) {
  const busy = [[0, PLACE.pieces - 4, 33, 19], [0, PLACE.goods, 34, 11]];
  if (kindOf(id) !== 'lake') busy.push([PLACE.building[0], PLACE.building[1], 13, 12]);
  if (MEETINGS.includes(id)) busy.push([PLACE.stranger[0], PLACE.stranger[1], 13, 11]);
  if (STATIONS.includes(id)) busy.push([0, -40, 15, 13]);
  const out = [];
  for (let tries = 0; out.length < n && tries < 260; tries++) {
    const [x, y] = [(rnd() - 0.5) * 2 * S, (rnd() - 0.5) * 2 * S];
    if (!inner(x, y, margin) || busy.some(([bx, by, rx, ry]) => ((x - bx) / (rx + room * 0.6)) ** 2 + ((y - by) / (ry + room * 0.6)) ** 2 < 1)) continue;
    if (out.some(([u, v]) => Math.hypot(u - x, v - y) < room * 1.5)) continue;
    out.push([x, y]);
  }
  return out.sort((p, q) => p[1] - q[1]);
}

const SCENERY = {
  woods(h, id, cx, cy, rnd) {
    for (const [x, y] of rims(id, rnd, 14, 6.5, 12)) {
      const tall = 17 + rnd() * 13;
      const r = 6 + rnd() * 2;
      const c = shade(['#3f5a38', '#4b683f', '#5b7543', '#8a6a34'][Math.floor(rnd() * 3.35)], 0.9 + rnd() * 0.25);
      h.rod([cx + x, -cy - y, 0], [cx + x, -cy - y, 6], 1.5, 1.2, WOOD, 5);
      h.rod([cx + x, -cy - y, 4], [cx + x, -cy - y, 4 + tall * 0.62], r, r * 0.25, c, 6).rod([cx + x, -cy - y, 4 + tall * 0.4], [cx + x, -cy - y, 6 + tall], r * 0.74, 0.1, shade(c, 1.12), 6);
    }
  },
  hills(h, id, cx, cy, rnd) {
    rims(id, rnd, 7, 9, 13).forEach(([x, y], i) => {
      const r = 10 + rnd() * 6;
      const up = (i % 3 ? 12 : 25) + rnd() * 9;
      const c = shade(['#8b8078', '#7a6f69', '#988c80'][i % 3], 0.9 + rnd() * 0.2);
      const at_ = place(cx + x, -cy - y, up / 2 - 1, [Math.PI / 2, 0, 0]);
      h.add(new T.ConeGeometry(r, up, 6, 1, false, rnd() * 6), c, at_);
      if (up > 23) h.add(new T.ConeGeometry(r * 0.4, up * 0.4, 6, 1, false, rnd() * 6), '#d9d2c6', place(cx + x, -cy - y, up * 0.82 - 0.4, [Math.PI / 2, 0, 0]));
      else h.ball(cx + x + 4, -cy - y - r * 0.8, 1.5, 3, '#a9634a', undefined, undefined, 0);
    });
  },
  field(h, id, cx, cy, rnd) {
    const turn = [0.5, -0.5, 1.571][Math.floor(rnd() * 3)] + (rnd() - 0.5) * 0.1;
    const [ux, uy] = [Math.cos(turn), Math.sin(turn)];
    for (let k = -46; k <= 46; k += 9.2) { // furrows, cut off at the hedge
      let lo = null;
      let hi = null;
      for (let t = -60; t <= 60; t += 2) if (inner(ux * t - uy * k, uy * t + ux * k, 6)) { lo ??= t; hi = t; }
      if (hi === null || hi - lo < 12) continue;
      const mid = (lo + hi) / 2;
      h.box(cx + ux * mid - uy * k, -cy + uy * mid + ux * k, 1, hi - lo, 4.6, 2.6, shade(['#d9b95f', '#c9a64e', '#e2c670'][Math.floor(rnd() * 3)], 0.95 + rnd() * 0.1), [0, 0, turn]);
    }
    for (const [x, y] of rims(id, rnd, 4, 8, 13)) h.rod([cx + x, -cy - y, 1], [cx + x, -cy - y, 8], 4.8, 2, '#cfa143', 7).rod([cx + x, -cy - y, 8], [cx + x, -cy - y, 14], 2, 5, '#edcb74', 7);
  },
  bog(h, id, cx, cy, rnd, water) {
    for (const [x, y] of [[-20, 12], [22, -6], [2, -30], [14, 26], [-36, -2]]) water.add(new T.CircleGeometry(8 + rnd() * 6, 8), '#33413e', place(cx + x, -cy - y, 1.7, [0, 0, rnd()], [1.35, 0.72, 1]));
    for (const [x, y] of rims(id, rnd, 11, 6, 11)) {
      if (rnd() < 0.3) { for (let i = 0; i < 3; i++) h.box(cx + x, -cy - y, 1.6 + i * 3, 9 - i * 1.6, 6.4 - i, 2.8, i % 2 ? '#5d3f2c' : '#4b3223', [0, 0, i * 0.5]); } else for (let i = 0; i < 4; i++) h.rod([cx + x + i * 2 - 3, -cy - y + (i % 2) * 2, 0], [cx + x + i * 2.8 - 4, -cy - y, 10 + rnd() * 6], 0.8, 0.5, i % 2 ? '#8a8650' : '#6f7443', 4);
    }
  },
  village(h, id, cx, cy, rnd) {
    rims(id, rnd, 6, 9.5, 14).forEach(([x, y], i) => {
      const w = 12 + rnd() * 3;
      const [X, Y] = [cx + x, -cy - y];
      h.box(X, Y, 4.5, w, 9, 9, ['#e3d3b4', '#d3bf9c', '#dccab0'][i % 3]);
      roof(h, X, Y, 9, w + 2.5, 11.5, 6.5, ['#94503d', '#7d4636', '#6f5a55'][i % 3]);
      h.box(X + w * 0.28, Y + 1, 14, 2, 2, 7, '#6b5d56').box(X - w * 0.2, Y - 4.6, 4.4, 2.6, 0.6, 3.4, '#f0c768').box(X + w * 0.18, Y - 4.6, 3, 2.8, 0.6, 5.6, '#4c3425');
    });
  },
  lake(h, id, cx, cy, rnd) {
    for (const [x, y] of rims(id, rnd, 5, 7, 12)) {
      if (rnd() < 0.5) h.ball(cx + x, -cy - y, 0.6, 3 + rnd() * 2.5, '#8d8a85', [1.2, 1, 0.7], undefined, 0);
      else for (let i = 0; i < 4; i++) h.rod([cx + x + i * 2 - 3, -cy - y, 0], [cx + x + i * 2.7 - 4, -cy - y, 9 + rnd() * 5], 0.7, 0.4, '#7c8a55', 4);
    }
  },
  heart(h, id, cx, cy) { colossus(h, cx, -cy + 15); },
};

/** The giant itself, on its side where it fell, half under the earth. */
function colossus(h, x, y) {
  const rust = ['#8a5a3e', '#7b4f38', '#96674a', '#6d4a3a'];
  const P = (dx, dy, dz) => [x + dx, y + dy, dz];
  const hull = new T.IcosahedronGeometry(27, 2);
  const p = hull.attributes.position;
  for (let i = 0; i < p.count; i += 3) { // plate by plate
    const f = [0, 1, 2].map((j) => [p.getX(i + j) * 1.2, p.getY(i + j) * 0.86, p.getZ(i + j) * 0.98]);
    const v = f.map(([a, b, c]) => [x + a * 0.985 - c * 0.17, y + b, 11 + a * 0.17 + c * 0.985]);
    const g = Math.abs(f[0][0] + f[1][0] + f[2][0]);
    h.tri(...v, shade(g < 13 ? '#59443a' : rust[(i / 3) % 4], 0.92 + ((i * 7) % 5) * 0.04));
  }
  hull.dispose();
  h.rod(P(9, -19, 21), P(10, -27, 20), 9.5, 8.4, STEEL, 12).rod(P(10, -26.5, 20), P(10.1, -28.2, 19.8), 6.6, 6.2, LAMP, 12); // the eye, still lit
  h.rod(P(-13, -17, 24), P(-14, -23, 23.5), 5.4, 4.6, STEEL, 10).rod(P(-14, -23, 23.5), P(-14, -23.8, 23.4), 3.4, 3.2, '#2a2020', 10);
  const leg = (pts, r) => { for (let i = 1; i < pts.length; i++) h.rod(P(...pts[i - 1]), P(...pts[i]), r, r * 0.8, rust[i % 4], 8); pts.slice(1, -1).forEach((q) => h.ball(...P(...q), r * 1.35, STEEL)); };
  leg([[-22, -4, 20], [-39, -10, 33], [-46, -22, 0]], 5.2);
  leg([[24, 8, 22], [38, 14, 44], [48, 4, 58]], 5);
  h.both((s) => h.rod(P(48, 4, 58), P(52 + s * 3, -2 + s * 5, 65), 2.6, 0.5, LIGHT, 5));
  leg([[14, 16, 24], [22, 26, 34], [12, 34, 1]], 4.4);
  h.rod(P(-9, 8, 34), P(-13, 11, 53), 4.6, 5.6, STEEL, 9).rod(P(3, 11, 35), P(5, 15, 47), 3.6, 4.4, STEEL, 9);
  for (const [dx, dy, r] of [[-30, -14, 10], [-16, -24, 9], [2, -27, 8], [22, -24, 9], [33, -9, 10], [30, 12, 9], [-32, 8, 9]]) h.ball(...P(dx, dy, -1), r, shade('#6f5a45', 0.9 + (r % 3) * 0.08), [1.3, 0.9, 0.55]);
  for (const [dx, dy, dz, r] of [[-4, -10, 36, 6], [15, 4, 36, 7], [-24, 3, 26, 5]]) h.ball(...P(dx, dy, dz), r, '#61744a', [1.3, 1, 0.35], [0, dx * 0.02, 0]);
}

function station(h, cx, cy) {
  const y = -cy + 38;
  for (let i = 0; i <= 6; i++) { const a = (Math.PI * i) / 6; h.box(cx + Math.cos(a) * 11, y + 1, 5 + Math.sin(a) * 10, 5.6, 9, 3.4, i % 2 ? '#a59a8b' : '#8f8476', [0, Math.PI / 2 - a, 0]); }
  h.both((s) => h.box(cx + s * 11, y + 1, 2, 4, 9, 6, '#8f8476'));
  h.box(cx, y + 5, 6, 18, 1, 14, '#171211');
  h.both((s) => h.box(cx + s * 4, y - 7, 1.6, 1.3, 15, 1.3, LIGHT));
  for (let i = 0; i < 4; i++) h.box(cx, y - 13 + i * 4, 1, 12, 1.7, 0.9, WOOD);
}

/** A ribbon along a chain of points, with round joints. */
function ribbon(h, pts, wide, z, color) {
  for (let i = 1; i < pts.length; i++) {
    const [[a, b], [c, d]] = [pts[i - 1], pts[i]];
    const n = Math.hypot(c - a, d - b);
    const [ox, oy] = [(-(d - b) / n) * wide, ((c - a) / n) * wide];
    const q = [[a + ox, -b - oy, z], [a - ox, -b + oy, z], [c - ox, -d + oy, z], [c + ox, -d - oy, z]];
    h.tri(q[0], q[2], q[1], color); h.tri(q[0], q[3], q[2], color);
    h.tri(q[0], q[1], q[2], color); h.tri(q[0], q[2], q[3], color);
  }
  for (const [a, b] of pts) h.add(new T.CircleGeometry(wide, 12), color, place(a, -b, z, [0, 0, 0]));
}

// ===================================================================== the view
export class View extends Stage {
  constructor(host, opts) {
    super(host, { lean: 0.95, far: 1.6, ...opts }); // a low angle: the walkers should be seen from the front
    this.scene.environmentIntensity = 0.42;
    this.fill.intensity = 1.35;
    const front = new T.DirectionalLight(0xffe9cf, 1.15); // so faces turned to the reader aren't in the dark
    front.position.set(-0.5, -1, 0.45);
    this.scene.add(front);
    this.world = new T.Group();
    this.scene.add(this.world);
    this.paintwork = new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.55, metalness: 0.12, envMapIntensity: 0.9 });
    this.shapes = new Map();
    this.standing = new Map();
    this._country();
    this.homes = null;
    const h = new Heap();
    worker(h);
    this.crowd = new T.InstancedMesh(h.geometry(), new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.5, metalness: 0.05 }), 60);
    this.crowd.castShadow = true;
    this.crowd.frustumCulled = false;
    this.crowd.count = 0;
    this.crowd.setColorAt(0, new T.Color(1, 1, 1));
    this.ring = new T.Mesh(new T.TorusGeometry(17, 1.9, 8, 32), new T.MeshBasicMaterial({ color: 0xffe7b0 }));
    this.ring.visible = false;
    this.world.add(this.crowd, this.ring);
    this.at_ = {}; // how far each crowd still has to walk
  }

  _country() {
    const land = new Heap();
    const water = new Heap();
    for (const id of IDS) {
      const [x, y] = at(id);
      const kind = kindOf(id);
      const rnd = seeded(id);
      tile(kind === 'lake' ? water : land, [x, y], kind, rnd);
      SCENERY[kind](land, id, x, y, rnd, water);
      if (STATIONS.includes(id)) station(land, x, y);
    }
    for (const s of STREAMS) { ribbon(land, s, 8.6, 1.6, '#4a3d2f'); ribbon(water, s, 5.8, 2, '#6fa0ad'); }
    const ground = new T.Mesh(land.geometry(), new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.86, envMapIntensity: 0.5 }));
    const wet = new T.Mesh(water.geometry(), new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.52, metalness: 0.1, envMapIntensity: 0.7 }));
    ground.castShadow = ground.receiveShadow = wet.receiveShadow = true;
    const table = new T.Mesh(new T.PlaneGeometry(4000, 4000), new T.ShadowMaterial({ opacity: 0.42 }));
    table.position.z = -10;
    table.receiveShadow = true;
    this.world.add(table, ground, wet);
  }

  _homes(on, colours) {
    if (this.homes) this.drop(this.homes);
    const h = new Heap();
    for (const [id, spot] of Object.entries(HOMES)) {
      if (!spot) continue;
      const [cx, cy] = at(id);
      const c = on[id] ? colours[on[id]] : '#3a322d';
      const lid = (r, z0, z1, color) => h.add(new T.CylinderGeometry(r, r, z1 - z0, 6).rotateX(Math.PI / 2), color, place(cx, -cy, (z0 + z1) / 2, [0, 0, 0]));
      lid(S * 0.86, -10, -1, on[id] ? BRASS : '#2c2522');
      lid(S * 0.79, -1, 0.4, shade(c, on[id] ? 0.62 : 1));
      if (on[id]) for (const [x, y] of corners([cx, cy], S * 0.76)) h.rod([x, -y, 0], [x, -y, 9], 2.4, 1.7, shade(c, 0.8), 6).ball(x, -y, 10, 2.2, BRASS, undefined, undefined, 0);
    }
    this.homes = new T.Mesh(h.geometry(), new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.7, envMapIntensity: 0.6 }));
    this.homes.castShadow = this.homes.receiveShadow = true;
    this.world.add(this.homes);
  }

  _shape(key, make) {
    if (!this.shapes.has(key)) {
      const h = new Heap();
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
    const { k, x, y } = d.view;
    this.world.scale.setScalar(k);
    this.world.position.set(x - d.box.x * k - this.w / 2, this.h / 2 - y + d.box.y * k, 0);
    const homes = JSON.stringify(d.homes);
    if (homes !== this.seenHomes) { this.seenHomes = homes; this._homes(d.homes, d.colours); }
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
        const mesh = this._piece(u.key, `${kind}-${u.people}`, (h) => (kind === 'leader' ? leader(h, c[u.people], PALE[u.people]) : (WALKERS[u.people](h, c[u.people]), arms(h, u.people, c[u.people], PALE[u.people]))));
        mesh.scale.setScalar(u.k * (kind === 'leader' ? 1.3 : 1.2));
        mesh.userData.home = [u.x, -u.y - 13 * u.k];
        mesh.position.set(u.x, -u.y - 13 * u.k, 0.5);
        if (this.walking && this.walking.pid === u.pid && this.walking.units.includes(u.u)) this._walk(mesh, this.walking);
      }
      for (const b of t.buildings) this._piece(`b-${b.h}`, `${b.kind}-${b.people}`, (h) => BUILD[b.kind](h, c[b.people])).position.set(b.x, -b.y - 9, 0.5);
      for (const g of t.goods) { const m = this._piece(`g-${g.h}-${g.good}`, g.good, GOOD[g.good]); m.position.set(g.x, -g.y - 3, 1); m.scale.setScalar(g.n > 3 ? 1.32 : 1.15); }
      for (const h of t.tokens) this._piece(`t-${h}`, 'stranger', stranger).position.set(at(h)[0] + PLACE.stranger[0], -at(h)[1] - PLACE.stranger[1] - 5, 0.5);
    }
    for (const [key, m] of this.standing) if (!m.used) { m.mesh.removeFromParent(); this.standing.delete(key); }
    this._crowds(d);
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
    this.paintwork.dispose();
  }
}
