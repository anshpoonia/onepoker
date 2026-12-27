// Tycoon's board as a model city on a table: tiles with a band of enamel, a plot behind every
// square where houses and towers go up, stations, a bazaar, a park in the middle and a toy train
// that never stops. The page still does the writing; the tokens and dice are the shared ones.
import { T, ease } from './stage.js';
import { Heap, place, shade } from './heap.js';
import { craft } from './craft.js';
import { cone, cottage, drum, gable, panes, plant, strip, wall } from './land.js';
import { View as Mirror } from './mirror.js';
import { train } from './soot.js';

const PI = Math.PI;
const LOT = 57; // the models are made for squares this wide
const WOOD = 'plank:#7a5337';
const STEEL = 'metal:#6a686c';
const LIT = 'glow:#ffce86';
const STONE = 'stone:#d5c6a6';
const BRASS = 'gold:#d0a050';
const WALLS = ['plaster:#f0e4cb', 'plaster:#e8cfa8', 'plaster:#d9e0d2', 'plaster:#ecd3bf'];

// ===================================================================== what stands behind the squares (front is −y; a plot is about 46 by 44)
const post = (h, x, y, up, c = WOOD, r = 0.7) => h.rod([x, y, 0], [x, y, up], r, r * 0.8, c, 8);
const awning = (h, x, y, w, c) => { h.box(x, y, 7.4, w, 7, 0.5, c, [0.34, 0, 0]).box(x, y - 0.6, 2.2, w * 0.86, 4.4, 4, WOOD); for (const t of [-1, 1]) h.rod([x + (t * w) / 2.2, y - 3, 0], [x + (t * w) / 2.2, y - 3, 7], 0.3, 0.3, WOOD, 5); };
const PLACES = {
  go(h) { // the bank, on payday
    wall(h, 0, 2, 34, 18, 15, STONE); h.box(0, -9, 1, 38, 8, 2, STONE).box(0, -7.6, 16.4, 37, 5, 2.6, STONE); gable(h, 0, -2, 17.6, 36, 14, 7.5, 'slate:#5f8f86', STONE);
    for (let i = 0; i < 6; i++) h.rod([-15 + i * 6, -9.4, 2], [-15 + i * 6, -9.4, 15], 1.15, 1, STONE, 12);
    h.box(0, -7.2, 6, 5, 0.6, 9, 'plank:#6a4632').rod([0, -9.6, 20.6], [0, -10.2, 20.6], 2.2, 2.2, BRASS, 16);
    for (let i = 0; i < 4; i++) h.rod([15 + (i % 2) * 5, -15 + (i > 1) * 3, 0], [15 + (i % 2) * 5, -15 + (i > 1) * 3, 2 + i * 1.4], 2.1, 2.1, BRASS, 14);
  },
  fortune(h) { // a wayside shrine under marigolds
    h.box(0, 0, 1.4, 26, 22, 2.8, STONE).box(0, 1, 3.6, 20, 17, 1.6, STONE); wall(h, 0, 3, 12, 10, 11, 'plaster:#f2dcc0', 4.4);
    for (const [r, z, u] of [[7.4, 15, 4], [5.8, 18.6, 4], [4, 22.2, 4.6]]) h.rod([0, 3, z], [0, 3, z + u], r, r * 0.76, 'plaster:#e8a94f', 14); h.ball(0, 3, 28, 1.6, BRASS).rod([0, 3, 28], [0, 3, 37], 0.35, 0.3, WOOD, 6).box(2.8, 3, 35, 5, 0.3, 2.6, 'flag:#e0752f');
    h.box(0, -2.2, 8.4, 4.6, 0.5, 7, 'coal:#2a1a14').ball(0, -2.5, 7.4, 1.4, LIT); h.both((s) => { post(h, s * 8.6, -6.4, 13); h.ball(s * 8.6, -6.4, 13.6, 1, BRASS); });
    for (let i = 0; i <= 12; i++) { const t = i / 6 - 1; h.ball(t * 8.6, -6.6, 12.6 - (1 - t * t) * 3.4, 0.95, i % 2 ? 'plain:#f0922e' : 'plain:#f7c33d', undefined, undefined, 1); }
  },
  headline(h) { // the newspaper office
    wall(h, 0, 3, 28, 16, 17, 'brick:#b5674a'); h.box(0, 3, 17.6, 30, 18, 1.4, STONE); panes(h, -12, 12, 4, -5.2, [12.4], LIT, 3, 5); awning(h, 0, -9.5, 24, 'cloth:#c24a40');
    h.box(0, -4.6, 21, 25, 1, 4.6, 'plain:#f4ead2').box(0, -5.2, 21, 21, 0.3, 1.2, 'plain:#2b2320'); post(h, 10, 7, 40, STEEL, 0.8); for (const z of [26, 31, 36]) h.box(10, 7, z, 7.5 - (z - 26) * 0.4, 0.5, 0.5, STEEL); h.ball(10, 7, 40.6, 1.1, 'glow:#ff6a4a');
  },
  tax(h) { // forms in triplicate
    wall(h, 0, 3, 34, 17, 21, 'plaster:#d8ccb2'); h.box(0, 3, 21.6, 36, 19, 1.4, STONE); panes(h, -15.5, 15.5, 6, -5.6, [7, 14.6], LIT, 2.4, 4.4); h.box(0, -7, 5, 7, 4, 10, STONE).box(0, -9.1, 4, 4, 0.5, 8, 'plank:#5a3b2a');
    post(h, 0, 3, 38, WOOD, 0.6); h.box(5, 3, 35.5, 9, 0.3, 5.5, 'flag:#e9e3d2'); for (let i = 0; i < 3; i++) h.box(-13 + i * 3.6, -12, 1.4 + i * 0.5, 3, 4, 2.8 + i, 'plain:#f4ead2', [0, 0, i * 0.2]);
  },
  metro(h, c, n) { // a railway terminus
    wall(h, 0, 4, 40, 15, 13, n % 2 ? 'brick:#c0714e' : 'plaster:#e8d2ac'); h.box(0, 4, 13.5, 42, 17, 1.2, STONE); for (let i = 0; i < 5; i++) { const x = -16 + i * 8; h.box(x, -3.8, 5, 5, 0.6, 9, 'coal:#2a211e').rod([x, -3.6, 9.4], [x, -4.2, 9.4], 2.5, 2.5, LIT, 14); }
    wall(h, 0, 2, 12, 12, 27, n % 2 ? 'brick:#b5674a' : 'plaster:#efdcb8'); h.box(0, 2, 27.4, 13.5, 13.5, 1.2, STONE); h.rod([0, -4.3, 21.5], [0, -4.9, 21.5], 3.6, 3.6, 'plain:#fff4d8', 20).box(0, -5.1, 22.8, 0.5, 0.3, 2.8, 'plain:#2b2320').box(1, -5.1, 21.5, 2, 0.3, 0.5, 'plain:#2b2320');
    h.ball(0, 2, 28, 6.6, n > 1 ? 'slate:#8a9c94' : 'slate:#a85a45', [1, 1, 1.1]); h.rod([0, 2, 34], [0, 2, 40], 0.6, 0.2, BRASS, 8); h.both((s) => { wall(h, s * 18, 0, 7, 9, 18, STONE); h.ball(s * 18, 0, 18, 3.8, 'slate:#8a9c94', [1, 1, 1.1]); });
  },
  power(h) { // cooling towers and a pylon
    for (const [x, k] of [[-12, 1], [3, 0.86]]) { const pts = [[8.5, 0], [6.6, 9], [5.7, 17], [6, 24], [6.5, 27]].map(([r, z]) => new T.Vector2(r * k, z * k)); h.add(new T.LatheGeometry(pts, 26).rotateX(PI / 2), 'plaster:#e3dccd', place(x, 4, 0, [0, 0, 0])); drum(h, x, 4, 25 * k, 25.2 * k, 5.9 * k, 5.9 * k, 'coal:#4a4444', 20); }
    h.both((s) => h.both((t) => h.rod([16 + s * 4, t * 4, 0], [16 + s * 0.8, t * 0.8, 32], 0.5, 0.4, STEEL, 5))); for (const [z, w] of [[20, 14], [26, 11], [31, 7]]) h.box(16, 0, z, w, 0.7, 0.7, STEEL); wall(h, -3, -9, 20, 8, 8, 'brick:#a5583f'); h.box(-3, -9, 8.5, 21, 9, 1, STONE); panes(h, -11, 5, 3, -13.1, [4.4], LIT, 3, 3.6);
  },
  water(h) { // a water tower and its pump house
    for (let i = 0; i < 6; i++) { const a = (i / 6) * 2 * PI; h.rod([-9 + Math.cos(a) * 7.5, 3 + Math.sin(a) * 7.5, 0], [-9 + Math.cos(a) * 6, 3 + Math.sin(a) * 6, 22], 0.7, 0.7, STEEL, 6); } drum(h, -9, 3, 11, 11.7, 7.2, 7.2, STEEL, 16);
    drum(h, -9, 3, 21, 34, 9.2, 9.2, 'plate:#5f93a8', 24); h.rod([-9, 3, 34], [-9, 3, 39], 9.7, 1, 'slate:#7a5a4a', 24); drum(h, -9, 3, 0, 21, 1.3, 1.3, STEEL, 10); wall(h, 13, 2, 16, 13, 10, WALLS[2]); gable(h, 13, 2, 10, 17.5, 13, 6, 'slate:#4f7f92', WALLS[2]); panes(h, 6, 20, 2, -4.6, [5.5], LIT, 3, 4);
    h.box(6, -13, 0.7, 26, 7, 1.4, STONE).box(6, -13, 1.2, 23, 4.5, 0.9, 'water:#4a94a8');
  },
  audit(h) { // the tower where the books are gone through
    drum(h, 0, 2, 0, 24, 12, 10.5, 'stone:#a99d8a', 26); drum(h, 0, 2, 24, 27, 12.5, 12.5, 'stone:#978b79', 26); for (let i = 0; i < 14; i++) { const a = (i / 14) * 2 * PI; h.box(Math.cos(a) * 11.6, 2 + Math.sin(a) * 11.6, 28.5, 3, 2.4, 3, 'stone:#a99d8a', [0, 0, a + PI / 2]); }
    for (const a of [-2.3, -1.57, -0.84]) for (const z of [9, 17]) { const [x, y] = [Math.cos(a) * 11.3, 2 + Math.sin(a) * 11.3]; h.box(x, y, z, 4, 0.8, 4.6, LIT, [0, 0, a + PI / 2]); for (const k of [-1, 0, 1]) h.box(x - Math.sin(a) * k * 1.1, y + Math.cos(a) * k * 1.1 - 0.5, z, 0.35, 0.5, 4.6, STEEL, [0, 0, a + PI / 2]); }
  },
  market(h) { // the bazaar
    const c = ['cloth:#c8483e', 'cloth:#e0a53c', 'cloth:#3f8a94', 'cloth:#7a5aa0', 'cloth:#6a9a52', 'cloth:#d9713a']; for (let i = 0; i < 6; i++) awning(h, -15 + (i % 3) * 15, i < 3 ? 9 : -7, 12.5, c[i]);
    for (let i = 0; i < 16; i++) h.ball(-19 + (i % 8) * 5.3, i < 8 ? 5.2 : -10.8, 5, 1.1, ['plain:#e2583c', 'plain:#f0b13a', 'plain:#7fae4a'][i % 3], undefined, undefined, 1); for (const x of [-20, 0, 20]) post(h, x, 1, 17); for (let i = 0; i <= 20; i++) { const x = -20 + i * 2; const t = ((i % 10) / 10) * 2 - 1; h.ball(x, 1, 16.4 - (1 - t * t) * 2.6, 0.55, 'glow:#ffd27a', undefined, undefined, 1); }
  },
  exchange(h) { // Dalal Street
    wall(h, 0, 4, 22, 16, 44, 'glass:#7fa3ad'); for (let z = 5; z < 43; z += 4.2) h.box(0, 4, z, 22.6, 16.6, 0.7, 'plaster:#e9e0cd'); for (let i = 0; i < 5; i++) h.box(-10.8 + i * 5.4, -4.2, 22, 0.8, 0.8, 44, 'plaster:#e9e0cd'); h.box(0, 4, 45, 24, 18, 2, STONE);
    wall(h, 0, -3, 38, 14, 11, STONE); h.box(0, -3, 11.5, 40, 16, 1.2, STONE); for (let i = 0; i < 6; i++) h.rod([-16 + i * 6.4, -11.2, 0], [-16 + i * 6.4, -11.2, 11], 1.1, 1, STONE, 12); h.box(0, -11, 14, 34, 0.8, 3, 'coal:#1d1816'); for (let i = 0; i < 9; i++) h.box(-14 + i * 3.5, -11.6, 14, 2.2, 0.3, 1.5, i % 3 ? 'glow:#7fe08a' : 'glow:#ff7a5a');
  },
  busted(h) { // somebody is going to have a bad day
    wall(h, 0, 4, 32, 16, 15, 'plaster:#d2d6d2'); h.box(0, 4, 15.6, 34, 18, 1.4, 'plate:#3f5f7a'); panes(h, -14, 14, 4, -4.2, [8.5], LIT, 3.4, 5); h.box(0, -4.5, 4, 5, 0.6, 8, 'plate:#3f5f7a');
    for (const x of [-9, 9]) { h.box(x, -12, 2.6, 11, 5.6, 3, 'lacquer:#f0ede4').box(x - 0.5, -12, 5, 6, 5, 2.4, 'glass:#4a5f6a').box(x, -12, 2.4, 11.2, 5.8, 1, 'lacquer:#2f5580').box(x - 0.5, -12, 6.5, 1.6, 3.6, 0.7, x < 0 ? 'glow:#ff4a3a' : 'glow:#4a8aff'); for (const u of [-3.4, 3.4]) h.both((t) => h.rod([x + u, -12 + t * 2.7, 1.4], [x + u, -12 + t * 3.1, 1.4], 1.4, 1.4, 'coal:#201c1c', 12)); }
  },
};
/** A plot in a street: empty, a few houses, or a tower. `flags`: the colours of whoever holds it. */
function plot(h, level, c, flags, mort, seed) {
  h.box(0, 0, 0.6, 48, 42, 1.2, level ? 'paving:#b3a78f' : 'grass:#7d9455');
  if (!level) {
    if (flags.length) for (let i = 0; i < 9; i++) h.ball(-20 + i * 5, 17, 2.4, 2.5, 'leaf:#5f8048', [1.1, 0.9, 1], [i, i, 0], 1);
    else { post(h, -9, 2, 20, WOOD, 0.9); post(h, 9, 2, 20, WOOD, 0.9); h.box(0, 1.2, 14, 25, 0.9, 13, 'plaster:#efe2c4').box(0, 0.6, 18.4, 25, 0.4, 4, c).box(0, 0.6, 13.6, 17, 0.3, 1.3, 'plain:#6b5443').box(0, 0.6, 10.6, 12, 0.3, 1.3, 'plain:#6b5443'); for (const [x, y] of [[-17, -10], [15, -13], [18, 10]]) h.ball(x, y, 1.6, 2.4, 'leaf:#6f8f4e', [1.2, 1, 0.8], [x, y, 0], 1); }
  } else if (level < 5) {
    for (let i = 0; i < level; i++) {
      const x = level > 2 ? -11 + (i % 2) * 22 : level === 2 ? -11 + i * 22 : 0;
      const y = level > 2 ? (i < 2 ? 10 : -7) : 2;
      h.put(cottage(level > 1 ? 1.5 : 1.95, WALLS[(i + seed) % 4], c.replace('lacquer', 'slate')), place(level === 3 && i === 2 ? 0 : x, y, 1.2, [0, 0, 0]));
    }
    for (const [x, y] of [[-21, -16], [21, -16]]) h.ball(x, y, 3.4, 3.2, 'leaf:#6a8c4c', [1, 1, 0.95], [x, y, 0], 1);
  } else { // the tower
    const up = 78;
    h.box(0, 3, 8, 34, 26, 14, 'stone:#cbbda0').box(0, 3, 15.4, 36, 28, 1.4, c);
    h.box(0, 4, 15 + up / 2, 22, 18, up, 'glass:#6d95a3');
    for (let z = 20; z < up + 14; z += 5) { h.box(0, 4, z, 22.8, 18.8, 0.9, 'plaster:#efe6d2'); for (let i = 0; i < 4; i++) if ((i * 7 + z * 3 + seed) % 5 < 3) h.box(-8.1 + i * 5.4, -5.2, z + 2.6, 3.8, 0.3, 3.2, LIT); }
    for (const x of [-11, -5.4, 0, 5.4, 11]) h.box(x, -5.3, 15 + up / 2, 0.8, 0.8, up, 'plaster:#efe6d2'); h.both((s) => h.both((t) => h.box(s * 11, 4 + t * 9, 15 + up / 2, 1.4, 1.4, up, 'plaster:#efe6d2')));
    h.box(0, 4, up + 16.4, 24, 20, 2.8, c).box(0, 4, up + 20, 12, 10, 5, 'plaster:#efe6d2').rod([0, 4, up + 22], [0, 4, up + 36], 0.7, 0.2, STEEL, 8).ball(0, 4, up + 36, 1, 'glow:#ff5a42');
    panes(h, -14, 14, 5, -10.2, [8], LIT, 3.4, 6);
  }
  flags.slice(0, 3).forEach((f, i) => { const x = level > 4 ? -20 : 19 - i * 9; const y = level ? 17 : 6; const z = 22 - i * 3; h.rod([x, y, 0], [x, y, z], 0.6, 0.45, WOOD, 6); const cloth = new Heap(); cloth.box(4, 0, 0, 7.6, 0.3, 5, `flag:${f}`); h.put(cloth, place(x, y, z - 2.8, [0, 0, 0])); });
  if (mort) { h.both((s) => post(h, s * 17, -17, 8)); h.box(0, -17.2, 6, 38, 0.8, 3, 'plain:#c8483e', [0, 0.1, 0]).box(0, -17.2, 3, 38, 0.8, 1.6, 'plain:#f4ead2', [0, -0.05, 0]); }
}

