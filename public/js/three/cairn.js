// The lost city of Vell, seen from across the gorge: camps under the peaks, three terraces of old
// stone, waterfalls, mist that thins a little every morning, and whatever has moved in since.
// Everything is made in code, and each piece is one mesh.
import { T, Stage, ease, swing } from './stage.js';
import { Heap, place, shade } from './heap.js';
import { clock, craft, noiseBlock } from './craft.js';
import { cuts, land, noise, plant, step, wild } from './land.js';
import { LEVEL, SPOT, MIST, inGorge, isCamp, levelOf, seeded } from '../cairn/map.js';

const BRASS = 'gold:#c49a55';
const BONE = 'plaster:#ece0c8';
const STONE = 'stone:#cbb994';
const DARK = 'metal:#2b2424';
const WOOD = 'plank:#7a5337';
const COPPER = 'metal:#c2744e';
const VERD = 'slate:#5f978c';
const TEAL = 'slate:#3f7c82';
const ROOF = 'slate:#a85a45';
const PANE = 'glass:#2b4a50';
const GLOW = 'glow:#ffd98a';
const FIRE = 'fire:#ff8a36';
const WEED = ['leaf:#6f7a4a', 'leaf:#7d8a55', 'leaf:#5d6a45'];
const AMBER = 'glass:#ffa62e';
const PI = Math.PI;

// ------------------------------------------------------------------ builders' tools (front is −y, up is +z)
const wall = (h, x, y, w, d, t, c, z = 0) => h.box(x, y, z + t / 2, w, d, t, c);
const cap = (h, x, y, z, r, up, c, n = 4, turn = PI / 4) => h.add(new T.ConeGeometry(r, up, n).rotateX(PI / 2).rotateZ(turn), c, place(x, y, z + up / 2, [0, 0, 0]));
const pole = (h, x, y, z0, z1, r, c, n = 8) => h.rod([x, y, z0], [x, y, z1], r, r * 0.88, c, n);
const arch = (h, x, y, w, t, c = PANE, z = 0) => { wall(h, x, y, w, 1.4, t, c, z); h.rod([x, y + 0.7, z + t], [x, y - 0.7, z + t], w / 2, w / 2, c, 12); };
const gable = (h, x, y, z, w, d, up, c) => {
  const [a, b, e, f] = [[x - w / 2, y - d / 2, z], [x + w / 2, y - d / 2, z], [x + w / 2, y + d / 2, z], [x - w / 2, y + d / 2, z]];
  const [r, s] = [[x - w / 2, y, z + up], [x + w / 2, y, z + up]];
  h.tri(a, b, s, c); h.tri(a, s, r, c); h.tri(e, f, r, c); h.tri(e, r, s, c); h.tri(f, a, r, c); h.tri(b, e, s, c);
};
const dial = (h, x, y, z, r) => { h.rod([x, y, z], [x, y - 1.6, z], r, r, BONE, 16); h.box(x, y - 2, z + r * 0.3, 1.2, 0.8, r * 0.7, DARK).box(x + r * 0.25, y - 2, z, r * 0.6, 0.8, 1.2, DARK); };
const weed = (h, x, y, z, up, rnd) => { let [a, b] = [x, z]; for (let i = 0; i < 3; i++) { const n = [a + (rnd() - 0.5) * 7, b + up / 3]; h.rod([a, y, b], [n[0], y, n[1]], 2 - i * 0.5, 1.5 - i * 0.5, WEED[i], 4); [a, b] = n; } };


