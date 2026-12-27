// Marshal's world: a relief of the whole globe set in a moving sea, with beaches, ranges under
// snow, forests, towns and a few ships about their business. The land takes the colour of whoever
// holds it. Little turned pieces stand for the armies, and dice really tumble. The coast lies
// exactly at floor level (z = 0), so the outlines and counters on the page always line up with it.
import { T, Stage, css, ease, drop, paint, tint } from './stage.js';
import { Kit, faceUp } from './kit.js';
import { Heap, place } from './heap.js';
import { craft, dress } from './craft.js';
import { cottage, cuts, land, noise, plant, step, wild } from './land.js';
import { IDS, LAKES, SIZE, at, pale, rings } from '../marshal/board.js';
import { seeded } from '../colossus/map.js';

const [W, H] = SIZE;
const FACES = [3, 4, 2, 5, 1, 6]; // which value is on which side of the cube, as in the shared dice
const spin = new T.Quaternion();

// ------------------------------------------------------------------ the chart, drawn once in small to know what's where
let chart = null;
function survey() {
  if (chart) return chart;
  const c = document.createElement('canvas');
  [c.width, c.height] = [W, H];
  const x = c.getContext('2d', { willReadFrequently: true });
  const trace = (pts) => { x.beginPath(); x.moveTo(pts[0], pts[1]); for (let i = 2; i < pts.length; i += 2) x.lineTo(pts[i], pts[i + 1]); x.closePath(); x.fill(); };
  const names = new Map();
  IDS.forEach((r, i) => { const [a, b] = [i * 5 + 20, (i * 47) % 251]; names.set(a * 256 + b, i + 1); x.fillStyle = `rgb(${a} 0 ${b})`; rings(r).forEach(trace); });
  x.fillStyle = '#000';
  LAKES.forEach(trace);
  const px = x.getImageData(0, 0, W, H).data;
  const who = new Uint8Array(W * H);
  let mask = new Float32Array(W * H);
  for (let i = 0; i < W * H; i++) { who[i] = names.get(px[i * 4] * 256 + px[i * 4 + 2]) || 0; mask[i] = px[i * 4] > 16 ? 1 : 0; }
  for (let i = 1; i < W * H - 1; i++) if (!who[i] && mask[i]) who[i] = who[i - 1] || who[i + 1] || who[i - W] || who[i + W] || 0; // a mixed colour on a border
  const blur = (src, r) => { // a box, both ways, twice
    let a = src;
    for (let pass = 0; pass < 2; pass++) for (const [n, m, sn, sm] of [[W, H, 1, W], [H, W, W, 1]]) {
      const out = new Float32Array(a.length);
      for (let j = 0; j < m; j++) { let sum = 0; for (let i = -r; i <= r; i++) sum += a[j * sm + Math.min(n - 1, Math.max(0, i)) * sn]; for (let i = 0; i < n; i++) { out[j * sm + i * sn] = sum / (r * 2 + 1); sum += a[j * sm + Math.min(n - 1, i + r + 1) * sn] - a[j * sm + Math.max(0, i - r) * sn]; } }
      a = out;
    }
    return a;
  };
  const get = (m) => (x_, y) => (x_ < 0 || y < 0 || x_ > W - 1 || y > H - 1 ? 0 : m[Math.round(y) * W + Math.round(x_)]);
  chart = { who: get(who), coast: get(blur(mask, 5)), shelf: get(blur(mask, 34)) };
  return chart;
}
const SPOTS = IDS.map(at);
const clear = (x, y) => { let m = 1e9; for (const [a, b] of SPOTS) m = Math.min(m, Math.hypot(a - x, (b - y) * 1.15)); return m; }; // how far from where an army stands
const ridge = (x, y) => { const n = wild(x * 0.95 + 11, y * 0.95 + 5); const r = 1 - Math.abs(noise(x / 52 + 3, y / 52) * 2 - 1); return step(0.52, 0.72, n) * (0.22 + 0.78 * r * r); };
const SEA = -1.6;
const MEADOW = new T.Color('#cbbd92');
function height(x, y) {
  const { coast } = survey();
  const c = coast(x, y);
  if (c < 0.02) return -14;
  const up = step(0.42, 0.72, c);
  return -9 * (1 - up) + up * (1.2 + noise(x / 34, y / 34) * 3 + 44 * ridge(x, y) * step(28, 66, clear(x, y)) * step(0.8, 1, c));
}

