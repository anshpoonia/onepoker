// A race as this browser sees it. It drives your kart (and the robots, if it's
// this browser's turn to), follows everyone else's, and trades short messages
// with the server, which referees: laps, cards, hits and chips only count once
// it says so. No drawing and no page here; the tests run whole races with it.
//
// All times are in seconds since the start signal, on the server's clock.
import { Kart, follow, pack, unpack } from './kart.js';
import { Driver } from './bots.js';
import { angle, clamp, makeWorld, SIZE, wrap } from './world.js';

const DT = 1 / 60;
const TELL = 1 / 15; // how often we say where our karts are
const REPORT = 0.1;
export const HAND = 3;
export const SHOT = { dart: { speed: 54, r: 1.7 }, homer: { speed: 47, r: 1.9 }, trap: { r: 1.5 }, wave: { r: 11, secs: 0.45 } };
const SHIELD_R = 0.5;

export class Race {
  /** hooks: now() server ms · tell(text) fast lane · report(list) · cue(name, kart, extra) */
  constructor(st, hooks) {
    const m = st.match;
    this.hooks = hooks;
    this.me = st.me;
    this.heat = m.heat;
    this.mode = m.mode;
    this.laps = m.laps;
    this.cards = m.cards;
    this.world = makeWorld(m.track);
    this.karts = m.karts.map((info) => {
      const kart = new Kart(info.k, info);
      Object.assign(kart, { pid: info.pid, bot: !info.pid, name: info.name, color: info.color, hand: [], gates: 0, shield: -99, solid: -99, ram: -99, safe: 0, purse: 0, done: null, place: 0, prog: 0, fresh: false, heard: null, auto: false });
      kart.put(this.world.spawn(m.grid.indexOf(info.k), m.karts.length));
      return kart;
    });
    this.mine = this.karts.find((k) => k.pid === this.me) || null;
    this.boxes = this.world.boxes.map(() => 0);
    this.shots = new Map();
    this.chips = new Map();
    this.waiting = new Set(); // boxes and chips we've claimed, until the server answers
    this.drivers = new Map();
    this.queue = [];
    this.input = { steer: 0, gas: false, brake: false, drift: false };
    this.time = -99;
    this.lag = 0;
    this.toldAt = this.reportedAt = -99;
    this.places = this.karts.slice();
    this.fastest = null;
    this.over = false;
    this.launch = null;
    this.update(st, true);
  }

  cue(name, kart, extra) { this.hooks.cue?.(name, kart, extra); }
  kart(k) { return this.karts[k]; }
  drives(kart) { return kart.owner === this.me; }

  // ------------------------------------------------------------ from the server
  /** A full snapshot: at the start, and after a pause, a reconnection or a change of driver. */
  update(st, first = false) {
    const m = st.match;
    this.st = st;
    this.goAt = m.go_at;
    this.phase = m.phase;
    this.paused = st.room.paused;
    this.ends = m.ends;
    this.limit = m.limit;
    this.skill = st.room.settings.skill;
    for (const info of m.karts) {
      const kart = this.karts[info.k];
      if (!kart) continue;
      const was = kart.turn === info.turn ? kart.owner : null; // someone else had it while we were cut off: start from where they left it
      kart.turn = info.turn;
      Object.assign(kart, { pid: info.pid, bot: !info.pid, name: info.name, hand: [...info.hand], shield: info.shield || -99, solid: info.solid || -99, purse: info.purse, done: info.done, place: info.place || 0, owner: info.owner });
      if (this.drives(kart)) kart.gates = Math.max(info.gates, was === this.me ? kart.gates : 0); else kart.gates = info.gates;
      if (first || was !== kart.owner) this.handover(kart, m.poses?.[info.k], first);
    }
    this.boxes = m.boxes.length ? [...m.boxes] : this.world.boxes.map(() => 0);
    const live = new Set(m.shots.map((s) => s[0]));
    for (const id of [...this.shots.keys()]) if (!live.has(id)) this.shots.delete(id);
    for (const s of m.shots) this.addShot(s);
    this.chips = new Map(m.chips.map(([id, x, z, v]) => [id, { id, x, z, v }]));
    this.waiting.clear();
  }

