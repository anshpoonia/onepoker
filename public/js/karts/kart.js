// One kart: how it drives, and how its position travels over the network.
import { angle, clamp, SIZE } from './world.js';

export const CARS = {
  roadster: { name: 'Roadster', note: 'Does everything well', top: 30, accel: 17, turn: 1, mass: 1, charge: 1 },
  saloon: { name: 'Saloon', note: 'Fast and heavy, slow to get going', top: 31.1, accel: 13.5, turn: 0.94, mass: 1.45, charge: 0.95 },
  buggy: { name: 'Buggy', note: 'Quick off the mark, easily shoved', top: 29.2, accel: 23, turn: 1.08, mass: 0.7, charge: 1 },
  hotrod: { name: 'Hot rod', note: 'Lives for drifting', top: 29.6, accel: 16, turn: 1.02, mass: 1, charge: 1.35 },
};
export const CAR_IDS = Object.keys(CARS);
// Ten enamel colours, numbered from 1.
export const PAINT = [null, ['Burgundy', '#8f2c3e'], ['Brass', '#cda256'], ['Moss', '#71834e'], ['Ink', '#3d5a80'], ['Ivory', '#e8dcc6'],
  ['Terracotta', '#c76a45'], ['Teal', '#3f8784'], ['Plum', '#74497a'], ['Charcoal', '#3a373d'], ['Rose', '#d79a9c']];
export const paintOf = (n) => (PAINT[n] || PAINT[1])[1];

const GRAVITY = 40;
const BOOST = 1.42; // how much faster a boost makes you
export const TOP_SPEED = Math.max(...Object.values(CARS).map((c) => c.top)) * BOOST * 1.04; // nothing ever goes faster than this
export const TIERS = [0.75, 1.55, 2.5]; // seconds of drifting for a small, medium and large boost
const TIER_BOOST = [0.55, 1.05, 1.7];
export const HURT = 1.25; // seconds a hit spins you round for
const IDLE = { steer: 0, gas: false, brake: false, drift: false };

export class Kart {
  constructor(k, info = {}) {
    this.k = k;
    this.car = CARS[info.car] ? info.car : 'roadster';
    this.pace = 1; // robots: how close to flat out they drive
    this.q = { i: 0, s: 0, d: 0, y: 0, w: 8, tx: 0, tz: 1, k: 0, rough: false };
    this.put({ x: 0, y: 0, z: 0, h: 0, s: 0 });
  }

  /** Stand still at a spot. */
  put(p) {
    Object.assign(this, {
      x: p.x, y: p.y, z: p.z, h: p.h, vx: 0, vy: 0, vz: 0, yaw: 0, steer: 0, air: false,
      slide: 0, charge: 0, held: false, boost: 0, slow: 0, hurt: 0, draft: 0, still: 0, away: 0,
    });
    this.q.s = p.s || 0;
    this.q.i = Math.floor(this.q.s);
    this.old = { x: p.x, y: p.y, z: p.z, h: p.h };
  }

  get speed() { return Math.hypot(this.vx, this.vz); }
  get tier() { return this.slide ? TIERS.filter((t) => this.charge >= t).length : 0; }
  get forward() { return this.vx * Math.sin(this.h) + this.vz * Math.cos(this.h); }

  push(seconds) { this.boost = Math.max(this.boost, seconds); }

  /** Spin out. */
  knock() {
    this.hurt = HURT;
    this.slide = this.charge = this.boost = 0;
    this.vx *= 0.35;
    this.vz *= 0.35;
    if (!this.air) { this.vy = 7; this.air = true; }
  }