// ===================================================================== the places
const PLACES = {
  q1(h) { // goat market
    wall(h, 0, 4, 66, 20, 20, 'stone:#a8966f');
    for (let i = 0; i < 6; i++) h.box(-27.5 + i * 11, -8, 24, 11, 22, 1.6, i % 2 ? BONE : 'cloth:#a5483f', [0.42, 0, 0]);
    for (const x of [-30, 0, 30]) pole(h, x, -17, 0, 20, 1.1, WOOD);
    h.box(-15, -13, 6, 24, 9, 9, WOOD).box(15, -13, 6, 24, 9, 9, WOOD);
    for (let i = 0; i < 6; i++) h.ball(-23 + i * 9, -13, 11.5, 3, i < 3 ? 'plaster:#e6c67a' : 'plaster:#c9803f', [1.2, 0.9, 0.8], undefined, 0);
    h.ball(27, -19, 7, 4.4, BONE, [0.8, 1.3, 0.9]).ball(27, -25, 11, 2.8, BONE); h.both((t) => h.rod([27 + t * 2, -17, 0], [27 + t * 2, -17, 5], 0.8, 0.8, DARK, 4).rod([27 + t * 2, -22, 0], [27 + t * 2, -22, 5], 0.8, 0.8, DARK, 4).rod([27 + t * 1.2, -24.6, 13], [27 + t * 2.4, -22, 16], 0.7, 0.2, 'stone:#8d7f6a', 4));
  },
  q2(h) { // map house
    wall(h, 0, 4, 56, 24, 30, STONE); gable(h, 0, 4, 30, 62, 30, 19, TEAL);
    for (const x of [-18, 18]) arch(h, x, -8.5, 8, 11, PANE, 8);
    arch(h, 0, -8.8, 11, 15, 'plank:#4a3425');
    pole(h, -20, 6, 40, 62, 2.6, STONE); h.ball(-20, 6, 64, 4.4, GLOW).rod([20, 0, 42], [31, -7, 53], 2.6, 3.8, BRASS, 8);
  },
  q3(h) { // kilns
    for (const x of [-18, 18]) {
      h.ball(x, 4, 8, 17, 'plaster:#b87a55', [1, 0.9, 1.35]); pole(h, x, 4, 26, 45, 5.4, 'plank:#96603f');
      arch(h, x, -11.5, 12, 8, 'coal:#2a1712'); h.ball(x, -12.6, 4, 3.6, FIRE, [1.2, 0.5, 1]);
    }
    for (let i = 0; i < 5; i++) h.box(-4 + (i % 3) * 5, -13, 2 + Math.floor(i / 3) * 4, 4.4, 4.4, 3.6, i % 2 ? 'slate:#3d7f9b' : BONE, [0, 0, i * 0.2]);
  },
  q4(h) { // tavern
    wall(h, 0, 4, 54, 24, 26, 'cloth:#b7996b'); gable(h, 0, 4, 26, 62, 32, 20, 'plank:#6b4a3a');
    h.both((s) => h.box(s * 17, -8.6, 14, 10, 1.4, 10, GLOW).box(s * 17, -9.4, 14, 1.2, 1, 10, WOOD));
    arch(h, 0, -8.8, 11, 13, 'plank:#4a2f22'); pole(h, 19, 8, 30, 54, 3.6, 'stone:#8d7f6a');
    h.box(33, -10, 27, 13, 1.4, 1.4, DARK).box(36, -10, 19, 11, 1.6, 12, BRASS);
    h.rod([-30, -15, 4], [-22, -15, 4], 4, 4, WOOD, 10);
  },
  q5(h) { // bell foundry
    wall(h, 0, 8, 62, 18, 17, 'stone:#7c6d55'); arch(h, -19, -1.6, 14, 9, 'coal:#2a1712'); h.ball(-19, -3, 5, 4, FIRE, [1.2, 0.5, 1]);
    pole(h, -26, -4, 0, 62, 2.6, WOOD); h.rod([-28, -4, 58], [18, -4, 58], 2.2, 2, WOOD, 6).rod([-24, -4, 42], [-10, -4, 57], 1.6, 1.6, WOOD, 5).rod([14, -4, 58], [14, -4, 50], 0.7, 0.7, DARK, 5);
    h.rod([14, -4, 24], [14, -4, 28], 14, 12, 'plank:#94713a', 14).rod([14, -4, 28], [14, -4, 45], 11.5, 7, BRASS, 14).ball(14, -4, 45, 7, BRASS, [1, 1, 0.7]).ball(14, -4, 22, 2.6, 'plank:#6d5128');
  },
  q6(h, rnd) { // amber diggings
    for (const [x, y, r] of [[-22, 8, 15], [2, 12, 20], [24, 7, 15]]) h.ball(x, y, 2, r, shade('stone:#8a6f55', 0.9 + rnd() * 0.2), [1.2, 0.8, 0.85], undefined, 1);
    arch(h, 0, -5, 17, 9, 'coal:#241a14'); h.both((t) => pole(h, t * 9.5, -6, 0, 19, 1.6, WOOD, 6)); h.box(0, -6, 19.6, 25, 3.4, 3, WOOD);
    for (const [x, y, z, r] of [[-22, -8, 3, 5], [-14, -13, 2, 3.4], [21, -9, 3, 4.6], [28, -5, 2.4, 3.6], [14, -14, 2, 3]]) h.ball(x, y, z, r, shade(AMBER, 0.9 + rnd() * 0.25), [1, 0.9, 1.2], [rnd(), rnd(), 0], 0);
    h.rod([22, 6, 13], [31, -2, 29], 1.1, 1, WOOD, 5).rod([26, -1, 32], [36, -4, 26], 1.4, 0.4, 'stone:#8f9a9e', 5);
  },
  bath(h) { wall(h, 0, 4, 58, 26, 22, STONE); h.ball(0, 4, 22, 19, VERD, [1.1, 0.75, 0.95], undefined, 2); pole(h, 0, 4, 38, 48, 1.4, BRASS); for (const x of [-21, -7, 7, 21]) arch(h, x, -9.6, 7, 9, PANE, 3); },
  court(h) { h.box(0, 0, 2, 66, 34, 4, STONE); for (let i = 0; i < 6; i++) for (let j = 0; j < 3; j++) h.box(-25 + i * 10, -10 + j * 9, 4.6, 8, 7.4, 1, (i + j) % 2 ? 'slate:#3d7f9b' : 'plaster:#e9b45a'); for (const x of [-30, -10, 10, 30]) { pole(h, x, 14, 4, 34, 2.8, 'plaster:#dccba6'); } h.box(0, 14, 36, 68, 7, 4, 'plaster:#dccba6'); h.ball(0, 0, 8, 5, 'plaster:#dccba6'); },
  scales(h) { wall(h, 0, 5, 52, 22, 26, STONE); h.box(0, 5, 27.5, 58, 27, 3.4, 'stone:#8d7a5c'); for (const x of [-15, 0, 15]) arch(h, x, -6.8, 8, 11, PANE, 3); pole(h, 0, 3, 28, 56, 1.8, BRASS); h.box(0, 3, 54, 46, 2, 2.2, BRASS); h.both((s) => h.rod([s * 21, 3, 54], [s * 21, 3, 43], 0.7, 0.7, BRASS, 4).rod([s * 21, 3, 42.6], [s * 21, 3, 40], 8, 4, BRASS, 10)); },
  arcade(h) { wall(h, 0, 5, 64, 24, 20, STONE); h.rod([-32, 5, 20], [32, 5, 20], 13, 13, 'cloth:#8fc3cb', 14); for (const x of [-24, -8, 8, 24]) { h.rod([x, 5, 20], [x + 1.6, 5, 20], 13.6, 13.6, BONE, 14); arch(h, x, -7.8, 10, 9, TEAL); } },
  smelter(h) { wall(h, -8, 5, 42, 24, 20, 'stone:#b8a27a'); gable(h, -8, 5, 20, 48, 30, 14, COPPER); pole(h, 23, 6, 0, 56, 6.4, 'plank:#96603f'); h.rod([23, 6, 55], [23, 6, 58], 7.4, 7.4, 'plank:#6f6047', 8); arch(h, -10, -7.8, 13, 9, 'coal:#2a1712'); h.ball(-10, -9, 5, 4, FIRE, [1.2, 0.5, 1]).rod([8, -13, 0], [8, -13, 8], 6, 5, COPPER, 10); },
  puppets(h) { wall(h, 0, 6, 56, 22, 38, 'cloth:#a5483f'); h.box(0, -4, 40, 62, 6, 5, BRASS); h.box(0, -5.6, 17, 38, 1.4, 28, 'coal:#1f171b'); h.both((s) => { for (let i = 0; i < 3; i++) h.rod([s * (18 - i * 4), -7, 31], [s * (19 - i * 3), -7, 4], 2.2, 2.6, 'cloth:#c96450', 6); }); h.rod([0, -9, 5], [0, -9, 14], 5, 2, BRASS, 8).ball(0, -9, 17, 3.4, BONE).rod([-3, -9, 20], [-6, -9, 31], 0.4, 0.4, BONE, 3).rod([3, -9, 20], [6, -9, 31], 0.4, 0.4, BONE, 3); h.box(0, -10, 2, 58, 8, 4, WOOD); },
  school(h) { wall(h, 0, 5, 48, 24, 24, STONE); gable(h, 0, 5, 24, 56, 31, 15, ROOF); wall(h, 0, 5, 11, 11, 16, STONE, 34); cap(h, 0, 5, 50, 10, 11, ROOF); h.ball(0, 0, 43, 3.2, BRASS); h.both((s) => arch(h, s * 15, -7.6, 8, 8, PANE, 6)); arch(h, 0, -7.8, 10, 13, WOOD); },
  clocks(h) { wall(h, 0, 6, 26, 24, 48, STONE); cap(h, 0, 6, 48, 22, 18, TEAL); dial(h, 0, -6.4, 35, 9.5); arch(h, 0, -6.8, 10, 12, WOOD); h.both((s) => { wall(h, s * 22, 4, 13, 14, 16, 'stone:#b8a27a'); dial(h, s * 22, -3.4, 10, 5.5); }); },
  aviary(h) { for (let i = 0; i < 7; i++) { const x = -27 + i * 9; const t = 20 + 26 * Math.sqrt(1 - (x / 31) ** 2); pole(h, x, 0, 0, t, 1.5, 'plaster:#dccba6', 5); if (i) { const w = -36 + i * 9; h.rod([w, 0, 20 + 26 * Math.sqrt(1 - (w / 31) ** 2)], [x, 0, t], 1.5, 1.5, 'plaster:#dccba6', 5); } } h.box(0, 0, 20, 58, 2.4, 2.4, 'plaster:#dccba6').box(0, 2, 1.6, 64, 22, 3.2, STONE); const bird = (x, z, c, s) => h.ball(x, -3, z, 4.4, c, [1.4, 0.8, 0.9]).ball(x + s * 5, -3, z + 4, 2.7, c).rod([x + s * 7, -3, z + 4], [x + s * 11, -3, z + 3], 1, 0.1, BRASS, 4).rod([x - s * 5, -3, z], [x - s * 12, -3, z - 2], 1.8, 0.8, c, 4); bird(-6, 25, VERD, 1); bird(14, 6.5, COPPER, -1); bird(16, 25, BONE, 1); },
  post(h) { wall(h, 0, 5, 54, 24, 23, STONE); gable(h, 0, 5, 23, 62, 31, 17, ROOF); h.box(0, -7.8, 14, 21, 1.6, 13, BONE).rod([-10, -9, 20], [0, -9, 13], 0.9, 0.9, 'cloth:#a5483f', 4).rod([10, -9, 20], [0, -9, 13], 0.9, 0.9, 'cloth:#a5483f', 4); h.both((s) => arch(h, s * 20, -7.6, 7, 8, PANE, 6)); h.rod([28, -12, 0], [28, -12, 13], 4.4, 4.4, 'cloth:#a5483f', 10).ball(28, -12, 13, 4.4, 'cloth:#a5483f'); },
  throne(h) { h.box(0, 2, 2, 70, 34, 4, 'stone:#a8966f').box(0, 4, 6, 54, 26, 4, 'stone:#b8a680').box(0, 6, 10, 38, 18, 4, STONE); wall(h, 0, 10, 24, 7, 46, STONE, 12); cap(h, 0, 10, 58, 13, 13, BRASS); h.box(0, 5.6, 32, 16, 2, 34, 'cloth:#a5483f').box(0, 3, 17, 18, 11, 7, 'cloth:#a5483f'); h.both((s) => { h.box(s * 11, 2, 20, 4, 12, 13, BRASS); pole(h, s * 29, -8, 4, 24, 2, BRASS); h.ball(s * 29, -8, 27, 3.4, GLOW); }); },
  library(h) { h.box(0, 4, 2, 72, 32, 4, 'stone:#a8966f'); wall(h, 0, 10, 60, 18, 28, 'stone:#a59273', 4); for (let i = 0; i < 5; i++) pole(h, -26 + i * 13, -6, 4, 32, 2.8, STONE); h.box(0, 2, 34, 70, 30, 4, STONE); gable(h, 0, 2, 36, 70, 30, 17, VERD); arch(h, 0, 0.4, 11, 15, 'plank:#4a3425', 4); for (let i = 0; i < 9; i++) h.box(-20 + i * 5, -13, 6 + (i % 3) * 1.6, 3.6, 5, 4 + (i % 3) * 3, ['cloth:#a5483f', TEAL, BRASS][i % 3]); },
  furnace(h) { h.ball(0, 6, 14, 27, 'stone:#7d5b4a', [1.1, 0.75, 1.15], undefined, 2); h.both((s) => { pole(h, s * 17, 8, 30, 62, 5, 'plank:#5d4a40'); h.rod([s * 17, 8, 61], [s * 17, 8, 64], 6, 6, 'plank:#3f322c', 8); }); h.rod([0, -11, 21], [0, -17, 21], 15, 13, 'plank:#4d3a31', 14).ball(0, -15, 21, 11.5, FIRE, [1, 0.4, 1]).ball(0, -18, 21, 6.6, GLOW, [1, 0.4, 1]); },
  garden(h, rnd) { h.box(0, 2, 1.6, 72, 34, 3.2, 'stone:#6d8a5f'); [[-24, 8, 0], [0, 4, 1], [24, 9, 2]].forEach(([x, y, i]) => { h.box(x, y, 6, 14, 12, 6, STONE); h.rod([x, y, 9], [x, y, 32], 5, 2.8, 'stone:#d3d8cf', 8).ball(x, y, 36, 4.4, 'stone:#d3d8cf'); if (i === 1) h.rod([x + 2, y, 29], [x + 12, y - 3, 39], 1.8, 1.4, 'stone:#d3d8cf', 5); if (i === 2) h.rod([x - 3, y, 28], [x - 9, y - 5, 20], 1.8, 1.4, 'stone:#d3d8cf', 5); }); for (let i = 0; i < 7; i++) h.ball(-32 + i * 11, -11 + rnd() * 3, 5, 3.6 + rnd() * 2, WEED[i % 3], undefined, undefined, 0); },
  nave(h) { wall(h, 0, 8, 36, 28, 32, STONE); gable(h, 0, 8, 32, 30, 0.1, 0.1, STONE); h.tri([-19, -6, 32], [19, -6, 32], [0, -6, 60], 'plaster:#d8c7a2'); h.tri([-19, -6, 32], [0, -6, 60], [0, 24, 60], TEAL); h.tri([-19, -6, 32], [0, 24, 60], [-19, 24, 32], TEAL); h.tri([19, -6, 32], [0, 24, 60], [0, -6, 60], TEAL); h.tri([19, -6, 32], [19, 24, 32], [0, 24, 60], TEAL); h.rod([0, -6.4, 40], [0, -8, 40], 7, 7, 'cloth:#8fc3cb', 14); arch(h, 0, -6.8, 13, 15); h.both((s) => { wall(h, s * 25, 4, 12, 12, 40, 'stone:#b8a680'); cap(h, s * 25, 4, 40, 10, 18, TEAL); }); },
  stars(h) { wall(h, 0, 5, 58, 26, 22, STONE); h.ball(0, 5, 22, 23, 'slate:#41567a', [1.05, 0.72, 1.05], undefined, 2); h.rod([4, -3, 34], [33, -17, 60], 4, 6, BRASS, 10).rod([33, -17, 60], [34, -17.6, 61], 5, 5, 'cloth:#8fc3cb', 10); for (const [x, y, z] of [[-13, -9, 33], [-5, -10, 38], [-17, -6, 27], [10, -10, 29], [-9, -11, 27]]) h.ball(x, y, z, 1.2, 'stone:#ffffff', undefined, undefined, 0); for (const x of [-20, 0, 20]) arch(h, x, -8.8, 8, 9, PANE, 3); },
};
/** Somewhere nobody has found yet: a broken archway, scrub, and the glint of a mask. */
function lost(h, rnd, masks) {
  const tone = () => shade('stone:#66706a', 0.82 + rnd() * 0.3);
  const up = 34 + rnd() * 8;
  h.both((s) => { // two piers, courses slipping, and what's left of the arch between them
    for (let i = 0; i < 5; i++) h.box(s * 21 + (rnd() - 0.5) * 2.4, 8 + (rnd() - 0.5) * 2, i * (up / 5) + up / 10, 13 - i * 0.6, 13, up / 5 + 0.4, tone(), [0, 0, (rnd() - 0.5) * 0.2]);
    for (let i = 0; i < 3 + (s > 0) * Math.floor(rnd() * 3); i++) { const a = PI * (s > 0 ? 0.06 + i * 0.14 : 0.94 - i * 0.14); h.box(Math.cos(a) * 21, 8, up + Math.sin(a) * 21, 9.4, 12, 8.4, tone(), [0, PI / 2 - a, 0]); }
  });
  h.box(0, 12, 6, 32, 3, 12, 'slate:#39433f');
  for (let i = 0; i < 5; i++) h.box(-24 + i * 12 + rnd() * 5, -5 - rnd() * 6, 2.4, 6 + rnd() * 6, 6, 5 + rnd() * 3, tone(), [rnd() * 0.4, 0, rnd() * 3]);
  for (let i = 0; i < 6; i++) weed(h, -32 + i * 12 + rnd() * 5, -1 - rnd() * 5, 0, 18 + rnd() * 20, rnd);
  for (let i = 0; i < masks; i++) { const x = masks > 1 ? (i ? 8.5 : -8.5) : 0; pole(h, x, 1, 0, 32, 1, WOOD, 5); h.ball(x, -1, 37, 7.4, 'plaster:#fff6e2', [0.9, 0.35, 1.15]).ball(x - 2.5, -3.6, 38.6, 1.6, DARK, undefined, undefined, 0).ball(x + 2.5, -3.6, 38.6, 1.6, DARK, undefined, undefined, 0).box(x, -3.6, 33.8, 4, 0.8, 1.1, 'cloth:#a5483f'); }
}