/** Glue simple geometries together (positions and normals are all we need). */
function weld(parts) {
  const pos = [];
  const nor = [];
  for (const p of parts) {
    const g = p.index ? p.toNonIndexed() : p;
    pos.push(...g.attributes.position.array);
    nor.push(...g.attributes.normal.array);
    g.dispose();
    p.dispose();
  }
  const out = new T.BufferGeometry();
  out.setAttribute('position', new T.Float32BufferAttribute(pos, 3));
  out.setAttribute('normal', new T.Float32BufferAttribute(nor, 3));
  return out;
}

// The pieces, about one unit wide, standing on z = 0.
const turned = (points, n = 20) => new T.LatheGeometry(points.map(([x, y]) => new T.Vector2(x, y)), n).rotateX(Math.PI / 2);
const PIECES = {
  foot: () => weld([
    turned([[0, 0], [0.46, 0], [0.46, 0.12], [0.36, 0.2], [0.2, 0.42], [0.15, 0.78], [0.25, 0.86], [0.12, 0.92], [0, 0.92]]),
    new T.SphereGeometry(0.25, 16, 12).translate(0, 0, 1.1),
  ]),
  horse: () => {
    const head = new T.Shape();
    [[-0.3, 0], [0.32, 0], [0.36, 0.5], [0.26, 0.92], [0.02, 1.16], [-0.06, 1.3], [-0.14, 1.12], [-0.34, 0.92], [-0.56, 0.72], [-0.5, 0.54], [-0.24, 0.6], [-0.12, 0.5], [-0.3, 0.26]]
      .forEach(([x, y], i) => (i ? head.lineTo(x, y) : head.moveTo(x, y)));
    head.closePath();
    return weld([
      turned([[0, 0], [0.52, 0], [0.52, 0.13], [0.42, 0.24], [0.34, 0.3], [0, 0.3]]),
      new T.ExtrudeGeometry(head, { depth: 0.24, bevelEnabled: true, bevelSize: 0.06, bevelThickness: 0.07, bevelSegments: 2 }).translate(0, 0, -0.12).rotateX(Math.PI / 2).translate(0.04, 0, 0.26),
    ]);
  },
  cannon: () => weld([
    new T.CylinderGeometry(0.17, 0.25, 1.35, 16).rotateZ(Math.PI / 2).rotateY(0.32).translate(-0.08, 0, 0.66),
    ...[-0.36, 0.36].map((y) => new T.CylinderGeometry(0.42, 0.42, 0.13, 20).translate(0.1, y, 0.42)),
    new T.BoxGeometry(0.95, 0.2, 0.16).rotateY(-0.42).translate(0.5, 0, 0.24),
  ]),
};
const made = (kind) => dress(PIECES[kind](), '#ffffff', 'lacquer');
const SIZES = { foot: 0.92, horse: 1.06, cannon: 1.05 };
const MANY = 160;

/** Up to three pieces that say roughly how big an army is; the counter has the exact number. */
function pieces(n) {
  const out = [];
  for (const [kind, worth] of [['cannon', 10], ['horse', 5], ['foot', 1]]) while (n >= worth && out.length < 3) { out.push(kind); n -= worth; }
  return out;
}

export class View extends Stage {
  constructor(host, opts) {
    super(host, { bleed: true, breeze: true, mood: 'golden', ...opts });
    this.kit = new Kit();
    this.world = new T.Group();
    this.scene.add(this.world);
    this.hues = new Map();
    this.looks = {};
    this.dice = [];
    this.earth = craft({ envMapIntensity: 0.4, clouds: 0.26, damp: 0, grain: 2 });
    this.scenery = craft({ envMapIntensity: 0.5, clouds: 0.2, glow: 1.6 });
    this.wet = craft({ envMapIntensity: 1.1, clouds: 0.22, damp: 0 });
    this._globe();
    this._sea();
    this.army = {};
    this.gloss = craft({ envMapIntensity: 1.1, damp: 0.5, grain: 20 });
    for (const kind of Object.keys(PIECES)) {
      const mesh = new T.InstancedMesh(made(kind), this.gloss, MANY);
      mesh.castShadow = mesh.receiveShadow = true;
      mesh.count = 0;
      mesh.frustumCulled = false;
      mesh.setColorAt(0, new T.Color(1, 1, 1));
      this.army[kind] = mesh;
      this.scene.add(mesh);
    }
    this.hop = {}; // territory -> how high its pieces are off the board right now
    this.shown = {};
  }

