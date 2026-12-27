// A 3D twin for things that are already on the page: the table under it, chips, dice and cups, a
// pile of cards, the dealer button, tokens. The page stays in charge: it says what is where (and is
// what you see if 3D is off); this reads it and keeps a real one on the same spot.
// Whatever has to be read (cards, names, amounts, buttons) stays on the page, flat and sharp.
//
// opts.table: 'oval' | 'rect' | 'moon'   build the table under `.table`
// opts.dice, pile, puck, tokens:  selectors for what to mirror
// opts.chips: { selector: where its chips are stacked: 'above', 'left', 'right' or 'inner' of the label it's in }
// opts.track, laps:   tokens walk square by square: `${track}${i}`, i < laps
import { T, Stage, ease, swing, drop, tint } from './stage.js';
import { Kit, faceUp } from './kit.js';
import { MOODS } from './sky.js';

const rnd = (a, b) => a + Math.random() * (b - a);
const SINK = 0.24; // a die is drawn this much lower, so what you see of it sits centred on its spot
const DENOMS = [1, 5, 20, 100, 500, 2000];

/** An amount as chips, biggest first, never more than a small handful. */
function change(n, unit) {
  let left = Math.max(1, Math.round(n / unit));
  const out = [];
  for (let i = DENOMS.length - 1; i >= 0; i--) {
    while (left >= DENOMS[i] && out.length < 14) { out.push(i); left -= DENOMS[i]; }
  }
  return out;
}

/** The page a card table stands on: rays out from under it, in the palette's colours. */
export function lounge() {
  const c = (n) => `#${tint(n).getHexString()}`;
  return { ...MOODS.lounge, rays: 1, paper: [c('--sky1'), c('--sky2')], print: c('--sky3'), amount: 0.6 };
}

export class View extends Stage {
  constructor(host, opts) {
    super(host, opts.table ? { bleed: true, mood: lounge(), ...opts } : opts);
    this.kit = new Kit();
    this.twins = new Map();
    if (!opts.table && !opts.bare) {
      // no table of our own: only shadows, falling on whatever is behind the canvas
      this.floor = new T.Mesh(new T.PlaneGeometry(1, 1), new T.ShadowMaterial({ opacity: opts.shade ?? 0.45 }));
      this.floor.receiveShadow = true;
      this.scene.add(this.floor);
    }
  }

  resize() {
    super.resize();
    this.floor?.scale.set(this.w, this.h, 1);
  }

  sync() {
    if (!this.w) return;
    this.floor?.scale.set(this.w, this.h, 1);
    if (this.opts.table) this.lay();
    const seen = new Set();
    if (this.opts.dice && this.opts.table) for (const el of this.host.querySelectorAll('.cup')) this._cup(el, seen);
    for (const [sel, where] of Object.entries(this.opts.chips || {})) for (const el of this.host.querySelectorAll(sel)) {
      if (!el.offsetParent) continue;
      const id = el.dataset.fx || el;
      seen.add(id);
      let twin = this.twins.get(id);
      if (!twin) { twin = new Chips(this); this.twins.set(id, twin); }
      twin.set(el, this._beside(el.parentElement, where));
    }
    for (const kind of ['puck', 'pile', 'dice', 'tokens']) {
      if (!this.opts[kind]) continue;
      for (const el of this.host.querySelectorAll(this.opts[kind])) {
        if (!el.offsetParent) continue;
        const id = el.dataset.fx || el;
        seen.add(id);
        const cup = kind === 'dice' && this.opts.table ? el.closest('.cup') : null;
        if (cup && !cup.closest('.me') && el.classList.contains('blank')) { seen.delete(id); el.classList.add('is3d'); continue; } // it's under the cup
        const box = cup ? this._inCup(el, cup) : this.measure(el);
        let twin = this.twins.get(id);
        if (!twin) { twin = new KINDS[kind](this, el, box); this.twins.set(id, twin); }
        twin.set(el, box);
        if (!el.classList.contains('is3d')) el.classList.add('is3d');
      }
    }
    for (const [id, twin] of this.twins) {
      if (seen.has(id)) continue;
      this.twins.delete(id);
      twin.leave();
    }
    this.draw();
  }