// ===================================================================== the wardens
const eyes = (h, x, y, z, r = 1.9) => h.both((s) => h.ball(s * x, y, z, r, GLOW, undefined, undefined, 0).ball(s * x, y - r * 0.8, z, r * 0.45, DARK, undefined, undefined, 0));
const WARDENS = {
  beetle(h) { h.ball(0, 1, 9, 13, 'leather:#5d4030', [1.2, 1.1, 0.5]); h.both((t) => { for (const y of [-6, 2, 9]) h.limb([[t * 11, y, 8], [t * 19, y - 1, 11], [t * 23, y - 3, 0.5]], 1.5, 'leather:#4a3326'); h.limb([[t * 4, -13, 10], [t * 9, -19, 16], [t * 7, -24, 13]], 0.8, 'leather:#4a3326').rod([t * 3, -14, 7], [t * 1.5, -20, 4], 1.8, 0.3, 'leather:#3a281e', 5); }); h.rod([0, 2, 13], [0, 2, 17], 13.5, 11.5, 'leather:#94713a', 14).rod([0, 2, 17], [0, 2, 33], 11, 6.6, BRASS, 14).ball(0, 2, 33, 6.6, BRASS, [1, 1, 0.7]).ball(0, 2, 39, 2, BRASS); eyes(h, 4.5, -12.5, 11.5); },
  adder(h) { let last = null; for (let i = 0; i <= 14; i++) { const t = i / 14; const q = [Math.sin(t * 7) * 13 * (1 - t * 0.5), 6 - t * 12, 4 + t * 38]; if (last) h.rod(last, q, 6.4 - t * 1.5, 6.2 - t * 1.5, i % 2 ? 'leather:#5f7a40' : 'leather:#7a9450', 8); last = q; } const [x, y, z] = last; h.ball(x, y - 3, z + 3, 7, 'leather:#7a9450', [1, 1.3, 0.85]); h.both((s) => h.ball(x + s * 4, y - 9, z + 5, 1.8, GLOW)); h.limb([[x, y - 4, z + 8], [x + 5, y - 10, z + 16], [x + 10, y - 14, z + 11]], 0.9, 'leather:#a8b870').ball(x + 10, y - 14, z + 8, 4, GLOW); },
  moth(h) { h.rod([0, 4, 14], [0, -2, 34], 3, 4.4, 'plaster:#c9b39a', 8).ball(0, -3.4, 37, 4.6, 'plaster:#d9c6ae'); h.both((t) => { const wing = (a, b, c, tone) => { h.tri(a, b, c, tone); h.tri(a, c, b, tone); }; wing([t * 2, 0, 34], [t * 29, 5, 47], [t * 26, 3, 25], 'leather:#8a6f8f'); wing([t * 2, 0, 34], [t * 26, 3, 25], [t * 2, 2, 24], 'leather:#7d6383'); wing([t * 2, 2, 25], [t * 22, 5, 22], [t * 13, 4, 7], 'leather:#6d5575'); wing([t * 2, 2, 25], [t * 13, 4, 7], [t * 2, 3, 15], 'leather:#634c6b'); h.rod([t * 20, 2, 35], [t * 20, 0.6, 35], 4, 4, 'plaster:#e6d3c0', 10).ball(t * 20, 0, 35, 1.9, DARK).rod([t * 13, 3, 16], [t * 13, 1.6, 16], 2, 2, BRASS, 8).limb([[t * 1.5, -5, 40], [t * 6, -8, 46], [t * 11, -8, 47]], 0.8, 'plaster:#c9b39a'); }); eyes(h, 2.3, -7, 38, 1.5); pole(h, 0, 3, 0, 15, 0.5, 'leather:#8d8299', 4); },
  tortoise(h, rnd) { h.ball(0, 2, 11, 19, 'leather:#7f8a78', [1.1, 0.9, 0.75], undefined, 1); for (let i = 0; i < 13; i++) { const a = i * 2.4; const r = 3 + i * 1.05; h.box(Math.cos(a) * r, 2 + Math.sin(a) * r * 0.75, 25.6 - r * r * 0.032, 7.4, 6, 3, ['plaster:#cbc2ab', 'plaster:#b3aa95', 'plaster:#bfb59c'][i % 3], [Math.sin(a) * -r * 0.035, Math.cos(a) * r * 0.045, rnd()]); } h.both((s) => { for (const y of [-9, 10]) h.rod([s * 14, y, 7], [s * 20, y - 3, 1], 4, 3, 'leather:#7c9a6c', 6); }); h.rod([0, -15, 9], [0, -21, 13], 4.4, 4, 'leather:#7c9a6c', 7).ball(0, -24, 14, 5.4, 'leather:#8bab79', [1, 1.15, 0.9]); eyes(h, 3.4, -27, 16, 1.5); pole(h, 9, 3, 22, 36, 0.8, DARK, 5); h.ball(9, 3, 37, 2.6, GLOW); },
  spider(h) { h.ball(0, 8, 22, 13, 'leather:#7a5a48', [1, 1.05, 0.95], undefined, 2).ball(0, -7, 15, 8.4, 'leather:#8d6a54', [1, 1, 0.9], undefined, 1); h.both((t) => { for (let i = 0; i < 4; i++) { const y = -10 + i * 6; h.limb([[t * 6, y * 0.6, 15], [t * (17 + (i % 2) * 2), y * 1.1, 31 - i * 2], [t * (26 + (i === 1 || i === 2 ? 3 : 0)), y * 1.9, 0.6]], 1.6, i % 2 ? 'leather:#5a4238' : 'leather:#6b5043'); } h.box(t * 23, -20, 6, 10, 3, 7, BONE, [0.5, 0, t * 0.3]).box(t * 23, -19.4, 5.4, 11, 2.4, 8, t > 0 ? 'leather:#a5483f' : TEAL, [0.5, 0, t * 0.3]); h.ball(t * 5.4, -13, 19, 1.2, GLOW, undefined, undefined, 0); }); eyes(h, 3, -14.6, 16.4, 2.2); h.rod([0, 6, 34], [0, 4, 35.6], 3, 2.4, BRASS, 10); },
  horse(h) { h.limb([[2, 8, 0], [7, 8, 7], [1, 6, 16], [-1, 3, 27]], 6.5, 'plaster:#a9b3ad'); h.ball(0, 5, 21, 9.5, 'plaster:#b7c1bb', [0.8, 1.1, 1.2]); h.rod([0, 2, 28], [0, -5, 41], 6, 4.6, 'plaster:#b7c1bb', 8).ball(0, -7, 43, 5.4, 'plaster:#b7c1bb', [0.85, 1.2, 1]).rod([0, -10, 42], [0, -18, 37], 4, 2.7, 'plaster:#a9b3ad', 8); for (let i = 0; i < 6; i++) h.box(0, 5 + Math.sin(i) * 1.5, 46 - i * 4.4, 1.6, 7, 4, 'plaster:#dfe7e2', [-0.4, 0, 0]); h.both((s) => h.rod([s * 3, -5, 46], [s * 4, -4, 52], 1.7, 0.2, 'plaster:#a9b3ad', 4).limb([[s * 6, -4, 22], [s * 8, -12, 27], [s * 7, -16, 20]], 1.9, 'plaster:#b7c1bb')); eyes(h, 3.6, -11, 44.5, 1.4); h.limb([[0, -19, 36], [0, -23, 28], [0, -24, 15]], 0.9, 'plaster:#9fd8e2'); },
  toad(h) { h.ball(0, 5, 12, 19, 'leather:#6f7a4a', [1.15, 0.95, 0.78], undefined, 2).ball(0, -7, 7, 15, 'plaster:#c9c08a', [1.15, 0.6, 0.55], undefined, 1); h.both((t) => { h.ball(t * 11, -5, 26, 6.4, 'leather:#7d8a55').ball(t * 17, 2, 4, 7, 'leather:#64703f', [0.9, 1.4, 0.7]).box(t * 17, -11, 1.4, 9, 8, 2.8, 'leather:#64703f'); h.ball(t * 11, -10.4, 27, 3.7, GLOW).ball(t * 11, -13.6, 27, 1.6, DARK, [1.5, 0.6, 0.7]); }); h.box(0, -14.6, 14.6, 27, 1.4, 1.5, 'leather:#3f4a2a'); for (const [x, y, z] of [[-14, 6, 22], [5, 10, 27], [15, 9, 20], [-3, 14, 25]]) h.ball(x, y, z, 2.3, 'leather:#8a9560', undefined, undefined, 0); h.rod([0, 0, 25], [0, 0, 36], 3.6, 3.3, BONE, 9).ball(0, 0, 39, 2.7, FIRE, [0.8, 0.8, 1.6]); },
  hedgehog(h) { h.ball(0, 5, 14, 15, 'leather:#8d7253', [1, 1.05, 0.92], undefined, 2).rod([0, -8, 11], [0, -21, 8], 7, 2.2, 'plaster:#d9bd94', 9).ball(0, -21.6, 8, 2.2, DARK); for (let i = 0; i < 60; i++) { const z = 1 - (2 * (i + 0.5)) / 60; const a = i * 2.399; const r = Math.sqrt(1 - z * z); const v = [Math.cos(a) * r, Math.sin(a) * r, z]; if (v[2] < -0.12 || v[1] < -0.5) continue; const q = i % 3 ? 24 : 28; h.rod([v[0] * 13, v[1] * 13 + 5, v[2] * 12 + 14], [v[0] * q, v[1] * q + 5, v[2] * q + 14], 1.7, 0.2, i % 2 ? 'leather:#a08a6a' : 'leather:#6b4f3a', 4); } h.both((t) => h.ball(t * 7, -9, 2.4, 3.4, 'leather:#6b4f3a', [1, 1.4, 0.7])); eyes(h, 4.4, -13.4, 13.4, 1.9); h.box(0, -10.6, 20.5, 9, 3, 10, BRASS, [0.5, 0, 0]).ball(0, -13, 21, 1.5, DARK, undefined, undefined, 0); },
  fungi(h) { for (const [x, y, up, r, c] of [[-15, 3, 19, 11, 'leather:#b8543f'], [15, 5, 22, 10, 'gold:#c98a3a'], [0, -4, 27, 13.5, 'leather:#8f5a86']]) { h.rod([x, y, 0], [x, y, up], r * 0.52, r * 0.36, 'plaster:#eadfc8', 9).ball(x, y, up, r, c, [1, 1, 0.66], undefined, 2).rod([x, y, up - 2.6], [x, y, up - 0.4], r * 0.96, r * 1.02, shade('plaster:#eadfc8', 0.9), 14); for (let i = 0; i < 6; i++) { const a = i * 1.05 + x; h.ball(x + Math.cos(a) * r * 0.62, y + Math.sin(a) * r * 0.62, up + r * 0.46, r * 0.14, 'plaster:#f8f0dc', undefined, undefined, 0); } h.both((t) => h.ball(x + t * r * 0.2, y - r * 0.44, up * 0.62, 1.1, DARK, undefined, undefined, 0)); h.ball(x, y - r * 0.47, up * 0.4, 1.8, DARK, [0.9, 0.5, 1.4], undefined, 0); } },
  scorpion(h) { h.ball(0, 0, 8, 11, 'leather:#a86a42', [1, 1.35, 0.6], undefined, 1); let last = [0, 12, 9]; [[0, 20, 13], [0, 24, 22], [0, 22, 32], [0, 14, 40], [0, 4, 43]].forEach((q, i) => { h.rod(last, q, 5.2 - i * 0.5, 4.7 - i * 0.5, i % 2 ? 'leather:#8d5a3a' : 'leather:#a86a42', 8).ball(...q, 5 - i * 0.5, 'leather:#b87a4a', undefined, undefined, 1); last = q; }); h.rod([0, 2, 43], [0, -7, 37], 3, 0.2, 'leather:#a5483f', 6); h.both((t) => { h.limb([[t * 6, -10, 8], [t * 15, -15, 12], [t * 17, -22, 15]], 2.3, 'leather:#8d5a3a').ball(t * 18, -25, 17, 5, 'leather:#a86a42', [0.8, 1.3, 0.8]).rod([t * 16, -29, 18], [t * 14.5, -35, 18], 2, 0.3, 'leather:#a86a42', 5).rod([t * 20, -29, 17], [t * 20, -35, 17], 2, 0.3, 'leather:#a86a42', 5); for (const y of [-5, 2, 9]) h.limb([[t * 8, y, 7], [t * 16, y + 1, 10], [t * 20, y, 0.6]], 1.2, 'leather:#7a4a2e'); }); h.rod([0, -7, 14], [0, -7, 15.4], 7.4, 7.4, DARK, 12).rod([0, -7, 15.4], [0, -7, 24], 4.7, 5, DARK, 12); eyes(h, 3.6, -14, 10.5, 1.8); },
  snail(h) { h.ball(0, -2, 4, 9, 'leather:#a59b84', [1, 2.5, 0.5]).rod([0, -18, 4], [0, -25, 17], 5, 4, 'leather:#a59b84', 8).ball(0, -26, 19, 4.8, 'plaster:#b3a992'); h.both((s) => h.rod([s * 2.4, -27, 22], [s * 4.5, -29, 30], 1, 0.7, 'leather:#a59b84', 5).ball(s * 4.5, -29, 31, 2, GLOW)); for (let i = 0; i < 16; i++) { const t = i / 16; const a = t * 4.4 * PI; const r = 14 * (1 - t); h.ball((1 - t) * 5.5 - 2, 4 + Math.cos(a) * r, 20 + Math.sin(a) * r, 8.4 * (1 - t * 0.62), i % 2 ? 'leather:#7a5a78' : 'leather:#97759a', [0.95, 1, 1], undefined, 1); } h.rod([0, 4, 38], [0, 4, 51], 5, 0.6, BONE, 4).box(0, 0.4, 43, 1.2, 1, 6, 'leather:#a5483f').box(0, 0.4, 44, 4, 1, 1.2, 'leather:#a5483f'); },
  mole(h, rnd) { for (let i = 0; i < 26; i++) { const [x, y] = [(rnd() - 0.5) * 50, -5 + (rnd() - 0.5) * 24]; const z = Math.max(0.6, 5 - Math.hypot(x, y + 5) * 0.16); h.rod([x, y, z], [x, y, z + 1.3], 3, 3, i % 3 ? BRASS : GLOW, 9); } h.ball(0, 5, 17, 15, 'leather:#4a4048', [0.95, 0.9, 1.25], undefined, 2).rod([0, -7, 22], [0, -19, 19], 6, 2.4, 'plaster:#e0a99a', 8).ball(0, -19.6, 19, 2.6, 'leather:#c96a62'); h.both((t) => { h.limb([[t * 11, -2, 17], [t * 16, -10, 12], [t * 13, -16, 9]], 3, 'leather:#3b3239'); for (let i = -1; i < 2; i++) h.rod([t * 13 + i * 2.2, -17, 9], [t * 12 + i * 2.6, -22, 6], 1.1, 0.2, BONE, 4); h.add(new T.TorusGeometry(3.9, 0.7, 6, 14).rotateX(PI / 2), BRASS, place(t * 5, -10, 27, [0, 0, 0])); h.ball(t * 5, -9.6, 27, 1.7, GLOW, undefined, undefined, 0); }); h.box(0, -10.2, 27.4, 3, 0.8, 0.9, BRASS).ball(0, -19, 9, 4.4, AMBER, [1, 0.9, 1.2]); },
  owl(h) { h.ball(0, 3, 18, 14, 'leather:#8d6b46', [0.98, 0.85, 1.32], undefined, 2).ball(0, 1, 36, 11, 'leather:#9a7850', [1.08, 0.9, 0.85], undefined, 2); h.both((t) => { h.ball(t * 13, 4, 18, 9.4, 'leather:#6b4f33', [0.42, 0.9, 1.45], [0, t * 0.14, 0]); h.rod([t * 7, 0, 42], [t * 10.5, 0, 51], 3, 0.2, 'leather:#6b4f33', 5).rod([t * 4.8, -8, 36.5], [t * 4.8, -9.6, 36.5], 5, 5, BONE, 14); for (let i = -1; i < 2; i++) h.rod([t * 5 + i * 1.6, -8, 0.8], [t * 5 + i * 2, -12, 0.6], 0.9, 0.5, BRASS, 4); }); eyes(h, 4.8, -10.6, 36.5, 3); h.rod([0, -10, 33.5], [0, -14, 30], 1.9, 0.2, BRASS, 5); dial(h, 0, -8.4, 18, 8.6); h.add(new T.TorusGeometry(8.6, 1.1, 6, 20).rotateX(PI / 2), BRASS, place(0, -9.4, 18, [0, 0, 0])); },
  cockerel(h) { pole(h, 0, 2, 0, 22, 1.6, 'leather:#8a6b3c'); h.box(0, 2, 12, 36, 1.4, 1.4, BRASS).box(0, 2, 12, 1.4, 26, 1.4, BRASS); h.both((s) => h.rod([s * 18, 2, 12], [s * 23, 2, 12], 2.6, 0.2, BRASS, 4)); h.ball(0, 3, 30, 10, VERD, [0.8, 1.3, 0.85]).rod([0, -7, 33], [0, -13, 43], 4.6, 3.4, VERD, 8).ball(0, -14, 45, 4.4, 'leather:#6fa196'); h.rod([0, -17, 45], [0, -26, 43], 1.8, 0.2, BRASS, 5); for (let i = 0; i < 3; i++) h.ball(0, -11 - i * 2.4, 50 + (i % 2), 2.3, 'leather:#a5483f', [0.5, 1, 1.4], undefined, 0); for (let i = -2; i <= 2; i++) h.rod([i, 12, 32], [i * 4, 26, 42 + Math.abs(i) * -3], 2.6, 0.8, i % 2 ? 'leather:#4b766f' : VERD, 5); h.both((s) => h.ball(s * 7.4, 4, 30, 7, 'leather:#4b766f', [0.4, 1.4, 0.8])); eyes(h, 3, -17, 46.4, 1.4); },
};

