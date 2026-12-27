// The Tarrow valley, seen from the hills to the south: pasture, woods and a river, then canals,
// chimneys and railways as the houses get to work, and a little more soot over everything each
// time. Barges and trains keep running, smoke drifts, and the light moves on with the age.
import { T, Stage, ease, swing } from './stage.js';
import { Heap, place, shade } from './heap.js';
import { cask, cone, cottage, crate, cuts, drum, gable, land, near, noise, panes, plant, smooth, stack, step, strip, wall, wild as hills } from './land.js';
import { craft } from './craft.js';
import { BOX, LINES, PLACES, PLOTS, RIVER, SITES, SPOT, covers, isMarket, seeded } from '../soot/map.js';

const PI = Math.PI;
const BRICK = 'brick:#a5583f';
const BRICK2 = 'brick:#8a4937';
const RED = 'brick:#b5674a';
const STONE = 'stone:#b9ab92';
const DARK = 'metal:#3a3638';
const WOOD = 'plank:#85603f';
const BEAM = 'bark:#6d4d33';
const IRON = 'metal:#6a686c';
const LIT = 'glow:#ffc876';
const FIRE = 'fire:#ff8a36';
const PANE = 'glass:#54626d';
const COAL = 'coal:#2c2a31';
const ROOFS = ['slate:#a8644c', 'slate:#8f6a5c', 'slate:#b57a58', 'slate:#7f7a78'];
const PLASTER = ['plaster:#efe2c6', 'plaster:#e6d3b3', 'plaster:#dcc1a2', 'brick:#b87a60'];

const row = (h, n, x, y) => { for (let i = 0; i < n; i++) h.box(x + i * 2.7, y, 1.3, 0.5, 0.5, 2.6, WOOD); h.box(x + ((n - 1) * 2.7) / 2, y, 2.1, (n - 1) * 2.7, 0.3, 0.5, WOOD).box(x + ((n - 1) * 2.7) / 2, y, 1.1, (n - 1) * 2.7, 0.3, 0.5, WOOD); };