  /** Where the chips for a label go: next to it, never under it. */
  _beside(label, where) {
    const b = this.measure(label);
    const r = Math.max(10, Math.min(17, (this.size?.w || this.w) * 0.019));
    if (where === 'above') return { x: b.x, y: b.y + b.h / 2 + r * 0.72, w: r * 2, centre: true };
    const left = where === 'left' || (where === 'inner' && b.x > this.size.x + 20); // on the side nearer the middle of the table
    return { x: b.x + (left ? -1 : 1) * (b.w / 2 + r * 1.3), y: b.y - r * 0.2, w: r * 2, way: left ? -1 : 1 };
  }

  lay() {
    const el = this.host.querySelector('.table');
    const b = this.measure(el);
    const portrait = el.classList.contains('portrait');
    const key = `${Math.round(b.w)}x${Math.round(b.h)}${portrait}`;
    if (key !== this.tableKey) {
      this.tableKey = key;
      if (this.table) this.drop(this.table);
      this.table = this.kit.table(this.opts.table, b.w, b.h, portrait);
      this.scene.add(this.table);
    }
    this.table.position.set(b.x, b.y, 0);
    this.size = b;
  }

  /** Where somebody's dice are thrown: on the cloth in front of them, as near as they can be without anything of theirs lying on top. */
  _spread(cup) {
    const seat = cup.closest('.seat');
    const me = seat.classList.contains('me');
    const b = this.size;
    const tall = b.h > b.w; // a phone held upright
    const n = cup.querySelectorAll('.die').length;
    const size = Math.max(tall && !me ? 15 : 19, Math.min(me ? 46 : 29, b.w * (me ? (tall ? 0.115 : 0.056) : tall ? 0.056 : 0.037)));
    const step = size * 1.36;
    const p = this.measure(seat.querySelector('.pod'));
    const across = Math.min(n, me ? 6 : !tall && Math.abs(p.x - b.x) < b.w * 0.12 ? 5 : 3); // in rows, a little untidy; in one row at the top, where the bid is close below
    const rows = Math.ceil(n / across);
    const [w, h] = [across * step, rows * step + size * 0.3];
    const gap = 9;
    const tag = seat.querySelector('.tag');
    const low = tag && !me ? 24 : 0; // what they've just said hangs under their name
    const [dx, dy] = [b.x - p.x, b.y - p.y];
    let at = null;
    for (let t = 0.12; t < 0.9 && !at; t += 0.02) { // from their seat towards the middle, until it's clear of their name
      const [x, y] = [p.x + dx * t, p.y + dy * t];
      const clear = Math.abs(x - p.x) > (p.w + w) / 2 + gap || y - h / 2 > p.y + p.h / 2 + gap || y + h / 2 < p.y - p.h / 2 - low - gap;
      if (clear) at = [x, y];
    }
    const [x, y] = at || [p.x + dx * 0.5, p.y + dy * 0.5];
    return { x, y, size, step, across, rows, me };
  }

  _inCup(el, cup) {
    const s = this._spread(cup);
    const dice = [...cup.querySelectorAll('.die')];
    const i = dice.indexOf(el);
    const n = dice.length;
    const row = Math.floor(i / s.across);
    const col = (i % s.across) - (Math.min(s.across, n - row * s.across) - 1) / 2;
    const jog = (hashed(i, n) - 0.5) * s.size * 0.2;
    return { x: s.x + col * s.step, y: s.y + ((s.rows - 1) / 2 - row) * s.step + jog, w: s.size, h: s.size };
  }