function scout(h, c_) {
  const c = `cloth:${c_}`;
  h.both((t) => { h.box(t * 3, -1.2, 1.4, 4.2, 7, 2.8, 'leather:#4a3425'); h.rod([t * 3, 0, 2.6], [t * 2.7, 0, 11], 2.5, 2.8, 'leather:#5d5148', 7); });
  h.rod([0, 0, 10], [0, 0, 20.5], 6.4, 4.8, c, 9).box(0, 0, 12.4, 11, 10, 1.7, 'leather:#5d4128').rod([0, 0, 19.6], [0, 0, 22.4], 4.8, 3.8, shade(c, 0.68), 9);
  h.box(0, 6.6, 16.5, 9.4, 5.6, 10.6, 'leather:#8d7250').rod([-6.4, 6.6, 23], [6.4, 6.6, 23], 2.4, 2.4, BONE, 8);
  h.both((t) => h.limb([[t * 5, 0, 18.4], [t * 8.4, -2.4, 13.6], [t * 8.4, -7, 13]], 1.9, shade(c, 0.86)).ball(t * 8.4, -7.6, 13, 1.9, 'plaster:#d8a982'));
  h.ball(0, -0.4, 25.4, 4.6, 'plaster:#e0b48c', undefined, undefined, 2);
  h.rod([0, -0.4, 27.2], [0, -0.4, 28.4], 9, 8.7, 'leather:#7a5a3a', 14).rod([0, -0.4, 28.4], [0, -0.4, 33.4], 5, 4.2, 'leather:#8d6b46', 12).rod([0, -0.4, 28.4], [0, -0.4, 30], 5.3, 5.2, c, 12);
  h.rod([9, -8.4, 0], [8, -7.4, 32], 0.8, 0.8, WOOD, 5).ball(8, -7.4, 32.6, 1.2, BRASS, undefined, undefined, 0);
}