  _globe() {
    const many = this.level > 2 ? 1 : this.level > 1 ? 0.7 : 0.4;
    const { who, coast } = survey();
    const fine = this.level > 1 ? 6.5 : 9;
    const rock = new T.Color('#8f867c');
    const snow = new T.Color('#f2f3f6');
    const sand = new T.Color('#dcc896');
    const own = []; // for every corner of the ground: whose land, how bright, and what shows through
    const mesh = land(cuts(-20, W + 20, 0, W, fine, 20), cuts(-20, H + 20, 0, H, fine, 20), height, (x, y, z, c) => {
      const i = who(x, y);
      const k = coast(x, y);
      const beach = i ? 1 - step(0.7, 0.93, k) : 1;
      const bare = step(17, 26, z + noise(x / 13, y / 13) * 6);
      const white = step(33, 38, z + noise(x / 16, y / 16) * 7);
      const over = white > 0.5 ? snow : bare > beach ? rock : sand;
      const much = Math.max(white, bare * 0.72, beach * 0.92);
      own.push([i, 0.84 + 0.3 * noise(x / 40 + 9, y / 40), over, much]);
      c.copy(over);
      return white > 0.5 ? 'snow' : bare > 0.5 ? 'rock' : beach > 0.6 ? 'sand' : 'grass';
    }, this.earth);
    mesh.castShadow = true;
    this.world.add(mesh);
    this.ground = mesh.geometry.attributes.color;
    this.own = own;
    this.verts = IDS.map(() => []);
    own.forEach(([i], v) => { if (i) this.verts[i - 1].push(v); });
    // woods, and a town in every territory
    const rnd = seeded('globe');
    const grow = { farfir: [], faroak: [] };
    for (let i = 0; i < 5200 * many; i++) {
      const [x, y] = [rnd() * W, rnd() * H];
      if (!who(x, y) || coast(x, y) < 0.95 || clear(x, y) < 42 || noise(x / 62 + 31, y / 62) < 0.54) continue;
      const z = height(x, y);
      if (z > 22) continue;
      const cold = y < H * 0.24 || z > 11;
      grow[cold ? 'farfir' : 'faroak'].push([x, y, 0.46 + rnd() * 0.24, rnd() * 6]);
    }
    for (const [k, list] of Object.entries(grow)) plant(this.world, this.scenery, k, list, height);
    const h = new Heap();
    for (const r of IDS) {
      const [ax, ay] = at(r);
      for (let i = 0, put = 0; i < 40 && put < 6; i++) {
        const [a, d] = [rnd() * 6.28, 30 + rnd() * 15];
        const [x, y] = [ax + Math.cos(a) * d * 1.25, ay - 10 + Math.sin(a) * d * 0.62];
        if (who(x, y) !== IDS.indexOf(r) + 1 || coast(x, y) < 0.86 || (y > ay && Math.abs(x - ax) < 36)) continue;
        put++;
        h.put(cottage(0.62 + rnd() * 0.2, ['plaster:#efe3c8', 'plaster:#e3cfae', 'stone:#c4b69b'][put % 3], ['slate:#a85f48', 'slate:#8a5a4a', 'slate:#77706c'][put % 3]), place(x, -y, height(x, y) - 0.2, [0, 0, (rnd() - 0.5) * 0.8]));
      }
    }
    const towns = new T.Mesh(h.geometry(), this.scenery);
    towns.castShadow = towns.receiveShadow = true;
    this.world.add(towns);
  }

