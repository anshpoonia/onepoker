// Getaway: a grand house at night with its front cut away. The camera follows the crew from room
// to room to the vault; the more noise they've made, the more beams are searching for them, and
// when the alarm goes everything turns red. A van waits outside for whoever runs.
//
//   sync({ rooms, room, cash, diamond, danger: 0…1, alarm, cracked,
//          crew: [{ id, text, color, state: 'in' | 'ran' | 'caught' }] })
import { T, Stage, ease, swing } from './stage.js';
import { Heap, place, shade } from './heap.js';
import { craft } from './craft.js';
import { MOODS } from './sky.js';
import { cone, crate, drum, wall } from './land.js';
import { distanceFor } from '../lens.js';

const PI = Math.PI;
const TILT = 1.06;
const [WIDE, DEEP, TALL] = [440, 250, 176];
const GOLD = 'gold:#d6a94e';
const WOOD = 'plank:#6a432c';
const LIT = 'glow:#ffd294';
const STONE = 'stone:#cdbf9f';
const MOOD = { ...MOODS.night, power: 2.2, fill: 0.95, env: 0.75, panels: 1, horizon: '#4a3a34', from: [0.4, -0.5, 0.9], fog: ['#0c1020', 1.35, 3], film: { ...MOODS.night.film, exposure: 1.1, glow: 0.12, vignette: 0.62, saturation: 1.08 } };

