// The lost city of Vell, seen from across the gorge: a rim of camps under the peaks, ledges of
// low-poly stone, mist that thins a little every morning, and whatever has moved in since. Everything is made in code, each
// piece is one mesh, and nothing is drawn unless something moves.
import { T, Stage, ease, swing } from './stage.js';
import { Heap, place, shade } from './heap.js';
import { LEVEL, SPOT, MIST, inGorge, isCamp, levelOf, seeded } from '../cairn/map.js';

const BRASS = '#c49a55';
const BONE = '#ece0c8';
const STONE = '#cbb994';
const DARK = '#2b2424';
const WOOD = '#7a5337';
const COPPER = '#b0694a';
const VERD = '#5f8f86';
const TEAL = '#3f7478';
const ROOF = '#9a5140';
const PANE = '#2b4a50';
const GLOW = '#ffd98a';
const FIRE = '#e08a3e';
const WEED = ['#6f7a4a', '#7d8a55', '#5d6a45'];
const PINE = ['#3f5a45', '#4a6850', '#35503f'];
const AMBER = '#e08f2c';
const SNOW = '#f2f1f6';
const LEAN = 0.95;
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

const pine = (h, x, y, z, up, c) => { h.rod([x, y, z], [x, y, z + up * 0.2], up * 0.06, up * 0.05, WOOD, 5); for (let i = 0; i < 3; i++) h.rod([x, y, z + up * (0.14 + i * 0.25)], [x, y, z + up * (0.52 + i * 0.24)], up * (0.27 - i * 0.065), 0.3, shade(c, 0.92 + i * 0.09), 6); };