  _sea() {
    const { shelf, who } = survey();
    const [deep, open, reef] = [new T.Color('#1f4657'), new T.Color('#2c6275'), new T.Color('#5a9aa0')];
    const sea = land(cuts(-1500, W + 1500, -30, W + 30, 14, 120), cuts(-1100, H + 900, -30, H + 30, 14, 120), () => SEA, (x, y, z, c) => {
      const s = shelf(x, y);
      c.copy(deep).lerp(open, step(0, 0.12, s)).lerp(reef, step(0.12, 0.55, s) * 0.85);
      return 'water';
    }, this.wet);
    this.world.add(sea);
    // ships, each going round and round its own bit of open water
    const h = new Heap(true);
    const hull = 'plank:#6d4630';
    h.box(0, 0, 1.6, 11, 4.2, 2.4, hull).rod([5.4, 0, 1.7], [9.4, 0, 2.7], 2, 0.3, hull, 8).box(-4.6, 0, 3.6, 3, 3.8, 2.2, 'plank:#8a5b3c').box(0, 0, 2.9, 11, 3.6, 0.3, 'plank:#b98d5c');
    for (const [x, t, w] of [[3, 13, 6], [-2, 15.5, 7.4]]) { h.rod([x, 0, 2], [x, 0, t], 0.35, 0.22, 'bark:#5d4232', 6); for (const [z, k] of [[t * 0.42 + 1, 1], [t * 0.75 + 1, 0.74]]) h.box(x + 0.6, 0, z, 0.5, w * k, t * 0.3, 'cloth:#f1e7d2', [0, 0.16, 0]); }
    h.box(-2, 0, 16, 2.6, 0.2, 1.1, 'flag:#b8433c');
    const g = h.geometry();
    g.userData.shared = true;
    this.shipShape = g;
    const rnd = seeded('fleet');
    this.ships = [];
    for (let i = 0; i < 700 && this.ships.length < 9; i++) {
      const [x, y, r] = [rnd() * W, rnd() * H, 20 + rnd() * 40];
      let open_ = true;
      for (let k = 0; k < 14 && open_; k++) { const a = (k / 14) * 6.28; const [u, v] = [x + Math.cos(a) * (r + 18), y + Math.sin(a) * (r + 18) * 0.7]; if (u < 6 || v < 6 || u > W - 6 || v > H - 6 || who(u, v) || shelf(u, v) > 0.34) open_ = false; }
      if (!open_ || shelf(x, y) > 0.34 || this.ships.some((q) => Math.hypot(q.x - x, q.y - y) < 150)) continue;
      const m = new T.Mesh(g, this.scenery);
      m.castShadow = true;
      m.scale.setScalar(1.7);
      this.world.add(m);
      this.ships.push({ m, x, y, r, a: rnd() * 6, way: rnd() < 0.5 ? 1 : -1, pace: 3.2 + rnd() * 2 });
    }
    this._sail(0);
    this.air('steam', Array.from({ length: 9 }, () => [rnd() * W, -rnd() * H, 95 + rnd() * 30]), { each: 3, life: 46, size: 74, grow: 1.5, drift: [2.6, 0.6, 0], scatter: 26, color: '#ffffff', power: 1.35, alpha: 0.15 }, this.world);
  }

  _sail(dt) {
    for (const s of this.ships) {
      s.a += (s.way * s.pace * dt) / s.r;
      s.m.position.set(s.x + Math.cos(s.a) * s.r, -(s.y + Math.sin(s.a) * s.r * 0.7), SEA + 0.1 + Math.sin(s.a * 9) * 0.25);
      s.m.rotation.z = Math.atan2(-Math.cos(s.a) * 0.7 * s.way, -Math.sin(s.a) * s.way);
      s.m.rotation.x = Math.sin(s.a * 11) * 0.05;
    }
  }

  hue(c) {
    if (!this.hues.has(c)) this.hues.set(c, new T.Color(c));
    return this.hues.get(c);
  }

  sync(d) {
    if (!d?.view || !this.w) return;
    this.setLens(d.tilt, d.distance);
    this.resize();
    if (this.post) Object.assign(this.post.look, { reach: 12 * d.view.k + 6, sharp: this.far * 0.4 });
    const { x, y, k } = d.view;
    this.view = { x, y, k };
    this.world.position.set(x - this.w / 2, this.h / 2 - y, 0); // the window may have changed size too
    this.world.scale.set(k, k, k);
    for (const r of IDS) this._paint(r, d.looks[r] || '#8d8378');
    // new arrivals drop in from a little above
    for (const [r, [n, c]] of Object.entries(d.armies)) {
      const was = this.shown[r];
      if (this.ready && was && (was[0] < n || was[1] !== c)) this._drop(r);
      this.shown[r] = [n, c];
    }
    for (const r of Object.keys(this.shown)) if (!d.armies[r]) delete this.shown[r];
    this.ready = true;
    this._stand();
    const fight = d.battle ? `${d.battle.n}|${this.w}x${this.h}` : null;
    if (fight !== this.fight) { this.fight = fight; this._battle(d.battle); }
    this.draw();
  }