  /** The cup: over the dice while they're secret. When they're shown it flies off, so it's never in the way. */
  _cup(el, seen) {
    const dice = el.querySelectorAll('.die');
    if (!dice.length || !el.offsetParent) return;
    const s = this._spread(el);
    const hidden = !s.me && [...dice].every((d) => d.classList.contains('blank'));
    const rolling = [...dice].some((d) => d.classList.contains('roll'));
    let c = this.twins.get(el);
    const roll = rolling && c?.rolled !== dice[0];
    if (!hidden && !c && !roll) return;
    seen.add(el);
    if (!c) {
      const node = this.kit.cup();
      this.scene.add(node);
      c = { node, leave: () => { this.moves.delete(c.go); node.removeFromParent(); this.draw(); } };
      this.twins.set(el, c);
    }
    const w = Math.max(s.size * 2.5, Math.min(s.size * 3.3, s.across * s.step));
    const at = [s.x, s.y - w * 0.12];
    const key = `${at.map(Math.round)}|${Math.round(w)}|${hidden}`;
    if (key === c.key && !roll) return;
    c.key = key;
    c.node.scale.setScalar(w);
    this.moves.delete(c.go);
    const off = (t) => { const k = t * t; c.node.visible = t < 1; c.node.position.set(at[0], at[1] + k * this.h * 0.5, k * w * 3); c.node.rotation.set(k * 1.1, k * 0.5, 0); c.node.scale.setScalar(w * (1 - k * 0.5)); };
    if (roll) { // shaken, slammed down, and for your own, lifted straight off again
      c.rolled = dice[0];
      c.node.visible = true;
      c.go = this.move(s.me ? 1000 : 720, (t0) => {
        const t = s.me ? Math.min(1, t0 / 0.72) : t0;
        const j = t < 0.72 ? 1 : 0;
        const up = Math.sin(Math.PI * Math.min(1, t * 1.18)) ** 0.7;
        c.node.scale.setScalar(w);
        c.node.position.set(at[0] + j * Math.sin(t * 58) * w * 0.12, at[1] + j * Math.cos(t * 47) * w * 0.09, 0.4 + (t < 0.85 ? up : 0) * w * 0.9);
        c.node.rotation.set(j * Math.sin(t * 52) * 0.2, j * Math.cos(t * 61) * 0.24, t * 2);
        if (s.me && t0 > 0.72) off((t0 - 0.72) / 0.28);
      });
      return;
    }
    if (hidden) { c.node.visible = true; c.node.rotation.set(0, 0, 0); c.node.position.set(at[0], at[1], 0.4); return; }
    if (c.node.visible) c.go = this.move(460, off);
  }

  /** How high the table is at a spot: chips pushed out to the edge lie on the wood. */
  height(x, y) {
    if (!this.table) return 0;
    this.table.updateMatrixWorld(true);
    const ray = new T.Raycaster(new T.Vector3(x, y, 200), new T.Vector3(0, 0, -1));
    return ray.intersectObject(this.table.rail)[0]?.point.z || 0;
  }

  spot(id) { return this.twins.get(id)?.home || null; }
}

const hashed = (i, s) => { let h = i * 7 + 3; for (const c of String(s)) h = (h * 31 + c.charCodeAt(0)) % 997; return h / 997; };

// ------------------------------------------------------------------- twins
class Twin {
  constructor(view) {
    this.v = view;
    this.node = new T.Group();
    view.scene.add(this.node);
  }

  leave() { this.v.drop(this.node); this.v.draw(); }

  /** Glide to a new place on the page (or go there at once the first time). */
  goto(box, ms = 420) {
    const { x, y } = box;
    const from = this.home;
    this.home = { x, y };
    if (!from) { this.node.position.set(x, y, 0); return false; }
    if (Math.hypot(from.x - x, from.y - y) < 0.5) return false;
    this.v.moves.delete(this.glide);
    const a = this.node.position.clone();
    this.glide = this.v.move(ms, (t) => { const k = swing(t); this.node.position.set(a.x + (x - a.x) * k, a.y + (y - a.y) * k, 0); });
    return true;
  }
}

class Puck extends Twin {
  constructor(view, el) {
    super(view);
    this.disc = view.kit.disc(el.textContent.trim() || 'D', getComputedStyle(el).getPropertyValue('--card').trim(), '#17121a');
    this.node.add(this.disc);
  }

  set(el, box) {
    const r = box.w / 2;
    this.disc.scale.set(r * 1.15, r * 1.15, r * 0.42);
    this.disc.position.z = r * 0.21;
    this.goto(box, 620);
  }
}

class Token extends Twin {
  constructor(view, el) {
    super(view);
    const s = getComputedStyle(el);
    this.disc = view.kit.disc(el.textContent.trim(), s.getPropertyValue('--c').trim(), s.color, false);
    this.rim = new T.Mesh(view.kit.once('rim', () => new T.CylinderGeometry(1, 1, 1, 48).rotateX(Math.PI / 2)), view.kit.brass);
    this.rim.castShadow = true;
    this.node.add(this.disc, this.rim);
  }

