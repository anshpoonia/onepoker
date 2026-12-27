// The page's half of the tilted camera. A board made of ordinary buttons is laid back in CSS
// exactly as far as js/three/stage.js leans its camera, so the two always line up: the signs lie
// in the world, and a tap still lands on the right one.
//
//   <div host>            perspective
//     <div plane>         leaned back about the middle of the host
//       <div world>       moved and scaled when somebody drags or zooms
import { clamp } from './util.js';
import { simple } from './look.js';

/** How far the camera stands from the middle of a host this big. */
export const distanceFor = (w, h) => Math.round(Math.max(1000, Math.max(w * 0.9, h) * 1.9));

/** Lean a card table back, about the middle of its host. Things marked `up` in the stylesheet stand up again, using --up. */
export function leanTable(host, table, degrees, up = 0) {
  const tilt = simple() ? 0 : (degrees * Math.PI) / 180;
  const d = distanceFor(host.clientWidth, host.clientHeight);
  host.style.perspective = tilt ? `${d}px` : '';
  table.style.transform = tilt ? `rotateX(${tilt}rad)${up ? ` translateY(${-up}px)` : ''}` : '';
  host.style.setProperty('--up', `${-tilt}rad`);
  host.classList.toggle('leaning', !!tilt);
  table.lean = { tilt, distance: d, up: tilt ? up : 0 };
}

/** The biggest square that fits a host once it's leaning, and how far up the plane to slide it so the near and far edges leave the same margin. */
export function leanSquare(host, degrees, margin = 10) {
  const [w, h] = [host.clientWidth, host.clientHeight];
  const [t, d] = [(degrees * Math.PI) / 180, distanceFor(w, h)];
  const [s, c, e] = [Math.sin(t), Math.cos(t), h / 2 - margin];
  let [near, far] = [(e * d) / (c * d + e * s), (e * d) / (c * d - e * s)];
  const wide = ((near + far) * d) / (d - near * s);
  const k = Math.min(1, (w - margin * 2) / wide);
  [near, far] = [near * k, far * k];
  return { size: Math.floor(near + far), up: (far - near) / 2 };
}

export class Lens {
  /**
   * `box`: how big the board is, before zooming. `tilt`: how far it leans, in degrees.
   * `depth`: parts of the board can stand up or be lifted with CSS (translateZ, and rotateX(var(--up)) to face you).
   * `room`: what covers the edges of the host: { top, right, bottom, left } in pixels, or a function giving that.
   */
  constructor(host, world, { box, tilt = 34, most = 2.6, first = null, room = null, depth = false, change = () => {} }) {
    Object.assign(this, { host, world, box, most, first, room, depth, change });
    this.lean = (tilt * Math.PI) / 180;
    this.plane = document.createElement('div');
    this.plane.className = 'lens-plane';
    world.replaceWith(this.plane);
    this.plane.append(world);
    if (depth) this.plane.style.transformStyle = world.style.transformStyle = 'preserve-3d';
    this.pointers = new Map();
    this.view = null;
    this.on = (e, f, o) => host.addEventListener(e, f, o);
    this.on('pointerdown', (e) => this._down(e));
    this.on('pointermove', (e) => this._move(e));
    for (const e of ['pointerup', 'pointercancel', 'pointerleave']) this.on(e, (x) => this._up(x));
    this.on('wheel', (e) => this._wheel(e), { passive: false });
    this.layout();
  }

  get tilt() { return simple() ? 0 : this.lean; }
  get size() { return { w: this.host.clientWidth, h: this.host.clientHeight }; }
  get distance() { const { w, h } = this.size; return distanceFor(w, h); }
  get pad() { const r = typeof this.room === 'function' ? this.room() : this.room; return { top: 0, right: 0, bottom: 0, left: 0, ...r }; }

  /** Where a point on the leaned plane (from its top left) is seen in the host, and how big things are there. */
  seen(x, y) {
    const { w, h } = this.size;
    const [s, c, d] = [Math.sin(this.tilt), Math.cos(this.tilt), this.distance];
    const [X, Y] = [x - w / 2, y - h / 2];
    const k = d / (d - Y * s);
    return { x: w / 2 + X * k, y: h / 2 + Y * c * k, k };
  }

