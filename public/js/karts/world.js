// The shape of a track, and where things are on it. No drawing, no page: this
// also runs in the tests.
//
// Ground is x/z with y up. A heading of 0 faces +z and grows towards +x, so
// "right of forward" is (−cos h, sin h). Lap position is measured in samples
// laid evenly along the middle of the road.
import { TRACKS } from './tracks.js';

export const STEP = 2; // length of one sample, near enough (each lap has a whole number of them)
export const SHOULDER = 2.8; // rough ground between the road and the rail
export const SIZE = 1.1; // a kart, as a circle
const TAU = Math.PI * 2;

export const wrap = (v, n) => { const r = (v % n + n) % n; return r > n / 2 ? r - n : r; }; // shortest way round
export const angle = (a) => wrap(a, TAU);
export const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);

function spline(points) {
  const n = points.length;
  const P = (i) => points[(i + n) % n];
  const out = [];
  for (let i = 0; i < n; i++) {
    const p = [P(i - 1), P(i), P(i + 1), P(i + 2)];
    const t = [0];
    for (let k = 1; k < 4; k++) t[k] = t[k - 1] + Math.sqrt(Math.hypot(p[k][0] - p[k - 1][0], p[k][1] - p[k - 1][1])); // centripetal: no loops or cusps
    const mix = (a, b, ta, tb, u) => a.map((v, c) => ((tb - u) * v + (u - ta) * b[c]) / (tb - ta));
    for (let k = 0; k < 48; k++) {
      const u = t[1] + ((t[2] - t[1]) * k) / 48;
      const a = mix(p[0], p[1], t[0], t[1], u);
      const b = mix(p[1], p[2], t[1], t[2], u);
      const c = mix(p[2], p[3], t[2], t[3], u);
      out.push(mix(mix(a, b, t[0], t[2], u), mix(b, c, t[1], t[3], u), t[1], t[2], u));
    }
  }
  return out;
}

export class Circuit {
  constructor(id) {
    const def = TRACKS[id];
    this.id = id;
    this.def = def;
    this.kind = 'race';
    const fine = spline(def.points);
    const dist = [0];
    for (let i = 1; i <= fine.length; i++) {
      const a = fine[i - 1];
      const b = fine[i % fine.length];
      dist.push(dist[i - 1] + Math.hypot(b[0] - a[0], b[1] - a[1]));
    }
    this.length = dist[fine.length];
    const n = this.n = Math.round(this.length / STEP);
    this.step = this.length / n;
    for (const k of ['x', 'y', 'z', 'w', 'tx', 'tz', 'k', 'rise']) this[k] = new Float32Array(n);
    for (let i = 0, j = 0; i < n; i++) {
      const want = i * this.step;
      while (dist[j + 1] < want) j++;
      const f = (want - dist[j]) / (dist[j + 1] - dist[j] || 1);
      const a = fine[j];
      const b = fine[(j + 1) % fine.length];
      this.x[i] = a[0] + (b[0] - a[0]) * f;
      this.z[i] = a[1] + (b[1] - a[1]) * f;
      this.y[i] = Math.max(0, a[2] + (b[2] - a[2]) * f);
      this.w[i] = a[3] + (b[3] - a[3]) * f;
    }
    const smooth = Float32Array.from(this.y); // no kinks in the hills
    for (let i = 0; i < n; i++) { let s = 0; for (let k = -4; k <= 4; k++) s += this.y[(i + k + n) % n]; smooth[i] = s / 9; }
    this.y = smooth;
    for (let i = 0; i < n; i++) {
      const a = (i + n - 1) % n;
      const b = (i + 1) % n;
      const l = Math.hypot(this.x[b] - this.x[a], this.z[b] - this.z[a]);
      this.tx[i] = (this.x[b] - this.x[a]) / l;
      this.tz[i] = (this.z[b] - this.z[a]) / l;
      this.rise[i] = (this.y[b] - this.y[a]) / (2 * this.step);
    }
    for (let i = 0; i < n; i++) { // bend: positive turns right
      const a = (i + n - 2) % n;
      const b = (i + 2) % n;
      this.k[i] = -angle(Math.atan2(this.tx[b], this.tz[b]) - Math.atan2(this.tx[a], this.tz[a])) / (4 * this.step);
    }
    this.gates = def.gates;
    this.gateLen = n / def.gates;
    this.boxes = def.rows.flatMap(([at, lanes]) => lanes.map((d) => this.place(at * n, d)));
    this.rows = def.rows.map(([at]) => at * n);
    this.pads = def.pads.map(([at, d]) => ({ s: at * n, d, half: 3.2 / this.step, wide: 2.1 }));
    this.posts = def.blocks.map((b) => ({ ...this.place(b.at * n, b.d), r: b.r, kind: b.kind }));
    this.movers = def.movers.map((m) => ({ ...m, s: m.at * n, phase: m.phase || 0 }));
  }

  /** A spot on the road: s samples round the lap, d to the right. */
  place(s, d = 0) {
    const n = this.n;
    const i = ((Math.floor(s) % n) + n) % n;
    const j = (i + 1) % n;
    const f = s - Math.floor(s);
    const tx = this.tx[i] + (this.tx[j] - this.tx[i]) * f;
    const tz = this.tz[i] + (this.tz[j] - this.tz[i]) * f;
    return {
      x: this.x[i] + (this.x[j] - this.x[i]) * f - tz * d, z: this.z[i] + (this.z[j] - this.z[i]) * f + tx * d,
      y: this.y[i] + (this.y[j] - this.y[i]) * f, h: Math.atan2(tx, tz), s: ((s % n) + n) % n, d,
    };
  }

