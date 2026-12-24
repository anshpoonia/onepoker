// The same sky on a plain 2D canvas, for devices without WebGL 2 or for anyone
// who prefers simple graphics. Same methods as scene.js, a lot less spectacle.
const R = [0.24, 0.40, 0.56, 0.72, 0.88];
const STAR = [0.12, 0.29, 0.45];
const SIZE = { ore: 0.026, ice: 0.027, gas: 0.034, throne: 0.038 };
const FILL = { ore: '#c9783f', ice: '#7cc4e6', gas: '#a679dc', throne: '#8790b5' };
const TAU = Math.PI * 2;
const ease = (t) => (t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2);

export class FlatScene {
  constructor(canvas, on) {
    this.canvas = canvas;
    this.on = on;
    this.g = canvas.getContext('2d');
    this.flat = true;
    this.planets = [];
    this.marks = [0, 0, 0, 0, 0];
    this.spokes = 12;
    this.star = { r: STAR[0], gone: 0 };
    this.inset = { l: 0, r: 0, t: 0, b: 0 };
    this.lines = [];
    this.lanes = [];
    this.ways = [];
    this.levels = {};
    this.flights = [];
    this.beams = [];
    this.tweens = new Set();
    this.turn = Math.PI / 2;
    this.act = 0;
    this.time = 0;
    this.last = performance.now();
    this.handlers = {
      pointerup: (e) => { const r = canvas.getBoundingClientRect(); on.tap(this.pick(e.clientX - r.left, e.clientY - r.top)); },
      pointermove: (e) => { if (e.pointerType === 'mouse') { const r = canvas.getBoundingClientRect(); on.hover?.(this.pick(e.clientX - r.left, e.clientY - r.top)); } },
    };
    for (const [k, f] of Object.entries(this.handlers)) canvas.addEventListener(k, f);
    this._loop = this._loop.bind(this);
    this.raf = requestAnimationFrame(this._loop);
  }

  build(worlds, spokes, colors) {
    this.spokes = spokes;
    this.colors = colors;
    this.planets = worlds.map((w) => ({ id: w.id, w, owner: null, ships: 0, structure: null, gone: false, x: 0, y: 0, r: 5 }));
    this.star = { r: STAR[0], gone: 0 };
    this.marks = [0, 0, 0, 0, 0];
    this.lines = [];
    this.lanes = [];
  }

  show(worlds) { for (const w of worlds) this._dress(this.planets[w.id], w.owner, w.ships, w.structure); }
  _dress(p, owner, ships, structure) { Object.assign(p, { owner, ships, structure }); }
  show_off(on) { this.showing = on; }
  setDead(on) { this.star.gone = on ? 1 : 0; }
  faceMark(mark) { this.turn = Math.PI / 2 - (mark / this.spokes) * TAU; }
  recenter() {}
  focus(levels) { this.levels = levels; }
  setLines(l) { this.lines = l; }
  setLanes(l) { this.lanes = l; }
  hintTurns(ways, color) { this.ways = ways; this.wayColor = color; }
  setInset(i) { Object.assign(this.inset, i); }

  resize() {
    const d = Math.min(2, devicePixelRatio || 1), w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    if (!w || !h || (w === this.w && h === this.h && d === this.d)) return;
    Object.assign(this, { w, h, d });
    this.canvas.width = w * d;
    this.canvas.height = h * d;
    this.step(0);
    this._draw(); // resizing wipes the canvas
  }

  tween(ms, fn) {
    let stop;
    const t = { t: 0, ms: Math.max(1, ms), fn };
    const p = new Promise((r) => { stop = r; });
    t.stop = stop;
    this.tweens.add(t);
    p.cancel = () => { this.tweens.delete(t); stop(); };
    return p;
  }

  glide(marks, burned, ms = 900) {
    const from = [...this.marks], r0 = this.star.r, r1 = STAR[Math.min(burned, 2)];
    this.skyTween?.cancel();
    return (this.skyTween = this.tween(ms, (t) => {
      const e = ease(t);
      marks.forEach((m, i) => { this.marks[i] = from[i] + (m - from[i]) * e; });
      this.star.r = r0 + (r1 - r0) * e;
      for (const p of this.planets) p.gone = p.w.orbit < burned && t > 0.6;
    }));
  }