// ===================================================================== the places
const PLACES = {
  q1(h) { // goat market
    wall(h, 0, 4, 66, 20, 20, '#a8966f');
    for (let i = 0; i < 6; i++) h.box(-27.5 + i * 11, -8, 24, 11, 22, 1.6, i % 2 ? BONE : '#a5483f', [0.42, 0, 0]);
    for (const x of [-30, 0, 30]) pole(h, x, -17, 0, 20, 1.1, WOOD);
    h.box(-15, -13, 6, 24, 9, 9, WOOD).box(15, -13, 6, 24, 9, 9, WOOD);
    for (let i = 0; i < 6; i++) h.ball(-23 + i * 9, -13, 11.5, 3, i < 3 ? '#e6c67a' : '#c9803f', [1.2, 0.9, 0.8], undefined, 0);
    h.ball(27, -19, 7, 4.4, BONE, [0.8, 1.3, 0.9]).ball(27, -25, 11, 2.8, BONE); h.both((t) => h.rod([27 + t * 2, -17, 0], [27 + t * 2, -17, 5], 0.8, 0.8, DARK, 4).rod([27 + t * 2, -22, 0], [27 + t * 2, -22, 5], 0.8, 0.8, DARK, 4).rod([27 + t * 1.2, -24.6, 13], [27 + t * 2.4, -22, 16], 0.7, 0.2, '#8d7f6a', 4));
  },
  q2(h) { // map house
    wall(h, 0, 4, 56, 24, 30, STONE); gable(h, 0, 4, 30, 62, 30, 19, TEAL);
    for (const x of [-18, 18]) arch(h, x, -8.5, 8, 11, PANE, 8);
    arch(h, 0, -8.8, 11, 15, '#4a3425');
    pole(h, -20, 6, 40, 62, 2.6, STONE); h.ball(-20, 6, 64, 4.4, GLOW).rod([20, 0, 42], [31, -7, 53], 2.6, 3.8, BRASS, 8);
  },
  q3(h) { // kilns
    for (const x of [-18, 18]) {
      h.ball(x, 4, 8, 17, '#b87a55', [1, 0.9, 1.35]); pole(h, x, 4, 26, 45, 5.4, '#96603f');
      arch(h, x, -11.5, 12, 8, '#2a1712'); h.ball(x, -12.6, 4, 3.6, FIRE, [1.2, 0.5, 1]);
    }
    for (let i = 0; i < 5; i++) h.box(-4 + (i % 3) * 5, -13, 2 + Math.floor(i / 3) * 4, 4.4, 4.4, 3.6, i % 2 ? '#3d7f9b' : BONE, [0, 0, i * 0.2]);
  },
  q4(h) { // tavern
    wall(h, 0, 4, 54, 24, 26, '#b7996b'); gable(h, 0, 4, 26, 62, 32, 20, '#6b4a3a');
    h.both((s) => h.box(s * 17, -8.6, 14, 10, 1.4, 10, GLOW).box(s * 17, -9.4, 14, 1.2, 1, 10, WOOD));
    arch(h, 0, -8.8, 11, 13, '#4a2f22'); pole(h, 19, 8, 30, 54, 3.6, '#8d7f6a');
    h.box(33, -10, 27, 13, 1.4, 1.4, DARK).box(36, -10, 19, 11, 1.6, 12, BRASS);
    h.rod([-30, -15, 4], [-22, -15, 4], 4, 4, WOOD, 10);
  },
  q5(h) { // bell foundry
    wall(h, 0, 8, 62, 18, 17, '#7c6d55'); arch(h, -19, -1.6, 14, 9, '#2a1712'); h.ball(-19, -3, 5, 4, FIRE, [1.2, 0.5, 1]);
    pole(h, -26, -4, 0, 62, 2.6, WOOD); h.rod([-28, -4, 58], [18, -4, 58], 2.2, 2, WOOD, 6).rod([-24, -4, 42], [-10, -4, 57], 1.6, 1.6, WOOD, 5).rod([14, -4, 58], [14, -4, 50], 0.7, 0.7, DARK, 5);
    h.rod([14, -4, 24], [14, -4, 28], 14, 12, '#94713a', 14).rod([14, -4, 28], [14, -4, 45], 11.5, 7, BRASS, 14).ball(14, -4, 45, 7, BRASS, [1, 1, 0.7]).ball(14, -4, 22, 2.6, '#6d5128');
  },
  q6(h, rnd) { // amber diggings
    for (const [x, y, r] of [[-22, 8, 15], [2, 12, 20], [24, 7, 15]]) h.ball(x, y, 2, r, shade('#8a6f55', 0.9 + rnd() * 0.2), [1.2, 0.8, 0.85], undefined, 1);
    arch(h, 0, -5, 17, 9, '#241a14'); h.both((t) => pole(h, t * 9.5, -6, 0, 19, 1.6, WOOD, 6)); h.box(0, -6, 19.6, 25, 3.4, 3, WOOD);
    for (const [x, y, z, r] of [[-22, -8, 3, 5], [-14, -13, 2, 3.4], [21, -9, 3, 4.6], [28, -5, 2.4, 3.6], [14, -14, 2, 3]]) h.ball(x, y, z, r, shade(AMBER, 0.9 + rnd() * 0.25), [1, 0.9, 1.2], [rnd(), rnd(), 0], 0);
    h.rod([22, 6, 13], [31, -2, 29], 1.1, 1, WOOD, 5).rod([26, -1, 32], [36, -4, 26], 1.4, 0.4, '#8f9a9e', 5);
  },
  bath(h) { wall(h, 0, 4, 58, 26, 22, STONE); h.ball(0, 4, 22, 19, VERD, [1.1, 0.75, 0.95], undefined, 2); pole(h, 0, 4, 38, 48, 1.4, BRASS); for (const x of [-21, -7, 7, 21]) arch(h, x, -9.6, 7, 9, PANE, 3); },
  court(h) { h.box(0, 0, 2, 66, 34, 4, STONE); for (let i = 0; i < 6; i++) for (let j = 0; j < 3; j++) h.box(-25 + i * 10, -10 + j * 9, 4.6, 8, 7.4, 1, (i + j) % 2 ? '#3d7f9b' : '#e9b45a'); for (const x of [-30, -10, 10, 30]) { pole(h, x, 14, 4, 34, 2.8, '#dccba6'); } h.box(0, 14, 36, 68, 7, 4, '#dccba6'); h.ball(0, 0, 8, 5, '#dccba6'); },
  scales(h) { wall(h, 0, 5, 52, 22, 26, STONE); h.box(0, 5, 27.5, 58, 27, 3.4, '#8d7a5c'); for (const x of [-15, 0, 15]) arch(h, x, -6.8, 8, 11, PANE, 3); pole(h, 0, 3, 28, 56, 1.8, BRASS); h.box(0, 3, 54, 46, 2, 2.2, BRASS); h.both((s) => h.rod([s * 21, 3, 54], [s * 21, 3, 43], 0.7, 0.7, BRASS, 4).rod([s * 21, 3, 42.6], [s * 21, 3, 40], 8, 4, BRASS, 10)); },
  arcade(h) { wall(h, 0, 5, 64, 24, 20, STONE); h.rod([-32, 5, 20], [32, 5, 20], 13, 13, '#8fc3cb', 14); for (const x of [-24, -8, 8, 24]) { h.rod([x, 5, 20], [x + 1.6, 5, 20], 13.6, 13.6, BONE, 14); arch(h, x, -7.8, 10, 9, TEAL); } },
  smelter(h) { wall(h, -8, 5, 42, 24, 20, '#b8a27a'); gable(h, -8, 5, 20, 48, 30, 14, COPPER); pole(h, 23, 6, 0, 56, 6.4, '#96603f'); h.rod([23, 6, 55], [23, 6, 58], 7.4, 7.4, '#6f6047', 8); arch(h, -10, -7.8, 13, 9, '#2a1712'); h.ball(-10, -9, 5, 4, FIRE, [1.2, 0.5, 1]).rod([8, -13, 0], [8, -13, 8], 6, 5, COPPER, 10); },
  puppets(h) { wall(h, 0, 6, 56, 22, 38, '#a5483f'); h.box(0, -4, 40, 62, 6, 5, BRASS); h.box(0, -5.6, 17, 38, 1.4, 28, '#1f171b'); h.both((s) => { for (let i = 0; i < 3; i++) h.rod([s * (18 - i * 4), -7, 31], [s * (19 - i * 3), -7, 4], 2.2, 2.6, '#c96450', 6); }); h.rod([0, -9, 5], [0, -9, 14], 5, 2, BRASS, 8).ball(0, -9, 17, 3.4, BONE).rod([-3, -9, 20], [-6, -9, 31], 0.4, 0.4, BONE, 3).rod([3, -9, 20], [6, -9, 31], 0.4, 0.4, BONE, 3); h.box(0, -10, 2, 58, 8, 4, WOOD); },
  school(h) { wall(h, 0, 5, 48, 24, 24, STONE); gable(h, 0, 5, 24, 56, 31, 15, ROOF); wall(h, 0, 5, 11, 11, 16, STONE, 34); cap(h, 0, 5, 50, 10, 11, ROOF); h.ball(0, 0, 43, 3.2, BRASS); h.both((s) => arch(h, s * 15, -7.6, 8, 8, PANE, 6)); arch(h, 0, -7.8, 10, 13, WOOD); },
  clocks(h) { wall(h, 0, 6, 26, 24, 48, STONE); cap(h, 0, 6, 48, 22, 18, TEAL); dial(h, 0, -6.4, 35, 9.5); arch(h, 0, -6.8, 10, 12, WOOD); h.both((s) => { wall(h, s * 22, 4, 13, 14, 16, '#b8a27a'); dial(h, s * 22, -3.4, 10, 5.5); }); },
  aviary(h) { for (let i = 0; i < 7; i++) { const x = -27 + i * 9; const t = 20 + 26 * Math.sqrt(1 - (x / 31) ** 2); pole(h, x, 0, 0, t, 1.5, '#dccba6', 5); if (i) { const w = -36 + i * 9; h.rod([w, 0, 20 + 26 * Math.sqrt(1 - (w / 31) ** 2)], [x, 0, t], 1.5, 1.5, '#dccba6', 5); } } h.box(0, 0, 20, 58, 2.4, 2.4, '#dccba6').box(0, 2, 1.6, 64, 22, 3.2, STONE); const bird = (x, z, c, s) => h.ball(x, -3, z, 4.4, c, [1.4, 0.8, 0.9]).ball(x + s * 5, -3, z + 4, 2.7, c).rod([x + s * 7, -3, z + 4], [x + s * 11, -3, z + 3], 1, 0.1, BRASS, 4).rod([x - s * 5, -3, z], [x - s * 12, -3, z - 2], 1.8, 0.8, c, 4); bird(-6, 25, VERD, 1); bird(14, 6.5, COPPER, -1); bird(16, 25, BONE, 1); },
  post(h) { wall(h, 0, 5, 54, 24, 23, STONE); gable(h, 0, 5, 23, 62, 31, 17, ROOF); h.box(0, -7.8, 14, 21, 1.6, 13, BONE).rod([-10, -9, 20], [0, -9, 13], 0.9, 0.9, '#a5483f', 4).rod([10, -9, 20], [0, -9, 13], 0.9, 0.9, '#a5483f', 4); h.both((s) => arch(h, s * 20, -7.6, 7, 8, PANE, 6)); h.rod([28, -12, 0], [28, -12, 13], 4.4, 4.4, '#a5483f', 10).ball(28, -12, 13, 4.4, '#a5483f'); },
  throne(h) { h.box(0, 2, 2, 70, 34, 4, '#a8966f').box(0, 4, 6, 54, 26, 4, '#b8a680').box(0, 6, 10, 38, 18, 4, STONE); wall(h, 0, 10, 24, 7, 46, STONE, 12); cap(h, 0, 10, 58, 13, 13, BRASS); h.box(0, 5.6, 32, 16, 2, 34, '#a5483f').box(0, 3, 17, 18, 11, 7, '#a5483f'); h.both((s) => { h.box(s * 11, 2, 20, 4, 12, 13, BRASS); pole(h, s * 29, -8, 4, 24, 2, BRASS); h.ball(s * 29, -8, 27, 3.4, GLOW); }); },
  library(h) { h.box(0, 4, 2, 72, 32, 4, '#a8966f'); wall(h, 0, 10, 60, 18, 28, '#a59273', 4); for (let i = 0; i < 5; i++) pole(h, -26 + i * 13, -6, 4, 32, 2.8, STONE); h.box(0, 2, 34, 70, 30, 4, STONE); gable(h, 0, 2, 36, 70, 30, 17, VERD); arch(h, 0, 0.4, 11, 15, '#4a3425', 4); for (let i = 0; i < 9; i++) h.box(-20 + i * 5, -13, 6 + (i % 3) * 1.6, 3.6, 5, 4 + (i % 3) * 3, ['#a5483f', TEAL, BRASS][i % 3]); },
  furnace(h) { h.ball(0, 6, 14, 27, '#7d5b4a', [1.1, 0.75, 1.15], undefined, 2); h.both((s) => { pole(h, s * 17, 8, 30, 62, 5, '#5d4a40'); h.rod([s * 17, 8, 61], [s * 17, 8, 64], 6, 6, '#3f322c', 8); }); h.rod([0, -11, 21], [0, -17, 21], 15, 13, '#4d3a31', 14).ball(0, -15, 21, 11.5, FIRE, [1, 0.4, 1]).ball(0, -18, 21, 6.6, GLOW, [1, 0.4, 1]); },
  garden(h, rnd) { h.box(0, 2, 1.6, 72, 34, 3.2, '#6d8a5f'); [[-24, 8, 0], [0, 4, 1], [24, 9, 2]].forEach(([x, y, i]) => { h.box(x, y, 6, 14, 12, 6, STONE); h.rod([x, y, 9], [x, y, 32], 5, 2.8, '#d3d8cf', 8).ball(x, y, 36, 4.4, '#d3d8cf'); if (i === 1) h.rod([x + 2, y, 29], [x + 12, y - 3, 39], 1.8, 1.4, '#d3d8cf', 5); if (i === 2) h.rod([x - 3, y, 28], [x - 9, y - 5, 20], 1.8, 1.4, '#d3d8cf', 5); }); for (let i = 0; i < 7; i++) h.ball(-32 + i * 11, -11 + rnd() * 3, 5, 3.6 + rnd() * 2, WEED[i % 3], undefined, undefined, 0); },
  nave(h) { wall(h, 0, 8, 36, 28, 32, STONE); gable(h, 0, 8, 32, 30, 0.1, 0.1, STONE); h.tri([-19, -6, 32], [19, -6, 32], [0, -6, 60], '#d8c7a2'); h.tri([-19, -6, 32], [0, -6, 60], [0, 24, 60], TEAL); h.tri([-19, -6, 32], [0, 24, 60], [-19, 24, 32], TEAL); h.tri([19, -6, 32], [0, 24, 60], [0, -6, 60], TEAL); h.tri([19, -6, 32], [19, 24, 32], [0, 24, 60], TEAL); h.rod([0, -6.4, 40], [0, -8, 40], 7, 7, '#8fc3cb', 14); arch(h, 0, -6.8, 13, 15); h.both((s) => { wall(h, s * 25, 4, 12, 12, 40, '#b8a680'); cap(h, s * 25, 4, 40, 10, 18, TEAL); }); },
  stars(h) { wall(h, 0, 5, 58, 26, 22, STONE); h.ball(0, 5, 22, 23, '#41567a', [1.05, 0.72, 1.05], undefined, 2); h.rod([4, -3, 34], [33, -17, 60], 4, 6, BRASS, 10).rod([33, -17, 60], [34, -17.6, 61], 5, 5, '#8fc3cb', 10); for (const [x, y, z] of [[-13, -9, 33], [-5, -10, 38], [-17, -6, 27], [10, -10, 29], [-9, -11, 27]]) h.ball(x, y, z, 1.2, '#ffffff', undefined, undefined, 0); for (const x of [-20, 0, 20]) arch(h, x, -8.8, 8, 9, PANE, 3); },
};
/** Somewhere nobody has found yet: a broken archway, scrub, and the glint of a mask. */
function lost(h, rnd, masks) {
  const tone = () => shade('#66706a', 0.82 + rnd() * 0.3);
  const up = 34 + rnd() * 8;
  h.both((s) => { // two piers, courses slipping, and what's left of the arch between them
    for (let i = 0; i < 5; i++) h.box(s * 21 + (rnd() - 0.5) * 2.4, 8 + (rnd() - 0.5) * 2, i * (up / 5) + up / 10, 13 - i * 0.6, 13, up / 5 + 0.4, tone(), [0, 0, (rnd() - 0.5) * 0.2]);
    for (let i = 0; i < 3 + (s > 0) * Math.floor(rnd() * 3); i++) { const a = PI * (s > 0 ? 0.06 + i * 0.14 : 0.94 - i * 0.14); h.box(Math.cos(a) * 21, 8, up + Math.sin(a) * 21, 9.4, 12, 8.4, tone(), [0, PI / 2 - a, 0]); }
  });
  h.box(0, 12, 6, 32, 3, 12, '#39433f');
  for (let i = 0; i < 5; i++) h.box(-24 + i * 12 + rnd() * 5, -5 - rnd() * 6, 2.4, 6 + rnd() * 6, 6, 5 + rnd() * 3, tone(), [rnd() * 0.4, 0, rnd() * 3]);
  for (let i = 0; i < 6; i++) weed(h, -32 + i * 12 + rnd() * 5, -1 - rnd() * 5, 0, 18 + rnd() * 20, rnd);
  for (let i = 0; i < masks; i++) { const x = masks > 1 ? (i ? 8.5 : -8.5) : 0; pole(h, x, 1, 0, 32, 1, WOOD, 5); h.ball(x, -1, 37, 7.4, '#fff6e2', [0.9, 0.35, 1.15]).ball(x - 2.5, -3.6, 38.6, 1.6, DARK, undefined, undefined, 0).ball(x + 2.5, -3.6, 38.6, 1.6, DARK, undefined, undefined, 0).box(x, -3.6, 33.8, 4, 0.8, 1.1, '#a5483f'); }
}

