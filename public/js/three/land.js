// Country and carpentry: ground with real hills in it, rivers, trees by the hundred, and the
// parts houses are put together from. The board games share all of it.
// In a map y grows downwards, as on the page; in the world it grows upwards.
import { T } from './stage.js';
import { Heap, place, shade } from './heap.js';
import { KINDS, bare } from './craft.js';

const PI = Math.PI;
const WOOD = 'plank:#85603f';
const IRON = 'metal:#6a686c';
const BRICK2 = 'brick:#8a4937';
const LIT = 'glow:#ffc876';
const LEAF = ['leaf:#5f7f45', 'leaf:#6c8b4b', 'leaf:#4f7040', 'leaf:#7f9450'];
const FIR = ['leaf:#3f6243', 'leaf:#4a6d48', 'leaf:#36563c'];

// ===================================================================== carpentry (front is −y, up is +z)
export const wall = (h, x, y, w, d, t, c, z = 0) => h.box(x, y, z + t / 2, w, d, t, c);
export const gable = (h, x, y, z, w, d, up, c, end = null) => { // a pitched roof with its ridge running left to right, and eaves
  const o = 0.9;
  const [a, b, e, f] = [[x - w / 2, y - d / 2 - o, z - o * 0.6], [x + w / 2, y - d / 2 - o, z - o * 0.6], [x + w / 2, y + d / 2 + o, z - o * 0.6], [x - w / 2, y + d / 2 + o, z - o * 0.6]];
  const [r, s] = [[x - w / 2, y, z + up], [x + w / 2, y, z + up]];
  h.quad(a, b, s, r, c); h.quad(e, f, r, s, c); h.tri(a, f, e, c); h.tri(a, e, b, c); // both slopes, and the underside (the ink needs it)
  const i = 0.7;
  h.tri([x - w / 2 + i, y + d / 2, z], [x - w / 2 + i, y - d / 2, z], [x - w / 2 + i, y, z + up - 0.4], end || c);
  h.tri([x + w / 2 - i, y - d / 2, z], [x + w / 2 - i, y + d / 2, z], [x + w / 2 - i, y, z + up - 0.4], end || c);
  h.box(x, y, z + up + 0.1, w + 0.4, 1, 0.8, 'slate:#5d5250');
};
export const cone = (h, x, y, z, r, up, c, n = 10) => h.add(new T.ConeGeometry(r, up, n).rotateX(PI / 2), c, place(x, y, z + up / 2, [0, 0, 0]));
export const drum = (h, x, y, z0, z1, r1, r2, c, n = 14) => h.rod([x, y, z0], [x, y, z1], r1, r2, c, n);
export const stack = (h, x, y, z0, z1, r, c = BRICK2) => {
  h.box(x, y, z0 + 3, r * 2.7, r * 2.7, 6, c);
  drum(h, x, y, z0 + 5, z1, r, r * 0.68, c, 12);
  drum(h, x, y, z1 - 5, z1 - 4, r * 0.88, r * 0.88, 'stone:#c9b699', 12);
  drum(h, x, y, z1 - 1.8, z1, r * 0.92, r * 0.98, 'stone:#8a7a6c', 12);
  drum(h, x, y, z1, z1 + 0.3, r * 0.6, r * 0.6, 'coal:#17151a', 10);
};
export const panes = (h, x0, x1, n, y, zs, c, w = 2.4, t = 3.2) => {
  for (let i = 0; i < n; i++) for (const z of zs) {
    const x = x0 + ((x1 - x0) * (i + 0.5)) / n;
    h.box(x, y - 0.1, z, w, 0.5, t, c).box(x, y - 0.4, z - t / 2 - 0.3, w + 0.9, 0.9, 0.5, 'stone:#cdbb9d').box(x, y - 0.3, z + t / 2 + 0.3, w + 0.7, 0.6, 0.6, 'stone:#cdbb9d').box(x, y - 0.42, z, 0.28, 0.2, t, 'plain:#4a3b33');
  }
};
export const crate = (h, x, y, s, c = 'plank:#c79b62') => h.box(x, y, s / 2, s, s, s, c).box(x, y - s / 2 - 0.1, s * 0.86, s, 0.4, 0.8, WOOD).box(x, y - s / 2 - 0.1, s * 0.14, s, 0.4, 0.8, WOOD);
export const cask = (h, x, y, z, r = 2.5) => { h.rod([x, y - 3, z], [x, y, z], r * 0.84, r, 'plank:#b98848', 12).rod([x, y, z], [x, y + 3, z], r, r * 0.84, 'plank:#b98848', 12); for (const k of [-2.3, 0, 2.3]) h.rod([x, y + k - 0.3, z], [x, y + k + 0.3, z], r * 1.02, r * 1.02, IRON, 12); };
export const cottage = (s, c, roof) => { // a small house, for the houses round each town
  const g = new Heap();
  wall(g, 0, 0, 10 * s, 7.5 * s, 6 * s, c);
  gable(g, 0, 0, 6 * s, 11 * s, 7.5 * s, 4.6 * s, roof, c);
  g.box(3.1 * s, 0.8 * s, 9.6 * s, 1.8 * s, 1.8 * s, 4.4 * s, BRICK2).box(-0.3 * s, -3.85 * s, 2 * s, 1.8 * s, 0.4, 3.6 * s, 'plank:#6a4632');
  for (const x of [-3.1, 2.8]) g.box(x * s, -3.85 * s, 3.4 * s, 1.7 * s, 0.4, 1.9 * s, LIT);
  return g;
};

