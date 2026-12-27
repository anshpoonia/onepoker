// A 3D twin for things that are already on the page. The page stays in charge:
// it says what is where (and is what you see if 3D is off); this reads it and
// keeps a real chip, die, pile or token on the same spot.
//
// opts.table: 'oval' | 'rect' | 'moon'   build the table under `.table`
// opts.dice, chips, pile, puck, tokens:  selectors for what to mirror
// opts.cards: { selector: how it lies }: 'flat' where the page has it, 'seat' in front of whoever holds it
// opts.seats: a selector for the people round the table; each gets a chair
// opts.track, laps:   tokens walk square by square: `${track}${i}`, i < laps
import { T, Stage, ease, swing, drop, paint } from './stage.js';
import { Kit, faceUp } from './kit.js';
import { storage } from '../util.js';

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

export class View extends Stage {
  constructor(host, opts) {
    super(host, opts.table ? { bleed: true, breeze: true, mood: 'lounge', ...opts } : opts);
    this.kit = new Kit();
    this.chairs = new Map();
    this.twins = new Map();
    if (!opts.table) {
      // no table of our own: only shadows, falling on whatever is behind the canvas
      this.floor = new T.Mesh(new T.PlaneGeometry(1, 1), new T.ShadowMaterial({ opacity: opts.shade ?? 0.3 }));
      this.floor.receiveShadow = true;
      this.scene.add(this.floor);
    } else {
      this.pool = new T.SpotLight('#fff0dc', 1.5, 0, 0.46, 1, 0); // the lamp over the table
      this.pool.position.set(0, 120, 1100);
      const near = new T.DirectionalLight('#ffe9d6', 1.15); // from your side, so what faces you isn't in the dark
      near.position.set(-0.35, -1, 0.7);
      this.scene.add(this.pool, this.pool.target, near);
      this.air('mote', { box: [-520, -330, 20, 520, 420, 420], n: 110 }, { size: 1.5, scatter: 34, color: '#ffdfae', power: 1.5, alpha: 0.5 });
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
    if (this.opts.cards) this._cards(seen);
    if (this.opts.dice && this.opts.table) for (const el of this.host.querySelectorAll('.cup')) this._cup(el, seen);
    for (const kind of ['puck', 'pile', 'chips', 'dice', 'tokens']) {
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

  lay() {
    const el = this.host.querySelector('.table');
    const b = this.measure(el);
    const portrait = el.classList.contains('portrait');
    const key = `${Math.round(b.w)}x${Math.round(b.h)}${portrait}`;
    if (el.lean) { this.setLens(el.lean.tilt, el.lean.distance); this.resize(); }
    if (key !== this.tableKey) {
      this.tableKey = key;
      this.shadowy = true;
      if (this.hall) this.drop(this.hall);
      this.hall = this.kit.room(b.w, b.h);
      this.hall.position.set(b.x, b.y, 0);
      this.scene.add(this.hall);
      if (this.table) this.drop(this.table);
      this.table = this.kit.table(this.opts.table, b.w, b.h, portrait);
      this.scene.add(this.table);
    }
    this.table.position.set(b.x, b.y, 0);
    this.size = b;
    this._sit(b);
  }

  /** A chair for everybody but you: you're in yours. */
  _sit(b) {
    const seen = new Set();
    for (const el of this.opts.seats ? this.host.querySelectorAll(this.opts.seats) : []) {
      if (!el.offsetParent || el.classList.contains('me')) continue;
      const p = this.measure(el);
      const [x, y] = [p.x - b.x, p.y - b.y];
      const l = Math.hypot(x, y) || 1;
      const k = Math.min(1, b.w / 640) * 1.08;
      const [u, v] = [x / l, y / l];
      seen.add(el);
      let c = this.chairs.get(el);
      if (!c) { c = this.kit.chair(); this.scene.add(c); this.chairs.set(el, c); this.shadowy = true; }
      const out = 74 * k;
      c.position.set(b.x + x + u * out, b.y + y + v * out, 0);
      c.scale.set(k, k, 1);
      c.rotation.z = Math.atan2(-y * 1.7, -x) - Math.PI / 2;
    }
    if (this.opts.sides) for (const [u, v] of [[0, 1], [1, 0], [-1, 0]]) { // four of you, one a side
      const id = `${u}${v}`;
      seen.add(id);
      let c = this.chairs.get(id);
      if (!c) { c = this.kit.chair(); this.scene.add(c); this.chairs.set(id, c); }
      const k = Math.min(1.15, b.w / 620);
      c.position.set(b.x + u * (b.w / 2 + 92 * k), b.y + v * (b.h / 2 + 96 * k), 0);
      c.scale.set(k * 1.1, k * 1.1, 1);
      c.rotation.z = Math.atan2(-v, -u) - Math.PI / 2;
    }
    for (const [el, c] of this.chairs) if (!seen.has(el)) { c.removeFromParent(); this.chairs.delete(el); this.shadowy = true; }
  }

  /** Where somebody's dice are thrown: on the cloth in front of them. */
  _spread(cup) {
    const seat = cup.closest('.seat');
    const p = this.measure(seat);
    const b = this.size;
    const [x, y] = [p.x - b.x, p.y - b.y];
    const me = seat.classList.contains('me');
    const l = Math.hypot(x, y) || 1;
    const tall = b.h > b.w; // a phone held upright
    const size = Math.max(tall && !me ? 13 : 17, Math.min(me ? 40 : 27, b.w * (me ? (tall ? 0.105 : 0.05) : tall ? 0.045 : 0.034)));
    const beside = !me && Math.abs(x) > Math.abs(y) * 1.6; // at an end of the table
    const pull = beside ? 0.62 : 0.7;
    const way = beside && x < 0 ? -1 : 1; // the cup is put down behind the dice, never in front of them
    return { x: b.x + x * pull, y: b.y + y * pull, u: [(-y / l) * way, (x / l) * way], out: [x / l, y / l], size, me };
  }

  _inCup(el, cup) {
    const s = this._spread(cup);
    const dice = [...cup.querySelectorAll('.die')];
    const i = dice.indexOf(el);
    const n = dice.length;
    const across = Math.min(n, s.me ? 5 : 3); // in rows, a little untidy
    const row = Math.floor(i / across);
    const col = (i % across) - (Math.min(across, n - row * across) - 1) / 2;
    const step = s.size * 1.42;
    const jog = (hashed(i, n) - 0.5) * s.size * 0.24;
    const [ux, uy] = [1, 0];
    return { x: s.x + col * step * ux + (s.me ? 0 : 0), y: s.y - row * step + jog + (s.me ? 6 : step * 0.4) + col * step * uy, w: s.size, h: s.size };
  }

  /** The cup itself: over the dice while they're secret, set down beside them once they've been shown. */
  _cup(el, seen) {
    const dice = el.querySelectorAll('.die');
    if (!dice.length || !el.offsetParent) return;
    const id = el;
    seen.add(id);
    const s = this._spread(el);
    const hidden = !s.me && [...dice].every((d) => d.classList.contains('blank'));
    let c = this.twins.get(id);
    if (!c) {
      const node = this.kit.cup();
      this.scene.add(node);
      c = { node, leave: () => { node.removeFromParent(); this.draw(); } };
      this.twins.set(id, c);
    }
    const w = s.size * (s.me ? 2.1 : 3.3);
    const to = hidden ? [s.x, s.y, 0.4, 0] : s.me ? (this.size.h > this.size.w ? [s.x + s.size * 2.9, s.y + s.size * 2.4, 0.4, 0] : [s.x + s.size * 5.2, s.y - 8, 0.4, 0]) : [s.x + s.u[0] * w * 1.05 - s.out[0] * 6, s.y + s.u[1] * w * 1.05 + (Math.abs(s.u[0]) > 0.5 ? 0 : w * 0.2), 0.4, 0];
    const rolling = [...dice].some((d) => d.classList.contains('roll')) || el.classList.contains('rolling') || !!el.closest('.rolling');
    const key = `${to.map(Math.round)}|${Math.round(w)}|${dice.length > 0}`;
    const roll = rolling && c.rolled !== dice[0];
    if (key === c.key && !roll) return;
    const from = c.key ? c.node.position.clone() : null;
    c.key = key;
    c.node.scale.setScalar(w);
    this.moves.delete(c.go);
    if (roll) { // shaken, then slammed down
      c.rolled = dice[0];
      c.go = this.move(760, (t) => {
        const up = Math.sin(Math.PI * Math.min(1, t * 1.18)) ** 0.7;
        const j = t < 0.72 ? 1 : 0;
        c.node.position.set(to[0] + j * Math.sin(t * 58) * w * 0.12, to[1] + j * Math.cos(t * 47) * w * 0.09, to[2] + (t < 0.85 ? up : 0) * w * 0.9);
        c.node.rotation.set(j * Math.sin(t * 52) * 0.2, j * Math.cos(t * 61) * 0.24, t * 2);
      });
      return;
    }
    if (!from) { c.node.position.set(...to.slice(0, 3)); return; }
    c.go = this.move(620, (t) => { // lifted off and put down beside them
      const k = swing(t);
      c.node.position.set(from.x + (to[0] - from.x) * k, from.y + (to[1] - from.y) * k, to[2] + Math.sin(Math.PI * t) * w * 1.25);
      c.node.rotation.set(Math.sin(Math.PI * t) * 0.5, 0, c.node.rotation.z);
    });
  }

  /** Every card on the page that should be a real one. */
  _cards(seen) {
    const four = !!storage.get('felt.fourColor', false);
    const nth = new Map();
    for (const [sel, how] of Object.entries(this.opts.cards)) for (const el of this.host.querySelectorAll(sel)) {
      if (!el.offsetParent) continue;
      if (!el.classList.contains('is3d')) el.classList.add('is3d');
      if (el.classList.contains('back') && el.closest('.seat.folded')) continue; // thrown in
      const home = el.closest('.seat, .board, [data-cards]') || el.parentElement;
      home.fxId ||= `h${++uid}`;
      const i = nth.get(home) || 0;
      nth.set(home, i + 1);
      const id = `card:${home.fxId}:${i}`;
      seen.add(id);
      let twin = this.twins.get(id);
      const code = codeOf(el);
      if (twin && twin.code && twin.code !== code) { twin.leave(); this.twins.delete(id); twin = null; } // a different card altogether
      if (!twin) { twin = new Card(this, how, i, this.twins.size); this.twins.set(id, twin); }
      twin.put(el, code, four, i, home);
    }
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

let uid = 0;
const SUIT = /(?:^| )([shdc])(?= |$)/;
/** What card an element shows: 'Ah', or '' if it's face down. */
const codeOf = (el) => { if (el.classList.contains('back')) return ''; const s = el.className.match(SUIT)?.[1]; const r = el.querySelector('.rk')?.textContent.trim().replace(/[^0-9AKQJ]/g, ''); return s && r ? (r === '10' ? 'T' : r) + s : ''; };

// ------------------------------------------------------------------- twins
/** A real card. It's dealt from across the table, turns over when it's shown, and rises when it wins. */
class Card {
  constructor(view, how, i, n) {
    this.v = view;
    this.how = how;
    this.node = new T.Group();
    view.scene.add(this.node);
    this.delay = Math.min(6, n % 7) * 45;
  }

  put(el, code, four, i, home) {
    const { v } = this;
    const cls = el.classList;
    const [hl, dim] = [cls.contains('hl') || cls.contains('win'), cls.contains('dim') || !!el.closest('.lose, .bust, .surrender')];
    const w = this._where(el, i, home, code, hl);
    const key = [code, four, dim, hl, Math.round(w.x), Math.round(w.y), Math.round(w.z), w.turn.toFixed(2), w.tip.toFixed(2), Math.round(w.w)].join('|');
    if (key === this.key) return;
    this.key = key;
    const fresh = !this.mesh;
    if (!this.mesh || Math.abs(this.w - w.w) > 0.6) {
      const old = this.mesh;
      this.mesh = v.kit.card(w.w, code, four);
      this.w = w.w;
      this.halo = new T.Mesh(v.kit.once('halo-geo', () => new T.PlaneGeometry(1, 1)), v.kit.once('halo', () => new T.MeshBasicMaterial({ color: v.kit.c.gold.clone().multiplyScalar(2.2), transparent: true, opacity: 0.55, map: glow(), depthWrite: false })));
      this.halo.scale.set(w.w * 1.62, w.w * 2.02, 1);
      this.halo.position.z = -1.2;
      if (old) this.node.clear();
      this.node.add(this.mesh, this.halo);
    }
    this.mesh.material = v.kit.cardSkin(code, four, dim);
    this.halo.visible = hl;
    const flip = !fresh && !this.code && code;
    const faceDown = !code;
    this.code = code;
    const to = { x: w.x, y: w.y, z: w.z, turn: w.turn, tip: w.tip };
    const from = this.at || to;
    this.at = to;
    v.moves.delete(this.go);
    const set = (x, y, z, turn, tip, roll) => { this.node.position.set(x, y, z); this.node.rotation.set(tip, 0, turn, 'ZXY'); this.mesh.rotation.y = roll; };
    if (fresh) { // from the dealer's side, spinning
      const b = v.size;
      const [sx, sy] = [b.x + (Math.random() - 0.5) * 30, b.y + b.h * 0.46];
      this.go = v.move(560, (t) => { const e = ease(t); set(sx + (to.x - sx) * e, sy + (to.y - sy) * e, to.z + 26 * Math.sin(Math.PI * e) + 4 * (1 - e), to.turn + 4.6 * (1 - e), to.tip * e, faceDown ? Math.PI : Math.PI * (1 - swing(Math.max(0, Math.min(1, t * 2.1 - 1.1))))); this.node.visible = t > 0; }, { delay: this.delay });
      return;
    }
    this.node.visible = true; // it may have been called back before it was even dealt
    const ms = flip ? 520 : 380;
    this.go = v.move(ms, (t) => { const k = swing(t); set(from.x + (to.x - from.x) * k, from.y + (to.y - from.y) * k, from.z + (to.z - from.z) * k + (flip ? Math.sin(Math.PI * t) * this.w * 0.62 : 0), from.turn + (to.turn - from.turn) * k, from.tip + (to.tip - from.tip) * k, faceDown ? Math.PI : flip ? Math.PI * (1 - k) : 0); }, { delay: flip ? i * 90 : 0 });
  }

  /** Where it belongs, how it's turned, how far it's tipped up towards you, and its width. */
  _where(el, i, home, code, hl) {
    const { v } = this;
    const b = v.size;
    if (this.how === 'seat') {
      const p = v.measure(home);
      const n = el.parentElement.children.length;
      const side = i - (n - 1) / 2;
      if (home.classList.contains('me')) { // held up in front of you
        const w = Math.min(el.offsetWidth * 1.32, b.h * 0.25);
        return { x: p.x + side * w * 0.88, y: p.y + w * 0.86, z: w * 0.66 + (hl ? 10 : 0), turn: -side * 0.1, tip: v.tilt * 0.94, w };
      }
      const [x, y] = [p.x - b.x, p.y - b.y];
      const show = !!code;
      const w = Math.max(22, Math.min(46, b.w * 0.052)) * (show ? 1.22 : 1);
      const l = Math.hypot(x, y * 1.4) || 1;
      const pull = (show ? 0.64 : 0.7) - (y > 0 ? 0.03 : 0);
      const face = show ? 0 : Math.atan2(-y * 1.35, -x) - Math.PI / 2;
      const [c, s] = [Math.cos(face), Math.sin(face)];
      const off = side * w * (show ? 0.92 : 0.5);
      return { x: b.x + x * pull + c * off - (x / l) * 6, y: b.y + y * pull + s * off, z: 1.4 + i * 0.7 + (hl ? 9 : 0), turn: face - side * (show ? 0.05 : 0.22), tip: 0, w };
    }
    const p = v.measure(el);
    const m = getComputedStyle(el).rotate; // a stylesheet can set one at an angle
    return { x: p.x, y: p.y, z: 1.2 + i * 0.55 + (hl ? 12 : 0), turn: m && m !== 'none' ? (-parseFloat(m) * Math.PI) / 180 : (hashed(i, home.fxId) - 0.5) * 0.045, tip: 0, w: p.w };
  }

  leave() {
    const { v } = this;
    v.moves.delete(this.go);
    const [x, y, z] = this.node.position.toArray();
    const b = v.size;
    v.move(320, (t) => { const k = t * t; this.node.position.set(x + (b.x - x) * k, y + (b.y + b.h * 0.44 - y) * k, z + 5); this.node.rotation.z += 0.05; this.node.scale.setScalar(1 - 0.35 * k); }, { done: () => { this.node.removeFromParent(); v.draw(); } });
  }
}
const hashed = (i, s) => { let h = i * 7 + 3; for (const c of String(s)) h = (h * 31 + c.charCodeAt(0)) % 997; return h / 997; };
let glowMap = null;
const glow = () => (glowMap ||= paint(64, 90, (x, W, H) => { const g = x.createRadialGradient(W / 2, H / 2, 6, W / 2, H / 2, W * 0.62); g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.55, 'rgba(255,255,255,.55)'); g.addColorStop(1, 'rgba(255,255,255,0)'); x.fillStyle = g; x.fillRect(0, 0, W, H); }));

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
    this.disc = view.kit.disc(el.textContent.trim() || 'D', getComputedStyle(el).getPropertyValue('--card').trim(), '#2a2422');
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
    const base = Math.max(...[-1, 0, 1].map((k) => this.v.height(box.x + k * r, box.y)));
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
    let row = 0;
    let high = 0;
    let last = coins[0];
    this.list.forEach((m, i) => {
      if (high >= 7 || (coins[i] !== last && high >= 3)) { row++; high = 0; }
      last = coins[i];
      const x = -row * (r * 2 + 1.5) + rnd(-0.7, 0.7);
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

const KINDS = { puck: Puck, tokens: Token, chips: Chips, pile: Pile, dice: Die };