// ===================================================================== things to walk past
const plinth = (h, x, y, up = 26, w = 20) => h.box(x, y, up / 2, w, w, up, STONE).box(x, y, up, w + 5, w + 5, 3, 'stone:#dccfb0').box(x, y, 2, w + 6, w + 6, 4, 'stone:#dccfb0');
const picture = (h, x, z, w, t, tones) => { // a painting of nothing in particular
  h.box(x, DEEP - 3, z, w + 9, 3, t + 9, GOLD).box(x, DEEP - 5, z, w, 2, t, tones[0]);
  h.box(x - w * 0.12, DEEP - 6.2, z - t * 0.2, w * 0.7, 1, t * 0.42, tones[1]).ball(x + w * 0.22, DEEP - 6, z + t * 0.18, t * 0.15, tones[2], [1, 0.2, 1]).box(x + w * 0.2, DEEP - 6.6, z - t * 0.26, w * 0.34, 0.8, t * 0.3, tones[3]);
};
const palm = (h, x, y) => { drum(h, x, y, 0, 15, 8, 10, 'lacquer:#8a4a34', 16); for (let i = 0; i < 9; i++) { const a = i * 0.7; const [u, v] = [Math.cos(a), Math.sin(a)]; h.rod([x, y, 14], [x + u * 9, y + v * 9, 40 + (i % 3) * 7], 1.3, 1, 'leaf:#4f7a42', 5).ball(x + u * 16, y + v * 16, 45 + (i % 3) * 7, 8, 'leaf:#5c8a4a', [1.2, 0.5, 0.35], [0, 0.4, a], 1); } };
const glassCase = (h, x, y, c) => { h.box(x, y, 14, 40, 26, 28, WOOD).box(x, y, 28.6, 43, 29, 2.4, GOLD).box(x, y, 40, 38, 24, 20, 'glass:#a8c4cc').box(x, y, 50.6, 40, 26, 1.4, GOLD); h.ball(x, y - 13.4, 38, 4.6, c, [1, 0.3, 1.2]).box(x, y - 13, 32.5, 12, 0.8, 1.6, GOLD); };
const lampPost = (h, x, y) => h.rod([x, y, 0], [x, y, 74], 1.8, 1.3, 'metal:#33302f', 10).box(x, y, 79, 8, 8, 11, LIT).rod([x, y, 84.6], [x, y, 92], 7.4, 0.6, 'metal:#33302f', 10).ball(x, y, 2, 4.4, 'metal:#33302f', [1, 1, 0.8]);
const chandelier = (h, x, y, z) => { h.rod([x, y, z], [x, y, TALL + 6], 0.9, 0.9, GOLD, 6); for (const [r, d, n] of [[34, 0, 10], [20, 11, 6]]) { h.add(new T.TorusGeometry(r, 1.4, 8, 40), GOLD, place(x, y, z - 6 + d, [0, 0, 0])); for (let i = 0; i < n; i++) { const a = (i / n) * 2 * PI; const [u, v] = [x + Math.cos(a) * r, y + Math.sin(a) * r]; h.rod([u, v, z - 6 + d], [u, v, z + 2 + d], 1, 1, 'plaster:#f6ecd8', 6).ball(u, v, z + 4.6 + d, 2, 'glow:#ffe0a8', [0.8, 0.8, 1.5]); } } h.ball(x, y, z - 13, 4.5, 'glass:#cfe4ea'); };
const ROOMS = [
  { // the entrance hall
    paper: 'plaster:#7a4038', floor: ['lacquer:#e6dcc6', 'lacquer:#3a2f2c'],
    fit(h) { for (let i = 0; i < 9; i++) h.box(0, DEEP - 12 - i * 9, 4 + (8 - i) * 6.4 - 4, 116, 9, (9 - i) * 6.4, STONE).box(0, DEEP - 12 - i * 9, (9 - i) * 6.4 + 0.4, 64, 9.2, 1, 'cloth:#8a2f36'); h.both((s) => { plinth(h, s * 74, DEEP - 86, 30, 18); h.ball(s * 74, DEEP - 86, 40, 9, 'stone:#e2d8c2', undefined, undefined, 2); palm(h, s * 178, DEEP - 34); picture(h, s * 132, 104, 46, 56, s < 0 ? ['cloth:#33475a', 'cloth:#8a6a4a', 'cloth:#e6cf9a', 'cloth:#5d3a30'] : ['cloth:#574a35', 'cloth:#a98a52', 'cloth:#e8dcc0', 'cloth:#3d4f3a']); }); },
  },
  { // the picture gallery
    paper: 'plaster:#3f5a54', floor: ['plank:#7d5236', 'plank:#7d5236'],
    fit(h) { [[-148, 96, 62, 78], [-52, 104, 74, 54], [56, 100, 54, 70], [150, 104, 66, 52]].forEach(([x, z, w, t], i) => { picture(h, x, z, w, t, [['cloth:#2f4458', 'cloth:#c08a4e', 'cloth:#f0dca6', 'cloth:#7a3a30'], ['cloth:#6b7f8a', 'cloth:#4f6a4a', 'cloth:#f2e6c4', 'cloth:#a8764a'], ['cloth:#5a2f3a', 'cloth:#c9a07a', 'cloth:#efe0c8', 'cloth:#2c2430'], ['cloth:#c4a25e', 'cloth:#8a4a34', 'cloth:#fff0cc', 'cloth:#4a5f5a']][i]); h.box(x, DEEP - 9, z + t / 2 + 9, w * 0.5, 5, 2.4, GOLD).box(x, DEEP - 9, z + t / 2 + 7.4, w * 0.4, 3, 0.9, LIT); }); for (const x of [-104, 104]) { h.box(x, 116, 13, 62, 22, 4, 'leather:#7a3a30'); h.both((s) => h.both((t) => h.rod([x + s * 26, 116 + t * 8, 0], [x + s * 26, 116 + t * 8, 12], 1.8, 1.4, WOOD, 8))); } },
  },
  { // the library
    paper: 'plaster:#5a4632', floor: ['plank:#5f3d2a', 'plank:#5f3d2a'],
    fit(h) { let s = 5; const r = () => (s = (s * 16807) % 2147483647) / 2147483647; for (const x of [-150, -50, 50, 150]) { h.box(x, DEEP - 13, 70, 92, 24, 140, WOOD); for (let k = 0; k < 5; k++) { h.box(x, DEEP - 25, 14 + k * 26, 86, 4, 22, 'coal:#1f1512').box(x, DEEP - 25, 3 + k * 26, 90, 8, 3, 'plank:#7d5236'); for (let u = -40; u < 40;) { const w = 3 + r() * 4; const up = 14 + r() * 6; h.box(x + u + w / 2, DEEP - 27, 5 + k * 26 + up / 2, w * 0.9, 7, up, ['leather:#8a3a30', 'leather:#3f5f5a', 'leather:#b08a4a', 'leather:#4a4668', 'leather:#6b4a34'][Math.floor(r() * 5)]); u += w + (r() < 0.08 ? 5 : 0); } } } h.rod([16, DEEP - 34, 0], [4, DEEP - 28, 132], 1.6, 1.6, WOOD, 6).rod([32, DEEP - 34, 0], [20, DEEP - 28, 132], 1.6, 1.6, WOOD, 6); for (let k = 1; k < 9; k++) h.box(24 - k * 1.3, DEEP - 34 + k * 0.7, k * 14, 16, 2, 2, WOOD); drum(h, -128, 104, 0, 20, 4, 7, WOOD, 12); h.ball(-128, 104, 34, 17, 'lacquer:#3f7a86').add(new T.TorusGeometry(19, 1.3, 8, 36).rotateY(PI / 2), GOLD, place(-128, 104, 34, [0, 0.4, 0])); },
  },
  { // the armoury
    paper: 'plaster:#4a4f58', floor: ['paving:#8f8a82', 'paving:#8f8a82'],
    fit(h) { for (const x of [-150, -52, 52, 150]) { h.box(x, DEEP - 24, 3, 34, 28, 6, STONE); const s = 'metal:#b9bcc2'; h.both((t) => { h.rod([x + t * 6, DEEP - 24, 6], [x + t * 5, DEEP - 24, 38], 4, 5, s).rod([x + t * 13, DEEP - 24, 62], [x + t * 15, DEEP - 28, 38], 3.8, 3, s).ball(x + t * 12, DEEP - 24, 64, 6, s); }); h.rod([x, DEEP - 24, 36], [x, DEEP - 24, 66], 9, 13, s, 14).ball(x, DEEP - 24, 78, 8, s, [1, 1, 1.15]).box(x, DEEP - 32, 78, 11, 1.4, 2, 'coal:#17151a').rod([x, DEEP - 24, 86], [x, DEEP - 22, 98], 1.6, 3.2, 'cloth:#a8352f', 8); h.rod([x + 18, DEEP - 32, 6], [x + 18, DEEP - 32, 112], 1.3, 1.3, WOOD, 8); cone(h, x + 18, DEEP - 32, 112, 4, 14, 'metal:#d0d2d6', 6); } h.both((t) => { h.rod([t * 101 - 20, DEEP - 6, 92], [t * 101 + 20, DEEP - 6, 132], 1.2, 1.2, 'metal:#c4c6cc', 6).rod([t * 101 + 20, DEEP - 6, 92], [t * 101 - 20, DEEP - 6, 132], 1.2, 1.2, 'metal:#c4c6cc', 6).ball(t * 101, DEEP - 6, 112, 13, 'lacquer:#8a2f36', [1, 0.3, 1.2]); }); },
  },
  { // the jewel room
    paper: 'plaster:#4d3a5a', floor: ['lacquer:#d8cfe0', 'lacquer:#4a3a58'],
    fit(h) { [[-140, 'glow:#6ae0c8'], [140, 'glow:#ff7a9a'], [-86, 'glow:#8ab4ff'], [86, 'glow:#ffd46a']].forEach(([x, c], i) => glassCase(h, x, i < 2 ? DEEP - 62 : DEEP - 128, c)); h.both((s) => { h.rod([s * 40, DEEP - 9, 0], [s * 40, DEEP - 9, TALL - 12], 8, 7, STONE, 16).box(s * 40, DEEP - 9, TALL - 8, 22, 18, 8, STONE); }); h.box(0, DEEP - 5, 84, 58, 4, 104, 'glass:#c9d6dc').box(0, DEEP - 3, 84, 66, 3, 112, GOLD); },
  },
  { // the study
    paper: 'plaster:#5f3a2e', floor: ['plank:#5a3a28', 'plank:#5a3a28'],
    fit(h) { h.box(0, DEEP - 14, 56, 104, 26, 112, STONE).box(0, DEEP - 28, 32, 62, 4, 58, 'coal:#161214').box(0, DEEP - 22, 115, 120, 38, 6, STONE); for (const [x, u] of [[-12, 20], [0, 30], [11, 22]]) h.rod([x, DEEP - 30, 4], [x * 0.7, DEEP - 30, u], 7, 0.6, 'fire:#ff8a30', 8); h.box(0, DEEP - 33, 4, 44, 6, 5, 'bark:#4a3024'); picture(h, 0, 146, 70, 40, ['cloth:#40352a', 'cloth:#7a6a4a', 'cloth:#e2c88a', 'cloth:#8a3a30']); h.both((s) => { const x = s * 116; h.box(x, 146, 14, 50, 46, 18, 'leather:#5d2f28').box(x, 168, 36, 52, 12, 34, 'leather:#6b372e'); h.both((t) => h.box(x + t * 27, 148, 24, 10, 46, 16, 'leather:#6b372e')); }); h.box(168, DEEP - 30, 26, 54, 26, 52, WOOD).box(168, DEEP - 44, 34, 40, 1.4, 14, 'plank:#8a5c3a').ball(168, DEEP - 46, 34, 1.4, GOLD); h.box(-166, DEEP - 26, 40, 40, 30, 80, 'plate:#4a5a58').add(new T.TorusGeometry(8, 1.4, 8, 24).rotateX(PI / 2), GOLD, place(-166, DEEP - 43, 44, [0, 0, 0])); },
  },
  { // the winter garden
    paper: 'glass:#5f8a86', floor: ['paving:#a8a08c', 'paving:#a8a08c'],
    fit(h) { for (let i = -4; i <= 4; i++) h.box(i * 48, DEEP - 2, TALL / 2, 3, 5, TALL, 'plaster:#e6e2d4'); for (const z of [58, 116]) h.box(0, DEEP - 2, z, WIDE - 10, 5, 3, 'plaster:#e6e2d4'); for (const [x, y] of [[-170, 206], [-112, 218], [108, 216], [172, 204], [-184, 128], [186, 132]]) palm(h, x, y); drum(h, 0, DEEP - 74, 0, 12, 46, 46, STONE, 30); drum(h, 0, DEEP - 74, 12, 12.6, 40, 40, 'water:#4f9aa2', 30); drum(h, 0, DEEP - 74, 12, 40, 5, 4, STONE, 12); drum(h, 0, DEEP - 74, 40, 44, 14, 19, STONE, 20); h.ball(0, DEEP - 74, 52, 7, STONE, undefined, undefined, 2); },
  },
];
function chamber(h, n, last) {
  const r = last ? null : ROOMS[(n - 1) % ROOMS.length];
  const w = WIDE;
  // floor, back wall with panelling, cornice, and the wall to the next room with a doorway in it
  const [a, b] = r ? r.floor : ['plate:#5f666c', 'plate:#525960'];
  if (a === b) h.box(0, DEEP / 2, -2, w, DEEP, 4, a); else for (let i = 0; i < 11; i++) for (let j = 0; j < 6; j++) h.box(-w / 2 + 20 + i * 40, 20.8 + j * 41.6, -2, 40, 41.6, 4, (i + j) % 2 ? b : a);
  h.box(0, DEEP + 5, TALL / 2, w, 10, TALL, r ? r.paper : 'plate:#707a80');
  if (r) h.box(0, DEEP - 1, 19, w, 4, 38, WOOD).box(0, DEEP - 3, 39, w, 6, 3, GOLD).box(0, DEEP - 2, TALL - 5, w, 9, 10, 'plaster:#e9dfc8').box(0, DEEP - 4, TALL - 12, w, 6, 2, GOLD);
  h.box(0, DEEP + 5, TALL + 4, w, 18, 8, 'stone:#8f8676');
  const x = w / 2;
  if (!last) {
    const c = shade(r.paper, 0.9);
    h.box(x, 34, TALL / 2, 11, 68, TALL, c).box(x, DEEP - 42, TALL / 2, 11, 84, TALL, c).box(x, 117, TALL - 28, 11, 99, 56, c);
    for (const y of [68, DEEP - 84]) h.box(x, y, 60, 15, 6, 120, WOOD); h.box(x, 117, 122, 15, 106, 7, WOOD); h.box(x, 117, 131, 15.6, 26, 10, GOLD);
    h.box(x, DEEP / 2, TALL + 4, 15, DEEP + 10, 8, 'stone:#8f8676').box(x, -1, TALL / 2, 15, 6, TALL, 'stone:#a89d8a');
  }
  h.box(0, -3, -9, w, 8, 16, 'stone:#a89d8a');
  if (r) { r.fit(h); h.box(0, 110, 0.6, 250, 120, 1.2, 'cloth:#7a2f36').box(0, 110, 0.9, 236, 106, 1.2, 'cloth:#b08a4a').box(0, 110, 1.2, 228, 98, 1.2, 'cloth:#8a3a3c'); chandelier(h, 0, 112, 140); }
}
function vaultRoom(h) {
  h.both((s) => { for (let k = 0; k < 4; k++) { h.box(s * (118 + (k % 2) * 66), DEEP - 8, 34 + Math.floor(k / 2) * 62, 58, 16, 56, 'plate:#828c92').rod([s * (118 + (k % 2) * 66), DEEP - 18, 34 + Math.floor(k / 2) * 62], [s * (118 + (k % 2) * 66), DEEP - 16, 34 + Math.floor(k / 2) * 62], 7, 7, GOLD, 20); } h.box(s * 160, DEEP - 60, 12, 74, 26, 24, 'plate:#6a7278'); for (let i = 0; i < 4; i++) crate(h, s * 160 - 26 + i * 17, DEEP - 60, 15, 'plank:#a87f4e'); });
  h.box(0, DEEP - 4, 88, 176, 14, 176, 'plate:#5f686e').add(new T.TorusGeometry(76, 7, 12, 56).rotateX(PI / 2), 'metal:#c9ccd0', place(0, DEEP - 11, 84, [0, 0, 0]));
  h.rod([0, DEEP - 9, 84], [0, DEEP - 10.5, 84], 72, 72, 'coal:#1a1412', 48);
  for (let i = 0; i < 26; i++) h.box(-46 + (i % 9) * 11.5, DEEP - 12.5, 24 + Math.floor(i / 9) * 6.5, 10.4, 5, 5.4, GOLD); // what they came for
  for (let i = 0; i < 12; i++) { const a = (i / 12) * 2 * PI; h.rod([Math.cos(a) * 76, DEEP - 18, 84 + Math.sin(a) * 76], [Math.cos(a) * 76, DEEP - 21, 84 + Math.sin(a) * 76], 3, 3, 'metal:#8a9096', 10); }
}
function burglar(h, c) {
  h.both((t) => h.rod([t * 4, 0, 0], [t * 3.6, 0, 17], 3.3, 3.6, 'cloth:#2a2b33', 10).box(t * 4, -2, 1.6, 6, 10, 3.2, 'leather:#1c1a1e'));
  h.rod([0, 0, 15], [0, 0, 34], 8.4, 6.4, `cloth:${c}`, 14); for (const z of [19, 24.5, 30]) h.rod([0, 0, z], [0, 0, z + 2.4], 8.2 - (z - 15) * 0.1, 8 - (z - 15) * 0.1, 'cloth:#ece4d2', 14);
  h.both((t) => h.rod([t * 7, 0, 32], [t * 11, -6, 22], 2.6, 2.3, `cloth:${c}`, 10).ball(t * 11, -7, 21, 2.6, 'leather:#1c1a1e'));
  h.ball(0, -0.5, 41, 7.4, 'plain:#e2b48e').ball(0, 0.4, 43.4, 7.7, 'cloth:#23242c', [1, 1, 0.8]).box(0, -6.6, 41.4, 11.6, 3, 3.6, 'coal:#17161a'); h.both((t) => h.ball(t * 2.8, -8.2, 41.4, 1.3, 'plain:#ffffff'));
  h.ball(9, 7, 27, 9.4, 'cloth:#b59a6a', [1, 0.9, 1.15]).rod([8, 5, 36], [8, 4, 40], 2, 3.4, 'cloth:#a08758', 10);
}
function van(h) {
  h.box(0, 0, 30, 128, 52, 42, 'lacquer:#2c3a44').box(-72, 0, 22, 34, 50, 26, 'lacquer:#2c3a44').box(-62, 0, 40, 22, 47, 16, 'glass:#8fb0b8').box(6, 0, 51.5, 112, 48, 3, 'lacquer:#22303a').box(18, -26.4, 32, 62, 0.6, 14, 'plain:#e8dcc0').box(18, -26.8, 32, 44, 0.5, 3.4, 'plain:#8a3a30');
  for (const x of [-60, 40]) h.both((t) => h.rod([x, t * 22, 11], [x, t * 28, 11], 11, 11, 'coal:#1a1819', 22).rod([x, t * 28, 11], [x, t * 28.6, 11], 5.4, 5.4, 'metal:#b9bcc0', 16));
  h.both((t) => h.box(-89.6, t * 17, 22, 1.4, 9, 6, 'glow:#ffe6ac').box(64.4, t * 20, 24, 1.2, 6, 9, 'glow:#ff4a3a'));
}

