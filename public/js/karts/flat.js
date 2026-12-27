// House of Karts from above, on a plain 2D canvas: for the flat graphics setting, old
// phones, and anywhere without WebGL. Same interface as three/karts.js.
import { angle, clamp, SHOULDER } from './world.js';
import { paintOf } from './kart.js';

const LOOK = {
  cards: { ground: '#4d1a26', side: '#6d2a38', road: '#3a3233', rail: '#c49a55', line: 'rgba(243,234,219,.45)' },
  study: { ground: '#5c3e2c', side: '#b6a283', road: '#d9cbb0', rail: '#7a6a5c', line: 'rgba(61,90,128,.45)' },
  garden: { ground: '#3e4c33', side: '#6b7050', road: '#8f8776', rail: '#cfc6b0', line: 'rgba(255,255,255,.35)' },
  wheel: { ground: '#3e4e32', side: '#4b2f20', road: '#3a2a22', rail: '#c49a55', line: 'rgba(205,162,86,.5)' },
};
const SUIT = { S: '♠', H: '♥', D: '♦', C: '♣' };

export function drawSuitText(x, s, px, py, size, color) {
  x.fillStyle = color;
  x.font = `${size}px serif`;
  x.textAlign = 'center';
  x.textBaseline = 'middle';
  x.fillText(`${SUIT[s]}\uFE0E`, px, py);
}

/** The road between samples a and b as a shape, `extra` wider than the tarmac. */
export function ribbon(w, a, b, extra = 0) {
  const p = new Path2D();
  const at = (i, s) => { const k = ((i % w.n) + w.n) % w.n; const d = s * (w.w[k] + extra); return [w.x[k] - w.tz[k] * d, w.z[k] + w.tx[k] * d]; };
  p.moveTo(...at(a, -1));
  for (let i = a + 1; i <= b; i++) p.lineTo(...at(i, -1));
  for (let i = b; i >= a; i--) p.lineTo(...at(i, 1));
  p.closePath();
  return p;
}

export class View {
  constructor(host) {
    this.host = host;
    this.canvas = document.createElement('canvas');
    this.canvas.className = 'kt-canvas';
    host.prepend(this.canvas);
    this.x = this.canvas.getContext('2d');
    this.h = 0;
    this.pops = [];
    this.resize();
  }

  resize() {
    this.w = this.host.clientWidth;
    this.tall = this.host.clientHeight;
    this.dpr = Math.min(devicePixelRatio || 1, 2);
    this.canvas.width = Math.max(1, this.w * this.dpr);
    this.canvas.height = Math.max(1, this.tall * this.dpr);
  }

  load(race) {
    if (this.race?.world !== race.world && race.world.kind === 'race') {
      const w = race.world;
      this.layers = [[], []]; // the table-top road, then whatever passes over it
      for (let i = 0; i < w.n; i += 6) {
        const b = Math.min(w.n, i + 6);
        this.layers[w.y[i % w.n] > 4 ? 1 : 0].push([ribbon(w, i, b, SHOULDER + 0.8), ribbon(w, i, b, SHOULDER), ribbon(w, i, b)]);
      }
    }
    this.race = race;
    this.fresh = true;
  }

  cue(name, kart, extra) {
    if (kart && (name === 'hurt' || name === 'block' || name === 'play')) this.pops.push({ x: kart.x, z: kart.z, at: performance.now(), color: name === 'hurt' ? '#ffb06a' : '#ff9aa8', r: name === 'play' ? (extra.suit === 'H' && extra.n === 2 ? 11 : 0) : 4 });
  }