  /** Someone else drives this kart now (or we do): pick it up where it was last seen. */
  handover(kart, pose, quiet) {
    const p = pose && unpack(pose);
    if (this.drives(kart)) {
      kart.heard = null;
      if (p && !quiet) {
        this.world.locate(kart.q, p.x, p.z, p.s);
        Object.assign(kart, { x: p.x, z: p.z, h: p.h, vx: p.vx, vz: p.vz, y: kart.q.y, vy: 0, air: false, slide: 0, charge: 0, hurt: 0, boost: 0 });
      } else if (p) {
        kart.put({ x: p.x, y: p.y, z: p.z, h: p.h, s: p.s });
        this.world.locate(kart.q, p.x, p.z, p.s);
      }
    } else if (p) {
      kart.heard = p;
      kart.fresh = true;
    }
  }

  /** The fast lane: where everybody is. */
  hear(text) {
    for (const part of text.split('|')) {
      const p = unpack(part);
      const kart = p && this.karts[p.k];
      if (!kart || this.drives(kart)) continue;
      if (kart.heard && p.t < kart.heard.t && kart.heard.t - p.t < 5) continue; // overtaken on the way here
      if (!kart.heard) kart.fresh = true;
      kart.heard = p;
    }
  }

  /** Things the server has ruled on. */
  events(list) {
    for (const e of list) {
      const kart = this.karts[e[1]];
      switch (e[0]) {
        case 'g': if (kart) { kart.gates = this.drives(kart) ? Math.max(kart.gates, e[2]) : e[2]; if (e[3] != null) this.lap(kart, e[3], e[4]); } break;
        case 'f': if (kart) { kart.done = e[2]; kart.place = e[3]; this.cue('finish', kart, e[3]); } break;
        case 'c': if (kart) { this.boxes[e[2]] = e[3]; this.waiting.delete(`b${e[2]}`); const n = kart.hand.length; kart.hand = [...e[4]]; this.cue('draw', kart, kart.hand.length - n); } break;
        case 'p': if (kart) this.played(kart, e); break;
        case 'h': this.hit(e); break;
        case '$': if (kart) { const c = this.chips.get(e[2]); this.chips.delete(e[2]); this.waiting.delete(`c${e[2]}`); kart.purse = e[3]; this.cue('chip', kart, c?.v || 1); } break;
        case '+': for (const [id, x, z, v, fx, fz] of e[1]) this.chips.set(id, { id, x, z, v, from: fx == null ? null : [fx, fz], at: this.time }); if (e[2]) this.cue('jackpot', null); break;
        case 'o':
          e[1].forEach((owner, k) => {
            const one = this.karts[k];
            if (!one || one.owner === owner) return;
            const mine = this.drives(one);
            one.owner = owner;
            one.turn = e[3]?.[k];
            if (mine || this.drives(one)) this.handover(one, e[2]?.[k], false);
          });
          break;
        case 'x': this.shots.delete(e[1]); break;
        case '!': if (kart) { kart.gates = e[2]; kart.hand = [...e[3]]; kart.sulk = this.time + 0.5; this.waiting.clear(); } break;
        default:
      }
    }
  }

  lap(kart, secs, best) {
    if (best) this.fastest = { k: kart.k, secs };
    this.cue('lap', kart, { secs, best });
  }

  played(kart, [, , suit, n, hand, shots]) {
    kart.hand = [...hand];
    const t = this.time;
    if (suit === 'D') {
      const secs = [1.4, 2.4, 4][n - 1];
      if (this.drives(kart) && !kart.jumped) kart.push(secs);
      if (n === 3) kart.solid = t + secs;
      if (n > 1) kart.ram = t + secs;
    }
    kart.jumped = false;
    if (suit === 'H') kart.shield = Math.max(kart.shield, t + (n === 3 ? 12 : 10));
    for (const s of shots) this.addShot(s);
    this.cue('play', kart, { suit, n });
  }

