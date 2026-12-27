// Moving about on a board that's bigger than the screen: drag, pinch, wheel, and gliding to a place.
// The board is an ordinary flat part of the page, moved and scaled in CSS; the 3D scene behind it
// is given the same `view`, so the two are always in step.
//
//   <div host>            the window onto it
//     <div world>         moved and scaled when somebody drags or zooms
import { clamp } from './util.js';

export class Lens {
  /**
   * `box`: how big the board is, before zooming.
   * `room`: what covers the edges of the host: { top, right, bottom, left } in pixels, or a function giving that.
   */
  constructor(host, world, { box, most = 2.6, first = null, room = null, change = () => {} }) {
    Object.assign(this, { host, world, box, most, first, room, change });
    world.style.transformOrigin = '0 0';
    this.pointers = new Map();
    this.view = null;
    this.on = (e, f, o) => host.addEventListener(e, f, o);
    this.on('pointerdown', (e) => this._down(e));
    this.on('pointermove', (e) => this._move(e));
    for (const e of ['pointerup', 'pointercancel', 'pointerleave']) this.on(e, (x) => this._up(x));
    this.on('wheel', (e) => this._wheel(e), { passive: false });
    this.layout();
  }

  get size() { return { w: this.host.clientWidth, h: this.host.clientHeight }; }
  get pad() { const r = typeof this.room === 'function' ? this.room() : this.room; return { top: 0, right: 0, bottom: 0, left: 0, ...r }; }

  /** The view that shows the whole board inside whatever isn't covered. */
  whole() {
    const { w, h } = this.size;
    const p = this.pad;
    const k = Math.min((w - p.left - p.right) / this.box.w, (h - p.top - p.bottom) / this.box.h);
    return { k, x: p.left + (w - p.left - p.right - this.box.w * k) / 2, y: p.top + (h - p.top - p.bottom - this.box.h * k) / 2 };
  }

  /** Keep some of the board on screen. */
  settle(v) {
    const { w, h } = this.size;
    const p = this.pad;
    const [mw, mh] = [this.box.w * v.k, this.box.h * v.k];
    const [cx, cy] = [p.left + (w - p.left - p.right) / 2, p.top + (h - p.top - p.bottom) / 2];
    v.x = clamp(v.x, cx - mw * 1.02, cx + mw * 0.02);
    v.y = clamp(v.y, cy - mh * 1.02 - (this.slack || 0), cy + mh * 0.02);
    return v;
  }

  layout() {
    const { w, h } = this.size;
    if (w < 40 || h < 40) return;
    const key = `${w}x${h}|${Object.values(this.pad).map(Math.round).join()}`;
    if (key === this.key) return;
    const was = this.last;
    this.key = key;
    this.last = { w, h };
    const showing = !this.view || !this.moved || this.view.k <= this.fit * 1.01;
    const all = this.whole();
    this.fit = all.k;
    if (showing) { this.stop(); this.view = this.first?.(all, this) || all; } else if (was) this.view = this.settle({ ...this.view, x: this.view.x + (w - was.w) / 2, y: this.view.y + (h - was.h) / 2 });
    this.apply();
  }

  apply() {
    const v = this.view;
    if (!v) return;
    this.world.style.transform = `translate(${v.x}px, ${v.y}px) scale(${v.k})`;
    this.world.style.setProperty('--zoom', v.k.toFixed(3)); // so names on the board can stay big enough to read
    this.change(v);
  }

  zoom(k, x = this.size.w / 2, y = this.size.h / 2) {
    const v = this.view;
    const to = clamp(k, this.fit * 0.9, this.most);
    const f = to / v.k;
    this.view = this.settle({ k: to, x: x - (x - v.x) * f, y: y - (y - v.y) * f });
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
  spot(p) { return { x: this.view.x + p[0] * this.view.k, y: this.view.y + p[1] * this.view.k, k: 1 }; }

  /** Bring a point of the board into the part that isn't covered, if it's outside it. `cover`: how much of the bottom something hides. */
  show(p, cover = 0) {
    if (!this.view || !p || this.pointers.size) return;
    const { w, h } = this.size;
    const pad = this.pad;
    const q = this.spot(p);
    const [l, r, t, b] = [pad.left + 50, w - pad.right - 50, pad.top + 60, h - pad.bottom - cover - 56];
    if (q.x > l && q.x < r && q.y > t && q.y < b) return;
    const to = { x: clamp(q.x, l + 20, Math.max(l + 20, r - 20)), y: clamp(q.y, t + 10, Math.max(t + 10, b - 10)) };
    this.slack = cover ? h : this.slack;
    this.moved = true;
    this.glide(this.settle({ k: this.view.k, x: this.view.x + to.x - q.x, y: this.view.y + to.y - q.y }));
  }

  _at(e) { const b = this.host.getBoundingClientRect(); return { x: e.clientX - b.left, y: e.clientY - b.top }; }
  _down(e) {
    if (e.target.closest('[data-hold]')) return; // controls that float over the board
    this.pointers.set(e.pointerId, this._at(e));
    if (this.pointers.size === 1) { this.dragged = false; const q = this._at(e); this.grab = { at: q, view: { ...this.view } }; }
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
    this.view = this.settle({ k: this.grab.view.k, x: this.grab.view.x + q.x - this.grab.at.x, y: this.grab.view.y + q.y - this.grab.at.y });
    this.apply();
  }
  _up(e) {
    this.pointers.delete(e.pointerId);
    if (this.pointers.size < 2) this.pinch = null;
    if (this.pointers.size === 1) { const q = [...this.pointers.values()][0]; this.grab = { at: q, view: { ...this.view } }; }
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