// ===================================================================== the works. R is the owner's colour, n the level (0 up), lit once it's finished. Each says where it smokes
const WORKS = {
  c(h, R, n, lit) {
    const up = 27 + n * 3.4;
    for (const [x, y] of [[-3.5, 6], [-3.5, -6], [9.5, 6], [9.5, -6]]) h.rod([x, y, 0], [3 + (x - 3) * 0.26, y * 0.36, up], 1.05, 0.85, BEAM, 6);
    for (const [z, k] of [[7, 0.86], [14, 0.68], [21, 0.5]]) { h.box(3, -6 * k, z, 12.5 * k, 0.9, 0.9, BEAM).box(3, 6 * k, z, 12.5 * k, 0.9, 0.9, BEAM); h.both((t) => h.box(3 + t * 6.2 * k, 0, z, 0.9, 12 * k, 0.9, BEAM)); }
    h.rod([-3.4, -6, 1], [8.4, -4.9, 13], 0.6, 0.6, BEAM, 5).rod([9.4, -6, 1], [-2.4, -4.9, 13], 0.6, 0.6, BEAM, 5);
    h.add(new T.TorusGeometry(5.4, 0.7, 7, 22).rotateX(PI / 2), IRON, place(3, 0, up + 1.5, [0, 0, 0]));
    for (let i = 0; i < 6; i++) { const a = (i * PI) / 6; h.rod([3 - Math.cos(a) * 5.2, 0, up + 1.5 - Math.sin(a) * 5.2], [3 + Math.cos(a) * 5.2, 0, up + 1.5 + Math.sin(a) * 5.2], 0.26, 0.26, IRON, 4); }
    h.rod([3, -2.4, up + 1.5], [3, 2.4, up + 1.5], 0.9, 0.9, DARK, 8).rod([3, 0, up - 4], [3, 0, 1], 0.24, 0.24, DARK, 4).rod([8, 0.5, up + 2.6], [16, 3, 13], 0.24, 0.24, DARK, 4);
    wall(h, 16, 2.5, 13, 12, 11, BRICK); gable(h, 16, 2.5, 11, 14.6, 12, 6.4, R, BRICK); panes(h, 11, 21, 2, -3.6, [5.6], lit ? LIT : PANE);
    if (n > 0) stack(h, 20.5, 8, 0, 29 + n * 3, 2.1);
    const heap = [[-14, 2, 7.6], [-9, -4, 5], [-18.5, -5, 4.2], [-19, 7, 4.6], [-12, 9, 4]];
    for (const [x, y, r] of heap) h.ball(x, y, 0.4, r, COAL, [1.15, 1, 0.82], [r, r, 0], 1);
    h.box(-5, -12.4, 2.2, 5.4, 3.4, 2.6, WOOD).ball(-5, -12.4, 3.6, 2.2, COAL, [1.1, 0.7, 0.6]);
    for (const x of [-6.6, -3.4]) h.both((t) => h.rod([x, -12.4 + t * 1.6, 1], [x, -12.4 + t * 2, 1], 0.9, 0.9, IRON, 8));
    return n > 0 ? [[20.5, 8, 30 + n * 3]] : [];
  },
  i(h, R, n, lit) {
    const up = 26 + n * 4.4;
    drum(h, -11.5, 1, 0, 5, 10.6, 9.9, STONE, 16); drum(h, -11.5, 1, 5, up, 9.6, 5.6, 'brick:#93695a', 16);
    for (const z of [9, 15, 21]) drum(h, -11.5, 1, z, z + 1.1, 9.5 - (z - 5) * 0.16, 9.4 - (z - 5) * 0.16, IRON, 16);
    drum(h, -11.5, 1, up, up + 3.4, 6.8, 6.2, DARK, 16);
    if (lit) h.ball(-11.5, 1, up + 3, 4.6, FIRE, [1, 1, 0.55]); else drum(h, -11.5, 1, up + 3.4, up + 3.6, 5, 5, 'coal:#1c1a1f', 12);
    h.rod([-4, 2, up - 2], [3, 3, 13], 1.2, 1.2, IRON, 8).rod([-19, 2, up - 6], [-20, 2, 0], 1.1, 1.1, IRON, 8);
    h.box(-11.5, -9, 4, 6.4, 3, 8, STONE).box(-11.5, -10.6, 3.2, 3.8, 0.5, 5.4, lit ? FIRE : 'coal:#1c1a1f');
    wall(h, 9, 2.5, 27, 15.5, 12, BRICK); gable(h, 9, 2.5, 12, 28.6, 15.5, 7.6, R, BRICK); h.box(9, 2.5, 20.6, 16, 4, 2.6, 'slate:#6d6461'); panes(h, -3, 21, 4, -5.3, [6.4], lit ? LIT : PANE, 3, 5);
    stack(h, 20, 8.5, 0, 34 + n * 4, 2.5);
    for (let i = 0; i < 4; i++) h.box(1 + i * 5, -11.4, 1, 4.2, 2, 1.7, 'metal:#d08a52').box(3.4 + i * 5, -11.4, 2.7, 4.2, 2, 1.7, i < 3 ? 'metal:#d08a52' : 'metal:#d08a52');
    return [[20, 8.5, 35 + n * 4], [-11.5, 1, up + 5]];
  },
  b(h, R, n, lit) {
    const t = 15 + n * 1.8;
    wall(h, -6, 2.5, 27, 16.5, t, BRICK); gable(h, -6, 2.5, t, 28.4, 16.5, 8.4, R, BRICK); panes(h, -18.5, 6.5, 4, -5.8, n ? [5.5, 12] : [6], lit ? LIT : PANE);
    h.box(-6, -6.2, 3.6, 4.4, 0.7, 7.2, WOOD).box(-6, 2.5, t + 7.6, 6, 5, 4, WOOD); gable(h, -6, 2.5, t + 9.6, 7, 5, 2.4, 'slate:#6d6461');
    drum(h, 14.5, 2.5, 0, 18 + n * 2, 7.6, 7, RED, 18); drum(h, 14.5, 2.5, 18 + n * 2, 19 + n * 2, 7.7, 7.7, 'stone:#cdbb9d', 18); cone(h, 14.5, 2.5, 19 + n * 2, 7.9, 13, R, 18); drum(h, 14.5, 2.5, 30 + n * 2, 35 + n * 2, 1.4, 2.3, 'plank:#efe6d3', 8);
    h.box(14.5, -4.9, 4.4, 3.6, 0.6, 6.4, 'plank:#6a4632');
    for (const [x, z] of [[2.6, 2.5], [7.8, 2.5], [13, 2.5], [18.2, 2.5], [5.2, 6.8], [10.4, 6.8], [15.6, 6.8]].slice(0, 5 + n)) cask(h, x, -11.6, z);
    return [[14.5, 2.5, 36 + n * 2]];
  },
  m(h, R, n, lit) {
    const up = 26 + n * 4.6;
    wall(h, -4.5, 2.5, 33, 17, up, BRICK); gable(h, -4.5, 2.5, up, 34.4, 17, 6.4, R, BRICK);
    for (let z = 7.4; z < up - 2; z += 7.4) h.box(-4.5, -6.2, z, 33.4, 0.5, 0.6, 'stone:#c9b699');
    panes(h, -20.5, 11.5, 7, -6.05, Array.from({ length: Math.floor((up - 2) / 7.4) }, (_, i) => 4.2 + i * 7.4), lit ? LIT : PANE, 2.4, 4.4);
    wall(h, 5, -7.2, 6, 4, up + 7, BRICK2); gable(h, 5, -7.2, up + 7, 6.8, 4, 4.4, R, BRICK2); h.rod([5, -9.4, up + 3], [5, -9.8, up + 3], 1.7, 1.7, 'plain:#f3ead6', 14); h.box(5, -9.5, 3, 3, 0.5, 6, 'plank:#5d3f2d');
    stack(h, 18.5, 5, 0, 48 + n * 5, 3);
    for (let i = 0; i < 3; i++) h.rod([-18 + i * 5.4, -11.6, 1.9], [-14.4 + i * 5.4, -11.6, 1.9], 1.9, 1.9, ['cloth:#dcd6c8', 'cloth:#8fb1c4', 'cloth:#c98a7a'][i], 12);
    return [[18.5, 5, 49 + n * 5]];
  },
  t(h, R, n, lit) {
    const up = 12 + n;
    wall(h, -4, 1.5, 34, 20, up, BRICK);
    for (let i = 0; i < 4; i++) { // the saw-tooth roof: glass to one side, slates to the other
      const [x0, x1, y0, y1] = [-21 + i * 8.5, -12.5 + i * 8.5, -8.9, 11.9];
      const g = lit ? LIT : 'glass:#8fa6ac';
      h.tri([x0, y0, up], [x0, y0, up + 7.4], [x0, y1, up + 7.4], g); h.tri([x0, y0, up], [x0, y1, up + 7.4], [x0, y1, up], g);
      h.tri([x0, y0, up + 7.4], [x1, y0, up], [x1, y1, up], R); h.tri([x0, y0, up + 7.4], [x1, y1, up], [x0, y1, up + 7.4], R);
      h.tri([x0, y0 + 0.2, up], [x1, y0 + 0.2, up], [x0, y0 + 0.2, up + 7.2], BRICK);
      for (let k = 0; k < 4; k++) h.box(x0 - 0.2, y0 + 2.6 + k * 5.2, up + 3.7, 0.5, 0.5, 7.2, IRON);
    }
    h.box(-4, -8.7, up, 34.6, 0.9, 0.9, 'stone:#c9b699');
    panes(h, -21, 12.6, 5, -8.55, [6], lit ? LIT : PANE, 3.6, 6);
    stack(h, 19, 6, 0, 33 + n * 3.4, 2.6); if (n > 2) stack(h, 19, -3.5, 0, 27 + n * 3, 2.2);
    h.box(-14, -12.4, 1.4, 6, 2.6, 2.2, 'plank:#a87f4e').rod([-16.4, -12.4, 3], [-11.4, -12.8, 3.2], 0.5, 0.5, IRON, 6).rod([-16, -12, 3.1], [-12, -13, 3.3], 0.4, 0.4, IRON, 6);
    return n > 2 ? [[19, 6, 34 + n * 3.4], [19, -3.5, 28 + n * 3]] : [[19, 6, 34 + n * 3.4]];
  },
  g(h, R, n, lit) {
    const k = 1 + n * 0.09;
    const q = 22;
    drum(h, -8, 1, 0, 3, 14, 13.8, STONE, q); drum(h, -8, 1, 3, 11 * k, 13.4, 12.6, RED, q); drum(h, -8, 1, 11 * k, 19 * k, 12.6, 9.4, RED, q); drum(h, -8, 1, 19 * k, 28 * k, 9.4, 5.8, RED, q); drum(h, -8, 1, 28 * k, 43 * k, 5.8, 4.1, RED, q);
    for (const [z, r] of [[11, 12.8], [19, 9.6], [28, 6]]) drum(h, -8, 1, z * k, z * k + 0.9, r, r, IRON, q);
    drum(h, -8, 1, 43 * k, 45 * k, 4.8, 4.8, 'stone:#8a7a6c', q); drum(h, -8, 1, 45 * k, 45 * k + 0.2, 3.6, 3.6, 'coal:#17151a', 12);
    for (const a of [-0.95, 0, 0.95]) { const [x, y] = [-8 + Math.sin(a) * 13.3, 1 - Math.cos(a) * 13.3]; h.box(x, y, 4.2, 5.4, 2.6, 8.4, STONE, [0, 0, a]).box(x + Math.sin(a) * 1.4, y - Math.cos(a) * 1.4, 3.6, 3, 0.4, 5.6, lit ? FIRE : 'coal:#1c1a1f', [0, 0, a]); }
    wall(h, 13.5, 3, 18, 14.5, 11, BRICK); gable(h, 13.5, 3, 11, 19.4, 14.5, 6.8, R, BRICK); panes(h, 5.5, 21.5, 3, -4.3, [6], lit ? LIT : PANE);
    for (let i = 0; i < 4; i++) { const x = 6 + i * 4.2; h.ball(x, -9.6, 1.9, 1.8, ['glass:#9fe0c8', 'glass:#e0b67a', 'glass:#8fc0e0', 'glass:#9fe0c8'][i], [1, 1, 1.1], undefined, 2).rod([x, -9.6, 3], [x, -9.6, 5], 0.6, 0.45, 'glass:#c8eadb', 8); }
    return [[-8, 1, 46 * k]];
  },
};
const plinth = (h, R) => {
  h.box(0, 0, 0.8, 49, 35, 1.6, R).box(0, 0, 1.3, 46, 32, 1.6, 'paving:#a89c88');
};