  /** [id, kind, by, at, until, x, z, h, s, j, extra] */
  addShot(row) {
    const [id, kind, by, at, until, x, z, h, s, j, extra] = row;
    if (this.shots.has(id)) return;
    const w = this.world;
    const shot = { id, kind, by, at, until, x, z, h, j, y: 0, q: { s, i: 0 }, target: extra, bounces: 0, met: new Set(), born: this.time };
    w.locate(shot.q, x, z, s);
    if (kind === 'ache') {
      for (const k of extra || []) { const v = this.karts[k]; if (v && this.drives(v)) v.slow = Math.max(v.slow, until - this.time); if (v) this.cue('ache', v); }
      return;
    }
    if (kind === 'trap') { // laid behind the kart in rows of three
      const back = 3.4 + Math.floor(j / 3) * 3.2;
      const side = extra === 1 ? 0 : [0, -3.1, 3.1][j % 3];
      shot.x = x - Math.sin(h) * back - Math.cos(h) * side;
      shot.z = z - Math.cos(h) * back + Math.sin(h) * side;
      w.locate(shot.q, shot.x, shot.z, s);
      w.fence(shot.q, shot, 1.3);
      for (const p of w.posts) { const d = Math.hypot(shot.x - p.x, shot.z - p.z); if (d < p.r + 1.4 && d > 0) { const f = (p.r + 1.4) / d; shot.x = p.x + (shot.x - p.x) * f; shot.z = p.z + (shot.z - p.z) * f; } }
      w.locate(shot.q, shot.x, shot.z, shot.q.s);
      shot.y = shot.q.y;
    } else if (kind === 'dart' || kind === 'homer') {
      const fan = extra === 'back' ? Math.PI : kind === 'dart' && j ? (j % 2 ? 1 : -1) * 0.16 : 0;
      shot.h = angle(h + fan);
      shot.x += Math.sin(shot.h) * 2.4;
      shot.z += Math.cos(shot.h) * 2.4;
      const behind = clamp(this.time - at, 0, 0.6); // it was fired a moment ago: catch up
      this.shots.set(id, shot);
      for (let k = 0; k < Math.round(behind / DT); k++) this.fly(shot, DT);
      return;
    }
    this.shots.set(id, shot);
  }

  hit([, id, k, result, left, purse, by]) {
    const kart = this.karts[k];
    const shot = this.shots.get(id);
    if (shot && !left) this.shots.delete(id);
    if (!kart) return;
    if (purse != null) kart.purse = purse;
    if (result === 'miss') { kart.met = null; return; }
    if (result === 'block') { if (kart.solid < this.time) kart.shield = 0; if (kart.met !== id) this.cue('block', kart); } else {
      kart.safe = this.time + 2.4;
      if (!this.drives(kart)) this.cue('hurt', kart, { by, kind: shot?.kind });
      else if (kart.met !== id) { kart.knock(); this.cue('hurt', kart, { by, kind: shot?.kind }); }
    }
    this.cue('ruling', kart, { by, result, kind: shot?.kind });
    kart.met = null;
  }

  // ------------------------------------------------------------ what we do
  say(...what) { this.queue.push(what); }

  /** Play every card of one suit from a kart's hand. */
  play(kart, suit) {
    const n = kart.hand.filter((s) => s === suit).length;
    if (!n || kart.hurt > 0 || this.phase !== 'race' || this.time < 0 || kart.done != null || this.paused) return false;
    kart.hand = kart.hand.filter((s) => s !== suit);
    let aims = [];
    if (suit === 'S' && n > 1) aims = this.targets(kart, n === 3 ? 3 : 1);
    this.say('p', kart.k, suit, +kart.x.toFixed(2), +kart.z.toFixed(2), +kart.h.toFixed(3), +kart.q.s.toFixed(1), +this.time.toFixed(3), aims);
    if (suit === 'D') { kart.push([1.4, 2.4, 4][n - 1]); kart.jumped = true; this.cue('boost', kart, 3); }
    return true;
  }

  targets(kart, n) {
    const others = this.karts.filter((o) => o !== kart && o.done == null);
    if (this.world.kind === 'arena') return others.sort((a, b) => Math.hypot(a.x - kart.x, a.z - kart.z) - Math.hypot(b.x - kart.x, b.z - kart.z)).slice(0, n).map((o) => o.k);
    return others.filter((o) => o.prog > kart.prog).sort((a, b) => a.prog - b.prog).slice(0, n).map((o) => o.k);
  }

  /** The closest kart in front (way 1) or behind (way −1): how far, and how far off the nose. */
  nearest(kart, way) {
    let best = null;
    for (const o of this.karts) {
      if (o === kart || o.done != null) continue;
      const dx = o.x - kart.x;
      const dz = o.z - kart.z;
      const off = angle(Math.atan2(dx, dz) - kart.h);
      if ((Math.abs(off) < Math.PI / 2 ? 1 : -1) !== way || Math.abs(o.y - kart.y) > 4) continue;
      const gap = Math.hypot(dx, dz);
      if (!best || gap < best.gap) best = { kart: o, gap, off };
    }
    return best;
  }

  rank(kart) { return this.places.indexOf(kart) + 1; }

  /** Laps ahead of its rival: the robots are shared out among the people, so everybody has somebody to race. */
  leadOver(kart) {
    const people = this.karts.filter((o) => !o.bot && o.done == null);
    return people.length ? kart.prog - people[kart.k % people.length].prog : null;
  }