// ===================================================================== the wardens
const eyes = (h, x, y, z, r = 1.9) => h.both((s) => h.ball(s * x, y, z, r, GLOW, undefined, undefined, 0).ball(s * x, y - r * 0.8, z, r * 0.45, DARK, undefined, undefined, 0));
const WARDENS = {
  beetle(h) { h.ball(0, 1, 9, 13, '#5d4030', [1.2, 1.1, 0.5]); h.both((t) => { for (const y of [-6, 2, 9]) h.limb([[t * 11, y, 8], [t * 19, y - 1, 11], [t * 23, y - 3, 0.5]], 1.5, '#4a3326'); h.limb([[t * 4, -13, 10], [t * 9, -19, 16], [t * 7, -24, 13]], 0.8, '#4a3326').rod([t * 3, -14, 7], [t * 1.5, -20, 4], 1.8, 0.3, '#3a281e', 5); }); h.rod([0, 2, 13], [0, 2, 17], 13.5, 11.5, '#94713a', 14).rod([0, 2, 17], [0, 2, 33], 11, 6.6, BRASS, 14).ball(0, 2, 33, 6.6, BRASS, [1, 1, 0.7]).ball(0, 2, 39, 2, BRASS); eyes(h, 4.5, -12.5, 11.5); },
  adder(h) { let last = null; for (let i = 0; i <= 14; i++) { const t = i / 14; const q = [Math.sin(t * 7) * 13 * (1 - t * 0.5), 6 - t * 12, 4 + t * 38]; if (last) h.rod(last, q, 6.4 - t * 1.5, 6.2 - t * 1.5, i % 2 ? '#5f7a40' : '#7a9450', 8); last = q; } const [x, y, z] = last; h.ball(x, y - 3, z + 3, 7, '#7a9450', [1, 1.3, 0.85]); h.both((s) => h.ball(x + s * 4, y - 9, z + 5, 1.8, GLOW)); h.limb([[x, y - 4, z + 8], [x + 5, y - 10, z + 16], [x + 10, y - 14, z + 11]], 0.9, '#a8b870').ball(x + 10, y - 14, z + 8, 4, GLOW); },
  moth(h) { h.rod([0, 4, 14], [0, -2, 34], 3, 4.4, '#c9b39a', 8).ball(0, -3.4, 37, 4.6, '#d9c6ae'); h.both((t) => { const wing = (a, b, c, tone) => { h.tri(a, b, c, tone); h.tri(a, c, b, tone); }; wing([t * 2, 0, 34], [t * 29, 5, 47], [t * 26, 3, 25], '#8a6f8f'); wing([t * 2, 0, 34], [t * 26, 3, 25], [t * 2, 2, 24], '#7d6383'); wing([t * 2, 2, 25], [t * 22, 5, 22], [t * 13, 4, 7], '#6d5575'); wing([t * 2, 2, 25], [t * 13, 4, 7], [t * 2, 3, 15], '#634c6b'); h.rod([t * 20, 2, 35], [t * 20, 0.6, 35], 4, 4, '#e6d3c0', 10).ball(t * 20, 0, 35, 1.9, DARK).rod([t * 13, 3, 16], [t * 13, 1.6, 16], 2, 2, BRASS, 8).limb([[t * 1.5, -5, 40], [t * 6, -8, 46], [t * 11, -8, 47]], 0.8, '#c9b39a'); }); eyes(h, 2.3, -7, 38, 1.5); pole(h, 0, 3, 0, 15, 0.5, '#8d8299', 4); },
  tortoise(h, rnd) { h.ball(0, 2, 11, 19, '#7f8a78', [1.1, 0.9, 0.75], undefined, 1); for (let i = 0; i < 13; i++) { const a = i * 2.4; const r = 3 + i * 1.05; h.box(Math.cos(a) * r, 2 + Math.sin(a) * r * 0.75, 25.6 - r * r * 0.032, 7.4, 6, 3, ['#cbc2ab', '#b3aa95', '#bfb59c'][i % 3], [Math.sin(a) * -r * 0.035, Math.cos(a) * r * 0.045, rnd()]); } h.both((s) => { for (const y of [-9, 10]) h.rod([s * 14, y, 7], [s * 20, y - 3, 1], 4, 3, '#7c9a6c', 6); }); h.rod([0, -15, 9], [0, -21, 13], 4.4, 4, '#7c9a6c', 7).ball(0, -24, 14, 5.4, '#8bab79', [1, 1.15, 0.9]); eyes(h, 3.4, -27, 16, 1.5); pole(h, 9, 3, 22, 36, 0.8, DARK, 5); h.ball(9, 3, 37, 2.6, GLOW); },
  spider(h) { h.ball(0, 8, 22, 13, '#7a5a48', [1, 1.05, 0.95], undefined, 2).ball(0, -7, 15, 8.4, '#8d6a54', [1, 1, 0.9], undefined, 1); h.both((t) => { for (let i = 0; i < 4; i++) { const y = -10 + i * 6; h.limb([[t * 6, y * 0.6, 15], [t * (17 + (i % 2) * 2), y * 1.1, 31 - i * 2], [t * (26 + (i === 1 || i === 2 ? 3 : 0)), y * 1.9, 0.6]], 1.6, i % 2 ? '#5a4238' : '#6b5043'); } h.box(t * 23, -20, 6, 10, 3, 7, BONE, [0.5, 0, t * 0.3]).box(t * 23, -19.4, 5.4, 11, 2.4, 8, t > 0 ? '#a5483f' : TEAL, [0.5, 0, t * 0.3]); h.ball(t * 5.4, -13, 19, 1.2, GLOW, undefined, undefined, 0); }); eyes(h, 3, -14.6, 16.4, 2.2); h.rod([0, 6, 34], [0, 4, 35.6], 3, 2.4, BRASS, 10); },
  horse(h) { h.limb([[2, 8, 0], [7, 8, 7], [1, 6, 16], [-1, 3, 27]], 6.5, '#a9b3ad'); h.ball(0, 5, 21, 9.5, '#b7c1bb', [0.8, 1.1, 1.2]); h.rod([0, 2, 28], [0, -5, 41], 6, 4.6, '#b7c1bb', 8).ball(0, -7, 43, 5.4, '#b7c1bb', [0.85, 1.2, 1]).rod([0, -10, 42], [0, -18, 37], 4, 2.7, '#a9b3ad', 8); for (let i = 0; i < 6; i++) h.box(0, 5 + Math.sin(i) * 1.5, 46 - i * 4.4, 1.6, 7, 4, '#dfe7e2', [-0.4, 0, 0]); h.both((s) => h.rod([s * 3, -5, 46], [s * 4, -4, 52], 1.7, 0.2, '#a9b3ad', 4).limb([[s * 6, -4, 22], [s * 8, -12, 27], [s * 7, -16, 20]], 1.9, '#b7c1bb')); eyes(h, 3.6, -11, 44.5, 1.4); h.limb([[0, -19, 36], [0, -23, 28], [0, -24, 15]], 0.9, '#9fd8e2'); },
  toad(h) { h.ball(0, 5, 12, 19, '#6f7a4a', [1.15, 0.95, 0.78], undefined, 2).ball(0, -7, 7, 15, '#c9c08a', [1.15, 0.6, 0.55], undefined, 1); h.both((t) => { h.ball(t * 11, -5, 26, 6.4, '#7d8a55').ball(t * 17, 2, 4, 7, '#64703f', [0.9, 1.4, 0.7]).box(t * 17, -11, 1.4, 9, 8, 2.8, '#64703f'); h.ball(t * 11, -10.4, 27, 3.7, GLOW).ball(t * 11, -13.6, 27, 1.6, DARK, [1.5, 0.6, 0.7]); }); h.box(0, -14.6, 14.6, 27, 1.4, 1.5, '#3f4a2a'); for (const [x, y, z] of [[-14, 6, 22], [5, 10, 27], [15, 9, 20], [-3, 14, 25]]) h.ball(x, y, z, 2.3, '#8a9560', undefined, undefined, 0); h.rod([0, 0, 25], [0, 0, 36], 3.6, 3.3, BONE, 9).ball(0, 0, 39, 2.7, FIRE, [0.8, 0.8, 1.6]); },
  hedgehog(h) { h.ball(0, 5, 14, 15, '#8d7253', [1, 1.05, 0.92], undefined, 2).rod([0, -8, 11], [0, -21, 8], 7, 2.2, '#d9bd94', 9).ball(0, -21.6, 8, 2.2, DARK); for (let i = 0; i < 60; i++) { const z = 1 - (2 * (i + 0.5)) / 60; const a = i * 2.399; const r = Math.sqrt(1 - z * z); const v = [Math.cos(a) * r, Math.sin(a) * r, z]; if (v[2] < -0.12 || v[1] < -0.5) continue; const q = i % 3 ? 24 : 28; h.rod([v[0] * 13, v[1] * 13 + 5, v[2] * 12 + 14], [v[0] * q, v[1] * q + 5, v[2] * q + 14], 1.7, 0.2, i % 2 ? '#a08a6a' : '#6b4f3a', 4); } h.both((t) => h.ball(t * 7, -9, 2.4, 3.4, '#6b4f3a', [1, 1.4, 0.7])); eyes(h, 4.4, -13.4, 13.4, 1.9); h.box(0, -10.6, 20.5, 9, 3, 10, BRASS, [0.5, 0, 0]).ball(0, -13, 21, 1.5, DARK, undefined, undefined, 0); },
  fungi(h) { for (const [x, y, up, r, c] of [[-15, 3, 19, 11, '#b8543f'], [15, 5, 22, 10, '#c98a3a'], [0, -4, 27, 13.5, '#8f5a86']]) { h.rod([x, y, 0], [x, y, up], r * 0.52, r * 0.36, '#eadfc8', 9).ball(x, y, up, r, c, [1, 1, 0.66], undefined, 2).rod([x, y, up - 2.6], [x, y, up - 0.4], r * 0.96, r * 1.02, shade('#eadfc8', 0.9), 14); for (let i = 0; i < 6; i++) { const a = i * 1.05 + x; h.ball(x + Math.cos(a) * r * 0.62, y + Math.sin(a) * r * 0.62, up + r * 0.46, r * 0.14, '#f8f0dc', undefined, undefined, 0); } h.both((t) => h.ball(x + t * r * 0.2, y - r * 0.44, up * 0.62, 1.1, DARK, undefined, undefined, 0)); h.ball(x, y - r * 0.47, up * 0.4, 1.8, DARK, [0.9, 0.5, 1.4], undefined, 0); } },
  scorpion(h) { h.ball(0, 0, 8, 11, '#a86a42', [1, 1.35, 0.6], undefined, 1); let last = [0, 12, 9]; [[0, 20, 13], [0, 24, 22], [0, 22, 32], [0, 14, 40], [0, 4, 43]].forEach((q, i) => { h.rod(last, q, 5.2 - i * 0.5, 4.7 - i * 0.5, i % 2 ? '#8d5a3a' : '#a86a42', 8).ball(...q, 5 - i * 0.5, '#b87a4a', undefined, undefined, 1); last = q; }); h.rod([0, 2, 43], [0, -7, 37], 3, 0.2, '#a5483f', 6); h.both((t) => { h.limb([[t * 6, -10, 8], [t * 15, -15, 12], [t * 17, -22, 15]], 2.3, '#8d5a3a').ball(t * 18, -25, 17, 5, '#a86a42', [0.8, 1.3, 0.8]).rod([t * 16, -29, 18], [t * 14.5, -35, 18], 2, 0.3, '#a86a42', 5).rod([t * 20, -29, 17], [t * 20, -35, 17], 2, 0.3, '#a86a42', 5); for (const y of [-5, 2, 9]) h.limb([[t * 8, y, 7], [t * 16, y + 1, 10], [t * 20, y, 0.6]], 1.2, '#7a4a2e'); }); h.rod([0, -7, 14], [0, -7, 15.4], 7.4, 7.4, DARK, 12).rod([0, -7, 15.4], [0, -7, 24], 4.7, 5, DARK, 12); eyes(h, 3.6, -14, 10.5, 1.8); },
  snail(h) { h.ball(0, -2, 4, 9, '#a59b84', [1, 2.5, 0.5]).rod([0, -18, 4], [0, -25, 17], 5, 4, '#a59b84', 8).ball(0, -26, 19, 4.8, '#b3a992'); h.both((s) => h.rod([s * 2.4, -27, 22], [s * 4.5, -29, 30], 1, 0.7, '#a59b84', 5).ball(s * 4.5, -29, 31, 2, GLOW)); for (let i = 0; i < 16; i++) { const t = i / 16; const a = t * 4.4 * PI; const r = 14 * (1 - t); h.ball((1 - t) * 5.5 - 2, 4 + Math.cos(a) * r, 20 + Math.sin(a) * r, 8.4 * (1 - t * 0.62), i % 2 ? '#7a5a78' : '#97759a', [0.95, 1, 1], undefined, 1); } h.rod([0, 4, 38], [0, 4, 51], 5, 0.6, BONE, 4).box(0, 0.4, 43, 1.2, 1, 6, '#a5483f').box(0, 0.4, 44, 4, 1, 1.2, '#a5483f'); },
  mole(h, rnd) { for (let i = 0; i < 26; i++) { const [x, y] = [(rnd() - 0.5) * 50, -5 + (rnd() - 0.5) * 24]; const z = Math.max(0.6, 5 - Math.hypot(x, y + 5) * 0.16); h.rod([x, y, z], [x, y, z + 1.3], 3, 3, i % 3 ? BRASS : GLOW, 9); } h.ball(0, 5, 17, 15, '#4a4048', [0.95, 0.9, 1.25], undefined, 2).rod([0, -7, 22], [0, -19, 19], 6, 2.4, '#e0a99a', 8).ball(0, -19.6, 19, 2.6, '#c96a62'); h.both((t) => { h.limb([[t * 11, -2, 17], [t * 16, -10, 12], [t * 13, -16, 9]], 3, '#3b3239'); for (let i = -1; i < 2; i++) h.rod([t * 13 + i * 2.2, -17, 9], [t * 12 + i * 2.6, -22, 6], 1.1, 0.2, BONE, 4); h.add(new T.TorusGeometry(3.9, 0.7, 6, 14).rotateX(PI / 2), BRASS, place(t * 5, -10, 27, [0, 0, 0])); h.ball(t * 5, -9.6, 27, 1.7, GLOW, undefined, undefined, 0); }); h.box(0, -10.2, 27.4, 3, 0.8, 0.9, BRASS).ball(0, -19, 9, 4.4, AMBER, [1, 0.9, 1.2]); },
  owl(h) { h.ball(0, 3, 18, 14, '#8d6b46', [0.98, 0.85, 1.32], undefined, 2).ball(0, 1, 36, 11, '#9a7850', [1.08, 0.9, 0.85], undefined, 2); h.both((t) => { h.ball(t * 13, 4, 18, 9.4, '#6b4f33', [0.42, 0.9, 1.45], [0, t * 0.14, 0]); h.rod([t * 7, 0, 42], [t * 10.5, 0, 51], 3, 0.2, '#6b4f33', 5).rod([t * 4.8, -8, 36.5], [t * 4.8, -9.6, 36.5], 5, 5, BONE, 14); for (let i = -1; i < 2; i++) h.rod([t * 5 + i * 1.6, -8, 0.8], [t * 5 + i * 2, -12, 0.6], 0.9, 0.5, BRASS, 4); }); eyes(h, 4.8, -10.6, 36.5, 3); h.rod([0, -10, 33.5], [0, -14, 30], 1.9, 0.2, BRASS, 5); dial(h, 0, -8.4, 18, 8.6); h.add(new T.TorusGeometry(8.6, 1.1, 6, 20).rotateX(PI / 2), BRASS, place(0, -9.4, 18, [0, 0, 0])); },
  cockerel(h) { pole(h, 0, 2, 0, 22, 1.6, '#8a6b3c'); h.box(0, 2, 12, 36, 1.4, 1.4, BRASS).box(0, 2, 12, 1.4, 26, 1.4, BRASS); h.both((s) => h.rod([s * 18, 2, 12], [s * 23, 2, 12], 2.6, 0.2, BRASS, 4)); h.ball(0, 3, 30, 10, VERD, [0.8, 1.3, 0.85]).rod([0, -7, 33], [0, -13, 43], 4.6, 3.4, VERD, 8).ball(0, -14, 45, 4.4, '#6fa196'); h.rod([0, -17, 45], [0, -26, 43], 1.8, 0.2, BRASS, 5); for (let i = 0; i < 3; i++) h.ball(0, -11 - i * 2.4, 50 + (i % 2), 2.3, '#a5483f', [0.5, 1, 1.4], undefined, 0); for (let i = -2; i <= 2; i++) h.rod([i, 12, 32], [i * 4, 26, 42 + Math.abs(i) * -3], 2.6, 0.8, i % 2 ? '#4b766f' : VERD, 5); h.both((s) => h.ball(s * 7.4, 4, 30, 7, '#4b766f', [0.4, 1.4, 0.8])); eyes(h, 3, -17, 46.4, 1.4); },
};

