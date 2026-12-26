// Robot drivers. They use the same pedals as you do: this only decides what to
// press. One player's browser drives all of them, and also takes the wheel for
// anyone whose connection has dropped.
import { angle, clamp, wrap } from './world.js';

export const SKILL = { 1: 0.86, 2: 0.93, 3: 1 };
const SLACK = { 1: 0.36, 2: 0.31, 3: 0.14 }; // how much a robot eases off once it's well clear of its rival
const PLACE = { 1: [-0.14, 0.04], 2: [-0.12, 0.05], 3: [-0.06, 0.13] }; // where round its rival each likes to be, in laps

export class Driver {
  constructor(kart, skill = 2, rng = Math.random) {
    this.kart = kart;
    this.skill = skill;
    this.rng = rng;
    this.lane = (rng() - 0.5) * 7;
    this.mood = rng() * 6;
    this.hold = 1 + rng() * 3; // seconds before it thinks about playing a card
    this.stuck = 0;
    this.back = 0;
    this.inp = { steer: 0, gas: true, brake: false, drift: false };
    this.line = 0;
    this.nerve = 0.985 + rng() * 0.03; // some are a touch quicker…
    this.taste = rng(); // …and some hang back where others want to lead
    this.ease = 0; // −1 far behind where it would like to be … 1 well ahead of it
  }

  think(dt, race) {
    this.mood += dt;
    return race.world.kind === 'race' ? this.road(dt, race) : this.table(dt, race);
  }

  /** Follow the road: inside of the bend, round trouble, through cards. */
  road(dt, race) {
    const { kart, inp } = this;
    const w = race.world;
    const q = kart.q;
    const speed = Math.max(0, kart.forward);
    const reach = 7 + speed * 0.42;
    const s = q.s + reach / w.step;

    // how the road bends just ahead, and further on
    let near = 0;
    let far = 0;
    for (let i = 0; i < 24; i++) {
      const k = w.k[Math.floor(q.s + i * 1.5) % w.n];
      if (i < 12) near += k / 12;
      far += k / 24;
    }
    const inside = clamp(near * 150, -1, 1) * 4.6;
    let lane = inside * (this.skill / 3) + this.lane * (1 - Math.min(0.8, Math.abs(near) * 25));

    // cards and boosts worth a small detour, unless the hand is full
    if (kart.hand.length < 3) {
      for (const r of w.rows) {
        const gap = wrap(r - q.s, w.n) * w.step;
        if (gap > 2 && gap < 34) {
          let best = null;
          race.boxes.forEach((b, i) => {
            if (Math.abs(wrap(w.boxes[i].s - r, w.n)) > 1 || b > race.time + gap / Math.max(8, speed)) return;
            const d = w.boxes[i].d;
            if (best === null || Math.abs(d - q.d) < Math.abs(best - q.d)) best = d;
          });
          if (best !== null) lane = best;
        }
      }
    }
    for (const p of w.pads) {
      const gap = wrap(p.s - q.s, w.n) * w.step;
      if (gap > 0 && gap < 30 && this.skill > 1 && this.ease < 0.5) lane = p.d;
    }
    // steer round traps and rolling things
    const dodge = (x, z, r, d, at) => {
      const gap = wrap(at - q.s, w.n) * w.step;
      if (gap < 1 || gap > 12 + speed * 0.75) return;
      const clear = r + 2;
      if (Math.abs(lane - d) < clear) lane = d + (lane >= d || d < -w.w[q.i] + clear + 1 ? clear : -clear);
    };
    if (this.skill > 1 || this.mood % 5 > 2) for (const tr of race.shots.values()) if (tr.kind === 'trap') dodge(tr.x, tr.z, 1.4, tr.q.d, tr.q.s);
    for (const m of w.movers) {
      const gap = wrap(m.s - q.s, w.n) * w.step;
      if (gap > 0 && gap < 60) dodge(0, 0, m.r, m.amp * Math.sin(Math.PI * 2 * ((race.time + gap / Math.max(10, speed)) / m.secs + m.phase)), m.s);
    }
    lane = clamp(lane, -w.w[q.i] + 1.6, w.w[q.i] - 1.6);
    this.line += clamp(lane - this.line, -9 * dt, 9 * dt);
    const aim = w.place(s, this.line);
    const off = angle(Math.atan2(aim.x - kart.x, aim.z - kart.z) - kart.h);

    inp.steer = clamp(-off * (kart.slide ? 2.2 : 2.8), -1, 1);
    // drift through real corners
    const sharp = Math.abs(far) * (speed || 1);
    if (kart.slide) inp.drift = Math.sign(far) === kart.slide && Math.abs(far) > 0.009 && kart.charge < 2.7 && Math.abs(off) < 0.9;
    else inp.drift = this.skill > 1 && (this.ease < 0.5 || this.skill > 2) && speed > 19 && Math.abs(near) > 0.022 && sharp > 0.5 && Math.sign(near) === Math.sign(inp.steer) && Math.abs(inp.steer) > 0.3 && !kart.air && !kart.held;
    inp.gas = Math.abs(off) < 1.2 || speed < 12;
    inp.brake = Math.abs(off) > 1 && speed > 18;

    // every robot has a rival among the people, and keeps the race close: easing off in front of them, pressing on behind
    if (kart.bot) {
      const [lo, hi] = PLACE[this.skill];
      const lead = race.leadOver(kart);
      this.ease = lead === null ? 0 : clamp((lead - lo - (hi - lo) * this.taste) / 0.08, -1, 1);
      kart.pace = SKILL[this.skill] * this.nerve * (1 - this.ease * (this.ease > 0 ? SLACK[this.skill] : 0.04)) * (1 + 0.012 * Math.sin(this.mood * 0.7));
    } else kart.pace = 0.94;
    this.unstick(dt, race);
    this.cards(dt, race);
    return inp;
  }