  /** Give a territory its holder's colour, gradually if it had another. */
  _paint(r, color) {
    const was = this.looks[r];
    if (was === color) return;
    this.looks[r] = color;
    const to = this.hue(color);
    const from = was ? this.hue(was).clone() : to;
    const list = this.verts[IDS.indexOf(r)];
    const c = new T.Color();
    const mix = new T.Color();
    const go = (t) => {
      if (this.looks[r] !== color) return; // it changed hands again meanwhile
      mix.lerpColors(from, to, t).lerp(MEADOW, 0.24); // softer than the pieces, so they stand out on it
      for (const v of list) { const [, lit, over, much] = this.own[v]; c.copy(mix).multiplyScalar(lit).lerp(over, much); this.ground.setXYZ(v, c.r, c.g, c.b); }
      this.ground.needsUpdate = true;
    };
    if (was) this.move(620, (t) => go(ease(t))); else go(1);
  }

  _drop(r) {
    this.move(420, (t) => { this.hop[r] = 34 * (1 - drop(t)); this.stirred = true; }, { done: () => { delete this.hop[r]; this.stirred = true; } });
  }

  tick(now) {
    const dt = Math.min(0.1, (now - (this.then || now)) / 1000);
    this.then = now;
    if (this.breezy) this._sail(dt);
    if (this.stirred) { this.stirred = false; this._stand(); }
  }