export class View extends Mirror {
  constructor(host, opts) {
    super(host, { ...opts, table: 'city', mood: 'study' });
    this.scenery = craft({ envMapIntensity: 0.7, glow: 2.6, damp: 0.7 });
    this.lots = new Map();
  }

  sync(d) {
    if (d?.spaces) this.data = d;
    super.sync();
    if (this.size && this.data) this._grow();
    this.draw();
  }

  /** The table, the board, and everything on it that never changes. */
  lay() {
    const el = this.host.querySelector('.ty-board');
    if (el.lean) this.setLens(el.lean.tilt, el.lean.distance);
    this.resize();
    const [w, h_] = [el.offsetWidth, el.offsetHeight];
    const b = { x: el.offsetLeft + w / 2 - this.w / 2, y: this.h / 2 - el.offsetTop - h_ / 2 + (el.lean?.up || 0), w, h: h_ };
    this.size = b;
    const names = (this.data?.spaces || []).map((s) => s.k + (s.d || '')).join();
    const key = `${w}|${names}`;
    if (key !== this.tableKey) {
      this.tableKey = key;
      this.shadowy = true;
      for (const o of [this.hall, this.city]) if (o) this.drop(o);
      this.lots.clear();
      this.hall = this.kit.room(w, h_);
      this.city = new T.Group();
      this.scene.add(this.hall, this.city);
      this._found(el, w);
    }
    this.hall.position.set(b.x, b.y, 0);
    this.city.position.set(b.x, b.y, 0);
  }