  rescue(kart) {
    if (this.world.kind === 'race') kart.put(this.world.place(kart.q.s, clamp(kart.q.d, -4, 4)));
    else { const a = Math.atan2(kart.x, kart.z); kart.put({ x: Math.sin(a) * 34, z: Math.cos(a) * 34, y: 0, h: a + Math.PI / 2, s: 0 }); }
    kart.safe = this.time + 1.5;
    this.cue('rescue', kart);
  }

  // ------------------------------------------------------------ the clock
  /** Move everything on to now. `dt` is how long since the last call. */
  advance(dt) {
    if (this.paused) return;
    const t = (this.hooks.now() - this.goAt) / 1000;
    const step = clamp(dt, 0, 1.2);
    this.lag += step;
    const n = Math.floor(this.lag / DT);
    this.lag -= n * DT;
    // After a hiccup the robots make up the whole gap. You only get the last quarter of a second of it: nobody can steer through a freeze.
    for (let i = n - 1; i >= 0; i--) this.tick(t - this.lag - i * DT, i >= 15);
    this.time = t;
    this.alpha = this.lag / DT;
    for (const kart of this.karts) if (!this.drives(kart)) follow(kart, step, t, this.world);
    this.standings();
    this.speak(t);
  }

  tick(t, frozen = false) {
    const started = this.time < 0 && t >= 0;
    this.time = t;
    const running = t >= 0 && (this.phase === 'race' || this.phase === 'grid');
    for (const kart of this.karts) {
      if (!this.drives(kart)) continue;
      let inp = this.input;
      if (frozen && kart === this.mine && !kart.auto && kart.done == null) { if (started) this.getaway(kart); continue; }
      if (kart !== this.mine || kart.done != null || kart.auto || this.phase === 'results') {
        let d = this.drivers.get(kart.k);
        if (!d) this.drivers.set(kart.k, d = new Driver(kart, kart.bot ? this.skill : 2, this.hooks.rng));
        inp = running || this.phase === 'results' ? d.think(DT, this) : inp;
        if (kart.done != null || this.phase === 'results') { kart.pace = 0.6; inp.drift = false; }
      } else {
        kart.pace = 1;
        this.rev(t, inp);
      }
      if (started) this.getaway(kart);
      if (t < 0 && this.phase !== 'results') { kart.old = { x: kart.x, y: kart.y, z: kart.z, h: kart.h }; continue; }
      if (kart.burnt > 0) { kart.burnt -= DT; inp = { ...inp, gas: false }; }
      kart.step(DT, inp, this.world, t, (name, one, x) => this.cue(name, one, x));
      this.draft(kart);
      this.lost(kart);
    }
    this.bumps();
    for (const shot of this.shots.values()) this.fly(shot, DT);
    if (this.phase === 'race') this.contact(t);
  }

  /** The start: put your foot down in the last moment before "go" for a flying start. */
  rev(t, inp) {
    if (t >= 0) return;
    const on = inp.gas || inp.drift;
    if (on && this.launch === null) this.launch = t;
    if (!on) this.launch = null;
  }

  getaway(kart) {
    if (kart === this.mine && !kart.auto) {
      const at = this.launch;
      if (at !== null && at > -0.75) { kart.push(at > -0.4 ? 1.1 : 0.7); kart.vx = Math.sin(kart.h) * 12; kart.vz = Math.cos(kart.h) * 12; this.cue('launch', kart, at > -0.4 ? 2 : 1); } else if (at !== null && at < -1.6) { kart.burnt = 0.7; this.cue('launch', kart, 0); }
    } else {
      const lucky = (this.hooks.rng || Math.random)();
      if (lucky < 0.14 * this.skill) kart.push(0.7);
    }
  }

  /** Tuck in behind someone to be pulled along. */
  draft(kart) {
    if (kart.speed < 20 || kart.boost > 0 || kart.hurt > 0) { kart.draft = 0; return; }
    let on = false;
    for (const o of this.karts) {
      if (o === kart || Math.abs(o.y - kart.y) > 2) continue;
      const dx = o.x - kart.x;
      const dz = o.z - kart.z;
      const ahead = dx * Math.sin(kart.h) + dz * Math.cos(kart.h);
      const side = Math.abs(dz * Math.sin(kart.h) - dx * Math.cos(kart.h));
      if (ahead > 2.5 && ahead < 15 && side < 1.7 && o.speed > 15) { on = true; break; }
    }
    kart.draft = on ? kart.draft + DT : Math.max(0, kart.draft - DT * 2);
    if (kart.draft > 1.15) { kart.draft = 0; kart.push(0.9); this.cue('draft', kart); }
  }