function scout(h, c) {
  h.both((t) => { h.box(t * 3, -1.2, 1.4, 4.2, 7, 2.8, '#4a3425'); h.rod([t * 3, 0, 2.6], [t * 2.7, 0, 11], 2.5, 2.8, '#5d5148', 7); });
  h.rod([0, 0, 10], [0, 0, 20.5], 6.4, 4.8, c, 9).box(0, 0, 12.4, 11, 10, 1.7, '#5d4128').rod([0, 0, 19.6], [0, 0, 22.4], 4.8, 3.8, shade(c, 0.68), 9);
  h.box(0, 6.6, 16.5, 9.4, 5.6, 10.6, '#8d7250').rod([-6.4, 6.6, 23], [6.4, 6.6, 23], 2.4, 2.4, BONE, 8);
  h.both((t) => h.limb([[t * 5, 0, 18.4], [t * 8.4, -2.4, 13.6], [t * 8.4, -7, 13]], 1.9, shade(c, 0.86)).ball(t * 8.4, -7.6, 13, 1.9, '#d8a982'));
  h.ball(0, -0.4, 25.4, 4.6, '#e0b48c', undefined, undefined, 2);
  h.rod([0, -0.4, 27.2], [0, -0.4, 28.4], 9, 8.7, '#7a5a3a', 14).rod([0, -0.4, 28.4], [0, -0.4, 33.4], 5, 4.2, '#8d6b46', 12).rod([0, -0.4, 28.4], [0, -0.4, 30], 5.3, 5.2, c, 12);
  h.rod([9, -8.4, 0], [8, -7.4, 32], 0.8, 0.8, WOOD, 5).ball(8, -7.4, 32.6, 1.2, BRASS, undefined, undefined, 0);
}