// ===================================================================== the ground
const EDGE = [152, 338, 556]; // where each terrace ends
const [X0, X1] = [-1150, 2150];
/** The front edge of a terrace: dressed stone where the city is, broken rock to either side. */
const edge = (i, x) => { const out = Math.max(0, -50 - x, x - 1050); return EDGE[i] + Math.sin(x / 88 + i * 2) * 4 + step(0, 220, out) * (noise(x / 70 + i * 9, i) - 0.5) * 150; };
const DEEP = -210;
function height(x, y) {
  const out = Math.max(0, -50 - x, x - 1050);
  const wild_ = step(10, 260, out);
  const [a, b, c] = [edge(0, x), edge(1, x), edge(2, x)];
  const soft = 3 + wild_ * 26;
  let z = LEVEL.camp - (LEVEL.camp - LEVEL.ledge) * step(a - 2, a + soft, y) - LEVEL.ledge * step(b - 2, b + soft, y) + DEEP * step(c - 2, c + 40 + wild_ * 60, y);
  z += wild_ * (wild(x * 1.7, y * 1.7) - 0.3) * 190 * (y < c ? 1 : 0.35);
  if (y < 8) z += step(8, -520, y) * (110 + 620 * wild(x * 1.15 + 40, y * 1.15) ** 1.35) + step(8, -60, y) * 14 * noise(x / 24, y / 24);
  if (y > c + 40) z += step(c + 60, c + 420, y) * 150 * wild(x + 90, y);
  return z + (noise(x / 21, y / 21) - 0.5) * (1 + wild_ * 9);
}
const C = Object.fromEntries(Object.entries({ grass: '#7d8658', dry: '#9a9468', moss: '#5c6b47', rock: '#8b8480', dark: '#6b6568', scree: '#a39a90', snow: '#f1f3f8', earth: '#93866a', deep: '#4b4a55' }).map(([k, v]) => [k, new T.Color(v)]));
function paint(x, y, z, c) {
  const n = noise(x / 38, y / 38);
  const slope = Math.abs(height(x + 7, y) - z) + Math.abs(height(x, y + 7) - z);
  if (y > edge(2, x) + 6) { c.copy(C.dark).lerp(C.deep, step(-40, DEEP, z)); return 'rock'; }
  c.copy(C.grass).lerp(C.dry, n);
  if (y > -20) c.lerp(C.moss, step(0.4, 0.7, noise(x / 90 + 5, y / 60)) * 0.7);
  if (y < 0 && z > 215 + n * 60 && slope < 13) { c.copy(C.snow); return 'snow'; }
  if (slope > 5.5) { c.copy(C.rock).lerp(C.scree, n); return 'rock'; }
  return 'grass';
}