  /** The other way: a point in the host → the plane. */
  under(x, y) {
    const { w, h } = this.size;
    const [s, c, d] = [Math.sin(this.tilt), Math.cos(this.tilt), this.distance];
    const [sx, sy] = [x - w / 2, y - h / 2];
    const Y = (sy * d) / (d * c + sy * s);
    return { x: w / 2 + (sx * (d - Y * s)) / d, y: h / 2 + Y };
  }

  /** The view that shows the whole board inside whatever isn't covered. */
  whole() {
    const { w, h } = this.size;
    const p = this.pad;
    let [lo, hi] = [0.05, 4];
    const box = this.box;
    const place = (k) => { // sit it so the far and near edges leave the same margin
      let y = (h - box.h * k) / 2;
      let x = (w - box.w * k) / 2;
      for (let i = 0; i < 12; i++) {
        const t = this.seen(w / 2, y).y - p.top;
        const b = h - p.bottom - this.seen(w / 2, y + box.h * k).y;
        y += (b - t) * 0.5;
        const l = this.seen(x, y + box.h * k).x - p.left;
        const r = w - p.right - this.seen(x + box.w * k, y + box.h * k).x;
        x += (r - l) * 0.5;
      }
      return { k, x, y };
    };
    const fits = (v) => this.seen(w / 2, v.y).y >= p.top - 1 && this.seen(v.x, v.y + box.h * v.k).x >= p.left - 1 && this.seen(v.x + box.w * v.k, v.y + box.h * v.k).x <= w - p.right + 1;
    for (let i = 0; i < 18; i++) { const mid = (lo + hi) / 2; if (fits(place(mid))) lo = mid; else hi = mid; }
    return place(lo);
  }

  /** Keep some of the board on screen. */
  settle(v) {
    const { w, h } = this.size;
    const p = this.pad;
    const [mw, mh] = [this.box.w * v.k, this.box.h * v.k];
    const [mx, my] = [p.left + (w - p.left - p.right) / 2, p.top + (h - p.top - p.bottom) / 2];
    const { x: cx, y: cy } = this.under(mx, my);
    v.x = clamp(v.x, cx - mw * 1.02, cx + mw * 0.02);
    v.y = clamp(v.y, cy - mh * 1.02 - (this.slack || 0), cy + mh * 0.02);
    return v;
  }

  layout() {
    const { w, h } = this.size;
    if (w < 40 || h < 40) return;
    const key = `${w}x${h}|${this.tilt}|${Object.values(this.pad).map(Math.round).join()}`;
    if (key === this.key) return;
    const was = this.last;
    this.key = key;
    this.last = { w, h };
    this.host.style.perspective = this.tilt ? `${this.distance}px` : '';
    this.plane.style.transform = this.tilt ? `rotateX(${this.lean}rad)` : '';
    this.host.style.setProperty('--up', `${-this.tilt}rad`);
    const showing = !this.view || !this.moved || this.view.k <= this.fit * 1.01;
    const all = this.whole();
    this.fit = all.k;
    if (showing) { this.stop(); this.view = this.first?.(all, this) || all; } else if (was) this.view = this.settle({ ...this.view, x: this.view.x + (w - was.w) / 2, y: this.view.y + (h - was.h) / 2 });
    this.apply();
  }

  apply() {
    const v = this.view;
    if (!v) return;
    this.world.style.transform = this.depth ? `translate3d(${v.x}px, ${v.y}px, 0) scale3d(${v.k}, ${v.k}, ${v.k})` : `translate(${v.x}px, ${v.y}px) scale(${v.k})`;
    this.change(v);
  }

  zoom(k, x = this.size.w / 2, y = this.size.h / 2) {
    const v = this.view;
    const to = clamp(k, this.fit * 0.9, this.most);
    const f = to / v.k;
    const q = this.under(x, y);
    this.view = this.settle({ k: to, x: q.x - (q.x - v.x) * f, y: q.y - (q.y - v.y) * f });
    this.moved = true;
    this.apply();
  }