const MARKET = {
  hall(h, open) { // an arcade with a clock, and stalls when anybody's buying
    const [w, r] = open ? ['stone:#e4d6b6', 'slate:#7d5f92'] : ['stone:#a39a8b', 'slate:#6e696b'];
    h.box(0, 0, 0.7, 56, 32, 1.4, 'paving:#b3a88f');
    for (let i = 0; i < 6; i++) { drum(h, -21.5 + i * 8.6, -9, 1, 13, 1.25, 1.05, w, 10); h.box(-21.5 + i * 8.6, -9, 13.6, 3.2, 3.2, 1.2, w); }
    for (let i = 0; i < 5; i++) h.add(new T.TorusGeometry(3.3, 0.8, 5, 12, PI).rotateX(PI / 2), w, place(-17.2 + i * 8.6, -9, 11, [0, 0, 0]));
    wall(h, 0, 4, 47, 15, 15, w); h.box(0, -9, 15, 47.5, 2.6, 2, w); gable(h, 0, 0, 15.5, 50, 24, 10.5, r, w); panes(h, -21, 21, 5, -3.7, [7], open ? LIT : PANE, 3, 6);
    wall(h, 0, -1, 10, 10, 35, w); h.box(0, -1, 35, 11.4, 11.4, 1.6, w); cone(h, 0, -1, 35.8, 8.2, 13, r, 4); h.rod([0, -6.1, 28.5], [0, -6.7, 28.5], 3.3, 3.3, open ? 'plain:#fff4d8' : 'plain:#8d8578', 22).box(0, -6.9, 29.5, 0.5, 0.3, 2.5, DARK).box(0.9, -6.9, 28.5, 2, 0.3, 0.5, DARK); h.rod([0, -1, 48], [0, -1, 53], 0.3, 0.3, 'gold:#d9b25a', 5).ball(0, -1, 53.5, 0.9, 'gold:#d9b25a');
    if (open) for (let i = 0; i < 4; i++) { const x = -19 + i * 12.7; const c = ['cloth:#c25a4c', 'cloth:#efe3cb', 'cloth:#4d8a96', 'cloth:#e0ab4a'][i]; h.box(x, -16.5, 6.5, 10, 6.5, 0.6, c, [0.32, 0, 0]).box(x, -16, 2, 8.5, 4, 2.6, WOOD); h.both((t) => h.rod([x + t * 4.5, -19, 0], [x + t * 4.5, -19, 5.3], 0.35, 0.35, BEAM, 5)); for (let k = 0; k < 4; k++) h.ball(x - 3 + k * 2, -16.5, 3.9, 1, ['plain:#d98a3a', 'plain:#b5483a', 'plain:#7f9a4a', 'plain:#e6c65c'][(i + k) % 4]); }
  },
  port(h, open) { // a quay, a crane and a ship waiting for the tide
    const w = open ? 'stone:#e4d6b6' : 'stone:#a39a8b';
    h.box(0, 5, 1.8, 84, 20, 3.6, STONE);
    wall(h, -24, 8, 27, 12, 17, w, 3.6); gable(h, -24, 8, 20.6, 28.5, 12, 7.5, open ? 'slate:#7d5f92' : 'slate:#6e696b', w); panes(h, -36, -12, 4, 1.9, [10], open ? LIT : PANE, 3, 5);
    h.rod([4, 2, 3.6], [4, 2, 26], 1.3, 1, BEAM, 8).rod([4, 2, 23], [17, -7, 30], 0.9, 0.7, BEAM, 6).rod([17, -7, 30], [17, -7, 15], 0.22, 0.22, DARK, 4).box(17, -7, 13.5, 4, 4, 3.4, WOOD).rod([4, 2, 25], [-4, 6, 4], 0.3, 0.3, DARK, 4);
    const hull = new T.CylinderGeometry(7, 3.6, 46, 18, 1, false, PI / 2, PI).rotateZ(PI / 2).scale(1, 0.9, 1);
    h.add(hull, 'plank:#6b4632', place(20, -17, 7, [-PI / 2, 0, 0], [1, 1, 1]));
    h.box(20, -17, 7, 46, 11, 1.2, 'plank:#a57a4c').box(36, -17, 10.5, 11, 9, 6, 'plank:#8d6442').box(36, -21.7, 10.8, 8, 0.4, 2.2, LIT).rod([-3, -17, 7.5], [-14, -17, 13], 0.7, 0.4, BEAM, 5);
    for (const [x, t] of [[6, 42], [20, 50], [32, 38]]) { h.rod([x, -17, 7], [x, -17, t], 0.8, 0.45, BEAM, 7).rod([x, -22, t - 7], [x, -12, t - 7], 0.4, 0.4, BEAM, 5).rod([x, -22, t - 20], [x, -12, t - 20], 0.4, 0.4, BEAM, 5); if (open) h.box(x + 0.8, -17, t - 13.5, 0.5, 10.5, 12, 'cloth:#f2ead8').box(x + 0.8, -17, t - 27, 0.5, 11.5, 11, 'cloth:#ece0c8'); }
    for (const [x, y] of [[-6, -1], [-1, -2.5], [-9, 1]]) cask(h, x, y, 6.1); crate(h, 9.5, -1.5, 5);
  },
};