  frame(dt, { mode, target, back }) {
    const { x, race } = this;
    if (!race) return;
    const w = race.world;
    const c = LOOK[w.def.theme];
    const f = clamp(race.alpha ?? 1, 0, 1);
    const pose = (k) => (race.drives(k) ? { x: k.old.x + (k.x - k.old.x) * f, z: k.old.z + (k.z - k.old.z) * f, h: k.old.h + angle(k.h - k.old.h) * f } : k);
    let scale;
    let cx = 0;
    let cz = 0;
    let turn = 0;
    if (mode === 'drive' && target) {
      const p = pose(target);
      if (this.fresh) { this.h = p.h; this.fresh = false; }
      this.h = angle(this.h + angle(p.h - this.h) * Math.min(1, 7 * dt));
      scale = Math.max(this.w / 86, this.tall / 74);
      turn = this.h + Math.PI + (back ? Math.PI : 0);
      const ahead = (this.tall / scale) * 0.13 * (back ? -1 : 1); // more road in front of you than behind
      cx = p.x + Math.sin(this.h) * ahead;
      cz = p.z + Math.cos(this.h) * ahead;
    } else scale = Math.min(this.w / (w.kind === 'race' ? 350 : 170), this.tall / (w.kind === 'race' ? 270 : 170));
    x.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    x.fillStyle = c.ground;
    x.fillRect(0, 0, this.w, this.tall);
    x.translate(this.w / 2, this.tall / 2);
    x.scale(scale, scale);
    x.rotate(turn);
    x.translate(-cx, -cz);
    if (w.kind === 'race') {
      this.road(this.layers[0], c);
      this.marks(w, c, false);
      this.things(race, pose, turn, false);
      this.road(this.layers[1], c);
      this.marks(w, c, true);
      this.things(race, pose, turn, true);
    } else {
      this.table(w, c, race.time);
      this.things(race, pose, turn, null);
    }
    const now = performance.now();
    this.pops = this.pops.filter((p) => {
      const t = (now - p.at) / 420;
      if (t >= 1) return false;
      x.globalAlpha = 1 - t; x.strokeStyle = p.color; x.lineWidth = 0.5; x.beginPath(); x.arc(p.x, p.z, p.r * t, 0, 7); x.stroke(); x.globalAlpha = 1;
      return true;
    });
  }

  road(layer, c) {
    const { x } = this;
    [c.rail, c.side, c.road].forEach((color, k) => {
      x.fillStyle = x.strokeStyle = color;
      x.lineWidth = 0.35; // hides the seams between the pieces
      for (const p of layer) { x.fill(p[k]); x.stroke(p[k]); }
    });
  }

  marks(w, c, high) {
    const { x } = this;
    x.strokeStyle = c.line; x.lineWidth = 0.35;
    x.beginPath();
    for (let i = 0; i < w.n; i += 8) if (w.y[i] > 4 === high) { const a = w.place(i); const b = w.place(i + 4); x.moveTo(a.x, a.z); x.lineTo(b.x, b.z); }
    x.stroke();
    for (const p of w.pads) {
      const a = w.place(p.s, p.d);
      if (a.y > 4 !== high) continue;
      x.save(); x.translate(a.x, a.z); x.rotate(-a.h);
      x.fillStyle = '#7c2836'; x.fillRect(-2.1, -3.2, 4.2, 6.4);
      x.strokeStyle = '#ffdf9e'; x.lineWidth = 0.6;
      for (const y of [-1.8, 0.2, 2.2]) { x.beginPath(); x.moveTo(-1.3, y - 0.8); x.lineTo(0, y + 0.4); x.lineTo(1.3, y - 0.8); x.stroke(); }
      x.restore();
    }
    if (!high) { const a = w.place(0); x.save(); x.translate(a.x, a.z); x.rotate(-a.h); for (let i = -4; i < 4; i++) for (let j = 0; j < 2; j++) { x.fillStyle = (i + j) % 2 ? '#2b2523' : '#f3eadb'; x.fillRect(i * w.w[0] / 4, j - 1, w.w[0] / 4, 1); } x.restore(); }
  }

  table(w, c, t) {
    const { x } = this;
    const disc = (r, color) => { x.fillStyle = color; x.beginPath(); x.arc(0, 0, r, 0, 7); x.fill(); };
    disc(w.radius + 5, c.side);
    disc(w.radius, c.road);
    x.save(); x.rotate(-w.def.turn * t);
    for (let i = 0; i < 37; i++) { x.fillStyle = i === 0 ? '#5f7a48' : i % 2 ? '#8f2c3e' : '#2b2523'; x.beginPath(); x.moveTo(0, 0); x.arc(0, 0, w.def.disc, (i / 37) * 6.2832, ((i + 1) / 37) * 6.2832 + 0.01); x.fill(); }
    disc(14, c.side);
    x.restore();
    x.strokeStyle = c.rail; x.lineWidth = 0.5; for (const r of [w.radius, w.def.disc]) { x.beginPath(); x.arc(0, 0, r, 0, 7); x.stroke(); }
    for (const p of w.posts) { x.fillStyle = p.kind === 'hub' ? '#c49a55' : '#8f2c3e'; x.beginPath(); x.arc(p.x, p.z, p.r, 0, 7); x.fill(); x.strokeStyle = '#f3eadb'; x.lineWidth = 0.4; x.stroke(); }
  }