export class View extends Stage {
  constructor(host, opts) {
    super(host, { bleed: true, breeze: true, tilt: TILT, mood: MOOD, ...opts });
    this.stuff = craft({ envMapIntensity: 0.7, glow: 2.3, damp: 0.5 });
    this.lampLight = new T.PointLight('#ffc88a', 2, 1, 0);
    this.alarmLight = new T.PointLight('#ff2a1c', 0, 1, 0);
    this.scene.add(this.lampLight, this.alarmLight);
    this.crew = new Map();
    this.panned = 0;
  }

  sync(d) {
    if (!d || !this.host.clientWidth) return;
    this.setLens(TILT, distanceFor(this.host.clientWidth, this.host.clientHeight));
    this.resize();
    const key = `${this.W}x${this.H}|${this.w}x${this.h}|${d.rooms}`;
    if (key !== this.plan) { this.plan = key; this._house(d.rooms); this.now = null; }
    if (d.room !== this.now) {
      const from = this.panned;
      const to = (d.room - 1) * WIDE;
      const first = this.now === null;
      this.now = d.room;
      this.moves.delete(this.pan);
      if (first) this._look(to); else this.pan = this.move(1500, (t) => this._look(from + (to - from) * swing(t)));
    }
    this._loot(d);
    this._crew(d);
    this._beams(d);
    this._vault(d);
    this._alarm(d.alarm);
    this.draw();
  }