// ===================================================================== lines on the ground
const canal = (h, pts, R) => {
  strip(h, pts, 0, 21, 0.9, R, 1.4);
  strip(h, pts, 0, 16.5, 1.5, 'stone:#cbb890', 1);
  strip(h, pts, 0, 11, 1.7, 'water:#3f7f92');
};
const railway = (h, pts, R) => {
  strip(h, pts, 0, 21, 0.9, R, 1.4);
  strip(h, pts, 0, 16, 1.7, 'rock:#8d857b', 1.2);
  let left = 0;
  for (let i = 0; i < pts.length - 1; i++) {
    const [[x0, y0], [x1, y1]] = [pts[i], pts[i + 1]];
    const l = Math.hypot(x1 - x0, y1 - y0);
    const turn = Math.atan2(-(y1 - y0), x1 - x0);
    for (let d = left; d < l; d += 3.6) { const t = d / l; h.box(x0 + (x1 - x0) * t, -(y0 + (y1 - y0) * t), 2, 1.5, 10.5, 0.9, 'plank:#6d4f3a', [0, 0, turn]); left = d + 3.6 - l; }
  }
  for (const k of [-3, 3]) { strip(h, pts, k, 1, 3, 'metal:#d9d5cf', 0.8); }
};
const boat = (h, R) => { // lying along x, bow to the right
  h.box(-1, 0, 2.2, 23, 6, 3.4, 'plank:#3f302a').add(new T.ConeGeometry(3, 6, 4).rotateZ(-PI / 2), 'plank:#3f302a', place(13.4, 0, 2.2, [PI / 4, 0, 0])).box(-1, 0, 4, 23.4, 6.4, 0.6, R);
  h.box(-4.5, 0, 5.7, 13, 4.8, 3.4, R).box(-4.5, 0, 7.7, 13.8, 5.4, 0.7, 'plank:#efe3cb');
  for (let i = 0; i < 3; i++) h.both((t) => h.box(-9 + i * 4.2, t * 2.45, 5.9, 2, 0.3, 1.5, LIT));
  h.box(7, 0, 4.5, 6.5, 4.2, 1.2, 'plank:#6b4632').ball(7, 0, 5.2, 2.3, COAL, [1.3, 0.8, 0.5]).rod([-10, 0, 7.5], [-10, 0, 12], 0.7, 0.6, DARK, 8).rod([-13, 0, 4], [-15.5, 0, 6], 0.35, 0.35, BEAM, 5);
};
const train = (h, R) => {
  h.rod([4, 0, 6.6], [15, 0, 6.6], 3, 3, R, 16).rod([15, 0, 6.6], [15.9, 0, 6.6], 3.1, 2.8, DARK, 16).rod([15.9, 0, 6.6], [16.1, 0, 6.6], 1.1, 1.1, 'gold:#d9b25a', 12);
  for (const x of [6.5, 9.5, 12.5]) h.rod([x, 0, 6.6], [x + 0.5, 0, 6.6], 3.1, 3.1, 'gold:#d9b25a', 16);
  h.box(0.5, 0, 7.5, 7, 7, 9, R).box(0.5, 0, 12.5, 8.5, 8.5, 1, DARK); h.both((t) => h.box(0.5, t * 3.55, 9, 3.5, 0.2, 3, LIT));
  h.rod([13.2, 0, 9], [13.2, 0, 14], 1, 1, DARK, 10).rod([13.2, 0, 14], [13.2, 0, 15.2], 1.2, 1.9, DARK, 10).ball(9, 0, 10, 1.6, 'gold:#d9b25a', undefined, undefined, 2).box(7.5, 0, 3.4, 19, 5.6, 1.4, DARK).box(17, 0, 2.9, 1.2, 7.5, 2, 'lacquer:#a5382f');
  for (const x of [0, 5.5, 11]) h.both((t) => h.rod([x, t * 2.7, 4.3], [x, t * 3.5, 4.3], 2.4, 2.4, 'metal:#8a3a30', 14));
  h.both((t) => h.box(5.5, t * 3.8, 4.3, 12.5, 0.4, 0.7, 'metal:#d9d5cf'));
  for (const [x, c] of [[-10.5, COAL], [-23, 'plank:#c79b62']]) { h.box(x, 0, 5.5, 11, 6.8, 4.4, 'plank:#75503a').box(x, 0, 3.1, 11.5, 5.6, 0.9, DARK); if (c === COAL) for (let i = 0; i < 3; i++) h.ball(x - 3 + i * 3, 0, 7.9, 2.3, c, [1.2, 1.1, 0.6], [i, i, 0], 1); else for (let i = 0; i < 2; i++) crate2(h, x - 2.6 + i * 5.2, c); for (const k of [-3.5, 3.5]) h.both((t) => h.rod([x + k, t * 2.7, 3.7], [x + k, t * 3.4, 3.7], 1.8, 1.8, IRON, 12)); }
};
const crate2 = (h, x, c) => h.box(x, 0, 9.5, 4.4, 4.4, 3.8, c);

