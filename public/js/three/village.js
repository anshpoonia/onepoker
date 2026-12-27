// Mafia's village: a cottage for everybody round a square with a fire in it, woods and hills
// behind, and light that follows the time of day. At night the windows glow, mist creeps in and
// fireflies come out; when someone dies their windows go dark and a stone goes up by the door.
// Nothing here depends on roles or moves, so there is nothing to read from it.
//
//   sync({ time, people: [{ x, y, alive }] })    x, y: % of the players' area
import { T, Stage, distanceFor, swing } from './stage.js';
import { Heap, place } from './heap.js';
import { craft } from './craft.js';
import { MOODS } from './sky.js';
import { cone, cottage, cuts, drum, gable, land, noise, panes, plant, step, wall, wild } from './land.js';

const PI = Math.PI;
const TILT = 0.92;
const TIMES = { // the light, how bright windows are, how big the fire is, and how far its light goes
  night: [{ ...MOODS.night, lit: '#7f9cf0', shade: '#232a66', from: [0.5, -0.5, 0.9], paper: ['#0c1030', '#34337a'] }, 1.9, 0.85],
  dawn: [{ ...MOODS.golden, lit: '#ffdccb', shade: '#8a6fb8' }, 0.9, 0.5],
  day: [{ ...MOODS.noon }, 0, 0],
  dusk: [{ ...MOODS.dusk, lit: '#ffc7a6', shade: '#6a55a4' }, 1.5, 0.7],
  blood: [{ ...MOODS.dusk, lit: '#ff8f7a', shade: '#6b1f4a', paper: ['#5a1238', '#e2574f'] }, 1.2, 0.8],
};
const WALLS = ['plaster:#ecdfc6', 'plaster:#dfc9a6', 'stone:#b5a892', 'plaster:#e6d9c8', 'plank:#a57c56'];
const ROOFS = ['thatch:#a98a54', 'slate:#8f5242', 'slate:#6d6a68', 'thatch:#94784a', 'slate:#4f6b62'];

/** One house: lit and lived in, or shut up for good. */
function home(h, i, alive) {
  const s = 4.3;
  const g = cottage(s, alive ? WALLS[i % 5] : 'plaster:#8b867e', alive ? ROOFS[(i * 3) % 5] : 'slate:#5a5654');
  if (!alive) { const c = new T.Color('#1a1716'); g.kind.forEach((k, j) => { if (k === 7) { g.kind[j] = 17; g.col[j * 3] = c.r; g.col[j * 3 + 1] = c.g; g.col[j * 3 + 2] = c.b; } }); } // nobody's home
  h.put(g, new T.Matrix4());
  h.box(0, 0, 0.6, 52, 41, 1.2, 'earth:#8b7a5c');
  for (let k = 0; k < 7; k++) { if (k === 3) continue; h.box(-25 + k * 8.4, -23, 3.6, 1.4, 1.2, 7.2, 'plank:#7a5b3f'); } // a fence, with a gap for the path
  h.box(-13, -23, 5, 25, 0.8, 1, 'plank:#7a5b3f').box(15, -23, 5, 21, 0.8, 1, 'plank:#7a5b3f');
  if (alive) {
    for (const [x, z, r] of [[-20, 3, 4], [-14.5, 2.5, 3], [18, 3, 3.8]]) h.ball(x, -18.6, z, r, 'leaf:#5f7f45', [1.1, 0.9, 0.9], [x, z, 0], 1);
    for (let k = 0; k < 6; k++) h.ball([-21, -18, -14, 16, 19, 21][k], -21.4, 5 + (k % 2), 0.9, ['plain:#e2664f', 'plain:#f2c14e', 'plain:#e8e0ee'][k % 3], undefined, undefined, 1);
    h.rod([9, -17.6, 0], [9, -17.6, 14], 0.6, 0.5, 'metal:#3a3638', 8).box(9, -17.6, 15.4, 2.6, 2.6, 3.2, 'glow:#ffce86').rod([9, -17.6, 17], [9, -17.6, 19.4], 2.4, 0.2, 'metal:#3a3638', 8);
  } else {
    h.box(16, -19, 5.4, 8, 2.4, 9, 'stone:#9a958c').rod([16, -20.2, 9.6], [16, -17.8, 9.6], 4, 4, 'stone:#9a958c', 18).box(16, -20.4, 7, 0.9, 0.3, 5, 'stone:#6d6861').box(16, -20.4, 7.8, 3.4, 0.3, 0.9, 'stone:#6d6861').ball(16, -24, 0.6, 4.6, 'earth:#6b5a45', [0.9, 1.3, 0.35], undefined, 2);
    h.rod([12.4, -21, 0], [12.4, -21, 2.4], 0.9, 0.8, 'plaster:#efe6d2', 10).ball(12.4, -21, 3.3, 0.7, 'fire:#ffb14a', [0.8, 0.8, 1.5]);
    h.box(-1.3, -16.7, 7.6, 11, 0.5, 1.8, 'plank:#5a4634', [0, 0.5, 0]).box(-1.3, -16.9, 7.6, 11, 0.5, 1.8, 'plank:#5a4634', [0, -0.5, 0]); // boards over the door
  }
}