  /** Slide the house so a room is in front of the camera. */
  _look(x) {
    this.panned = x;
    this.house.position.x = this.mid.x - x * this.k;
    this.lampLight.position.set(this.mid.x, this.mid.y + 100 * this.k, 150 * this.k);
    this.alarmLight.position.copy(this.lampLight.position);
    this.shadowy = true;
  }

  _house(rooms) {
    if (this.house) this.drop(this.house);
    this.crew.clear();
    const b = this.host.getBoundingClientRect();
    this.k = Math.max(0.5, Math.min(1.7, b.width / (b.width > 850 ? 720 : 480), b.height / 420));
    this.mid = this.under(b.left + b.width / 2, b.top + b.height * (b.width > 850 ? 0.8 : b.height > b.width ? 0.5 : 0.84));
    this.house = new T.Group();
    this.house.position.set(this.mid.x, this.mid.y, 0);
    this.house.scale.setScalar(this.k);
    this.scene.add(this.house);
    this.lampLight.distance = 640 * this.k;
    this.alarmLight.distance = 900 * this.k;
    this.rooms = rooms;
    const h = new Heap();
    for (let n = 1; n <= rooms; n++) { const r = new Heap(true); chamber(r, n, n === rooms); if (n === rooms) vaultRoom(r); h.put(r, place((n - 1) * WIDE, 0, 0, [0, 0, 0])); }
    // the end walls, the street, and the town behind
    const [l, r] = [-WIDE / 2, (rooms - 0.5) * WIDE];
    for (const x of [l, r]) h.box(x, DEEP / 2, TALL / 2, 14, DEEP + 10, TALL, 'stone:#a89d8a').box(x, DEEP / 2, TALL + 4, 18, DEEP + 14, 8, 'stone:#8f8676');
    h.box((l + r) / 2, -44, -14, r - l + 2600, 72, 8, 'paving:#8d867b').box((l + r) / 2, -400, -17, r - l + 2600, 640, 8, 'earth:#3f3d42').box((l + r) / 2, -82, -12, r - l + 2600, 5, 10, 'stone:#b0a794');
    h.box((l + r) / 2, DEEP + 700, -16, r - l + 3600, 1400, 8, 'grass:#2f3f33');
    for (let x = l; x < r + 10; x += WIDE) lampPost(h, x, -62); // in line with the walls, so they never stand in front of anybody
    let s = 11;
    const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < 44; i++) { const x = l - 1000 + ((r - l + 2000) * i) / 44; const w = 60 + rnd() * 90; const up = 150 + rnd() * 330; const y = DEEP + 420 + rnd() * 420; wall(h, x, y, w, 60, up, shade('stone:#4a4f62', 0.7 + rnd() * 0.5)); for (let z = 40; z < up - 14; z += 26) for (let u = -w / 2 + 14; u < w / 2 - 8; u += 20) if (rnd() < 0.3) h.box(x + u, y - 31, z, 8, 1, 12, rnd() < 0.8 ? 'glow:#c98f4c' : 'glow:#8fa8c8'); if (rnd() < 0.3) cone(h, x, y, up, w * 0.5, 50, 'slate:#3f4354', 4); }
    for (let i = 0; i < 30; i++) { const [x, y] = [l - 700 + rnd() * (r - l + 1400), DEEP + 60 + rnd() * 260]; const k = 1.6 + rnd() * 1.4; h.rod([x, y, -14], [x, y, 20 * k], 3 * k, 2 * k, 'bark:#3a2c26', 6); for (const [u, v, z, q] of [[0, 0, 34, 16], [10, 4, 28, 11], [-10, 2, 30, 12]]) h.ball(x + u * k, y + v * k, z * k, q * k, 'leaf:#2f4636', undefined, [u, v, 0], 1); }
    const v = new Heap(true); van(v); h.put(v, place(l - 80, -112, -13, [0, 0, 0]));
    const m = new T.Mesh(h.geometry(), this.stuff);
    m.castShadow = m.receiveShadow = true;
    this.house.add(m);
    this.air('mote', { box: [l, 10, 20, r, DEEP, TALL], n: 34 * rooms }, { size: 1.2, scatter: 16, color: '#ffdca4', power: 1.5, alpha: 0.5 }, this.house);
    // the round door on the vault: opened by whoever gets that far
    const d = new Heap(true);
    d.rod([72, 0, 0], [72, -9, 0], 71, 71, 'plate:#a9b0b4', 56).rod([72, -9, 0], [72, -12, 0], 58, 58, 'metal:#c9ccd0', 48).rod([72, -12, 0], [72, -20, 0], 9, 9, GOLD, 20).add(new T.TorusGeometry(30, 2.8, 10, 40).rotateX(PI / 2), GOLD, place(72, -20, 0, [0, 0, 0]));
    for (let i = 0; i < 5; i++) { const a = (i / 5) * 2 * PI; d.rod([72, -20, 0], [72 + Math.cos(a) * 36, -20, Math.sin(a) * 36], 2, 2, GOLD, 8).ball(72 + Math.cos(a) * 36, -20, Math.sin(a) * 36, 3.6, GOLD); }
    this.door = new T.Mesh(d.geometry(), this.stuff);
    this.door.castShadow = true;
    this.door.position.set((rooms - 1) * WIDE - 72, DEEP - 21, 84);
    this.house.add(this.door);
    this.openTo = null;
    this.bars = this.beams = null;
    this.haul = this.net = '';
    this.shadowy = true;
  }

  _vault(d) {
    const to = d.cracked ? 1 : 0;
    if (to === this.openTo) return;
    const [a, b] = [this.door.rotation.z, to * -1.95];
    if (this.openTo === null) this.door.rotation.z = b; else this.move(1500, (t) => { this.door.rotation.z = a + (b - a) * swing(t); });
    this.openTo = to;
  }

  /** The room's money on a stand in the middle: sacks, bars, and now and then a diamond. */
  _loot(d) {
    const key = `${d.room}|${d.cash}|${d.diamond}`;
    if (key === this.haul) return;
    this.haul = key;
    const old = this.bars;
    this.bars = null;
    if (old) this.move(260, (t) => old.scale.setScalar(1 - t * 0.98), { done: () => this.drop(old) });
    if (!d.cash) return;
    const h = new Heap(true);
    h.box(0, 0, 9, 64, 34, 18, WOOD).box(0, 0, 18.6, 68, 38, 2.4, GOLD);
    const n = Math.max(2, Math.min(18, Math.round(d.cash / 2200)));
    for (let i = 0, row = 0, j = 0; i < n; i++) { const most = 5 - row; h.add(new T.CylinderGeometry(4.4, 6, 7, 4).rotateY(PI / 4).rotateX(PI / 2).scale(1.05, 1.5, 1), i % 3 ? 'lacquer:#f0bd4a' : 'lacquer:#ffd873', place((j - (most - 1) / 2) * 10.4, 2, 23.4 + row * 7, [0, 0, 0])); if (++j >= most && row < 4) { row++; j = 0; } }
    for (let i = 0; i < Math.min(4, Math.ceil(n / 4)); i++) { const x = [-46, 46, -58, 58][i]; h.ball(x, -6, 10, 12, 'cloth:#c4aa78', [1, 0.9, 1.05]).rod([x, -6, 19], [x, -6, 26], 3, 5.4, 'cloth:#b09664', 12).rod([x, -6, 20.4], [x, -6, 22], 3.6, 3.6, 'cloth:#8a3a30', 12); }
    if (d.diamond) h.add(new T.OctahedronGeometry(11), 'ice:#bfe6f4', place(0, -8, 62 + Math.min(4, Math.floor(n / 4)) * 2, [0.2, 0, 0.4], [1, 1, 0.86])).ball(0, -8, 62, 4, 'glow:#dff6ff');
    const m = new T.Mesh(h.geometry(), this.stuff);
    m.castShadow = m.receiveShadow = true;
    m.position.set((d.room - 1) * WIDE, 128, 0);
    this.house.add(m);
    this.bars = m;
    this.move(520, (t) => { m.scale.set(1, 1, Math.max(0.02, ease(t))); }, { delay: 300 });
  }

  _crew(d) {
    const inside = d.crew.filter((c) => c.state !== 'ran');
    const seen = new Set();
    const l = -WIDE / 2;
    d.crew.forEach((c, i) => {
      seen.add(c.id);
      let x; let y;
      if (c.state === 'ran') [x, y] = [l - 150 - i * 17, -96 - (i % 2) * 18];
      else {
        const j = inside.indexOf(c);
        const row = Math.floor(j / 6);
        const n = Math.min(6, inside.length - row * 6);
        [x, y] = [(d.room - 1) * WIDE + (j % 6 - (n - 1) / 2) * Math.min(52, 330 / n) + (row % 2) * 14, 44 - row * 28];
      }
      let p = this.crew.get(c.id);
      if (!p) {
        const h = new Heap(true);
        burglar(h, `#${new T.Color(c.color).offsetHSL(0, 0.28, 0.06).getHexString()}`);
        p = { m: new T.Mesh(h.geometry(), this.stuff) };
        p.m.castShadow = true;
        p.m.position.set(x, y, 0);
        this.house.add(p.m);
        this.crew.set(c.id, p);
      }
      const { m } = p;
      const to = `${x}|${y}|${c.state}`;
      if (p.to === to) return;
      const first = !p.to;
      p.to = to;
      this.moves.delete(p.move);
      const [ax, ay, far] = [m.position.x, m.position.y, Math.hypot(m.position.x - x, m.position.y - y)];
      if (c.state === 'caught') { p.move = this.move(2200, (t) => { m.position.set(x, y, Math.abs(Math.sin(t * PI * 5)) * 7 * (1 - t)); m.rotation.z = Math.sin(t * 18) * 0.9 * (1 - t); }); return; }
      if (first || far < 1) { m.position.set(x, y, 0); return; }
      const hurry = c.state === 'ran';
      const turn = Math.atan2(y - ay, x - ax) + PI / 2;
      p.move = this.move(hurry ? 1300 : 1500, (t) => {
        const e = hurry ? t : swing(t);
        m.position.set(ax + (x - ax) * e, ay + (y - ay) * e, Math.abs(Math.sin(t * PI * (hurry ? 9 : 7))) * (hurry ? 6 : 3.4) * (1 - t ** 6)); // on tiptoe
        m.rotation.z = turn * (t < 0.85 ? 1 : (1 - t) / 0.15);
        m.rotation.y = Math.sin(t * PI * 14) * 0.06;
      }, { delay: hurry ? i * 40 : i * 70 });
    });
    for (const [id, p] of this.crew) if (!seen.has(id)) { this.drop(p.m); this.crew.delete(id); }
  }

  /** Beams searching the room: none at first, a net of them when the next noise could be the last. */
  _beams(d) {
    const n = d.alarm ? 0 : Math.min(9, Math.floor((d.danger || 0) * 10));
    const key = `${n}|${d.room}`;
    if (key === this.net) return;
    this.net = key;
    if (this.beams) this.drop(this.beams);
    this.beams = new T.Group();
    this.beams.position.set((d.room - 1) * WIDE, 0, 0);
    this.house.add(this.beams);
    const mat = new T.MeshBasicMaterial({ color: new T.Color('#ff3a2a').multiplyScalar(1.7), transparent: true, opacity: 0.55, blending: T.AdditiveBlending, depthWrite: false });
    for (let i = 0; i < n; i++) {
      const b = new T.Mesh(new T.CylinderGeometry(0.7, 0.7, WIDE - 22, 6).rotateZ(PI / 2), mat);
      b.userData = { y: 78 + ((i * 53) % 118), z: 14 + ((i * 37) % 92), tip: (((i * 29) % 10) - 4.5) * 0.05, pace: 0.35 + (i % 4) * 0.13, off: i * 1.7 };
      this.beams.add(b);
    }
  }

  _alarm(on) {
    if (on && !this.ringing) this.siren = this.move(6500, (t) => {
      const p = t >= 1 ? 0 : (0.5 + 0.5 * Math.sin(t * 74)) * (1 - t ** 5);
      this.alarmLight.intensity = 5.5 * p;
      this.lampLight.intensity = 2 - 1.5 * p;
      if (this.post) this.post.look.vignette = MOOD.film.vignette + p * 0.2;
    });
    this.ringing = !!on;
  }

  tick(now) {
    if (this.beams) for (const b of this.beams.children) { const u = b.userData; const s = Math.sin(now * 0.001 * u.pace + u.off); b.position.set(0, u.y + s * 34, u.z + Math.cos(now * 0.0007 * u.pace + u.off) * 14); b.rotation.set(0, u.tip + s * 0.03, s * 0.05); }
  }

  dispose() {
    super.dispose();
    this.stuff.dispose();
  }
}