// ===================================================================== the land
const RIVERLINE = smooth(RIVER, 8);
const WIDE = RIVERLINE.map((_, i) => 17 + 42 * (i / RIVERLINE.length) ** 2.4);
const boxes = Object.keys(PLACES).map(covers);
const toBox = (x, y) => { let m = 1e9; for (const [l, t, r, b] of boxes) { const d = Math.hypot(Math.max(l - x, 0, x - r), Math.max(t - y, 0, y - b)); if (d < m) m = d; } return m; };
const WAYLINES = Object.values(LINES);
/** How high the ground is at a spot of the board. It's level wherever something may be built. */
export function height(x, y) {
  const inside = x > -80 && x < BOX.w + 80 && y > -60 && y < BOX.h + 80;
  let level = 1;
  if (inside) { let way = 1e9; for (const l of WAYLINES) { if (Math.abs(l[0][0] - x) > 260 && Math.abs(l[24]?.[0] - x) > 260) continue; way = Math.min(way, near(l, x, y)); } level = step(10, 74, Math.min(toBox(x, y), way - 9)); }
  let river = 1e9; let i = 0;
  RIVERLINE.forEach(([a, b], k) => { const d = Math.hypot(a - x, b - y); if (d < river) { river = d; i = k; } });
  const bank = river - WIDE[i] / 2;
  level *= step(2, 60, bank);
  const rim = step(60, -330, y) * 190 + step(-40, -520, x) * 130 + step(BOX.w + 40, BOX.w + 520, x) * 130;
  return hills(x, y) * (14 * level) + rim * (0.35 + 0.95 * hills(x * 1.3, y * 1.3)) * level - (bank < 5 ? step(5, -4, bank) * 5 : 0);
}


// ===================================================================== the view
const TONE = { canal: new T.Color('#ffffff'), rail: new T.Color('#e2d6c4') };
const SOOT = new T.Color('#a3988f');
const WHITE = new T.Color('#ffffff');

export class View extends Stage {
  constructor(host, opts) {
    super(host, { bleed: true, breeze: true, mood: 'golden', ...opts });
    this.world = new T.Group();
    this.scene.add(this.world);
    this.paintwork = craft({ envMapIntensity: 0.9 });
    this.earth = craft({ envMapIntensity: 0.35, clouds: 0.34, damp: 0 });
    this.scenery = craft({ envMapIntensity: 0.45, clouds: 0.3 });
    this.water = craft({ envMapIntensity: 1.25, clouds: 0.2 });
    this.shapes = new Map();
    this.standing = new Map();
    this.runs = [];
    this._land();
    this._woods();
    this._towns();
    this.ring = new T.Mesh(new T.TorusGeometry(27, 1.5, 8, 48), new T.MeshBasicMaterial({ color: new T.Color('#ffe0a0').multiplyScalar(2.2) }));
    this.ring.visible = false;
    this.world.add(this.ring);
    this.air('mote', { box: [-60, -760, 10, 1060, 40, 120], n: 90 }, { size: 1.3, scatter: 26, color: '#ffe9c0', power: 1.6, alpha: 0.5 }, this.world);
  }