  /** Put every piece where it belongs, at a size that suits the zoom. */
  _stand() {
    const { x, y, k } = this.view;
    const size = Math.min(34, Math.max(13, 10 + 18 * k));
    const m = new T.Matrix4();
    const q = new T.Quaternion();
    const used = { foot: 0, horse: 0, cannon: 0 };
    for (const [r, [n, c]] of Object.entries(this.shown)) {
      const [ax, ay] = at(r);
      const list = k < 0.36 ? pieces(n).slice(0, 1) : pieces(n);
      const wide = size * 0.82;
      list.forEach((kind, i) => {
        const mesh = this.army[kind];
        if (used[kind] >= MANY) return;
        const s = size * SIZES[kind];
        const px = x + ax * k + (i - (list.length - 1) / 2) * wide;
        const py = y + ay * k + size * 0.18 - (list.length === 3 && i === 1 ? size * 0.3 : 0);
        spin.setFromAxisAngle(new T.Vector3(0, 0, 1), kind === 'foot' ? 0 : -0.18);
        q.copy(spin);
        m.compose(new T.Vector3(px - this.w / 2, this.h / 2 - py, (this.hop[r] || 0) * (0.7 + i * 0.25) + 2.6 * k), q, new T.Vector3(s, s, s));
        mesh.setMatrixAt(used[kind], m);
        mesh.setColorAt(used[kind], this.hue(c));
        used[kind]++;
      });
    }
    for (const [kind, mesh] of Object.entries(this.army)) {
      mesh.count = used[kind];
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
  }

  // ---------------------------------------------------------------- dice
  _skin(color, lost) {
    if (!color) return this.kit.dieSkin(lost ? 'dim' : 'face');
    return this.kit.once(`war-${color}-${lost}`, () => {
      const pips = { 1: [[0, 0]], 2: [[-1, -1], [1, 1]], 3: [[-1, -1], [0, 0], [1, 1]], 4: [[-1, -1], [1, -1], [-1, 1], [1, 1]], 5: [[-1, -1], [1, -1], [0, 0], [-1, 1], [1, 1]], 6: [[-1, -1], [1, -1], [-1, 0], [1, 0], [-1, 1], [1, 1]] };
      return FACES.map((v) => new T.MeshStandardMaterial({
        color: lost ? 0x6b625c : 0xffffff, roughness: 0.4, envMapIntensity: 0.6,
        map: paint(128, 128, (x, w) => {
          x.fillStyle = color; x.fillRect(0, 0, w, w);
          x.fillStyle = css(pale(color) ? this.kit.c.ink : this.kit.c.card);
          for (const [a, b] of pips[v]) { x.beginPath(); x.arc(w / 2 + a * w * 0.23, w / 2 + b * w * 0.23, w * (v === 1 ? 0.13 : 0.09), 0, 7); x.fill(); }
        }),
      }));
    });
  }

  /** Where something `z` above the floor has to be, to be seen at (x, y) on the page. */
  above(x, y, z) {
    if (this.tilt) { const [cy, cz] = [-Math.sin(this.tilt) * this.far, Math.cos(this.tilt) * this.far]; const f = (cz - z) / cz; return { x: x * f, y: cy + (y - cy) * f, f }; }
    const f = (this.far - z) / this.far;
    return { x: x * f, y: (y + this.shift) * f - this.shift, f };
  }

  /** The dice roll on a small tray above the map, so no piece is ever in their way. */
  _battle(b) {
    for (const d of this.dice) d.removeFromParent();
    this.dice = [];
    if (!b) return;
    const slots = [...this.host.querySelectorAll('.ma-battle .die')];
    const values = b.roll.flat();
    if (slots.length !== values.length) return;
    const level = 50;
    const flat = this.host.querySelector('.ma-battle .dice');
    const tray = this.measure(flat);
    const board = this._tray(tray.w, tray.h);
    const mid = this.above(tray.x, tray.y, level);
    board.position.set(mid.x, mid.y, level);
    board.scale.set(mid.f, mid.f, 1);
    this.scene.add(board);
    this.dice.push(board);
    slots.forEach((el, i) => {
      const mine = i < b.roll[0].length;
      // by layout, not by where it's drawn: the flat dice are mid-tumble themselves
      const bx = tray.x - tray.w / 2 + el.offsetLeft - flat.offsetLeft + el.offsetWidth / 2;
      const by = tray.y + tray.h / 2 - (el.offsetTop - flat.offsetTop) - el.offsetHeight / 2;
      const die = this.kit.die('face');
      const color = mine ? b.colour : null;
      die.material = this._skin(color, false);
      const s = el.offsetWidth * 0.96;
      die.scale.setScalar(s);
      this.scene.add(die);
      this.dice.push(die);
      const rest = faceUp(values[i], (((i * 37 + b.n * 13) % 9) - 4) * 0.04);
      const axis = new T.Vector3(mine ? 0.3 : -0.4, mine ? 0.9 : -0.8, 0.3).normalize();
      const from = mine ? -1 : 1;
      const turn = new T.Quaternion();
      const lost = el.classList.contains('lost');
      this.move(620, (t) => {
        const e = ease(t);
        const z = level + s / 2 + 60 * (1 - drop(t));
        const p = this.above(bx + from * 26 * (1 - e), by - 2, z);
        die.quaternion.multiplyQuaternions(turn.setFromAxisAngle(axis, 9 * (1 - e)), rest);
        die.position.set(p.x, p.y, z);
      }, { delay: i * 45, done: () => { if (lost) die.material = this._skin(color, true); } });
    });
  }

  _tray(w, h) {
    const r = 12;
    const s = new T.Shape();
    s.moveTo(-w / 2 + r, -h / 2);
    s.lineTo(w / 2 - r, -h / 2).quadraticCurveTo(w / 2, -h / 2, w / 2, -h / 2 + r);
    s.lineTo(w / 2, h / 2 - r).quadraticCurveTo(w / 2, h / 2, w / 2 - r, h / 2);
    s.lineTo(-w / 2 + r, h / 2).quadraticCurveTo(-w / 2, h / 2, -w / 2, h / 2 - r);
    s.lineTo(-w / 2, -h / 2 + r).quadraticCurveTo(-w / 2, -h / 2, -w / 2 + r, -h / 2);
    const geo = this.kit.once(`tray-${w}-${h}`, () => new T.ExtrudeGeometry(s, { depth: 3, bevelEnabled: true, bevelSize: 1.5, bevelThickness: 1.5, bevelSegments: 2 }).translate(0, 0, -4.5));
    const mats = this.kit.once('tray', () => [new T.MeshStandardMaterial({ color: tint('--felt3'), roughness: 0.95, envMapIntensity: 0.2 }), new T.MeshStandardMaterial({ color: tint('--gold2'), roughness: 0.4, metalness: 0.6 })]);
    const m = new T.Mesh(geo, mats);
    m.castShadow = m.receiveShadow = true;
    return m;
  }

  dispose() {
    super.dispose();
    this.shipShape.dispose();
    for (const m of [this.earth, this.scenery, this.wet, this.gloss]) m.dispose();
  }
}