// ===================================================================== sums
export const near = (pts, x, y) => { let m = 1e9; for (const [a, b] of pts) { const d = (a - x) ** 2 + (b - y) ** 2; if (d < m) m = d; } return Math.sqrt(m); };
const hash = (x, y) => { const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return s - Math.floor(s); };
export const noise = (x, y) => { const [i, j] = [Math.floor(x), Math.floor(y)]; const [f, g] = [x - i, y - j].map((t) => t * t * (3 - 2 * t)); return (hash(i, j) * (1 - f) + hash(i + 1, j) * f) * (1 - g) + (hash(i, j + 1) * (1 - f) + hash(i + 1, j + 1) * f) * g; };
/** Rolling country, 0 to 1. */
export const wild = (x, y) => noise(x / 190, y / 190) * 0.6 + noise(x / 83 + 9, y / 83) * 0.28 + noise(x / 31, y / 31 + 4) * 0.12;
export const step = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
/** Lines for a grid: close together between two places, further apart outside them. */
export const cuts = (a, b, from, to, fine, rough) => { const out = []; for (let v = a; v < b;) { out.push(v); v += v >= from && v < to ? fine : rough; } out.push(b); return out; };

// ===================================================================== the ground
/** One sheet of ground. `height(x, y)` in map units; `paint(x, y, z, color)` sets the colour and returns the kind of surface. */
export function land(xs, ys, height, paint, material) {
  const pos = [];
  const col = [];
  const kind = [];
  const c = new T.Color();
  for (const y of ys) for (const x of xs) {
    const z = height(x, y);
    pos.push(x, -y, z);
    kind.push(KINDS[paint(x, y, z, c)] ?? KINDS.grass);
    col.push(c.r, c.g, c.b);
  }
  const n = xs.length;
  const idx = [];
  for (let j = 0; j < ys.length - 1; j++) for (let i = 0; i < n - 1; i++) { const a = j * n + i; idx.push(a, a + n, a + 1, a + 1, a + n, a + n + 1); }
  const g = new T.BufferGeometry();
  g.setAttribute('position', new T.Float32BufferAttribute(pos, 3));
  g.setAttribute('color', new T.Float32BufferAttribute(col, 3));
  g.setAttribute('kind', new T.Float32BufferAttribute(kind, 1));
  g.setIndex(idx);
  g.computeVertexNormals();
  bare(g, false);
  const m = new T.Mesh(g, material);
  m.receiveShadow = true;
  return m;
}