  _land() {
    const [x0, x1, y0, y1] = [-900, 1900, -640, 1250];
    // fine near the board, coarser far away
    const xs = cuts(x0, x1, -90, 1090, 9, 44);
    const ys = cuts(y0, y1, -110, 800, 9, 40);
    const rnd = seeded('tarrow');
    const tones = { grass: ['#7f9455', '#8a9c5b', '#748b4e', '#93a262'], crop: ['#b7a75c', '#a9a65a', '#c4b26c', '#8f9d52'], wood: '#64794a', hill: '#8b9168', rock: '#8f877a', shore: '#a59a72', lane: '#a8926a' };
    const field = {};
    const lanes = WAYLINES;
    this.world.add(land(xs, ys, height, (x, y, z, c) => {
      const f = `${Math.floor((x + y * 0.22) / 92)},${Math.floor((y - x * 0.12) / 66)}`;
      field[f] ||= rnd() < 0.26 && x > -200 && x < 1200 ? tones.crop[Math.floor(rnd() * 4)] : tones.grass[Math.floor(rnd() * 4)];
      c.set(field[f]);
      const town = toBox(x, y);
      if (town < 22) c.lerp(new T.Color(tones.lane), 0.62 * (1 - town / 22));
      if (x > -60 && x < 1060 && y > -40 && y < 740) { let way = 1e9; for (const l of lanes) way = Math.min(way, near(l, x, y)); if (way < 9) c.lerp(new T.Color(tones.lane), 0.5 * (1 - way / 9)); }
      if (z > 26) c.lerp(new T.Color(tones.hill), Math.min(1, (z - 26) / 60)); if (z > 95) c.lerp(new T.Color(tones.rock), Math.min(0.85, (z - 95) / 70));
      let r = 1e9; let i = 0; RIVERLINE.forEach(([a, b], k) => { const d = Math.hypot(a - x, b - y); if (d < r) { r = d; i = k; } });
      const bank = r - WIDE[i] / 2; if (bank < 13) c.lerp(new T.Color(tones.shore), 1 - Math.max(0, bank) / 13);
      return 'grass';
    }, this.earth));
    const h = new Heap();
    strip(h, RIVERLINE, 0, WIDE.map((w) => w + 4), -0.6, 'water:#3b7c8e');
    const river = new T.Mesh(h.geometry(), this.water);
    river.receiveShadow = true;
    this.world.add(river);
    // a yard under every plot
    const y = new Heap();
    for (const [px, py] of Object.values(PLOTS)) { y.box(px, -(py - 18), 0.35, 47, 35, 0.9, 'earth:#ab9671'); for (const [a, b] of [[-22.5, -16], [22.5, -16], [-22.5, 16], [22.5, 16]]) y.box(px + a, -(py - 18) + b, 1.6, 1, 1, 3, WOOD); }
    const yards = new T.Mesh(y.geometry(), this.scenery);
    yards.castShadow = yards.receiveShadow = true;
    this.world.add(yards);
  }

  /** Trees by the hundred, each kind drawn in one go. */
  _woods() {
    const rnd = seeded('hollow');
    const spots = { fir: [], oak: [], bush: [] };
    const free = (x, y, gap) => toBox(x, y) > gap && !WAYLINES.some((l) => near(l, x, y) < gap + 10) && near(RIVERLINE, x, y) > gap + 24;
    const add = (kind, x, y, s) => spots[kind].push([x, y, s, rnd() * 6.3]);
    const many = this.level > 1 ? 1 : 0.5;
    for (let i = 0; i < 1500 * many; i++) {
      const far = i % 3 === 0;
      const [x, y] = far ? [-420 + rnd() * 1840, -320 + rnd() * 330] : [-300 + rnd() * 1600, -60 + rnd() * 1000];
      const thick = noise(x / 74 + 30, y / 74); // woods come in clumps
      if (thick < (far ? 0.42 : 0.55) || !free(x, y, 15)) continue;
      const cold = height(x, y) > 30 || noise(x / 160, y / 160 + 50) > 0.52;
      add(cold ? 'fir' : 'oak', x, y, 0.72 + rnd() * 0.62);
    }
    for (let i = 0; i < 150 * many; i++) { const [x, y] = [-40 + rnd() * 1080, -20 + rnd() * 760]; if (free(x, y, 6)) add(rnd() < 0.55 ? 'bush' : 'oak', x, y, 0.55 + rnd() * 0.5); }
    for (const [kind, list] of Object.entries(spots)) for (let v = 0; v < (kind === 'oak' ? 2 : 1); v++) plant(this.world, this.scenery, kind, list.filter((_, i) => i % (kind === 'oak' ? 2 : 1) === v).map(([x, y, s, a]) => [x, y, s, a, 0.9 + (a % 1) * 0.25]), height, v);
  }