  async play(R_, info) {
    const id = ++this.act, live = () => id === this.act && !this.dead, wait = (ms) => (live() ? this.tween(ms, () => {}) : null), P = this.planets, b = R_.before;
    P.forEach((p, i) => this._dress(p, ...b.worlds[i]));
    this.lines = [];
    this.lanes = [];
    this.ways = [];
    await this.glide(b.turned, b.burned, 300);
    if (R_.harvest.length + R_.drips.length && live()) {
      this.on.caption('Harvest', 'harvest');
      for (const [, w, r, n] of [...R_.drips.map((x) => [...x, 1]), ...R_.harvest]) this.on.note(w, `+${n} ${r}`, `res-${r}`);
      await wait(1100);
    }
    if (R_.forge.length + R_.raise.length && live()) {
      this.on.caption('Forge & raise', 'forge');
      for (const [s, w, n] of R_.forge) { if (P[w].ships >= 0 && n > 0) P[w].ships += n; this.on.note(w, n < 0 ? 'ships' : `+${n} ship${n > 1 ? 's' : ''}`, `s${s}`); }
      for (const [s, w, k] of R_.raise) { P[w].structure = k; this.on.note(w, info.structures[k], `s${s}`); }
      await wait(1100);
    }
    if (R_.moves.length && live()) {
      this.on.caption('Fleets sail', 'sail');
      this.flights = R_.moves.map(([s, a, c, n]) => ({ a, c, color: this.colors[s], t: 0, s, n }));
      for (const [, a, , n] of R_.moves) if (P[a].ships > 0 && n > 0) P[a].ships -= n;
      await this.tween(1200, (t) => { for (const f of this.flights) f.t = ease(t); });
      const fights = new Set(R_.battles.map((x) => x.world));
      for (const f of this.flights) if (!fights.has(f.c)) { const p = P[f.c], had = p.owner === f.s ? p.ships : 0; this._dress(p, f.s, had < 0 || f.n < 0 ? -1 : had + f.n, p.structure); }
      this.flights = [];
      for (const f of R_.battles) {
        if (!live()) return;
        this.on.caption('Battle', 'battle');
        this._dress(P[f.world], f.winner, f.left, P[f.world].structure);
        this.on.battle(f);
        await wait(650);
      }
    }
    if (!live()) return;
    this.on.caption('The heavens turn', 'turn');
    const sky = b.turned.map((t, o) => t + info.drift[o] + R_.spin[o]);
    await this.glide(sky, b.burned, 1700);
    if (R_.lines.length && live()) this.on.caption(R_.final ? 'The final conjunction' : 'Conjunction', 'line');
    for (const l of R_.lines) {
      const pts = Object.entries(l.points).sort((x, y) => y[1] - x[1]);
      if (!live() || !pts.length) continue;
      const w = P[l.worlds[0]].w;
      this.beams = [{ mark: w.mark + this.marks[w.orbit], color: this.colors[pts[0][0]], power: 1.4 }];
      for (const [s, p] of pts) this.on.tally(Number(s), p);
      this.on.note(l.worlds[l.worlds.length - 1], pts.map(([s, p]) => `<i class="s${s}">+${p}</i>`).join(' '), 'points');
      await wait(700);
    }
    this.beams = [];
    if (R_.burned.length && live()) {
      this.on.caption('The star swells', 'burn');
      await this.glide(sky, b.burned + 1, 1500);
    }
    if (R_.final && live()) { this.on.caption('The star dies', 'burn'); await wait(1200); this.star.gone = 1; await wait(600); }
    if (live()) this.on.caption(null);
  }

  skip() {
    this.act++;
    for (const t of [...this.tweens]) { t.fn(1); this.tweens.delete(t); t.stop(); }
    this.flights = [];
    this.beams = [];
    this.on.caption(null);
  }

  project(id) { const p = this.planets[id]; return { x: p.x, y: p.y, r: p.r, behind: false }; }
  pick(x, y) {
    let best = null;
    for (const p of this.planets) { const d = Math.hypot(p.x - x, p.y - y); if (!p.gone && d < Math.max(24, p.r + 6) && (!best || d < best.d)) best = { d, id: p.id }; }
    return best ? best.id : null;
  }

  _loop(now) {
    if (this.dead) return;
    this.raf = requestAnimationFrame(this._loop);
    if (!this.w || document.hidden || now - this.last < 24) return;
    const dt = Math.min(0.1, (now - this.last) / 1000);
    this.last = now;
    this.step(dt);
    this._draw();
    this.on.frame();
  }