  set(el, box) {
    const r = box.w * 0.56;
    this.lift = r * 0.27;
    this.disc.scale.set(r, r, r * 0.45);
    this.rim.scale.set(r * 1.2, r * 1.2, r * 0.2);
    this.rim.position.z = r * 0.1;
    this.rim.visible = el.classList.contains('on');
    if (!this.walking) this.disc.position.z = this.lift;
    const at = Number(el.dataset.i);
    const steps = this.steps(this.at, at);
    this.at = at;
    if (steps.length < 2) {
      if (!this.walking) this.goto(box);
      else { this.home = { x: box.x, y: box.y }; this.walking.end = this.home; }
      return;
    }
    this.v.moves.delete(this.glide);
    this.v.moves.delete(this.walking?.move);
    this.home = { x: box.x, y: box.y };
    const p = this.node.position;
    const walk = { end: this.home, path: [{ x: p.x, y: p.y }, ...steps.slice(0, -1)] };
    this.walking = walk;
    const n = steps.length;
    walk.move = this.v.move(n * 120, (t) => {
      const k = Math.min(n - 1, Math.floor(t * n));
      const f = t * n - k;
      const a = walk.path[k];
      const b = k === n - 1 ? walk.end : walk.path[k + 1];
      p.set(a.x + (b.x - a.x) * f, a.y + (b.y - a.y) * f, 0);
      this.disc.position.z = this.lift + Math.sin(Math.PI * f) * r * 1.1;
      this.rim.position.z = this.disc.position.z - r * 0.17;
    }, { done: () => { this.walking = null; } });
  }

  /** The squares between two places, when it's a move forward of a dozen or less. */
  steps(from, to) {
    const { track, laps } = this.v.opts;
    if (!track || from === undefined || from === to) return [];
    const n = (to - from + laps) % laps;
    if (n > 12) return [];
    return Array.from({ length: n }, (_, i) => this.v.measure(this.v.host.querySelector(`${track}${(from + i + 1) % laps}`)));
  }
}

class Chips extends Twin {
  constructor(view) {
    super(view);
    this.list = [];
    this.key = '';
    this.base = 0;
  }

  set(el, box) {
    const amount = Number(el.dataset.n) || 0;
    const won = !!el.closest('.won');
    const key = `${amount}|${Math.round(box.w)}|${won}`;
    const fresh = !this.home;
    this.goto(box);
    const r = box.w / 2;
    const base = 0;
    for (const m of this.list) m.position.z += base - this.base;
    this.base = base;
    if (key === this.key) return;
    this.key = key;
    const t = r * 0.36;
    const coins = change(amount, Number(el.dataset.u) || 1);
    const before = won || fresh ? 0 : this.list.length;
    for (const m of this.list) m.removeFromParent();
    this.list = coins.map((d) => this.v.kit.chip(d));
    // Chips arrive from the player's side of the table, or from the pot when it's won.
    const pot = this.v.spot('pot');
    const len = Math.hypot(this.home.x, this.home.y) || 1;
    const from = won && pot ? { x: pot.x - this.home.x, y: pot.y - this.home.y } : el.dataset.fx === 'pot' ? { x: 0, y: 0 } : { x: (this.home.x / len) * 46, y: (this.home.y / len) * 46 };
    const cols = Math.min(3, Math.ceil(coins.length / 5)); // no more than five high
    const per = Math.ceil(coins.length / cols);
    let row = box.centre ? -(cols - 1) / 2 - 1 : -1;
    let high = per;
    this.list.forEach((m, i) => {
      if (high >= per) { row++; high = 0; }
      const x = row * (r * 2 + 3) * (box.way || 1) + rnd(-0.7, 0.7);
      const y = rnd(-0.7, 0.7) - r * 0.1;
      const z = base + t * (high + 0.5);
      high++;
      m.scale.set(r, r, t * 0.94);
      m.rotation.z = rnd(0, 6.3);
      m.position.set(x, y, z);
      this.node.add(m);
      if (i >= before) {
        this.v.move(won ? 460 : 330, (k) => {
          const e = ease(k);
          m.visible = k > 0;
          m.position.set(x + from.x * (1 - e), y + from.y * (1 - e), z + 34 * (1 - drop(k)));
        }, { delay: (i - before) * 26 });
      }
    });
  }

  // A finished bet slides into the pot.
  leave() {
    const pot = this.v.spot('pot');
    if (!pot || !this.home) { super.leave(); return; }
    const a = this.node.position.clone();
    this.v.move(360, (t) => { const k = swing(t); this.node.position.set(a.x + (pot.x - a.x) * k, a.y + (pot.y - a.y) * k, 0); }, { done: () => super.leave() });
  }
}

class Pile extends Twin {
  constructor(view) {
    super(view);
    this.list = [];
  }