  step(dt, input, world, t, cue) {
    const c = CARS[this.car];
    this.old.x = this.x; this.old.y = this.y; this.old.z = this.z; this.old.h = this.h;
    this.boost = Math.max(0, this.boost - dt);
    this.slow = Math.max(0, this.slow - dt);
    this.hurt = Math.max(0, this.hurt - dt);
    const inp = this.hurt > 0 ? IDLE : input;
    const want = clamp(inp.steer || 0, -1, 1);
    this.steer += clamp(want - this.steer, -8 * dt, 8 * dt);

    const sin = Math.sin(this.h);
    const cos = Math.cos(this.h);
    let f = this.vx * sin + this.vz * cos; // forwards
    let r = this.vz * sin - this.vx * cos; // to the right
    const rough = this.q.rough && !this.air;
    let top = c.top * this.pace;
    if (this.boost > 0) top = c.top * BOOST;
    else if (rough) top *= 0.6;
    if (this.slow > 0) top *= 0.66;

    // speed
    if (this.hurt > 0) f -= f * 2.4 * dt;
    else if (inp.brake) f = f > 0.5 ? f - 42 * dt : Math.max(f - 16 * dt, -9);
    else if (this.boost > 0) { if (f < top) f += Math.min(top - f, 70 * dt); }
    else if (inp.gas && !this.air) { if (f < top) f = Math.min(top, f + c.accel * (1.08 - (Math.max(0, f) / top) ** 2) * dt); }
    else if (!this.air) f -= f * 0.8 * dt;
    if (f > top) f += (top - f) * Math.min(1, (rough ? 4 : 1.9) * dt);

    // drifting: hold the button in a corner, let go for a boost
    const press = inp.drift && !this.held;
    this.held = !!inp.drift;
    if (press && !this.slide && !this.air && Math.abs(want) > 0.25 && f > 13) {
      this.slide = Math.sign(want);
      this.charge = 0;
      this.vy = 4.4;
      this.air = true;
      cue?.('hop', this);
    }
    if (this.slide) {
      const before = this.tier;
      if (!this.air) this.charge += dt * c.charge * (0.75 + 0.5 * Math.max(0, want * this.slide));
      if (this.tier > before) cue?.('tier', this, this.tier);
      if (!inp.drift) {
        if (this.tier) { this.push(TIER_BOOST[this.tier - 1]); cue?.('boost', this, this.tier); }
        this.slide = this.charge = 0;
      } else if (f < 9) this.slide = this.charge = 0;
    }

    // steering
    const bite = clamp(f / 9, -1, 1) * (1 - 0.24 * clamp(f / c.top, 0, 1.2));
    let yaw = this.slide ? this.slide * (0.98 + 0.78 * this.steer * this.slide) * c.turn : this.steer * 1.95 * c.turn * bite;
    if (this.air) yaw *= this.slide ? 0.9 : 0.5;
    this.yaw = yaw;
    this.h = angle(this.h - yaw * dt);

    // grip: sideways speed bleeds away, most of it back into forwards
    const keep = Math.exp(-(this.air ? 0.4 : this.slide ? 3.4 : this.hurt > 0 ? 2 : 11) * dt);
    const lost = Math.abs(r) * (1 - keep);
    r *= keep;
    if (f > 0 && f < top && this.hurt <= 0) f = Math.min(top, f + lost * (this.slide ? 0.72 : 0.5));
    // f and r were measured along the old heading, so that is how they go back
    this.vx = f * sin - r * cos;
    this.vz = f * cos + r * sin;

    const turn = !this.air && world.carry(this.x, this.z);
    if (turn) { this.x += turn[0] * dt; this.z += turn[1] * dt; this.h = angle(this.h + turn[2] * dt); }
    this.x += this.vx * dt;
    this.z += this.vz * dt;
    this.touch(dt, world, t, cue);
  }

  /** Meet the ground, the rails and whatever is standing or rolling about. */
  touch(dt, world, t, cue) {
    const q = this.q;
    const ground = q.y;
    world.locate(q, this.x, this.z, q.s);
    const wall = world.fence(q, this, SIZE);
    if (wall) {
      const vn = this.vx * wall[0] + this.vz * wall[1];
      if (vn > 0) {
        this.vx -= wall[0] * vn * 1.35;
        this.vz -= wall[1] * vn * 1.35;
        const drag = 1 - Math.min(0.3, vn * 0.018);
        this.vx *= drag;
        this.vz *= drag;
        if (vn > 6) cue?.('bump', this, vn);
        if (vn > 11) this.slide = this.charge = 0;
      }
      // nose back towards the road, so a wall never holds on to you
      const along = Math.atan2(-wall[1], wall[0]);
      const way = Math.abs(angle(along - this.h)) < Math.PI / 2 ? along : along + Math.PI;
      if (this.hurt <= 0) this.h = angle(this.h + angle(way - this.h) * Math.min(1, 2.6 * dt));
    }
    for (const p of world.posts) this.shove(p.x, p.z, p.r, 1.5, cue);
    for (const m of world.movers) {
      if (Math.abs(q.s - m.s) > 8) continue;
      const p = world.moverAt(m, t);
      this.shove(p.x, p.z, m.r, 1.9, cue);
    }
    if (!this.air && world.pad(q) && this.hurt <= 0) {
      if (this.boost < 0.6) cue?.('pad', this);
      this.push(0.95);
    }

    // up and down
    if (this.air) {
      this.vy -= GRAVITY * dt;
      this.y += this.vy * dt;
      if (this.y <= q.y) {
        if (this.vy < -13) cue?.('land', this, -this.vy);
        this.y = q.y;
        this.vy = 0;
        this.air = false;
      }
    } else {
      const climb = (q.y - ground) / dt;
      if (climb < this.vy - GRAVITY * dt - 1.5) { this.air = true; this.y += this.vy * dt; } // the road fell away: you're flying
      else { this.vy = clamp(climb, -20, 20); this.y = q.y; }
    }
  }