  lost(kart) {
    if (this.world.kind !== 'race') return;
    const facing = Math.sin(kart.h) * kart.q.tx + Math.cos(kart.h) * kart.q.tz;
    kart.away = facing < -0.35 && kart.speed > 4 ? kart.away + DT : 0;
    if (!Number.isFinite(kart.x + kart.z + kart.y + kart.vx + kart.vz + kart.h)) this.rescue(kart);
  }

  /** Karts against karts. Everyone sorts out their own side of it. */
  bumps() {
    const all = this.karts;
    for (let i = 0; i < all.length; i++) {
      for (let j = i + 1; j < all.length; j++) {
        const a = all[i];
        const b = all[j];
        const da = this.drives(a);
        const db = this.drives(b);
        if (!da && !db) continue;
        const dx = b.x - a.x;
        const dz = b.z - a.z;
        const d2 = dx * dx + dz * dz;
        const near = SIZE * 2;
        if (d2 >= near * near || d2 < 1e-6 || Math.abs(a.y - b.y) > 2) continue;
        const d = Math.sqrt(d2);
        const nx = dx / d;
        const nz = dz / d;
        const ma = { roadster: 1, saloon: 1.45, buggy: 0.7, hotrod: 1 }[a.car];
        const mb = { roadster: 1, saloon: 1.45, buggy: 0.7, hotrod: 1 }[b.car];
        const shareA = mb / (ma + mb);
        const over = near - d;
        const rel = (b.vx - a.vx) * nx + (b.vz - a.vz) * nz;
        if (da) { a.x -= nx * over * shareA; a.z -= nz * over * shareA; }
        if (db) { b.x += nx * over * (1 - shareA); b.z += nz * over * (1 - shareA); }
        if (rel < 0) {
          if (da) { a.vx += nx * rel * 1.5 * shareA; a.vz += nz * rel * 1.5 * shareA; }
          if (db) { b.vx -= nx * rel * 1.5 * (1 - shareA); b.vz -= nz * rel * 1.5 * (1 - shareA); }
          if (rel < -3) this.cue('nudge', da ? a : b, -rel);
        }
      }
    }
  }

  // ------------------------------------------------------------ darts, traps and shockwaves
  fly(shot, dt) {
    if (this.time > shot.until) { this.shots.delete(shot.id); return; }
    if (shot.kind !== 'dart' && shot.kind !== 'homer') return;
    const w = this.world;
    const speed = SHOT[shot.kind].speed;
    if (shot.kind === 'homer') {
      const v = this.karts[shot.target];
      if (v) {
        const dist = Math.hypot(v.x - shot.x, v.z - shot.z);
        let want;
        if (w.kind === 'arena' || (dist < 22 && Math.abs(v.y - shot.y) < 3)) want = Math.atan2(v.x - shot.x, v.z - shot.z);
        else { const p = w.place(shot.q.s + 9 / w.step, 0); want = Math.atan2(p.x - shot.x, p.z - shot.z); }
        shot.h = angle(shot.h + clamp(angle(want - shot.h), -4.6 * dt, 4.6 * dt));
      }
    }
    shot.x += Math.sin(shot.h) * speed * dt;
    shot.z += Math.cos(shot.h) * speed * dt;
    w.locate(shot.q, shot.x, shot.z, shot.q.s);
    const turnBack = (nx, nz) => {
      const vx = Math.sin(shot.h);
      const vz = Math.cos(shot.h);
      const vn = vx * nx + vz * nz;
      if (vn <= 0) return;
      shot.h = Math.atan2(vx - 2 * vn * nx, vz - 2 * vn * nz);
      shot.bounces++;
      this.cue('ping', null, shot);
      if (shot.bounces > (shot.kind === 'homer' ? 12 : 4)) this.shots.delete(shot.id);
    };
    const wall = w.fence(shot.q, shot, 0.5);
    if (wall) turnBack(wall[0], wall[1]);
    for (const p of w.posts) {
      const dx = p.x - shot.x;
      const dz = p.z - shot.z;
      const d = Math.hypot(dx, dz);
      if (d < p.r + 0.5 && d > 0) { shot.x = p.x - (dx / d) * (p.r + 0.5); shot.z = p.z - (dz / d) * (p.r + 0.5); turnBack(dx / d, dz / d); }
    }
    shot.y = shot.q.y;
  }