/** Sheets of drifting mist, thickest where the ground is deepest. */
const MIST_V = 'varying vec3 vW; varying vec2 vU; void main(){ vU = uv; vec4 w = modelMatrix * vec4(position, 1.); vW = position; gl_Position = projectionMatrix * viewMatrix * w; }';
const MIST_F = `precision highp float; precision highp sampler3D; varying vec3 vW; varying vec2 vU; uniform sampler3D uNoise; uniform float uTime, uThick, uSeed; uniform vec3 uTone;
float f(vec3 p){ return texture(uNoise, p * 4. / 48.).g; }
void main(){ vec2 q = vW.xy * .0085; float t = uTime * .02; float n = f(vec3(q + vec2(t, t * .3), uSeed + t * .6)) * .65 + f(vec3(q * 2.7 - vec2(t * 1.4, 0.), uSeed + 3.)) * .35;
  float a = smoothstep(.30, .74, n) * uThick; vec2 e = smoothstep(vec2(0.), vec2(.09, .05), vU) * smoothstep(vec2(0.), vec2(.09, .16), 1. - vU); a *= e.x * e.y;
  gl_FragColor = vec4(uTone * (.86 + .26 * n), a); }`;

export class View extends Stage {
  constructor(host, opts) {
    super(host, { bleed: true, breeze: true, mood: 'alpine', ...opts });
    this.world = new T.Group();
    this.scene.add(this.world);
    this.paintwork = craft({ envMapIntensity: 0.9 });
    this.earth = craft({ envMapIntensity: 0.4, clouds: 0.3, damp: 0 });
    this.scenery = craft({ envMapIntensity: 0.5, clouds: 0.24 });
    this.shapes = new Map();
    this.standing = new Map();
    this.z = MIST[0];
    this._ground();
    this._mist();
    this.ring = new T.Mesh(new T.TorusGeometry(44, 1.8, 8, 56), new T.MeshBasicMaterial({ color: new T.Color('#ffe0a0').multiplyScalar(2.2) }));
    this.ring.visible = false;
    this.world.add(this.ring);
  }

  /** Map position and height → where that is in the scene. */
  _at(x, y, z) { return [x, -y, z]; }