  /** Cottages, a church and hedges round every town, and a few sheep in the fields. */
  _towns() {
    const rnd = seeded('parish');
    const h = new Heap();
    for (const [k, [, x, y, plots]] of Object.entries(SITES)) {
      const half = plots.length * 25;
      const lone = k === 'mon' || k === 'mal';
      const n = lone ? 1 : 3 + plots.length;
      const put = (px, py, g, turn) => { if (WAYLINES.some((l) => near(l, px, py) < 13) || near(RIVERLINE, px, py) < 22) return; h.put(g, place(px, -py, height(px, py) - 0.3, [0, 0, turn])); };
      for (let i = 0; i < n; i++) {
        const side = i % 4 === 3;
        const px = side ? x + (rnd() < 0.5 ? -1 : 1) * (half + 10 + rnd() * 9) : x - half + 8 + ((half * 2 - 16) * (i + rnd() * 0.5)) / n;
        const py = side ? y - 6 - rnd() * 24 : y - 49 - rnd() * 10;
        put(px, py, cottage(1.12 + rnd() * 0.26, PLASTER[Math.floor(rnd() * 4)], ROOFS[Math.floor(rnd() * 4)]), (rnd() - 0.5) * 0.5);
      }
      if (!lone && plots.length > 1) {
        const c = new Heap();
        wall(c, 0, 0, 7, 7, 21, STONE); c.box(0, 0, 21.5, 8, 8, 1, STONE); cone(c, 0, 0, 22, 5, 16, 'slate:#6f6a6c', 4); c.box(0, -3.7, 16, 2, 0.4, 4, LIT);
        wall(c, 10.5, 0, 15, 8.5, 9.5, STONE); gable(c, 10.5, 0, 9.5, 15.5, 8.5, 6, 'slate:#6f6a6c', STONE); panes(c, 4, 17.5, 3, -4.4, [5], LIT, 1.6, 4);
        put(x + half * 0.3, y - 62, c, -0.1);
      }
    }
    for (let i = 0; i < 46; i++) { // sheep
      const [x, y] = [20 + rnd() * 960, 40 + rnd() * 640];
      if (toBox(x, y) < 14 || WAYLINES.some((l) => near(l, x, y) < 18) || near(RIVERLINE, x, y) < 34) continue;
      const s = new Heap();
      s.ball(0, 0, 2.5, 1.9, 'snow:#efe9dc', [1.35, 0.9, 0.9], undefined, 1).ball(2.7, 0, 3.1, 0.9, 'plain:#3b3330', [1.2, 0.8, 0.9]);
      for (const a of [-1.2, 1.2]) s.both((t) => s.rod([a, t * 0.8, 0], [a, t * 0.8, 1.6], 0.28, 0.28, 'plain:#3b3330', 4));
      h.put(s, place(x, -y, height(x, y), [0, 0, rnd() * 6.3]));
    }
    const m = new T.Mesh(h.geometry(), this.scenery);
    m.castShadow = m.receiveShadow = true;
    this.world.add(m);
  }

  _shape(key, make) {
    if (!this.shapes.has(key)) {
      const h = new Heap();
      const extra = make(h);
      const g = h.geometry();
      g.userData.shared = true; // many pieces, one shape; freed with the view
      g.userData.smoke = extra;
      this.shapes.set(key, g);
    }
    return this.shapes.get(key);
  }

  _piece(key, shape, make) {
    let m = this.standing.get(key);
    if (m && m.shape !== shape) { m.mesh.removeFromParent(); this.standing.delete(key); m = null; }
    if (!m) {
      m = { shape, mesh: new T.Mesh(this._shape(shape, make), this.paintwork), fresh: true };
      m.mesh.castShadow = m.mesh.receiveShadow = true;
      this.world.add(m.mesh);
      this.standing.set(key, m);
    } else m.fresh = false;
    m.used = true;
    return m;
  }

  sync(d) {
    if (!d?.view) return;
    this.setLens(d.tilt, d.distance);
    this.resize();
    const { k, x, y } = d.view;
    this.world.scale.setScalar(k);
    this.world.position.set(x - this.w / 2, this.h / 2 - y, 0);
    if (this.post) Object.assign(this.post.look, { reach: 15 * k + 6, sharp: this.far * 0.34 });
    const news = `${d.game}|${d.seq}|${d.era}|${JSON.stringify(d.board)}|${JSON.stringify(d.links)}|${d.open.join()}`;
    if (news !== this.seen) {
      const first = !this.seen || this.game !== d.game;
      this.seen = news;
      this.game = d.game;
      this._stand(d, first);
      const n = Object.keys(d.board).length;
      const to = TONE[d.era].clone().lerp(SOOT, Math.min(0.36, n * 0.01 + (d.era === 'rail' ? 0.06 : 0)));
      const from = this.earth.color.clone();
      const paint = (c) => { this.earth.color.copy(c); this.scenery.color.copy(c).lerp(WHITE, 0.45); this.water.color.copy(c).lerp(WHITE, 0.3); }; // houses and trees don't get quite as dirty as the ground
      if (first) paint(to); else this.move(d.era === this.era ? 900 : 2600, (t) => paint(from.clone().lerp(to, swing(t))));
      const late = d.round / d.rounds;
      const mood = d.era === 'canal' ? (late > 0.55 ? 'golden' : 'alpine') : late > 0.7 ? 'dusk' : 'smog';
      this.setMood(mood, first ? 0 : 3200);
      const bright = { alpine: 0.7, golden: 1.2, smog: 2, dusk: 3.4 }[mood];
      this.paintwork.knobs.uGlow.value = this.scenery.knobs.uGlow.value = bright;
      this.era = d.era;
    }
    this.ring.visible = !!d.at;
    if (d.at) { const [a, b] = PLOTS[d.at]; this.ring.position.set(a, -(b - 18), 3.5); this.ring.scale.set(1.05, 0.82, 1); }
    this.draw();
  }