const LAND = ['#78a94f', '#dcb878', '#a297b4']; // grass, trodden earth, bare rock
const BARE = LAND.map((c) => new T.Color(c));

export class View extends Stage {
  constructor(host, opts) {
    super(host, { bleed: true, breeze: true, tilt: TILT, mood: TIMES.dusk[0], ...opts });
    this.homes = [];
    this.earth = craft({ outline: false, bands: LAND });
    this.scenery = craft({ nib: 0.8 });
    this.scenery.color.setScalar(1.15);
    this.fire = new T.PointLight('#ff9a52', 0, 1, 0);
    this.scene.add(this.fire);
    this.time = null;
  }

  sync(data) {
    if (!data || !this.host.clientWidth) return;
    this.setLens(TILT, distanceFor(this.host.clientWidth, this.host.clientHeight));
    this.resize();
    const square = this.host.querySelector('.mf-square');
    const area = this.host.querySelector('.mf-toks').getBoundingClientRect();
    const key = [this.W, this.H, square.offsetWidth, square.offsetHeight, data.people.map((p) => `${p.x},${p.y}`).join()].join('|');
    if (key !== this.plan) {
      this.plan = key;
      const spots = data.people.map((p) => this.under(area.left + (p.x / 100) * area.width, area.top + (p.y / 100) * area.height + 34));
      const box = square.getBoundingClientRect();
      this._build(this.under(box.left + box.width / 2, box.top + box.height / 2), spots, square.offsetWidth < 500);
    }
    data.people.forEach((p, i) => this._home(i, p.alive));
    this._hour(data.time);
    this.draw();
  }