  set(el, box) {
    this.goto(box);
    const n = Math.min(60, Number(el.dataset.n) || 0);
    const w = box.w * 0.87;
    while (this.list.length > n) this.v.drop(this.list.pop());
    const start = this.list.length;
    const from = Number(el.dataset.from) || 0; // the side it was played from, in degrees
    while (this.list.length < n) {
      const i = this.list.length;
      const m = this.v.kit.cardBack(w, w * 1.4);
      const z = i * 1.05;
      const x = rnd(-3.4, 3.4);
      const y = rnd(-3.4, 3.4);
      const turn = rnd(-0.32, 0.32);
      m.position.set(x, y, z);
      m.rotation.z = turn;
      this.node.add(m);
      this.list.push(m);
      if (this.seen) {
        const dx = Math.cos(from) * 170;
        const dy = Math.sin(from) * 120;
        this.v.move(420, (k) => {
          const e = ease(k);
          m.visible = k > 0;
          m.position.set(x + dx * (1 - e), y + dy * (1 - e), z + 20 * Math.sin(Math.PI * k));
          m.rotation.z = turn + 2.2 * (1 - e);
        }, { delay: (i - start) * 70 });
      }
    }
    this.seen = true;
  }
}

class Die extends Twin {
  constructor(view, el, box) {
    super(view);
    const cls = el.classList;
    const face = Number([...cls].find((c) => /^f[1-6]$/.test(c))?.[1]) || 0;
    const delays = getComputedStyle(el).animationDelay.split(',').map((d) => parseFloat(d) * 1000 || 0);
    this.size = box.w;
    this.mesh = view.kit.die(face && !cls.contains('flip') ? 'face' : 'blank');
    this.node.add(this.mesh);
    const s = this.size;
    this.base = this.ground(box);
    const rest = faceUp(face || 1 + Math.floor(Math.random() * 6), rnd(-0.16, 0.16));
    const z = this.base + s / 2;
    this.mesh.scale.setScalar(s);
    this.mesh.position.set(0, -s * SINK, z);
    this.mesh.quaternion.copy(rest);
    if (cls.contains('roll') || el.closest('.rolling')) this.tumble(rest, s, z, delays[0]);
    else if (cls.contains('flip')) this.reveal(rest, s, z, face, cls, delays[1] ?? 900);
  }

  tumble(rest, s, z, delay) {
    const axis = new T.Vector3(rnd(-1, 1), rnd(-1, 1), rnd(-0.4, 0.4)).normalize();
    const turns = rnd(5, 8);
    const spin = new T.Quaternion();
    const dx = rnd(-1.4, 1.4) * s;
    const dy = rnd(1.2, 2.6) * s;
    this.v.move(620, (t) => {
      const e = ease(t);
      spin.setFromAxisAngle(axis, turns * (1 - e));
      this.mesh.quaternion.multiplyQuaternions(spin, rest);
      this.mesh.visible = t > 0;
      this.mesh.position.set(dx * (1 - e), -s * SINK + dy * (1 - e), z + s * 2.2 * (1 - drop(t)));
    }, { delay });
  }

  // Cups are up: turn over to show the face, then hop when it's counted, or fade.
  reveal(rest, s, z, face, cls, after) {
    const X = new T.Vector3(1, 0, 0);
    const spin = new T.Quaternion();
    this.v.move(430, (t) => {
      const e = ease(t);
      if (t > 0.3) this.mesh.material = this.v.kit.dieSkin('face');
      spin.setFromAxisAngle(X, -Math.PI * (1 - e));
      this.mesh.quaternion.multiplyQuaternions(spin, rest);
      this.mesh.position.z = z + Math.sin(Math.PI * t) * s * 0.7;
    });
    if (cls.contains('miss')) this.v.move(1, (t) => { if (t >= 1) this.mesh.material = this.v.kit.dieSkin('dim'); }, { delay: 900 });
    if (cls.contains('hit')) {
      this.v.move(420, (t) => { if (t > 0) this.mesh.position.z = z + Math.sin(Math.PI * t) * s * 0.55; }, { delay: after });
    }
  }

  set(el, box) {
    const base = this.ground(box);
    if (Math.abs(box.w - this.size) > 0.5) {
      this.size = box.w;
      this.mesh.scale.setScalar(box.w);
      this.mesh.position.set(0, -box.w * SINK, base + box.w / 2);
    } else this.mesh.position.z += base - this.base;
    this.base = base;
    this.goto(box, 300);
  }

  ground(box) { return Math.max(...[-0.5, 0, 0.5].map((k) => this.v.height(box.x + k * box.w, box.y - box.w * SINK))); }
}

const KINDS = { puck: Puck, tokens: Token, pile: Pile, dice: Die };