  _stand(d, first) {
    for (const m of this.standing.values()) m.used = false;
    const smoky = [];
    for (const [at, [pid, w, level, , done]] of Object.entries(d.board)) {
      const R = d.colours[d.house[pid]];
      const [x, y] = PLOTS[at];
      const key = `w-${at}-${w}${level}${pid}`;
      const was = this.standing.get(key);
      const lit = done ? 1 : 0;
      const p = this._piece(key, `${w}${level}${R}${lit}`, (h) => { plinth(h, `lacquer:${R}`); const s = WORKS[w](h, `slate:${R}`, level, lit); if (!lit && 'mtg'.includes(w)) { crate(h, 21, -13, 5); crate(h, 15.5, -13.5, 4, 'plank:#b58a55'); crate(h, 20.5, -7.5, 4.5, 'plank:#d0a56a'); } return s; });
      const s = 0.9 + level * 0.02;
      if (p.fresh) {
        p.mesh.position.set(x, -(y - 18), 0.4);
        p.mesh.scale.setScalar(s);
        if (!first && !was) {
          this.move(1100, (t) => { p.mesh.scale.set(s, s, s * (0.02 + 0.98 * ease(t))); });
          const dust = this.air('steam', [[x, -(y - 18), 2]], { each: 26, once: true, life: 1.4, size: 9, grow: 2.2, drift: [0, 0, 9], scatter: 34, color: '#d8c6a4', alpha: 0.5 }, this.world);
          if (dust) this.move(2400, () => {}, { done: () => this.drop(dust) });
        }
      }
      if (lit) for (const [a, b, c] of p.mesh.geometry.userData.smoke || []) smoky.push([x + a * s, -(y - 18) + b * s, 0.4 + c * s]);
    }
    const plume = JSON.stringify(smoky);
    if (plume !== this.plume) {
      this.plume = plume;
      if (this.smoke) this.drop(this.smoke);
      this.smoke = smoky.length ? this.air('smoke', smoky, { each: 9, life: 7.5, size: 5.2, grow: 3.3, drift: [3.4, 1.6, 6.2], scatter: 5, color: '#6b625e', alpha: 0.62 }, this.world) : null;
    }
    this.runs = [];
    for (const [w, pid] of Object.entries(d.links)) {
      const R = d.colours[d.house[pid]];
      const pts = LINES[w];
      const rail = d.era === 'rail';
      const p = this._piece(`l-${w}`, `${d.era}-${w}${R}`, (h) => (rail ? railway : canal)(h, pts, `lacquer:${R}`));
      const v = this._piece(`v-${w}`, `${d.era}-go${R}`, (h) => (rail ? train : boat)(h, `lacquer:${R}`));
      v.mesh.scale.setScalar(rail ? 0.72 : 0.86);
      const r = seeded(w);
      const run = { m: v.mesh, pts, rail, t: 0.2 + r() * 0.6, way: r() < 0.5 ? 1 : -1, pace: (rail ? 26 : 9) * (0.8 + r() * 0.4), len: pts.reduce((s, q, i) => s + (i ? Math.hypot(q[0] - pts[i - 1][0], q[1] - pts[i - 1][1]) : 0), 0), wait: 0 };
      const old = v.run;
      if (old) Object.assign(run, { t: old.t, way: old.way, wait: old.wait });
      v.run = run;
      this.runs.push(run);
      this._drive(run, 0);
      if (v.fresh && !first) this.move(800, (t) => { p.mesh.position.z = -4 * (1 - ease(t)); });
    }
    for (const k of Object.keys(PLACES)) {
      if (!isMarket(k)) continue;
      const open = d.open.includes(k);
      const port = k === 'gat';
      const m = this._piece(`m-${k}`, `${port ? 'port' : 'hall'}${open}`, (h) => { MARKET[port ? 'port' : 'hall'](h, open); });
      m.mesh.position.set(SPOT[k][0], -(SPOT[k][1] - (port ? 22 : 17)), 0.2);
      m.mesh.scale.setScalar(port ? 1 : 0.94);
    }
    let late = 0;
    for (const [key, m] of this.standing) {
      if (m.used) continue;
      this.standing.delete(key);
      const again = key[0] === 'w' && [...this.standing.keys()].some((x) => x.startsWith(key.split('-').slice(0, 2).join('-')) && this.standing.get(x).used);
      if (first || key[0] === 'm' || again) { m.mesh.removeFromParent(); continue; }
      const { x, y, z } = m.mesh.scale;
      const wait = Math.min(1200, (late++) * 60); // when an age ends the old works come down one after another
      this.move(620, (t) => { m.mesh.scale.set(x, y, z * Math.max(0.01, 1 - t * t)); if (key[0] !== 'w') m.mesh.position.z = -4 * t; }, { delay: wait, done: () => m.mesh.removeFromParent() });
    }
  }

  /** Move a barge or a train along its line. They stop a while at each end. */
  _drive(r, dt) {
    if (r.wait > 0) r.wait -= dt;
    else {
      r.t += (r.way * r.pace * dt) / r.len;
      const end = r.rail ? 0.16 : 0.13;
      if (r.t > 1 - end || r.t < end) { r.t = Math.min(1 - end, Math.max(end, r.t)); r.way *= -1; r.wait = r.rail ? 3 : 2; }
    }
    const f = r.t * (r.pts.length - 1);
    const i = Math.min(r.pts.length - 2, Math.floor(f));
    const [a, b] = [r.pts[i], r.pts[i + 1]];
    const u = f - i;
    r.m.position.set(a[0] + (b[0] - a[0]) * u, -(a[1] + (b[1] - a[1]) * u), r.rail ? 1.2 : 0.7 + Math.sin((r.t * 40)) * 0.15);
    const want = Math.atan2(-(b[1] - a[1]), b[0] - a[0]);
    r.m.rotation.z = r.rail ? want : want + (r.way < 0 ? PI : 0);
  }

  tick(now) {
    const dt = Math.min(0.1, (now - (this.then || now)) / 1000);
    this.then = now;
    if (this.breezy) for (const r of this.runs) this._drive(r, dt);
  }

  dispose() {
    super.dispose();
    for (const g of this.shapes.values()) g.dispose();
    for (const m of [this.paintwork, this.earth, this.scenery, this.water]) m.dispose();
  }
}
export const KINDS = { works: Object.keys(WORKS) };
/** For the shelf on the front page. */
export { WORKS, plinth, canal, railway, boat, train, cottage };