  _found(el, S) {
    const q = (this.q = S / 11 / LOT);
    const cells = Array.from({ length: 40 }, (_, i) => { const c = el.querySelector(`#ty-c${i}`); return { x: c.offsetLeft + c.offsetWidth / 2 - S / 2, y: S / 2 - c.offsetTop - c.offsetHeight / 2, w: c.offsetWidth, h: c.offsetHeight }; });
    const way = (i) => (i % 10 === 0 ? [Math.sign(-cells[i].x), Math.sign(-cells[i].y)] : i < 10 ? [0, -1] : i < 20 ? [-1, 0] : i < 30 ? [0, 1] : [1, 0]);
    this.spot = null;
    this.plots = cells.map((c, i) => { // [x, y, size]
      const [u, v] = way(i);
      const far = c.w / 2 + 25 * q;
      if (i % 10 === 0) { const p = S / 2 - S / 11 - 92 * q; return [Math.sign(c.x) * p, Math.sign(c.y) * p, 0.92]; } // the corners' landmarks stand in the park
      if (i % 10 > 1 && i % 10 < 9) return [c.x + u * far, c.y + v * far, 1];
      const off = 12.5 * q; // two streets meet here, and share the corner
      return [c.x + u * (far - 11 * q) - (v ? Math.sign(c.x) * off : 0), c.y + v * (far - 11 * q) - (u ? Math.sign(c.y) * off : 0), 0.6];
    });
    const h = new Heap();
    // the table it stands on, and the board
    h.rod([0, 0, -40], [0, 0, -20], S * 0.8, S * 0.81, 'plank:#4a2d20', 72).add(new T.TorusGeometry(S * 0.808, 2.4, 8, 90), 'metal:#6e5530', place(0, 0, -29, [0, 0, 0])).rod([0, 0, -218], [0, 0, -40], S * 0.13, S * 0.1, 'plank:#4a2c1e', 24);
    h.box(0, 0, -11, S + 26, S + 26, 18, 'plank:#6d4129').box(0, 0, -2.4, S + 16, S + 16, 2.4, 'gold:#b98f43').box(0, 0, -1.4, S + 8, S + 8, 2.4, 'lacquer:#2a1a15');
    const spaces = this.data?.spaces || [];
    cells.forEach((c, i) => {
      const s = spaces[i];
      const [u, v] = way(i);
      const tone = i % 10 === 0 ? 'plaster:#e6d2a6' : s?.k === 'lot' || !s ? 'plaster:#f3e9d2' : s.k === 'metro' ? 'plaster:#e4ddcf' : s.k === 'utility' ? 'plaster:#dbe4e2' : 'plaster:#ecdcc0';
      h.box(c.x, c.y, 0, c.w - 1.6, c.h - 1.6, 2, tone);
      if (s?.g) h.box(c.x + u * (c.w / 2 - 4.6 * q), c.y + v * (c.h / 2 - 4.6 * q), 1, u ? 7.6 * q : c.w - 1.8, v ? 7.6 * q : c.h - 1.8, 3, `lacquer:${s.g}`);
    });
    // behind the squares: a street of plots, the railway, then the park
    const a = S / 2 - S / 11;
    h.box(0, 0, -0.4, a * 2 - 2, a * 2 - 2, 1.2, 'paving:#a89c86');
    const g = a - 50 * q;
    const r = 26 * q;
    const track = [];
    const t = g - 7 * q;
    for (const [cx, cy, a0] of [[t - r, -(t - r), -PI / 2], [t - r, t - r, 0], [-(t - r), t - r, PI / 2], [-(t - r), -(t - r), PI]]) for (let i = 0; i <= 8; i++) { const k = a0 + (i / 8) * (PI / 2); track.push([cx + Math.cos(k) * r, cy + Math.sin(k) * r]); }
    track.push(track[0]);
    strip(h, track, 0, 11 * q, 0.5, 'rock:#8d8174');
    let left = 0;
    for (let i = 0; i < track.length - 1; i++) {
      const [[x0, y0], [x1, y1]] = [track[i], track[i + 1]];
      const l = Math.hypot(x1 - x0, y1 - y0);
      for (let d = left; d < l; d += 3.4 * q) { const k = d / l; h.box(x0 + (x1 - x0) * k, -(y0 + (y1 - y0) * k), 0.7, 1.1 * q, 7.6 * q, 0.6, 'plank:#5d4030', [0, 0, Math.atan2(-(y1 - y0), x1 - x0)]); }
      left = 0;
    }
    for (const k of [-2.1 * q, 2.1 * q]) strip(h, track, k, 0.7 * q, 1.4, 'metal:#d9d5cf', 0.6);
    const p = g - 15 * q;
    h.box(0, 0, 0, p * 2, p * 2, 1.4, 'grass:#5b7345').box(0, 0, 0.1, p * 2 + 3 * q, p * 2 + 3 * q, 0.9, 'stone:#c2b596');
    for (const [x, y] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) h.rod([x * p * 0.93, y * p * 0.93, 0], [x * p * 0.93, y * p * 0.93, 14 * q], 0.6 * q, 0.5 * q, STEEL, 8).ball(x * p * 0.93, y * p * 0.93, 15 * q, 1.8 * q, 'glow:#ffd694');
    // the buildings that are always there
    let n = 0;
    spaces.forEach((s, i) => {
      const kind = s.k === 'card' ? s.d : s.k === 'utility' ? (i < 20 ? 'power' : 'water') : s.k;
      if (!PLACES[kind]) return;
      const b = new Heap(true);
      PLACES[kind](b, null, s.k === 'metro' ? n++ : 0);
      const [x, y, k] = this.plots[i];
      h.put(b, place(x, y, 0.4, [0, 0, 0], [q * k, q * k, q * k * 1.2]));
    });
    const m = new T.Mesh(h.geometry(), this.scenery);
    m.castShadow = m.receiveShadow = true;
    this.city.add(m);
    // trees round the park
    const trees = { oak: [], bush: [], fir: [] };
    let seed = 7;
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < 70; i++) { const side = i % 4; const u = (rnd() * 2 - 1) * p * 0.86; const e = p * (0.8 + rnd() * 0.12); if ((side === 3 && Math.abs(u) < p * 0.5) || Math.abs(u) > p * 0.58) continue; const [x, y] = [[u, -e], [-e, u], [e, u], [u, e]][side]; trees[['oak', 'bush', 'oak', 'fir'][i % 4]].push([x, y, (side === 3 ? 0.42 : 0.62) * q * (0.8 + rnd() * 0.4), rnd() * 6]); }
    for (const [k, list] of Object.entries(trees)) plant(this.city, this.scenery, k, list);
    // and the train
    const tr = new Heap(true);
    train(tr, 'lacquer:#b3392f');
    this.engine = new T.Mesh(tr.geometry(), this.scenery);
    this.engine.castShadow = true;
    this.engine.scale.setScalar(0.5 * q);
    this.city.add(this.engine);
    this.track = track;
    this.rail = track.slice(1).reduce((s, x, i) => s + Math.hypot(x[0] - track[i][0], x[1] - track[i][1]), 0);
    this.gone ||= 0;
    this._run(0);
  }

  /** Houses and towers, as they go up and come down. */
  _grow() {
    this.data.spaces.forEach((s, i) => {
      if (s.k !== 'lot') return;
      const l = this.data.lots?.[i] || { level: 0, own: [], mort: false };
      const key = JSON.stringify([l, s.g]);
      const was = this.lots.get(i);
      if (was?.key === key) return;
      const h = new Heap();
      plot(h, l.level, `lacquer:${s.g}`, l.own, l.mort, i);
      const m = new T.Mesh(h.geometry(), this.scenery);
      m.castShadow = m.receiveShadow = true;
      const [x, y, size] = this.plots[i];
      const k = this.q * size;
      m.position.set(x, y, 0.3);
      m.scale.set(k, k, k * 1.2);
      this.city.add(m);
      this.lots.set(i, { key, m, level: l.level });
      this.shadowy = true;
      if (!was) return;
      this.drop(was.m);
      if (l.level !== was.level) {
        this.move(l.level > 4 ? 1300 : 700, (t) => { m.scale.set(k, k, k * 1.2 * Math.max(0.02, ease(t))); });
        const dust = this.air('steam', [[x, y, 3]], { each: 20, once: true, life: 1.3, size: 6 * this.q, grow: 2.2, drift: [0, 0, 9], scatter: 26 * this.q, color: '#d8c6a4', alpha: 0.5 }, this.city);
        if (dust) this.move(2200, () => {}, { done: () => this.drop(dust) });
      }
    });
  }

  _run(dt) {
    if (!this.track) return;
    this.gone = (this.gone + dt * 24 * this.q) % this.rail;
    let d = this.gone;
    for (let i = 0; i < this.track.length - 1; i++) {
      const [a, b] = [this.track[i], this.track[i + 1]];
      const l = Math.hypot(b[0] - a[0], b[1] - a[1]);
      if (d > l) { d -= l; continue; }
      this.engine.position.set(a[0] + ((b[0] - a[0]) * d) / l, -(a[1] + ((b[1] - a[1]) * d) / l), 0.6);
      const want = Math.atan2(-(b[1] - a[1]), b[0] - a[0]);
      const off = ((want - this.engine.rotation.z + PI * 3) % (PI * 2)) - PI;
      this.engine.rotation.z += off * Math.min(1, dt ? dt * 5 : 1);
      return;
    }
  }

  tick(now) {
    super.tick?.(now);
    const dt = Math.min(0.1, (now - (this.then || now)) / 1000);
    this.then = now;
    if (this.breezy && this.engine) this._run(dt);
  }

  dispose() {
    super.dispose();
    this.scenery.dispose();
  }
}