/** A strip along a line of points: `off` to one side, `w` wide, at `z`. */
export function strip(h, pts, off, w, z, tone, thick = 0) {
  const n = pts.length;
  const side = pts.map((q, i) => { const [a, b] = [pts[Math.max(0, i - 1)], pts[Math.min(n - 1, i + 1)]]; const [dx, dy] = [b[0] - a[0], -(b[1] - a[1])]; const l = Math.hypot(dx, dy) || 1; return [-dy / l, dx / l]; });
  const at = (i, k, up = z) => [pts[i][0] + side[i][0] * k, -pts[i][1] + side[i][1] * k, up];
  for (let i = 0; i < n - 1; i++) {
    const c = typeof tone === 'function' ? tone(i) : tone;
    const wd = Array.isArray(w) ? [w[i], w[i + 1]] : [w, w];
    const [l0, l1, r1, r0] = [off - wd[0] / 2, off - wd[1] / 2, off + wd[1] / 2, off + wd[0] / 2];
    const [a, b, e, f] = [at(i, l0), at(i + 1, l1), at(i + 1, r1), at(i, r0)];
    h.tri(a, b, e, c); h.tri(a, e, f, c);
    if (thick) for (const [p, q, d] of [[l0, l1, 1], [r0, r1, -1]]) { const [A, B, C, D] = [at(i, p), at(i + 1, q), at(i + 1, q + -d * 0.4, z - thick), at(i, p - d * 0.4, z - thick)]; if (d > 0) { h.tri(A, D, C, c); h.tri(A, C, B, c); } else { h.tri(A, C, D, c); h.tri(A, B, C, c); } }
  }
}
export const smooth = (pts, per = 6) => { // round off a chain of points
  const out = [];
  for (let i = 0; i < pts.length - 1; i++) {
    const [a, b, c, d] = [pts[Math.max(0, i - 1)], pts[i], pts[i + 1], pts[Math.min(pts.length - 1, i + 2)]];
    for (let j = 0; j < per; j++) { const t = j / per; out.push([0, 1].map((k) => 0.5 * (2 * b[k] + (c[k] - a[k]) * t + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * t * t + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * t ** 3))); }
  }
  return [...out, pts[pts.length - 1]];
};