  step(dt) {
    this.time += dt;
    for (const t of [...this.tweens]) { t.t += dt * 1000; t.fn(Math.min(1, t.t / t.ms)); if (t.t >= t.ms) { this.tweens.delete(t); t.stop(); } }
    if (this.showing) for (let o = 0; o < 5; o++) this.marks[o] += dt * 0.08 * (3 - o);
    const I = this.inset, w = this.w - I.l - I.r, h = this.h - I.t - I.b;
    this.S = Math.max(60, Math.min(w, h) / 2 - 8);
    this.cx = I.l + w / 2;
    this.cy = I.t + h / 2;
    for (const p of this.planets) {
      const a = ((p.w.mark + this.marks[p.w.orbit]) / this.spokes) * TAU + this.turn, r = R[p.w.orbit] * this.S;
      p.x = this.cx + Math.cos(a) * r;
      p.y = this.cy + Math.sin(a) * r;
      p.r = Math.max(5, SIZE[p.w.kind] * this.S);
    }
  }

  _draw() {
    const { g, S, cx, cy, d } = this;
    g.setTransform(d, 0, 0, d, 0, 0);
    g.fillStyle = '#07080f';
    g.fillRect(0, 0, this.w, this.h);
    const glow = g.createRadialGradient(cx, cy, 0, cx, cy, S * 0.9);
    glow.addColorStop(0, 'rgba(255,150,60,.28)');
    glow.addColorStop(1, 'rgba(255,120,60,0)');
    g.fillStyle = glow;
    g.fillRect(0, 0, this.w, this.h);
    R.forEach((r, i) => {
      g.strokeStyle = this.ways[i] ? this.wayColor : 'rgba(140,160,220,.28)';
      g.lineWidth = this.ways[i] ? 2.5 : 1;
      g.beginPath();
      g.arc(cx, cy, r * S, 0, TAU);
      g.stroke();
    });
    for (const l of [...this.lines, ...this.beams]) {
      const a = (l.mark / this.spokes) * TAU + this.turn;
      g.strokeStyle = l.color;
      g.globalAlpha = Math.min(1, 0.35 + l.power * 0.4);
      g.lineWidth = 3 + l.power * 2;
      g.beginPath();
      g.moveTo(cx, cy);
      g.lineTo(cx + Math.cos(a) * S * 0.98, cy + Math.sin(a) * S * 0.98);
      g.stroke();
      g.globalAlpha = 1;
    }
    for (const l of this.lanes) {
      const a = this.planets[l.from], b = this.planets[l.to];
      g.strokeStyle = l.color;
      g.globalAlpha = l.mode ? 1 : 0.4;
      g.lineWidth = l.mode ? 3 : 1.5;
      g.setLineDash(l.mode ? [] : [4, 5]);
      g.beginPath();
      g.moveTo(a.x, a.y);
      g.lineTo(b.x, b.y);
      g.stroke();
      g.setLineDash([]);
      g.globalAlpha = 1;
    }
    g.fillStyle = this.star.gone ? '#dfe9ff' : this.star.r > 0.35 ? '#ff6a3a' : '#ffc45a';
    g.beginPath();
    g.arc(cx, cy, (this.star.gone ? 0.02 : this.star.r) * S, 0, TAU);
    g.fill();
    for (const p of this.planets) {
      if (p.gone) continue;
      g.fillStyle = FILL[p.w.kind];
      g.beginPath();
      g.arc(p.x, p.y, p.r, 0, TAU);
      g.fill();
      const lv = this.levels[p.id] || 0;
      if (p.owner != null || lv) {
        g.strokeStyle = p.owner != null ? this.colors[p.owner] : '#fff';
        g.lineWidth = 2 + lv;
        g.beginPath();
        g.arc(p.x, p.y, p.r + 3 + lv, 0, TAU);
        g.stroke();
      }
    }
    for (const f of this.flights) {
      const a = this.planets[f.a], b = this.planets[f.c];
      g.fillStyle = f.color;
      g.beginPath();
      g.arc(a.x + (b.x - a.x) * f.t, a.y + (b.y - a.y) * f.t, 5, 0, TAU);
      g.fill();
    }
  }

  dispose() {
    this.dead = true;
    cancelAnimationFrame(this.raf);
    for (const t of this.tweens) t.stop();
    for (const [k, f] of Object.entries(this.handlers)) this.canvas.removeEventListener(k, f);
  }
}