  _ground() {
    const many = this.level > 2 ? 1 : this.level > 1 ? 0.7 : 0.4;
    const rnd = seeded('vell');
    this.world.add(land(cuts(X0, X1, -120, 1120, 11, 34), cuts(-900, 1250, -40, 640, 7, 30), height, paint, this.earth));
    const h = new Heap();
    // each terrace: a paved street, a retaining wall with buttresses, and a parapet
    const [from, to] = [-52, 1052];
    [[8, 0, LEVEL.camp, LEVEL.ledge], [EDGE[0] + 14, 1, LEVEL.ledge, 0], [EDGE[1] + 14, 2, 0, DEEP]].forEach(([y0, i, z, z1], row) => {
      const tones = [['#b7aa90', '#aa9d84', '#c2b69d'], ['#a39a88', '#978e7c', '#ada492'], ['#8e8b80', '#838176', '#99968a']][row];
      const n = 46;
      const cell = (to - from) / n;
      const rows = Math.round((EDGE[i] - y0) / cell);
      const lost_ = () => rnd() < 0.05 + row * 0.05; // here and there the paving has gone back to grass
      for (let a = 0; a < n; a++) for (let j = 0; j < rows; j++) {
        if (lost_()) continue;
        const [xa, xb] = [from + a * cell, from + (a + 1) * cell];
        const f = (x, t) => [x, -(y0 + (edge(i, x) - y0) * t), z + 1.1];
        const c = shade(`paving:${tones[Math.floor(rnd() * 3)]}`, 0.95 + rnd() * 0.1);
        const [p, q, r, s] = [f(xa, j / rows), f(xb, j / rows), f(xb, (j + 1) / rows), f(xa, (j + 1) / rows)];
        h.tri(p, s, r, c); h.tri(p, r, q, c);
      }
      const deep = Math.max(z1, z - 90);
      for (let a = 0; a < n; a++) {
        const [xa, xb] = [from + a * cell, from + (a + 1) * cell];
        const [ya, yb] = [edge(i, xa) + 4, edge(i, xb) + 4];
        const c = shade(`stone:${tones[1]}`, 0.8 + rnd() * 0.12);
        h.tri([xa, -ya, z + 1], [xa, -ya - 3, deep], [xb, -yb - 3, deep], c); h.tri([xa, -ya, z + 1], [xb, -yb - 3, deep], [xb, -yb, z + 1], c);
        const turn = Math.atan2(ya - yb, cell);
        if (rnd() < 0.94) h.box((xa + xb) / 2, -(ya + yb) / 2 + 1, z + 2.4, cell + 0.3, 5, 3.6, shade(`stone:${tones[2]}`, 1.02 + rnd() * 0.08), [0, 0, turn]);
        if (a % 4 === 2) h.box((xa + xb) / 2, -(ya + yb) / 2 - 4, (z + deep) / 2 - 2, 9, 9, z - deep + 1, shade(`stone:${tones[0]}`, 0.86)).box((xa + xb) / 2, -(ya + yb) / 2 - 3, z + 3, 11, 11, 3, shade(`stone:${tones[2]}`, 1));
        if (rnd() < 0.36) for (let v = 0; v < 3; v++) h.ball(xa + rnd() * cell, -ya - 3, z - 2 - v * (4 + rnd() * 4), 3.4 - v * 0.7, WEED[v], [1.2, 0.5, 1.3], [v, 0, rnd()]); // ivy
      }
    });
    // flights of steps from one terrace to the next, between the signs
    const steps = (x, i, z) => { const y = edge(i, x); for (let k = 0; k < 8; k++) h.box(x, -(y + 5 + k * 5), z - 2.6 - k * 5.2 - 10, 28, 5.4, 26, shade('stone:#c4b797', 0.94 + (k % 2) * 0.05)); h.both((t) => h.box(x + t * 16, -(y + 22), z - 22, 4, 44, 48 - 14, 'stone:#b0a385', [0.76, 0, 0]).box(x + t * 16, -(y + 1), z + 6, 6, 6, 12, 'stone:#b7aa8c').ball(x + t * 16, -(y + 1), z + 14, 3.2, 'stone:#cfc3a4', undefined, undefined, 2)); };
    for (const x of [-20, 168, 499, 831, 1020]) steps(x, 0, LEVEL.camp);
    for (const x of [-20, 62, 282, 720, 940, 1020]) steps(x, 1, LEVEL.ledge);
    for (const [x, y, z] of [[60, 118, 84], [330, 122, 84], [668, 122, 84], [944, 118, 84], [170, 306, 42], [390, 308, 42], [610, 308, 42], [835, 306, 42], [60, 520, 0], [320, 528, 0], [500, 530, 0], [680, 528, 0], [950, 520, 0]]) { // lamps along the streets
      h.rod([x, -y, z], [x, -y, z + 17], 0.7, 0.55, DARK, 8).box(x, -y, z + 1.4, 3.4, 3.4, 2.4, 'stone:#a59a84').box(x, -y, z + 18.4, 2.8, 2.8, 3.6, GLOW).rod([x, -y, z + 20], [x, -y, z + 23], 2.8, 0.3, DARK, 8);
    }
    // the rest of the city, long fallen
    for (let i = 0; i < 90 * many; i++) {
      const side = rnd() < 0.5 ? -1 : 1;
      const x = side < 0 ? -70 - rnd() * 520 : 1070 + rnd() * 520;
      const y = 20 + rnd() * 500;
      const z = height(x, y);
      const t = shade('stone:#9c937f', 0.85 + rnd() * 0.25);
      const u = 8 + rnd() * 26;
      if (rnd() < 0.5) h.rod([x, -y, z - 2], [x + (rnd() - 0.5) * 4, -y, z + u], 4.2, 3.7, t, 12).rod([x, -y, z - 1], [x, -y, z + 3], 5.4, 5.2, t, 12); else h.box(x, -y, z + u * 0.3, 12 + rnd() * 26, 6, u * 0.7, t, [0, (rnd() - 0.5) * 0.1, rnd() * 3]);
    }
    // two falls, dropping terrace by terrace into the gorge, and the river far below
    const wet = new Heap();
    this.falls = [];
    for (const x of [-92, 1092]) {
      const ys = [-60, edge(0, x) + 6, edge(1, x) + 6, edge(2, x) + 10];
      const zs = [LEVEL.camp + 4, LEVEL.ledge + 4, 4, DEEP + 8];
      for (let i = 0; i < 3; i++) {
        const w = 19;
        const [ya, yb] = [i ? ys[i] + 12 : ys[0], ys[i + 1]];
        const flat = (y, z) => [[x - w, -y, z], [x + w, -y, z]];
        const [[a, b_], [c, d], [e, f]] = [flat(ya, zs[i]), flat(yb, zs[i]), flat(yb + 12, zs[i + 1])];
        wet.tri(a, c, d, 'water:#5c93a3'); wet.tri(a, d, b_, 'water:#5c93a3');
        wet.tri(c, e, f, 'snow:#d5e6ea'); wet.tri(c, f, d, 'snow:#d5e6ea');
        for (let k = 0; k < 7; k++) wet.box(x - w + 3 + k * 5.4, -(yb + 7 + (k % 3)), (zs[i] + zs[i + 1]) / 2, 2.4 + (k % 2), 1.4, zs[i] - zs[i + 1], k % 2 ? 'water:#7fb3bf' : 'snow:#eef6f7', [-0.16, 0, 0]);
        this.falls.push([x - 8, -(yb + 14), zs[i + 1] + 3], [x + 8, -(yb + 14), zs[i + 1] + 3]);
      }
    }
    wet.add(new T.PlaneGeometry(X1 - X0, 190, 1, 1), 'water:#3f6f7c', place((X0 + X1) / 2, -(EDGE[2] + 175), DEEP + 6, [0, 0, 0]));
    const w = new T.Mesh(wet.geometry(), craft({ envMapIntensity: 1.1, damp: 0 }));
    const g = new T.Mesh(h.geometry(), this.scenery);
    g.castShadow = g.receiveShadow = w.receiveShadow = true;
    this.world.add(w, g);
    // pines up the mountain, scrub among the ruins
    const grow = { fir: [], farfir: [], pine: [], bush: [], crag: [], reeds: [] };
    for (let i = 0; i < 2600 * many; i++) {
      const [x, y] = [X0 + 60 + rnd() * (X1 - X0 - 120), i % 3 ? 4 - rnd() * 520 : rnd() * 540];
      const inside = x > -120 && x < 1120;
      if (inside && y > -14) continue;
      const z = height(x, y);
      const steep = Math.abs(height(x + 9, y) - z) + Math.abs(height(x, y + 9) - z);
      if (steep > 15 || z > 330 || noise(x / 60 + 3, y / 60) < 0.36) { if (steep > 15 && rnd() < 0.05) grow.crag.push([x, y, 0.9 + rnd() * 1.4, rnd() * 6]); continue; }
      const near_ = y > -170 && x > -330 && x < 1330;
      grow[near_ ? (rnd() < 0.8 ? 'fir' : 'pine') : 'farfir'].push([x, y, 0.9 + rnd() * 0.7, rnd() * 6, 0.95 + rnd() * 0.35]);
    }
    for (let i = 0; i < 46; i++) { const row = i % 3; const x = -40 + rnd() * 1080; const y = [16, EDGE[0] + 20, EDGE[1] + 20][row] + rnd() * 6; grow[rnd() < 0.7 ? 'bush' : 'reeds'].push([x, y, 0.7 + rnd() * 0.6, rnd() * 6]); }
    for (const [k, list] of Object.entries(grow)) plant(this.world, this.scenery, k, list, height);
    this.air('steam', this.falls, { each: 5, life: 3.6, size: 9, grow: 2, drift: [0, -3, 7], scatter: 9, color: '#e8f0f3', alpha: 0.34 }, this.world);
    this.air('snow', { box: [X0, -60, 260, X1, 800, 420], n: Math.round(320 * many) }, { life: 26, size: 1.9, drift: [6, -2, -10], scatter: 16, alpha: 0.75 }, this.world);
    this.air('mote', { box: [-40, -550, 10, 1040, -10, 120], n: 60 }, { size: 1.4, scatter: 24, color: '#fff0cc', power: 1.4, alpha: 0.4 }, this.world);
  }

