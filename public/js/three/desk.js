// Inkling's desk: whoever is drawing works on real paper, on a leather blotter, among the mess that
// comes with it. The paper itself is the page's; this is everything round it. (The pencil that
// follows the line is in pencil.js, because it has to be in front of the paper.)
import { T, Stage } from './stage.js';
import { Heap, place } from './heap.js';
import { craft } from './craft.js';

const PI = Math.PI;
const GOLD = 'gold:#cfa24e';
const STEEL = 'metal:#b9bcc0';
const WOOD = 'plank:#d8b07a';
const TONES = ['#c8483e', '#e6a23c', '#e8cf4a', '#6a9a52', '#3f8a94', '#4a6fb0', '#7a5aa0', '#2f2b2c'];
const lathe = (h, x, y, pts, c, n = 30) => h.add(new T.LatheGeometry(pts.map(([r, z]) => new T.Vector2(r, z)), n).rotateX(PI / 2), c, place(x, y, 0, [0, 0, 0]));

const THINGS = {
  mug(h) { lathe(h, 0, 0, [[0, 0], [27, 0], [29, 3], [30, 58], [28.5, 60], [27, 58], [26, 6], [0, 5]], 'lacquer:#4f7f86'); h.add(new T.CircleGeometry(27, 30), 'lacquer:#3b2115', place(0, 0, 50, [0, 0, 0])).add(new T.TorusGeometry(17, 4.6, 10, 26, PI * 1.1).rotateX(PI / 2), 'lacquer:#4f7f86', place(30, 0, 31, [0, PI / 2 + 0.2, 0])); h.rod([0, 0, 0], [0, 0, 1.6], 42, 42, 'cloth:#b0894f', 34); },
  pot(h) { // pencils and brushes in a jar
    lathe(h, 0, 0, [[0, 0], [29, 0], [31, 4], [31, 74], [28, 76], [27, 70], [27, 6], [0, 5]], 'lacquer:#d9cdb4');
    TONES.forEach((c, i) => { const a = i * 0.8; const [u, v, t] = [Math.cos(a), Math.sin(a), 128 + (i % 3) * 16]; const [a0, b0] = [[u * 9, v * 9, 6], [u * 30, v * 30 - 4, t]]; h.rod(a0, b0, 3.6, 3.6, `lacquer:${c}`, i % 2 ? 6 : 10); const top = [b0[0] + u * 3, b0[1] + v * 3, t + 15]; if (i % 3 === 0) h.rod(b0, top, 4, 4.4, STEEL, 10).ball(top[0] + u * 2, top[1] + v * 2, t + 24, 6, 'thatch:#8a6440', [0.8, 0.8, 1.7]); else h.rod(b0, top, 3.6, 0.6, WOOD, 10); });
  },
  inks(h) { [['#2f4a7a', 0], ['#8a2f36', 42], ['#2f6a4a', 84]].forEach(([c, x], i) => { h.box(x, 0, 16, 32, 32, 32, 'glass:#9fb4ba').box(x, 0, 11, 28, 28, 20, `lacquer:${c}`).box(x, -16.4, 16, 22, 0.8, 15, 'plaster:#f0e6cf').box(x, -17, 16, 12, 0.5, 6, `plain:${c}`).rod([x, 0, 32], [x, 0, 39], 10, 10, 'glass:#9fb4ba', 20); if (i !== 1) h.rod([x, 0, 38], [x, 0, 49], 12.5, 12, 'lacquer:#2a2422', 24); }); h.rod([42, 30, 3], [96, 62, 3], 12, 12, 'lacquer:#2a2422', 24); },
  tin(h) { // watercolours, well used
    h.box(0, 0, 5, 176, 74, 10, 'metal:#2f2b2c').box(0, 0, 10.4, 168, 66, 1, 'plaster:#efe8da'); TONES.concat('#d98a94', '#9a6a44', '#8fb7c8', '#efe6d2').forEach((c, i) => { const [x, y] = [-70 + (i % 6) * 28, 16 - Math.floor(i / 6) * 32]; h.box(x, y, 12, 23, 26, 4, STEEL).box(x, y, 14.4, 19, 22, 1.6, `lacquer:${c}`); }); h.box(0, 66, 30, 176, 6, 60, 'metal:#2f2b2c', [-0.5, 0, 0]); for (const [x, r, c] of [[-52, 18, '#4a6fb0'], [-8, 22, '#c8483e'], [44, 16, '#6a9a52']]) h.ball(x, 60, 34, r, `lacquer:${c}`, [1.2, 0.08, 0.8], [-0.5, 0, 0], 3);
  },
  brush(h, c) { h.rod([-88, 0, 5], [40, 0, 5], 3, 5, `lacquer:${c}`, 12).rod([40, 0, 5], [66, 0, 5], 5.4, 6, GOLD, 14).ball(84, 0, 5, 9, 'thatch:#5a3d28', [2.2, 0.75, 0.6], undefined, 3); },
  pencil(h, c) { h.rod([-86, 0, 5], [62, 0, 5], 5, 5, `lacquer:${c}`, 6).rod([62, 0, 5], [82, 0, 5], 5, 1.4, WOOD, 6).rod([82, 0, 5], [88, 0, 5], 1.4, 0.2, `plain:${c}`, 6).rod([-98, 0, 5], [-86, 0, 5], 5.2, 5.2, GOLD, 16).rod([-108, 0, 5], [-98, 0, 5], 4.8, 4.8, 'plain:#d99a92', 16); },
  rubber(h) { h.box(0, 0, 8, 56, 28, 16, 'plain:#f1ece2').box(-9, 0, 8, 38, 29, 17, 'plaster:#4a6fb0').box(-9, -14.8, 8, 38, 0.4, 5, 'plaster:#efe6d2'); for (let i = 0; i < 14; i++) h.box(38 + (i * 17) % 40, -22 + (i * 29) % 46, 1, 6, 1.6, 1.4, 'plain:#cfc6b8', [0, 0, i]); },
  sharpener(h) { h.box(0, 0, 8, 26, 17, 16, STEEL).rod([-13.4, 0, 8], [-14, 0, 8], 4.4, 4.4, 'coal:#1a1715', 14).box(0, 0, 16.6, 20, 10, 1, 'metal:#d9dce0', [0, 0.12, 0]); for (let i = 0; i < 9; i++) { const a = i * 0.7; h.add(new T.ConeGeometry(9, 5, 12, 1, true, 0, 4.6).rotateX(PI / 2), i % 2 ? WOOD : `plank:${TONES[i % 8]}`, place(28 + Math.cos(a) * 20, -8 + Math.sin(a) * 18, 3.5, [a, 0.5, a])); } },
  ball(h) { h.add(new T.IcosahedronGeometry(26, 1), 'plaster:#f2ede0', place(0, 0, 21, [0.4, 0.8, 0.2], [1.1, 0.95, 0.85])).ball(7, -8, 25, 17, 'plaster:#e6dfcf', [1, 1, 0.9], [1, 0.3, 0.7], 1); },
  ruler(h) { h.box(0, 0, 1.6, 340, 30, 3, 'plank:#d9a85a'); for (let i = 0; i < 34; i++) h.box(-165 + i * 10, 11 - (i % 5 ? 0 : 2), 3.3, 1, i % 5 ? 6 : 10, 0.4, 'plain:#3a2a1c'); h.box(0, -14.4, 3.2, 340, 1, 0.8, STEEL); },
  plant(h) { lathe(h, 0, 0, [[0, 0], [27, 0], [36, 44], [39, 45], [39, 54], [35, 54], [33, 46], [0, 46]], 'plaster:#c0714e'); h.ball(0, 0, 46, 32, 'earth:#4a3626', [1, 1, 0.16]); for (let r = 0; r < 4; r++) for (let i = 0; i < 9 - r * 2; i++) { const a = (i / (9 - r * 2)) * 2 * PI + r * 0.4; const d = 34 - r * 9; h.ball(Math.cos(a) * d, Math.sin(a) * d, 56 + r * 8, 14 - r * 1.6, ['leaf:#7fa77a', 'leaf:#8fb58a'][r % 2], [1.35, 0.7, 0.45], [0, -0.5 - r * 0.16, a], 2); } },
  tape(h) { h.add(new T.TorusGeometry(24, 9, 4, 40), 'plaster:#e6d3a4', place(0, 0, 9, [0, 0, PI / 4])).rod([0, 0, 1], [0, 0, 17], 17.5, 17.5, 'plaster:#c9b07a', 34); },
};