// ===================================================================== the ground
const EDGE = [150, 334, 560]; // where each ledge's front edge is on the page
const X0 = -1100;
const X1 = 2100;
const flat = (h, y0, y1, z, tones, rnd, cell = 26) => { // paving, a little uneven
  const cols = Math.round((X1 - X0) / cell);
  const rows = Math.max(1, Math.round((y1 - y0) / cell));
  const spot = {};
  const at = (i, j) => (spot[`${i},${j}`] ||= [X0 + ((X1 - X0) * i) / cols + (i % cols ? (rnd() - 0.5) * 9 : 0), -(y0 + ((y1 - y0) * j) / rows) - LEAN * z + (j % rows ? (rnd() - 0.5) * 7 : 0), z]);
  for (let i = 0; i < cols; i++) for (let j = 0; j < rows; j++) {
    const t = shade(tones[Math.floor(rnd() * tones.length)], 0.96 + rnd() * 0.08); // one flagstone, one colour
    const [a, b, c, d] = [at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)];
    h.tri(a, d, c, t); h.tri(a, c, b, t);
  }
};
const face = (h, y, z, z1, tones, rnd) => { // the retaining wall under a ledge, course by course
  const w = -y - LEAN * z;
  const n = Math.max(1, Math.round((z - z1) / 10.5));
  for (let j = 0; j < n; j++) {
    const [a, b] = [z - ((z - z1) * j) / n, z - ((z - z1) * (j + 1)) / n];
    for (let x = X0 - (j % 2) * 18; x < X1; x += 36) { const c = shade(tones[Math.floor(rnd() * tones.length)], (0.82 - j * 0.04) + rnd() * 0.14); h.tri([x, w, a], [x, w, b], [x + 36, w, b], c); h.tri([x, w, a], [x + 36, w, b], [x + 36, w, a], c); }
  }
  for (let x = X0; x < X1; x += 36) h.box(x + 18, w - 1.4, z + 0.6, 35, 4, 3.4, shade(tones[0], 1.12 + rnd() * 0.1)); // the kerb
};