  _build(mid, spots, slim) {
    if (this.town) this.drop(this.town);
    this.town = new T.Group();
    this.town.position.set(mid.x, mid.y, 0);
    this.scene.add(this.town);
    this.homes = [];
    const many = spots.length;
    const size = (slim ? 0.86 : 1.62) * (many > 12 ? 0.62 : many > 8 ? 0.78 : 1);
    this.spots = spots.map((s) => { // behind the player, a step to the inside of the ring, and turned to the fire
      const [x, y] = [s.x - mid.x, s.y - mid.y];
      const side = Math.abs(x) < 40 ? 0 : -Math.sign(x);
      return { x: x + side * (slim ? 10 : 66 * Math.min(1, size)), y: y + (side || slim ? 30 : 62) * size, k: size, turn: Math.max(-0.42, Math.min(0.42, (-x / 900) * 1.1)) };
    });
    const far = Math.max(230, ...spots.map((s) => Math.hypot(s.x - mid.x, (s.y - mid.y) * 0.9))) + 34 * size;
    const clear = (x, y) => { let m = Math.hypot(x, y * 0.92) - far; for (const s of this.spots) m = Math.min(m, Math.max(0, Math.hypot(x - s.x, y - s.y) - 46 * size)); return m; };
    // map y runs down the page; here everything is in world coordinates, so flip it on the way in
    const height = (x, y_) => {
      const y = -y_;
      const out = clear(x, y);
      const up = step(20, 900, out);
      return noise(x / 34, y / 34) * 2.4 * step(0, 30, out) + up * (30 + (y > 0 ? 560 : 90) * wild(x * 0.6 + 70, y * 0.6)) + step(10, 90, out) * 9 * noise(x / 46, y / 46);
    };
    const lanes = this.spots.map((s) => [s.x, s.y - 24 * size]);
    const lane = (x, y) => { let m = 1e9; for (const [a, b] of lanes) { const t = Math.max(0, Math.min(1, (x * a + y * b) / (a * a + b * b))); m = Math.min(m, Math.hypot(x - a * t, y - b * t)); } return m; };
    const ring = Math.min(150, far * 0.42) * (slim ? 0.72 : 1);
    this.town.add(land(cuts(-2300, 2300, -far - 60, far + 60, 11, 60), cuts(-2700, 900, -far - 80, far + 60, 11, 60), height, (x, y_, z, c) => {
      const y = -y_;
      const path = Math.min(lane(x, y), Math.abs(Math.hypot(x, y) - ring * 1.02) + 4);
      c.copy(BARE[0]).lerp(BARE[1], Math.hypot(x, y) < ring ? 1 : 1 - step(1, 19 + noise(x / 40 + 6, y / 40) * 5, path));
      if (z > 200) c.lerp(BARE[2], step(200, 260, z));
      return 'wild';
    }, this.earth));
    const h = new Heap();
    // the square: flagstones round a fire, logs to sit on, a well, lamps
    for (let r = ring * 0.24; r < ring; r += 13) { const n = Math.floor((r * 6.28) / 17); for (let i = 0; i < n; i++) { const a = ((i + (r % 2)) / n) * 2 * PI; if (noise(i * 3.1, r) < 0.16) continue; h.box(Math.cos(a) * r, Math.sin(a) * r, 0.7, 11.6, 15, 1.7, ['stone:#a59a86', 'stone:#958a77', 'stone:#b3a893'][(i * 7 + (r | 0)) % 3], [0, 0, a]); } }
    for (let i = 0; i < 9; i++) { const a = (i / 9) * 2 * PI; h.ball(Math.cos(a) * 15, Math.sin(a) * 15, 2, 4.4, 'rock:#847b72', [1, 1, 0.8], [a, i, 0], 1); }
    for (let i = 0; i < 6; i++) { const a = (i / 6) * 2 * PI; h.rod([Math.cos(a) * 11, Math.sin(a) * 11, 1], [Math.cos(a) * 1.5, Math.sin(a) * 1.5, 15], 1.7, 1.3, 'bark:#54392a', 7); }
    for (const a of [0.5, 1.9, 3.5, 5]) { const [x, y] = [Math.cos(a) * ring * 0.52, Math.sin(a) * ring * 0.52]; h.rod([x - Math.sin(a) * 15, y + Math.cos(a) * 15, 4], [x + Math.sin(a) * 15, y - Math.cos(a) * 15, 4], 4, 3.8, 'bark:#6a4a34', 12); }
    const [wx, wy] = [ring * 0.72, ring * 0.62];
    drum(h, wx, wy, 0, 9, 9, 9, 'stone:#a1968a', 18); drum(h, wx, wy, 9, 9.4, 7.2, 7.2, 'water:#2f5a66', 18); h.both((t) => h.rod([wx + t * 8.4, wy, 0], [wx + t * 8.4, wy, 25], 1, 0.9, 'plank:#6b4a33', 7)); gable(h, wx, wy, 24, 23, 15, 8, 'slate:#7a4c3e'); h.rod([wx - 8, wy, 19], [wx + 8, wy, 19], 1, 1, 'plank:#8a6648', 8);
    for (const a of [0.9, 2.3, 3.95, 5.5]) { const [x, y] = [Math.cos(a) * ring * 1.03, Math.sin(a) * ring * 1.03]; h.rod([x, y, 0], [x, y, 25], 1, 0.8, 'metal:#3a3638', 8).box(x, y, 27.4, 4.4, 4.4, 5.6, 'glow:#ffce86').rod([x, y, 30], [x, y, 34.4], 4.2, 0.3, 'metal:#3a3638', 8); }
    // the church, up the hill behind
    const [kx, ky] = [-far * 0.42, far + 74 * size];
    const kz = height(kx, -ky) - 1;
    const k = new Heap();
    wall(k, 0, 0, 22, 22, 62, 'stone:#aaa08f'); k.box(0, 0, 62.6, 25, 25, 2, 'stone:#beb4a2'); cone(k, 0, 0, 63, 15.5, 42, 'slate:#5f5a5e', 4); k.box(0, -11.3, 50, 7, 0.8, 12, 'glow:#ffce86'); k.rod([0, -11.4, 36], [0, -12, 36], 4.6, 4.6, 'plain:#efe6d2', 20);
    wall(k, 34, 0, 48, 27, 26, 'stone:#aaa08f'); gable(k, 34, 0, 26, 50, 27, 20, 'slate:#5f5a5e', 'stone:#aaa08f'); panes(k, 14, 56, 4, -13.6, [13], 'glow:#ffce86', 4.6, 12);
    h.put(k, place(kx, ky, kz, [0, 0, 0.12], [size, size, size]));
    for (let i = 0; i < 9; i++) { const [x, y] = [kx + 20 + (i % 5) * 13 - 30, ky - 34 - Math.floor(i / 5) * 13]; h.box(x, y, height(x, -y) + 3, 5, 1.6, 7, 'stone:#8f897f', [0, 0.05 * ((i % 3) - 1), 0.1 * (i % 3)]); }
    const m = new T.Mesh(h.geometry(), this.scenery);
    m.castShadow = m.receiveShadow = true;
    this.town.add(m);
    const f = new Heap(); // the fire itself
    for (const [x, y, r, u] of [[0, 0, 7.4, 22], [4, 2, 5, 15], [-4, 1, 5.2, 16], [1, -4, 4.6, 13]]) f.rod([x, y, 2], [x * 0.3, y * 0.3, u], r, 0.4, 'fire:#ff8a30', 9);
    this.flames = new T.Mesh(f.geometry(), craft({ glow: 3 }));
    this.town.add(this.flames);
    // the woods
    let seed = 41;
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    const grow = { fir: [], oak: [], farfir: [], faroak: [], bush: [], rock: [] };
    const lots = 0.6;
    for (let i = 0; i < 4200 * lots; i++) {
      const [x, y] = [(rnd() - 0.5) * 3600, -far - 260 + rnd() * (far + 2100)];
      const out = clear(x, y);
      if (out < 20 || (Math.abs(x - kx - 20) < 90 && Math.abs(y - ky) < 66) || noise(x / 90 + 3, y / 90) < 0.3 + (out < 90 ? 0.16 : 0)) continue;
      const near = out < 190;
      const cold = y > far * 0.4 || noise(x / 130, y / 130 + 9) > 0.5;
      grow[(near ? '' : 'far') + (cold ? 'fir' : 'oak')].push([x, -y, (1.7 + rnd() * 1.1) * (slim ? 0.8 : 1), rnd() * 6, 0.95 + rnd() * 0.35]);
    }
    for (let i = 0; i < 260; i++) { const a = rnd() * 6.28; const r = ring * 1.15 + rnd() * (far - ring); const [x, y] = [Math.cos(a) * r, Math.sin(a) * r]; if (lane(x, y) < 15 || this.spots.some((s) => Math.hypot(s.x - x, s.y - y) < 48 * size)) continue; if (noise(x / 60 + 40, y / 60) < 0.42) continue; const tall = r > ring * 1.7 && i % 3 === 0; grow[tall ? (i % 2 ? 'oak' : 'fir') : i % 5 ? 'bush' : 'rock'].push([x, -y, tall ? 1.3 + rnd() * 0.7 : 0.9 + rnd(), a]); }
    for (const [kind, list] of Object.entries(grow)) plant(this.town, this.scenery, kind, list, height);
    this.far = this.distance;
    this.reach = far;
    this.life = { fire: this.air('ember', { box: [-9, -9, 8, 9, 9, 20], n: 34 }, { life: 3, size: 3, drift: [4, 2, 22], scatter: 12, color: '#ffc04a', alpha: 1 }, this.town), smoke: this.air('smoke', [[0, 0, 22]], { each: 6, life: 5, size: 8, grow: 2.2, drift: [7, 3, 15], scatter: 7, color: '#e8dfe0' }, this.town),
      fly: this.air('firefly', { box: [-far * 1.25, -far, 6, far * 1.25, far * 1.2, 46], n: 90 }, { size: 4.5, scatter: 26, color: '#e9ff9a', alpha: 1 }, this.town) };
    this.chimneys = null;
    if (this.time) { const t = this.time; this.time = null; this._hour(t, true); }
  }