export class View extends Stage {
  constructor(host, opts) {
    super(host, { bleed: true, breeze: true, mood: 'study', lean: 0.42, far: 2.2, ...opts });
    this.stuff = craft({ envMapIntensity: 0.9, grain: 0.42, damp: 0.6 });
    const boards = new Heap().box(0, 0, -6, 5200, 5200, 4, 'plank:#5b3a28');
    this.wood = new T.Mesh(boards.geometry(), craft({ grain: 0.034, damp: 0, roughness: 0.6, envMapIntensity: 0.6 }));
    this.wood.receiveShadow = true;
    this.scene.add(this.wood);
    this.lampLight = new T.SpotLight('#ffe3b8', 1.7, 0, 0.62, 1, 0);
    this.scene.add(this.lampLight, this.lampLight.target);
    this.air('mote', { box: [-700, -420, 20, 700, 420, 300], n: 70 }, { size: 1.5, scatter: 30, color: '#ffdfae', power: 1.5, alpha: 0.45 });
  }

  sync() {
    this.resize();
    const el = this.host.querySelector('.ik-board');
    const b = this.measure(el);
    const key = [b.x, b.y, b.w, b.h, this.W, this.H, this.left, this.top].map((v) => Math.round(v || 0)).join();
    if (key === this.plan) { this.draw(); return; }
    this.plan = key;
    if (this.mess) this.drop(this.mess);
    this.mess = new T.Group();
    this.scene.add(this.mess);
    const h = new Heap(true);
    const k = Math.max(0.5, Math.min(1.05, this.W / 1500));
    // the blotter, and a few sheets under the one that's being drawn on
    h.box(b.x, b.y, -3, b.w + 74 * k, b.h + 66 * k, 4, 'leather:#4a2a24').box(b.x, b.y, -1.4, b.w + 62 * k, b.h + 54 * k, 1.4, 'cloth:#3f5a4c');
    for (const [u, v] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) h.box(b.x + u * (b.w / 2 + 22 * k), b.y + v * (b.h / 2 + 18 * k), 0, 34 * k, 34 * k, 2.4, GOLD);
    for (const [i, t] of [[0, 0.012], [1, -0.009], [2, 0.004]]) h.box(b.x + (i - 1) * 4, b.y - i * 3, i * 0.9 - 0.3, b.w + 6, b.h + 6, 0.8, ['plaster:#ddd3bd', 'plaster:#e9e1cf', 'plaster:#f3eddf'][i], [0, 0, t]);
    // the rest goes wherever there's desk to be seen: just outside the paper, and out to the edges
    const [l, r] = [b.x - b.w / 2 - 40 * k, b.x + b.w / 2 + 40 * k];
    const [t, low] = [b.y + b.h / 2 + 34 * k, b.y - b.h / 2 - 34 * k];
    const edge = this.under(this.W, 0);
    const far = this.under(0, this.H);
    const put = (name, x, y, turn = 0, size = 1, ...more) => { const g = new Heap(true); THINGS[name](g, ...more); h.put(g, place(x, y, -4, [0, 0, turn], [size * k, size * k, size * k])); };
    const right = edge.x - r;
    if (right > 90) {
      const x = r + Math.min(right * 0.5, 150 * k);
      put('pot', x + 10, t - 60 * k); put('mug', x + 24 * k, b.y + b.h * 0.12); put('tin', x + 40 * k, b.y - b.h * 0.2, -0.24, 0.9); put('brush', x + 10, b.y - b.h * 0.36, 0.5, 1, '#8a2f36'); put('rubber', x, low + 40 * k, 0.3);
      if (right > 330) { put('plant', x + 200 * k, t - 90 * k, 0, 1.2); put('ball', x + 210 * k, b.y - 30 * k); put('inks', x + 170 * k, low + 90 * k, 0.1); }
    }
    const left = l - far.x;
    if (left > 90) {
      const x = l - Math.min(left * 0.5, 120 * k);
      put('inks', x - 50 * k, t - 34 * k, 0.12); put('plant', x, b.y + b.h * 0.12, 0, 1); put('sharpener', x + 10, b.y - b.h * 0.12, 0.6); put('ball', x - 30 * k, b.y - b.h * 0.33, 1); put('tape', x + 30 * k, low + 26 * k);
    }
    put('ruler', b.x - b.w * 0.16, t + 26 * k, 0.03); put('pencil', b.x + b.w * 0.24, t + 24 * k, -0.12, 1, '#3f8a94'); put('brush', b.x - b.w * 0.3, low - 26 * k, 0.05, 1, '#4a6fb0'); put('pencil', b.x + b.w * 0.05, low - 22 * k, 0.1, 1, '#e6a23c'); put('rubber', b.x + b.w * 0.3, low - 24 * k, -0.3); put('ball', b.x + b.w * 0.44, t + 60 * k, 0.4, 0.9);
    const m = new T.Mesh(h.geometry(), this.stuff);
    m.castShadow = m.receiveShadow = true;
    this.mess.add(m);
    if (right > 90) { const x = r + Math.min(right * 0.5, 150 * k) + 24 * k; this.air('steam', [[x, b.y + b.h * 0.12, 50 * k]], { each: 7, life: 4.5, size: 9 * k, grow: 2.4, drift: [2, 3, 17], scatter: 6, color: '#f4ece0', alpha: 0.3 }, this.mess); }
    this.lampLight.position.set(b.x - b.w * 0.5, b.y + b.h * 0.9, 900);
    this.lampLight.target.position.set(b.x, b.y, 0);
    this.lampLight.target.updateMatrixWorld();
    this.shadowy = true;
    this.draw();
  }

  dispose() {
    super.dispose();
    this.stuff.dispose();
  }
}