  /** The closest sample, looking everywhere. */
  find(x, z) {
    let best = 0;
    let low = Infinity;
    for (let i = 0; i < this.n; i++) {
      const d = (x - this.x[i]) ** 2 + (z - this.z[i]) ** 2;
      if (d < low) { low = d; best = i; }
    }
    return best;
  }

  /** Where (x, z) is on the road, starting the search at sample `from`. That start is what tells the two roads of a crossing apart. Fills and returns q. */
  locate(q, x, z, from) {
    const n = this.n;
    let i = ((Math.floor(from) % n) + n) % n;
    let along = 0;
    for (let tries = 0; tries < 40; tries++) {
      along = (x - this.x[i]) * this.tx[i] + (z - this.z[i]) * this.tz[i];
      if (along > this.step * 0.5) i = (i + 1) % n;
      else if (along < -this.step * 0.5) i = (i + n - 1) % n;
      else break;
    }
    const f = clamp(along / this.step, -1, 1);
    const j = f >= 0 ? (i + 1) % n : (i + n - 1) % n;
    const a = Math.abs(f);
    let tx = this.tx[i] + (this.tx[j] - this.tx[i]) * a;
    let tz = this.tz[i] + (this.tz[j] - this.tz[i]) * a;
    const l = Math.hypot(tx, tz) || 1;
    tx /= l; tz /= l;
    const px = this.x[i] + (this.x[j] - this.x[i]) * a;
    const pz = this.z[i] + (this.z[j] - this.z[i]) * a;
    q.i = i;
    q.s = (i + f + n) % n;
    q.d = (x - px) * -tz + (z - pz) * tx;
    q.y = this.y[i] + (this.y[j] - this.y[i]) * a;
    q.w = this.w[i];
    q.tx = tx; q.tz = tz;
    q.k = this.k[i];
    q.rough = Math.abs(q.d) > q.w;
    return q;
  }

  /** Keep a circle inside the rails. Returns the outward normal of the rail it's touching, or null. */
  fence(q, p, r) {
    const lim = q.w + SHOULDER - r;
    if (Math.abs(q.d) <= lim) return null;
    const side = Math.sign(q.d);
    const over = Math.abs(q.d) - lim;
    const nx = -q.tz * side;
    const nz = q.tx * side;
    p.x -= nx * over;
    p.z -= nz * over;
    q.d = side * lim;
    return [nx, nz];
  }

  moverAt(m, t) {
    return this.place(m.s, m.amp * Math.sin(TAU * (t / m.secs + m.phase)));
  }

  pad(q) {
    for (const p of this.pads) if (Math.abs(wrap(q.s - p.s, this.n)) < p.half && Math.abs(q.d - p.d) < p.wide) return p;
    return null;
  }

  /** Two abreast behind the line, staggered. */
  spawn(slot) {
    return this.place(-(5 + slot * 4.2) / this.step, slot % 2 ? 3.4 : -3.4);
  }

  carry() { return null; }
}

/** The roulette table: a round arena whose middle turns. */
export class Arena {
  constructor(id) {
    const def = TRACKS[id];
    this.id = id;
    this.def = def;
    this.kind = 'arena';
    this.radius = def.radius;
    this.length = TAU * def.radius;
    const ring = (n, at, off = 0) => Array.from({ length: n }, (_, i) => {
      const a = ((i + off) / n) * TAU;
      return { x: Math.sin(a) * at, z: Math.cos(a) * at, y: 0, h: a };
    });
    this.boxes = ring(def.boxes.n, def.boxes.at, 0.5);
    this.posts = [{ x: 0, z: 0, r: def.hub, kind: 'hub' }, ...ring(def.posts.n, def.posts.at).map((p) => ({ ...p, r: def.posts.r, kind: 'chips' }))];
    this.movers = [];
    this.pads = [];
  }

  locate(q, x, z) {
    const r = Math.hypot(x, z);
    q.i = q.s = 0;
    q.d = r;
    q.y = 0;
    q.w = this.radius;
    q.tx = 0; q.tz = 1; q.k = 0;
    q.rough = false;
    return q;
  }

  fence(q, p, r) {
    const lim = this.radius - r;
    if (q.d <= lim) return null;
    const nx = p.x / q.d;
    const nz = p.z / q.d;
    p.x = nx * lim;
    p.z = nz * lim;
    q.d = lim;
    return [nx, nz];
  }

  pad() { return null; }
  find() { return 0; }

  /** How the turning disc moves whatever stands at (x, z), per second. */
  carry(x, z) {
    return x * x + z * z < this.def.disc ** 2 ? [z * this.def.turn, -x * this.def.turn, this.def.turn] : null;
  }

  spawn(slot, n = 8) {
    const a = ((slot + 0.5) / Math.max(1, n)) * TAU;
    return { x: Math.sin(a) * (this.radius - 14), z: Math.cos(a) * (this.radius - 14), y: 0, h: a + Math.PI, s: 0, d: 0 };
  }
}

export function makeWorld(id) {
  return TRACKS[id].kind === 'race' ? new Circuit(id) : new Arena(id);
}