  /** What our karts have touched since the last step. The victim's own browser calls the hits, so nobody is hit by something they had already dodged. */
  contact(t) {
    const w = this.world;
    for (const kart of this.karts) {
      if (!this.drives(kart) || kart.done != null) continue;
      if (w.kind === 'race') this.gate(kart, t);
      if (this.cards && kart.hand.length < HAND && kart.hurt <= 0) {
        w.boxes.forEach((b, i) => {
          if (this.boxes[i] > t || Math.abs(b.x - kart.x) > 2.4 || Math.abs(b.z - kart.z) > 2.4 || Math.abs(b.y - kart.y) > 3 || this.waiting.has(`b${i}`) || kart.asked > t) return;
          this.waiting.add(`b${i}`);
          kart.asked = t + 0.9;
          this.boxes[i] = t + 1.5; // out of the way until the server answers
          this.say('c', kart.k, i);
          this.cue('take', kart, i);
        });
      }
      for (const c of this.chips.values()) {
        if (Math.abs(c.x - kart.x) > 2.2 || Math.abs(c.z - kart.z) > 2.2 || this.waiting.has(`c${c.id}`) || kart.hurt > 0.5) continue;
        this.waiting.add(`c${c.id}`);
        this.say('$', kart.k, c.id);
      }
      if (t < kart.safe || kart.hurt > 0) continue;
      for (const shot of this.shots.values()) {
        if (shot.met.has(kart.k) || (shot.by === kart.k && (shot.kind !== 'trap' || t < shot.at + 1.5))) continue;
        const d = Math.hypot(shot.x - kart.x, shot.z - kart.z);
        const reach = shot.kind === 'wave' ? SHOT.wave.r : SHOT[shot.kind]?.r + SIZE * 0.6;
        if (shot.kind === 'ram') {
          const o = this.karts[shot.by];
          if (Math.hypot(o.x - kart.x, o.z - kart.z) > SIZE * 2 + 0.5 || Math.abs(o.y - kart.y) > 2) continue;
        } else if (!(d < reach) || Math.abs(shot.y - kart.y) > 2.6) continue;
        this.struck(kart, shot, t);
        if (kart.hurt > 0) break;
      }
    }
  }

  struck(kart, shot, t) {
    shot.met.add(kart.k);
    kart.met = shot.id;
    const saved = kart.shield > t || kart.solid > t;
    if (saved) { if (kart.solid <= t) kart.shield = t + SHIELD_R; this.cue('block', kart); } else {
      kart.safe = t + 2.4;
      kart.knock();
      this.cue('hurt', kart, { by: shot.by, kind: shot.kind });
    }
    this.say('h', kart.k, shot.id, +kart.x.toFixed(2), +kart.z.toFixed(2));
  }

  gate(kart, t) {
    const w = this.world;
    const next = kart.gates + 1;
    if (next > this.laps * w.gates || kart.sulk > t) return;
    const off = wrap(kart.q.s - next * w.gateLen, w.n);
    if (off < 0 || off > w.n * 0.35) return; // (well past it is fine: we may have been corrected)
    kart.gates = next;
    this.say('g', kart.k, next, +t.toFixed(3));
    if (next === this.laps * w.gates) this.cue('line', kart);
  }

  standings() {
    const w = this.world;
    for (const kart of this.karts) {
      if (w.kind === 'arena') { kart.prog = kart.purse; continue; }
      kart.prog = (kart.gates * w.gateLen + clamp(wrap(kart.q.s - kart.gates * w.gateLen, w.n), -w.gateLen, w.gateLen)) / w.n;
    }
    this.places = [...this.karts].sort((a, b) => (a.done != null || b.done != null ? (a.place || 99) - (b.place || 99) : 0) || b.prog - a.prog || a.k - b.k);
  }

  speak(t) {
    if (t - this.toldAt >= TELL || t < this.toldAt) {
      const own = this.karts.filter((kart) => this.drives(kart));
      if (own.length) { if (t > -4) this.hooks.tell(own.map((kart) => pack(kart, Math.max(t, 0))).join('|')); } else if (t > -4 && Math.floor(t) !== Math.floor(this.toldAt)) this.hooks.tell(''); // still here, just not driving
      this.toldAt = t;
    }
    if (this.queue.length && (t - this.reportedAt >= REPORT || t < this.reportedAt)) {
      if (this.hooks.report(this.queue.slice(0, 20))) this.queue.splice(0, 20);
      this.reportedAt = t;
    }
  }
}