  things(race, pose, turn, high) {
    const { x } = this;
    const w = race.world;
    const here = (y) => high === null || y > 4 === high;
    const upright = (px, pz, fn) => { x.save(); x.translate(px, pz); x.rotate(-turn); fn(); x.restore(); };
    if (race.cards !== false) w.boxes.forEach((b, i) => {
      if (!here(b.y) || race.boxes[i] > race.time) return;
      upright(b.x, b.z, () => { x.fillStyle = '#f3eadb'; x.fillRect(-0.95, -1.3, 1.9, 2.6); x.fillStyle = '#7c2836'; x.fillRect(-0.7, -1.05, 1.4, 2.1); });
    });
    for (const m of w.movers) { const p = w.moverAt(m, race.time); if (here(p.y)) { x.fillStyle = '#f3eadb'; x.beginPath(); x.arc(p.x, p.z, m.r, 0, 7); x.fill(); x.fillStyle = '#a5303f'; x.beginPath(); x.arc(p.x, p.z, m.r * 0.35, 0, 7); x.fill(); } }
    for (const ch of race.chips.values()) { x.fillStyle = ch.v >= 5 ? '#ffc65c' : '#c94a5c'; x.beginPath(); x.arc(ch.x, ch.z, ch.v >= 5 ? 1.5 : 1, 0, 7); x.fill(); x.strokeStyle = '#f3eadb'; x.lineWidth = 0.25; x.stroke(); }
    for (const s of race.shots.values()) if (here(s.y) && (s.kind === 'trap' || s.kind === 'dart' || s.kind === 'homer')) upright(s.x, s.z, () => { x.fillStyle = 'rgba(243,234,219,.85)'; x.beginPath(); x.arc(0, 0, 1.35, 0, 7); x.fill(); drawSuitText(x, s.kind === 'trap' ? 'C' : 'S', 0, 0.1, 2.3, '#2b2523'); });
    for (const k of race.karts) {
      if (!here(k.q.y)) continue;
      const p = pose(k);
      x.save();
      x.translate(p.x, p.z);
      x.rotate(-(p.h - (k.slide ? k.slide * 0.42 : 0) + (k.hurt > 0 ? k.hurt * 10 : 0)));
      if (k.boost > 0) { x.fillStyle = '#ffcf83'; x.beginPath(); x.moveTo(-0.5, -1.4); x.lineTo(0, -3 - Math.random()); x.lineTo(0.5, -1.4); x.fill(); }
      x.fillStyle = '#221d1d'; for (const [a, b] of [[-1, -1], [0.65, -1], [-1, 0.55], [0.65, 0.55]]) x.fillRect(a, b - 0.2, 0.38, 0.85);
      x.fillStyle = paintOf(k.color); x.beginPath(); x.roundRect(-0.72, -1.45, 1.44, 2.95, 0.5); x.fill();
      x.fillStyle = k.bot ? '#c49a55' : '#f3eadb'; x.beginPath(); x.arc(0, -0.2, 0.42, 0, 7); x.fill();
      if (k.shield > race.time || k.solid > race.time) { x.strokeStyle = '#ff9aa8'; x.lineWidth = 0.3; x.beginPath(); x.arc(0, 0, 2.2, 0, 7); x.stroke(); }
      x.restore();
      upright(p.x, p.z, () => { x.fillStyle = 'rgba(255,250,240,.9)'; x.font = '600 1.5px system-ui, sans-serif'; x.textAlign = 'center'; x.fillText(k.name, 0, -2.7); });
    }
  }

  dispose() { this.canvas.remove(); }
}