  /** Glide to a view, or back to the whole board. */
  glide(goal = this.whole(), ms = 420) {
    const from = { ...this.view };
    const t0 = performance.now();
    this.stop();
    const step = (now) => {
      const t = Math.min(1, (now - t0) / ms);
      const e = 1 - (1 - t) ** 3;
      this.view = { k: from.k + (goal.k - from.k) * e, x: from.x + (goal.x - from.x) * e, y: from.y + (goal.y - from.y) * e };
      this.apply();
      if (t < 1) this.raf = requestAnimationFrame(step);
    };
    this.raf = requestAnimationFrame(step);
  }

  stop() { cancelAnimationFrame(this.raf); }

  /** Where a point of the board is seen in the host now. */
  spot(p) { return this.seen(this.view.x + p[0] * this.view.k, this.view.y + p[1] * this.view.k); }

  /** Bring a point of the board into the part that isn't covered, if it's outside it. `cover`: how much of the bottom something hides. */
  show(p, cover = 0) {
    if (!this.view || !p || this.pointers.size) return;
    const { w, h } = this.size;
    const pad = this.pad;
    const q = this.spot(p);
    const [l, r, t, b] = [pad.left + 50, w - pad.right - 50, pad.top + 60, h - pad.bottom - cover - 56];
    if (q.x > l && q.x < r && q.y > t && q.y < b) return;
    const to = this.under(clamp(q.x, l + 20, Math.max(l + 20, r - 20)), clamp(q.y, t + 10, Math.max(t + 10, b - 10)));
    const at = { x: this.view.x + p[0] * this.view.k, y: this.view.y + p[1] * this.view.k };
    this.slack = cover ? h : this.slack;
    this.moved = true;
    this.glide(this.settle({ k: this.view.k, x: this.view.x + to.x - at.x, y: this.view.y + to.y - at.y }));
  }

  _at(e) { const b = this.host.getBoundingClientRect(); return { x: e.clientX - b.left, y: e.clientY - b.top }; }
  _down(e) {
    if (e.target.closest('[data-hold]')) return; // controls that float over the board
    this.pointers.set(e.pointerId, this._at(e));
    if (this.pointers.size === 1) { this.dragged = false; const q = this._at(e); this.grab = { at: q, on: this.under(q.x, q.y), view: { ...this.view } }; }
    if (this.pointers.size === 2) {
      const [a, b] = [...this.pointers.values()];
      this.pinch = { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, k: this.view.k };
      this.dragged = true;
    }
  }
  _move(e) {
    if (!this.pointers.has(e.pointerId)) return;
    const q = this._at(e);
    this.pointers.set(e.pointerId, q);
    if (this.pointers.size === 2 && this.pinch) {
      const [a, b] = [...this.pointers.values()];
      this.zoom(this.pinch.k * Math.hypot(a.x - b.x, a.y - b.y) / this.pinch.d, (a.x + b.x) / 2, (a.y + b.y) / 2);
      return;
    }
    if (!this.dragged && Math.hypot(q.x - this.grab.at.x, q.y - this.grab.at.y) < 8) return;
    this.dragged = true;
    this.stop();
    this.moved = true;
    const to = this.under(q.x, q.y);
    this.view = this.settle({ k: this.grab.view.k, x: this.grab.view.x + to.x - this.grab.on.x, y: this.grab.view.y + to.y - this.grab.on.y });
    this.apply();
  }
  _up(e) {
    this.pointers.delete(e.pointerId);
    if (this.pointers.size < 2) this.pinch = null;
    if (this.pointers.size === 1) { const q = [...this.pointers.values()][0]; this.grab = { at: q, on: this.under(q.x, q.y), view: { ...this.view } }; }
  }
  _wheel(e) {
    if (e.target.closest('[data-hold]')) return;
    e.preventDefault();
    const q = this._at(e);
    this.zoom(this.view.k * Math.exp(-clamp(e.deltaY, -60, 60) * 0.006), q.x, q.y);
  }
  /** True once after a drag, so the tap that ends it isn't taken for a press. */
  tookDrag() { const d = this.dragged; this.dragged = false; return d; }
}