  /** Bounce off a round thing. */
  shove(x, z, r, spring, cue) {
    const dx = this.x - x;
    const dz = this.z - z;
    const near = r + SIZE;
    const d2 = dx * dx + dz * dz;
    if (d2 >= near * near || d2 < 1e-9) return;
    const d = Math.sqrt(d2);
    const nx = dx / d;
    const nz = dz / d;
    this.x = x + nx * near;
    this.z = z + nz * near;
    const vn = this.vx * nx + this.vz * nz;
    if (vn < 0) {
      this.vx -= nx * vn * spring;
      this.vz -= nz * vn * spring;
      if (vn < -5) cue?.('bump', this, -vn);
    }
  }
}

// ------------------------------------------------------------ over the network
// "k:t,x,z,y,h,vx,vz,yaw,s,flags" in whole numbers. The server passes these on
// without reading them, and only checks that they look like this.
export function pack(kart, t) {
  const flags = (kart.slide ? (kart.slide > 0 ? 2 : 1) : 0) | (kart.boost > 0 ? 4 : 0) | (kart.air ? 8 : 0) | (kart.hurt > 0 ? 16 : 0) | (kart.tier << 5) | (kart.slow > 0 ? 128 : 0);
  return `${kart.k}:${[t * 1000, kart.x * 50, kart.z * 50, kart.y * 50, kart.h * 1000, kart.vx * 50, kart.vz * 50, kart.yaw * 1000, kart.q.s * 10, flags].map(Math.round).join(',')}`;
}

export function unpack(text) {
  const [k, rest] = text.split(':');
  const v = (rest || '').split(',').map(Number);
  if (v.length !== 10 || !v.every(Number.isFinite) || !/^\d+$/.test(k)) return null;
  const f = v[9];
  return {
    k: Number(k), t: v[0] / 1000, x: v[1] / 50, z: v[2] / 50, y: v[3] / 50, h: v[4] / 1000, vx: v[5] / 50, vz: v[6] / 50, yaw: v[7] / 1000, s: v[8] / 10,
    slide: f & 2 ? 1 : f & 1 ? -1 : 0, boost: !!(f & 4), air: !!(f & 8), hurt: !!(f & 16), tier: (f >> 5) & 3, slow: !!(f & 128),
  };
}

/** Somebody else's kart: carry on from the last we heard, and ease out any error. */
export function follow(kart, dt, t, world) {
  const p = kart.heard;
  kart.old.x = kart.x; kart.old.y = kart.y; kart.old.z = kart.z; kart.old.h = kart.h;
  if (!p) return;
  const late = clamp(t - p.t, 0, 0.6);
  const bend = p.air ? 0 : p.yaw;
  const mid = -bend * late * 0.5; // it was turning: carry on round the corner
  const cos = Math.cos(mid);
  const sin = Math.sin(mid);
  const vx = p.vx * cos + p.vz * sin;
  const vz = p.vz * cos - p.vx * sin;
  const live = p.hurt ? 0.6 : 1;
  const wx = p.x + vx * late * live;
  const wz = p.z + vz * late * live;
  const far = Math.hypot(wx - kart.x, wz - kart.z);
  if (far > 14 || kart.fresh) {
    kart.x = wx; kart.z = wz; kart.h = p.h - bend * late; kart.q.s = p.s; kart.y = p.y;
    kart.old.x = kart.x; kart.old.y = kart.y; kart.old.z = kart.z; kart.old.h = kart.h;
    kart.fresh = false;
  } else {
    const ease = 1 - Math.exp(-11 * dt);
    kart.x += p.vx * dt * live; kart.z += p.vz * dt * live;
    kart.x += (wx - kart.x) * ease; kart.z += (wz - kart.z) * ease;
    kart.h = angle(kart.h + angle(p.h - bend * late - kart.h) * (1 - Math.exp(-14 * dt)));
  }
  // look for the road near where the kart said it was: that is how we know which way round a crossing it went
  world.locate(kart.q, kart.x, kart.z, Math.abs(kart.q.s - p.s) > 12 ? p.s : kart.q.s);
  world.fence(kart.q, kart, SIZE);
  kart.y = p.air ? kart.y + (Math.max(p.y, kart.q.y) - kart.y) * (1 - Math.exp(-12 * dt)) : kart.y + (kart.q.y - kart.y) * (1 - Math.exp(-18 * dt));
  kart.vx = p.vx; kart.vz = p.vz; kart.yaw = p.yaw; kart.slide = p.slide; kart.air = p.air; kart.charge = [0, 0.8, 1.6, 2.6][p.tier];
  kart.boost = p.boost ? 0.2 : 0; kart.hurt = p.hurt ? Math.max(kart.hurt - dt, 0.05) : 0; kart.slow = p.slow ? 0.2 : 0;
  kart.steer += (clamp(p.yaw / 1.4, -1, 1) - kart.steer) * Math.min(1, 10 * dt);
}