export class View extends Stage {
  constructor(host, opts) {
    super(host, { lean: LEAN, far: 5, ...opts }); // from far away, so upright things don't splay at the edges
    this.scene.environmentIntensity = 0.45;
    this.fill.intensity = 1.3;
    const front = new T.DirectionalLight(0xffe6c8, 1.25); // so walls facing the reader aren't in the dark
    front.position.set(-0.5, -1, 0.5);
    this.scene.add(front);
    this.world = new T.Group();
    this.scene.add(this.world);
    this.paintwork = new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.62, metalness: 0.1, envMapIntensity: 0.85 });
    this.shapes = new Map();
    this.standing = new Map();
    this.z = MIST[0];
    this._ground();
    this._mist();
    this.ring = new T.Mesh(new T.TorusGeometry(44, 1.8, 6, 48), new T.MeshBasicMaterial({ color: 0xffe3a1 }));
    this.ring.visible = false;
    this.world.add(this.ring);
  }

  /** Page position and height → where that is in the scene. */
  _at(x, y, z) { return [x, -y - LEAN * z, z]; }

  _ground() {
    const rnd = seeded('vell');
    const h = new Heap();
    flat(h, -700, EDGE[0], LEVEL.camp, ['#b0a48c', '#a5997f', '#bbb09a', '#a89d8a'], rnd);
    face(h, EDGE[0], LEVEL.camp, LEVEL.ledge, ['#8f8478', '#857a6e', '#998e82'], rnd);
    flat(h, EDGE[0] + LEAN * 42, EDGE[1], LEVEL.ledge, ['#989080', '#8d8678', '#a29b8b', '#88897a'], rnd);
    face(h, EDGE[1], LEVEL.ledge, LEVEL.gorge, ['#7a736c', '#706a64', '#847d75'], rnd);
    flat(h, EDGE[1] + LEAN * 42, EDGE[2], LEVEL.gorge, ['#7d7f76', '#73766d', '#87897f', '#6a7067'], rnd);
    face(h, EDGE[2], LEVEL.gorge, -90, ['#57545c', '#4e4b54', '#605d65'], rnd);
    flat(h, EDGE[2] + LEAN * 90, 1500, -90, ['#3f3d4a', '#393744', '#464452'], rnd, 60);
    // flights of steps from one ledge to the next, between the signs
    const steps = (x, y, z) => { for (let i = 0; i < 7; i++) { const [a, b, c] = this._at(x, y, z - 6 * i); h.box(a, b - 3.6 - i * 5.4, c - 3 - (42 - 6 * i) / 2 + 3, 30, 5.6, 42 - 6 * i, shade('#b7aa8d', 0.9 + i * 0.03)); } };
    for (const x of [-60, 170, 499, 829, 1060]) steps(x, EDGE[0], LEVEL.camp);
    for (const x of [-60, 60, 280, 720, 940, 1060]) steps(x, EDGE[1], LEVEL.ledge);
    // behind the camps the mountain starts again: pines first, then the peaks
    const [px, py, pz] = [0, 1, 2];
    for (let i = 0; i < 90; i++) { const q = this._at(X0 + rnd() * (X1 - X0), -26 - rnd() * 70, LEVEL.camp); pine(h, q[px], q[py], q[pz], 26 + rnd() * 26, PINE[i % 3]); }
    for (let r = 0; r < 3; r++) for (let x = X0; x < X1; x += 92 + rnd() * 60) {
      const q = this._at(x, -104 - r * 74 - rnd() * 26, LEVEL.camp);
      const up = 74 + r * 46 + rnd() * 52;
      const tone = shade(['#8a8492', '#7d7886', '#96909c'][Math.floor(rnd() * 3)], 0.92 - r * 0.05);
      const turn = rnd() * 6;
      h.add(new T.ConeGeometry(52 + rnd() * 26, up, 6).rotateX(PI / 2).rotateZ(turn), tone, place(q[px], q[py], q[pz] + up / 2 - 4, [0, 0, 0]));
      h.add(new T.ConeGeometry(23 + rnd() * 9, up * 0.42, 6).rotateX(PI / 2).rotateZ(turn), SNOW, place(q[px], q[py] - 1.4, q[pz] + up * 0.8 - 3, [0, 0, 0]));
    }
    // weed and broken columns along the lower ledges
    for (let i = 0; i < 64; i++) {
      const low = i % 2;
      const x = X0 + rnd() * (X1 - X0);
      const y = low ? EDGE[1] + 48 + rnd() * 16 : EDGE[0] + 48 + rnd() * 12;
      const [a, b, c] = this._at(x, y, low ? 0 : LEVEL.ledge);
      if (rnd() < 0.3) pine(h, a, b, c, 15 + rnd() * 12, PINE[i % 3]); else if (rnd() < 0.6) weed(h, a, b, c, 8 + rnd() * 10, rnd); else pole(h, a, b, c, c + 8 + rnd() * 16, 3.4, '#a39a82');
    }
    for (let i = 0; i < 40; i++) { const [a, b, c] = this._at(X0 + rnd() * (X1 - X0), 520 + rnd() * 32, 0); if (rnd() < 0.55) pine(h, a, b, c, 18 + rnd() * 18, PINE[i % 3]); else h.ball(a, b, c + 2, 6 + rnd() * 7, shade('#76727c', 0.8 + rnd() * 0.3), [1.2, 0.9, 0.7], undefined, 0); }
    const g = new T.Mesh(h.geometry(), new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.88, envMapIntensity: 0.5 }));
    g.castShadow = g.receiveShadow = true;
    this.world.add(g);
  }

  _mist() {
    const rnd = seeded('mist');
    this.mist = new T.Group();
    for (let k = 0; k < 3; k++) { // three thin sheets, so what's deeper in is paler
      const h = new Heap();
      const [y0, y1] = [EDGE[0] + LEAN * LEVEL.camp, 1500];
      const [nx, ny] = [46, 20];
      const spot = {};
      const at = (i, j) => (spot[`${i},${j}`] ||= [X0 + ((X1 - X0) * i) / nx + (rnd() - 0.5) * 34, -(y0 + ((y1 - y0) * j) / ny) + (j ? (rnd() - 0.5) * 30 : 0), rnd() * 5 - 2.5]);
      for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) {
        const t = () => shade(['#d9d6e4', '#cfccdc', '#e2dfea'][Math.floor(rnd() * 3)], 0.97 + rnd() * 0.05);
        const [a, b, c, d] = [at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)];
        h.tri(a, d, c, t()); h.tri(a, c, b, t());
      }
      const m = new T.Mesh(h.geometry(), new T.MeshBasicMaterial({ vertexColors: true, transparent: true, opacity: [0.2, 0.26, 0.34][k], depthWrite: false }));
      m.position.z = -k * 13;
      m.renderOrder = 3 - k;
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
    const { k, x, y } = d.view;
    this.world.scale.setScalar(k);
    this.world.position.set(x - this.w / 2, this.h / 2 - y, 0);
    const news = `${d.seq}|${d.sites.map((s) => s.tile + s.warden).join()}|${d.scouts.map((v) => v.key + v.site).join()}`;
    if (news !== this.seen) { const first = !this.seen; this.seen = news; this._stand(d, first); }
    if (d.day !== this.day) {
      const [from, to] = [this.z, MIST[d.day - 1]];
      if (this.day && Math.abs(from - to) > 1) this.move(2400, (t) => this._settle(from + (to - from) * swing(t))); else this._settle(to);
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
    this.paintwork.dispose();
  }
}
export const KINDS = { places: Object.keys(PLACES), wardens: Object.keys(WARDENS) };