  _home(i, alive) {
    const was = this.homes[i];
    if (was?.alive === alive) return;
    const s = this.spots[i];
    if (!s) return;
    const h = new Heap();
    home(h, i, alive);
    const m = new T.Mesh(h.geometry(), this.scenery);
    m.castShadow = m.receiveShadow = true;
    m.position.set(s.x, s.y, 0);
    m.rotation.z = s.turn;
    m.scale.setScalar(s.k);
    this.town.add(m);
    if (was) this.drop(was.m);
    this.homes[i] = { alive, m };
    this.shadowy = true;
    if (this.smoke) this.drop(this.smoke);
    const lit = this.homes.map((q, j) => q?.alive && [this.spots[j].x + 13.3 * this.spots[j].k, this.spots[j].y + 3.4 * this.spots[j].k, 52 * this.spots[j].k]).filter(Boolean);
    this.smoke = lit.length ? this.air('smoke', lit, { each: 4, life: 7, size: 4, grow: 2.6, drift: [4, 2, 8], scatter: 5, color: '#f1ebe6' }, this.town) : null;
  }

  _hour(time, now = false) {
    if (time === this.time) return;
    const first = !this.time || now;
    this.time = time;
    const [mood, glow, fire] = TIMES[time] || TIMES.dusk;
    const ms = first ? 0 : 1800;
    if (mood !== this.mood) this.setMood(mood, ms);
    const from = { glow: this.scenery.knobs.uGlow.value, fire: this.fire.intensity };
    const set = (k) => {
      this.scenery.knobs.uGlow.value = from.glow + (glow - from.glow) * k;
      this.fire.intensity = from.fire + (fire - from.fire) * k;
    };
    if (this.life?.fly) this.life.fly.visible = time === 'night' || time === 'dusk';
    this.flames.visible = fire > 0;
    for (const a of [this.life?.fire, this.life?.smoke]) if (a) a.visible = fire > 0;
    if (ms) this.move(ms, (t) => set(swing(t))); else set(1);
  }

  tick(now) {
    if (!this.town || !this.flames.visible) return;
    const f = 1 + 0.13 * Math.sin(now * 0.011) + 0.09 * Math.sin(now * 0.027 + 2);
    this.flames.scale.set(1.25, 1.25, 1.25 * f);
    this.fire.position.set(this.town.position.x, this.town.position.y, 62);
    this.fire.distance = this.reach * (0.98 + 0.03 * f);
    
  }

  dispose() {
    super.dispose();
    this.earth.dispose();
    this.scenery.dispose();
  }
}