  /** Round the wheel: nearest thing worth having, without driving into the posts. */
  table(dt, race) {
    const { kart, inp } = this;
    const w = race.world;
    this.pick = (this.pick || 0) - dt;
    if (this.pick <= 0 || !this.goal) {
      this.pick = 0.35 + this.rng() * 0.3;
      let best = null;
      let top = -Infinity;
      const see = (x, z, worth) => {
        const d = Math.hypot(x - kart.x, z - kart.z);
        const turn = Math.abs(angle(Math.atan2(x - kart.x, z - kart.z) - kart.h));
        const v = worth * 12 - d - turn * 9;
        if (v > top) { top = v; best = { x, z }; }
      };
      for (const c of race.chips.values()) see(c.x, c.z, 1.4 + c.v * 0.8);
      if (kart.hand.length < 3) race.boxes.forEach((b, i) => { if (b <= race.time + 0.5) see(w.boxes[i].x, w.boxes[i].z, 1.6 - kart.hand.length * 0.4); });
      if (kart.hand.length) for (const o of race.karts) if (o !== kart && o.purse > 3) see(o.x, o.z, 0.6 + o.purse * 0.06);
      this.goal = best || { x: 0, z: 30 };
    }
    let tx = this.goal.x;
    let tz = this.goal.z;
    // is a post in the way? aim past its nearer side
    const dx = tx - kart.x;
    const dz = tz - kart.z;
    const dist = Math.hypot(dx, dz) || 1;
    for (const p of w.posts) {
      const ax = p.x - kart.x;
      const az = p.z - kart.z;
      const along = (ax * dx + az * dz) / dist;
      if (along < 0 || along > Math.min(dist, 24)) continue;
      const side = (ax * dz - az * dx) / dist;
      const need = p.r + 2.6;
      if (Math.abs(side) < need) {
        const s = side > 0 ? -1 : 1;
        tx = p.x + (dz / dist) * need * 1.25 * s;
        tz = p.z - (dx / dist) * need * 1.25 * s;
        break;
      }
    }
    const off = angle(Math.atan2(tx - kart.x, tz - kart.z) - kart.h);
    const speed = kart.forward;
    inp.steer = clamp(-off * 2.4, -1, 1);
    inp.drift = false;
    inp.brake = Math.abs(off) > 1.3 && speed > 13;
    inp.gas = !inp.brake && (Math.abs(off) < 0.9 || speed < 15);
    kart.pace = SKILL[this.skill] * 0.97;
    this.unstick(dt, race);
    this.cards(dt, race);
    return inp;
  }

  unstick(dt, race) {
    const { kart, inp } = this;
    if (this.back > 0) { this.back -= dt; inp.gas = false; inp.brake = true; inp.drift = false; inp.steer = -inp.steer; return; }
    if (kart.hurt <= 0 && kart.speed < 2.5) this.stuck += dt; else this.stuck = Math.max(0, this.stuck - dt * 2);
    if (this.stuck > 1.3) {
      this.tries = (this.tries || 0) + 1;
      this.stuck = 0;
      if (this.tries % 3 === 0) race.rescue(kart); else this.back = 0.8;
    }
  }

  /** Play a hand when it would do some good, or when it has been held long enough. */
  cards(dt, race) {
    const { kart } = this;
    if (!kart.hand.length || kart.hurt > 0) return;
    this.hold -= dt;
    if (this.hold > 0) return;
    this.hold = 0.4 + this.rng() * 0.5;
    const full = kart.hand.length >= 3;
    const counts = {};
    for (const s of kart.hand) counts[s] = (counts[s] || 0) + 1;
    for (const s of Object.keys(counts).sort((a, b) => counts[b] - counts[a])) {
      if (counts[s] < 2 && !full && this.rng() < 0.45) continue; // maybe a pair is coming
      if (this.good(s, counts[s], race) || (full && this.rng() < 0.25)) {
        race.play(kart, s);
        this.hold = 1.5 + this.rng() * (4 - this.skill);
        return;
      }
    }
  }

  good(suit, n, race) {
    const { kart } = this;
    const ahead = race.nearest(kart, 1);
    const behind = race.nearest(kart, -1);
    if (suit === 'D') return kart.boost <= 0 && Math.abs(kart.q.k) < 0.018 && Math.abs(this.inp.steer) < 0.4;
    if (suit === 'S') return n > 1 ? race.world.kind === 'arena' ? ahead?.gap < 60 : race.rank(kart) > 1 : !!ahead && ahead.gap < 40 && Math.abs(ahead.off) < 0.14;
    if (suit === 'C') return !!behind && behind.gap < 26;
    return race.time > kart.shield && (n < 3 || race.rank(kart) > 1);
  }
}