  _mist() {
    this.mist = new T.Group();
    const y0 = EDGE[0] - 20;
    for (let k = 0; k < (this.level > 1 ? 6 : 3); k++) { // thin sheets, one under another, so what's deeper in is paler
      const m = new T.Mesh(new T.PlaneGeometry(X1 - X0, 1050), new T.ShaderMaterial({ vertexShader: MIST_V, fragmentShader: MIST_F, transparent: true, depthWrite: false, side: T.DoubleSide, uniforms: { uTime: clock, uNoise: { value: noiseBlock() }, uThick: { value: [0.34, 0.4, 0.44, 0.5, 0.55, 0.6][k] }, uSeed: { value: k * 1.7 }, uTone: { value: new T.Color(['#f3f1f6', '#eae8f0', '#e0deea', '#d6d5e4', '#cccbdc', '#c2c2d6'][k]) } } }));
      m.position.set((X0 + X1) / 2, -(y0 + 525), -k * 11 - (k > 3 ? (k - 3) * 22 : 0));
      m.renderOrder = 4 - k;
      this.mist.add(m);
    }
    this.world.add(this.mist);
    this._settle(this.z);
  }

  _settle(z) {
    this.z = z;
    this.mist.position.z = z;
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
    const old = m;
    if (m && m.shape !== shape) { m.mesh.removeFromParent(); m = null; }
    if (!m) {
      m = { shape, mesh: new T.Mesh(this._shape(shape, make), this.paintwork), fresh: true, swapped: !!old };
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
    if (this.post) Object.assign(this.post.look, { reach: 15 * d.view.k + 6, sharp: this.far * 0.36 });
    const { k, x, y } = d.view;
    this.world.scale.setScalar(k);
    this.world.position.set(x - this.w / 2, this.h / 2 - y, 0);
    const news = `${d.seq}|${d.sites.map((s) => s.tile + s.warden).join()}|${d.scouts.map((v) => v.key + v.site).join()}`;
    if (news !== this.seen) { const first = !this.seen; this.seen = news; this._stand(d, first); }
    if (d.day !== this.day) {
      const [from, to] = [this.z, MIST[d.day - 1]];
      if (this.day && Math.abs(from - to) > 1) this.move(2400, (t) => this._settle(from + (to - from) * swing(t))); else this._settle(to);
      const mood = ['alpine', 'alpine', 'golden', 'golden', 'dusk'][d.day - 1] || 'alpine';
      this.setMood(mood, this.day ? 3200 : 0);
      const lamps = { alpine: 1, golden: 1.7, dusk: 3.4 }[mood];
      this.paintwork.knobs.uGlow.value = this.scenery.knobs.uGlow.value = lamps;
      this.day = d.day;
    }
    this.ring.visible = !!d.sel;
    if (d.sel) { const [a, b] = SPOT[d.sel]; this.ring.position.set(...this._at(a, b - 9, levelOf(d.sel) + 1.4)); this.ring.scale.set(1, 0.42, 1); }
    this.draw();
  }

  _stand(d, first) {
    for (const m of this.standing.values()) m.used = false;
    for (const s of d.sites) {
      const [x, y] = SPOT[s.id];
      const camp = isCamp(s.id);
      const big = inGorge(s.id) ? 1.2 : 1.1;
      const z = levelOf(s.id);
      const p = this._piece(`s-${s.id}`, s.tile === '?' ? `?-${s.id}` : s.tile, (h) => (s.tile === '?' ? lost(h, seeded(s.id), inGorge(s.id) ? 2 : 1) : PLACES[s.tile](h, seeded(s.tile))));
      p.mesh.position.set(...this._at(x - (camp ? 0 : 19 * big), y - 20, z));
      p.mesh.scale.setScalar(big);
      if (p.fresh && p.swapped && !first) this.move(900, (t) => { p.mesh.scale.set(big, big, big * (0.15 + 0.85 * ease(t))); });
      if (s.warden) {
        const w = this._piece(`w-${s.id}`, `w-${s.warden}`, (h) => WARDENS[s.warden](h, seeded(s.warden)));
        const at = this._at(x + 41 * big, y - 21, z);
        w.mesh.position.set(...at);
        w.mesh.scale.setScalar(big);
        if (w.fresh && !first) this.move(1000, (t) => { w.mesh.position.z = at[2] - 46 * (1 - ease(t)); w.mesh.rotation.z = 0.7 * (1 - ease(t)); }, { delay: 500 });
      }
    }
    const smoky = [];
    for (const s of d.sites) { // whoever lights a fire here
      const from = { q3: [[-18, 4, 46], [18, 4, 46]], q4: [[19, 8, 55]], q5: [[-19, 8, 20]], smelter: [[23, 6, 60]], furnace: [[-17, 8, 65], [17, 8, 65]] }[s.tile];
      if (from) { const [x, y] = SPOT[s.id]; const big = inGorge(s.id) ? 1.2 : 1.1; for (const [a, b, c] of from) smoky.push([x - (isCamp(s.id) ? 0 : 19 * big) + a * big, -(y - 20) + b * big, levelOf(s.id) + c * big]); }
    }
    const plume = JSON.stringify(smoky);
    if (plume !== this.plume) { this.plume = plume; if (this.smoke) this.drop(this.smoke); this.smoke = smoky.length ? this.air('smoke', smoky, { each: 8, life: 7, size: 4, grow: 3.2, drift: [3, 1.4, 6], scatter: 4, color: '#8d868a', alpha: 0.5 }, this.world) : null; }
    for (const v of d.scouts) {
      const [x, y] = SPOT[v.site];
      const big = inGorge(v.site) ? 1.2 : 1.1;
      const m = this._piece(`d-${v.key}`, `d-${v.banner}`, (h) => scout(h, d.colours[v.banner]));
      const dx = isCamp(v.site) ? (v.n > 1 ? -45 : 45) : 11 * big;
      const at = this._at(x + dx, y - 9, levelOf(v.site));
      if (m.site !== v.site) {
        m.site = v.site;
        m.mesh.scale.setScalar(1.05 * big);
        m.mesh.position.set(...at);
        if (!first) this.move(950, (t) => { m.mesh.position.x = at[0] - 46 * (1 - ease(t)); m.mesh.position.z = at[2] + Math.abs(Math.sin(t * PI * 4)) * 6 * (1 - t); });
      }
    }
    for (const [key, m] of this.standing) {
      if (m.used) continue;
      this.standing.delete(key);
      if (first || key[0] === 's') { m.mesh.removeFromParent(); continue; }
      const { x, z } = m.mesh.position; // scouts walk back to camp, wardens go home
      const k = m.mesh.scale.x;
      this.move(700, (t) => { if (key[0] === 'd') { m.mesh.position.x = x - 60 * t; m.mesh.position.z = z + Math.abs(Math.sin(t * PI * 3)) * 5; m.mesh.scale.setScalar(k * (1 - t * t)); } else m.mesh.position.z = z - 70 * t * t; }, { done: () => m.mesh.removeFromParent() });
    }
  }

  dispose() {
    super.dispose();
    for (const g of this.shapes.values()) g.dispose();
    for (const m of [this.paintwork, this.earth, this.scenery]) m.dispose();
  }
}
export const KINDS = { places: Object.keys(PLACES), wardens: Object.keys(WARDENS) };
export { PLACES, WARDENS, scout, lost };