// ===================================================================== what grows
export const TREES = {
  fir(h) { h.rod([0, 0, 0], [0, 0, 7], 1, 0.8, 'bark:#6a4c36', 6); for (let i = 0; i < 5; i++) h.add(new T.ConeGeometry(6.4 - i * 1.15, 6.9, 8, 1, true).rotateX(PI / 2), shade(FIR[i % 3], 0.92 + i * 0.05), place(Math.sin(i) * 0.2, 0, 7 + i * 4.25, [0, 0, i])); },
  oak(h, k = 0) { h.rod([0, 0, 0], [0.4, 0, 8], 1.3, 0.9, 'bark:#6d5039', 6); for (const [x, y, z, r] of [[0, 0, 13, 6.2], [4, 1.5, 11, 4.4], [-4, -1, 11.5, 4.7], [0.5, 3.5, 10.5, 4.2], [0, -3.8, 11, 4.5], [1, 0, 17, 4]]) h.ball(x, y, z, r, shade(LEAF[(k + Math.round(z)) % 4], 0.95 + r * 0.012), [1, 1, 0.86], [x, y, z], 1); },
  // the same trees, seen from far away: a tenth of the work
  farfir(h) { for (let i = 0; i < 3; i++) h.add(new T.ConeGeometry(6.3 - i * 1.7, 11.5, 6, 1, true).rotateX(PI / 2), shade(FIR[i % 3], 0.95 + i * 0.07), place(0, 0, 8.5 + i * 6.2, [0, 0, i])); },
  faroak(h) { for (const [x, y, z, r] of [[0, 0, 12.5, 6.4], [4, 1.5, 10.5, 4.6], [-4, -1.2, 11, 4.8]]) h.ball(x, y, z, r, LEAF[(x + 5) % 3 | 0], [1, 1, 0.9], [x, y, z], 0); },
  bush(h) { for (const [x, y, r] of [[0, 0, 3.4], [2.6, 0.6, 2.4], [-2.2, -0.8, 2.6]]) h.ball(x, y, r * 0.55, r, LEAF[1], [1, 1, 0.8], [x, y, r], 1); },
  pine(h) { h.rod([0, 0, 0], [0.6, 0, 17], 1.1, 0.7, 'bark:#7a5238', 6); for (const [x, y, z, r] of [[0.6, 0, 18, 5.4], [3.6, 1, 15, 3.4], [-3, -1, 16, 3.6]]) h.ball(x, y, z, r, FIR[1], [1.15, 1.1, 0.6], [z, x, 0], 1); },
  palm(h) { h.rod([0, 0, 0], [1.6, 0, 9], 1.1, 0.9, 'bark:#8a6a48', 7).rod([1.6, 0, 9], [4, 0, 18], 0.9, 0.7, 'bark:#8a6a48', 7); for (let i = 0; i < 8; i++) { const a = (i / 8) * PI * 2; const [u, v] = [Math.cos(a), Math.sin(a)]; for (const [r0, r1, z0, z1] of [[0, 4.6, 18, 19.4], [4.6, 9.4, 19.4, 16.2]]) { const w0 = r0 ? 1.8 : 0.5; const w1 = r0 ? 0.2 : 1.8; h.tri([4 + u * r0 - v * w0, v * r0 + u * w0, z0], [4 + u * r0 + v * w0, v * r0 - u * w0, z0], [4 + u * r1 + v * w1, v * r1 - u * w1, z1], LEAF[i % 2]).tri([4 + u * r0 - v * w0, v * r0 + u * w0, z0], [4 + u * r1 + v * w1, v * r1 - u * w1, z1], [4 + u * r1 - v * w1, v * r1 + u * w1, z1], LEAF[i % 2]); } } h.ball(3.4, -0.8, 17.4, 0.9, 'bark:#6a4a30').ball(4.4, 0.8, 17.2, 0.9, 'bark:#6a4a30'); },
  jungle(h) { h.rod([0, 0, 0], [0, 0, 12], 1.5, 1, 'bark:#5f4a36', 6); for (const [x, y, z, r] of [[0, 0, 15, 6.4], [5, 2, 13, 4.8], [-5, 1, 13.5, 5], [1, -4.5, 12.5, 4.6], [-1, 4.5, 13, 4.4]]) h.ball(x, y, z, r, ['leaf:#3f7a3f', 'leaf:#4d8a42', 'leaf:#35683a'][Math.abs(x | 0) % 3], [1, 1, 0.72], [x, y, z], 1); },
  wheat(h) { for (let i = 0; i < 5; i++) { const [x, y] = [(i - 2) * 1.5, (i % 2) * 1.6 - 0.8]; h.add(new T.CylinderGeometry(1.3, 0.55, 5.5 + (i % 3), 4, 1, true).rotateX(PI / 2), ['leaf:#d8b75c', 'leaf:#c9a648', 'leaf:#e2c674'][i % 3], place(x, y, 2.75 + (i % 3) / 2, [0, 0, i])); } },
  reeds(h) { for (let i = 0; i < 6; i++) { const a = i * 1.05; const [x, y] = [Math.cos(a) * 2, Math.sin(a) * 1.6]; h.rod([x, y, 0], [x * 1.6, y * 1.5, 8 + (i % 3) * 2], 0.42, 0.16, 'leaf:#8a9458', 4); if (i % 2) h.rod([x * 1.5, y * 1.4, 6.5 + (i % 3) * 2], [x * 1.6, y * 1.5, 9 + (i % 3) * 2], 0.62, 0.62, 'bark:#5c3f2a', 5); } },
  rock(h) { h.ball(0, 0, 1, 4.4, 'rock:#8f867b', [1.2, 0.9, 0.8], [0.4, 0.7, 1], 1).ball(4, 1.6, 0.6, 2.6, 'rock:#9a9085', [1, 1.2, 0.8], [1, 0, 0.6], 1); },
  crag(h) { h.ball(0, 0, 5, 8.5, 'rock:#8b8178', [0.95, 0.85, 1.35], [0.3, 0.2, 1], 1).ball(6, 2, 2, 5.5, 'rock:#978c81', [1, 1, 1.1], [1, 0.3, 0.6], 1).ball(-5.5, -2.5, 1.5, 5, 'rock:#7f756d', [1.1, 0.9, 1], [0.2, 0.9, 0.1], 1); },
};

/** Put down many of one thing in one go. `spots`: [x, y, size, turn, tall?] in map units. */
export function plant(parent, material, shape, spots, height = () => 0, v = 0) {
  if (!spots.length) return null;
  const h = new Heap();
  TREES[shape](h, v);
  const t = new T.InstancedMesh(h.geometry(), material, spots.length);
  const [m, q, Z] = [new T.Matrix4(), new T.Quaternion(), new T.Vector3(0, 0, 1)];
  spots.forEach(([x, y, s, a, tall = 1], i) => { q.setFromAxisAngle(Z, a); t.setMatrixAt(i, m.compose(new T.Vector3(x, -y, height(x, y) - 0.4), q, new T.Vector3(s, s, s * tall))); });
  t.castShadow = t.receiveShadow = true;
  t.outline = !['wheat', 'reeds'].includes(shape); // too thin for ink round them
  t.frustumCulled = false;
  parent.add(t);
  return t;
}
