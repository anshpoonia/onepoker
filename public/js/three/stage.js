// The common ground for every 3D view except Sovereign's sky.
//
// One world unit is one CSS pixel, and the floor (z = 0) lines up exactly with the page, so
// anything flat can be placed with ordinary page coordinates. The camera looks straight down
// through a shifted lens, like an architect's: the floor isn't distorted at all, but things that
// stand up show their front. So a board in 3D is exactly where its buttons are, and the buttons
// stay flat and sharp. (A view with nothing on the page to line up with may lean a real camera: `tilt`.)
//
// With `bleed` the picture fills the whole window, behind the panels, and still lines up with its host.
// Nothing is drawn unless something moves. A scene with weather in it (`breeze`) keeps moving, at the
// screen's own speed, until it's been left alone for a while. On a slow device the picture gets a little
// coarser, and then the breeze drops; a view is never torn down and built again.
import * as T from '../vendor/three/three.module.min.js';
import { Air, PARTY } from './air.js';
import { INK, clock, drawInk, forgetNoise, outliner } from './craft.js';
import { MOODS, Paper } from './sky.js';

export { T };

const probe = document.createElement('i');
/** A CSS custom property as a Three colour. */
export function tint(name) {
  probe.style.color = `var(${name})`;
  document.body.appendChild(probe);
  const rgb = getComputedStyle(probe).color.match(/[\d.]+/g).map(Number);
  probe.remove();
  return new T.Color().setRGB(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, T.SRGBColorSpace);
}
export const css = (color) => `#${color.getHexString()}`;

/** How far a leaning camera stands from the middle of a host this big. */
export const distanceFor = (w, h) => Math.round(Math.max(1000, Math.max(w * 0.9, h) * 1.9));

export const ease = (t) => 1 - (1 - t) ** 3;
export const swing = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
export const drop = (t) => (t < 0.62 ? (t / 0.62) ** 2 : 1 - 0.16 * Math.sin(((t - 0.62) / 0.38) * Math.PI));

/** Paint a texture with the 2D canvas. */
export function paint(w, h, fn) {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  fn(c.getContext('2d'), w, h);
  const t = new T.CanvasTexture(c);
  t.colorSpace = T.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}

const LONELY = 40_000; // after this long without anybody touching anything, the breeze drops
const MOST = 3.4e6; // pixels, so a big screen can't sink a small graphics card

export class Stage {
  constructor(host, opts = {}) {
    this.host = host;
    this.opts = opts;
    this.calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.canvas = document.createElement('canvas');
    this.canvas.className = 'stage3d';
    this.canvas.stage = this; // handy from the console
    this.bleed = !!opts.bleed && !opts.above;
    if (this.bleed) document.getElementById('backdrop').append(this.canvas);
    else if (opts.above) host.append(this.canvas); else host.prepend(this.canvas);
    this.gl = new T.WebGLRenderer({ canvas: this.canvas, antialias: true, alpha: !this.bleed, powerPreference: 'high-performance' });
    this.gl.autoClear = false;
    this.gl.shadowMap.enabled = true;
    this.gl.shadowMap.type = T.PCFShadowMap;
    this.gl.shadowMap.autoUpdate = false; // shadows are redrawn when something has moved, not for the breeze
    this.canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); if (!this.dead) opts.lost?.(); });

    this.scene = new T.Scene();
    this.key = new T.DirectionalLight(0xffffff, 1);
    this.key.castShadow = true;
    this.key.shadow.mapSize.set(2048, 2048);
    this.key.shadow.bias = -0.0006;
    this.key.shadow.normalBias = 1.1;
    this.scene.add(this.key, this.key.target);
    this.pen = outliner();
    this.nib = opts.nib || 1.7; // how thick the ink round things is, in CSS pixels
    if (this.bleed) { this.paper = new Paper(); this.scene.add(this.paper); }
    this.cam = new T.PerspectiveCamera();
    this.pan = { x: 0, y: 0 }; // how far a map has been dragged, so the printed dots go along with it
    this.moves = new Set();
    this.tilt = opts.tilt || 0;
    this.sharp = 1;
    this.frame = this.frame.bind(this);
    this.wake = this.wake.bind(this);
    this.setMood(opts.mood || 'lounge');
    this.touched = performance.now();
    if (opts.breeze) for (const e of ['pointermove', 'pointerdown', 'keydown', 'wheel']) addEventListener(e, this.wake, { passive: true });
    this.onWindow = () => this.resize();
    if (this.bleed) addEventListener('resize', this.onWindow);
    this.resize();
  }

  /** The light and the paper: a name from sky.js, or the values themselves. Give it a time to get there gradually. */
  setMood(name, ms = 0) {
    const m = typeof name === 'string' ? MOODS[name] : name;
    if (m === this.mood) return;
    const old = this.mood;
    this.mood = m;
    const c = (x) => new T.Color(x);
    const [lit, shade, dir] = [c(m.lit), c(m.shade), new T.Vector3(...m.from)];
    const paper = this.paper?.material.uniforms;
    const to = [c(m.paper[0]), c(m.paper[1]), c(m.print)];
    if (!old || !ms) {
      this.ink = { lit, shade, vivid: m.vivid };
      this.sun = dir;
      this.paper?.set(m);
      if (this.W) this._light();
      this.draw();
      return;
    }
    const was = { ...this.ink, sun: this.sun.clone(), paper: paper && [paper.uA.value.clone(), paper.uB.value.clone(), paper.uC.value.clone()] };
    this.move(ms, (t) => {
      const k = swing(t);
      this.ink = { lit: was.lit.clone().lerp(lit, k), shade: was.shade.clone().lerp(shade, k), vivid: was.vivid + (m.vivid - was.vivid) * k };
      this.sun = was.sun.clone().lerp(dir, k);
      if (paper) [paper.uA, paper.uB, paper.uC].forEach((u, i) => u.value.lerpColors(was.paper[i], to[i], k));
      this._light();
    });
  }

  /** A real camera: how far it leans (radians) and how far away it is. */
  setLens(tilt, distance) {
    if (this.tilt === tilt && this.distance === distance) return;
    this.tilt = tilt;
    this.distance = distance;
    this.w = 0;
    this.resize();
  }

  resize() {
    const w = this.host.clientWidth;
    const h = this.host.clientHeight;
    if (!w || !h) return;
    let [W, H, left, top] = [w, h, 0, 0];
    if (this.bleed) {
      const b = this.host.getBoundingClientRect();
      [W, H, left, top] = [innerWidth, innerHeight, b.left + (b.width - w) / 2, b.top + (b.height - h) / 2];
    }
    if (w === this.w && h === this.h && W === this.W && H === this.H && left === this.left && top === this.top) return;
    Object.assign(this, { w, h, left, top });
    if (W !== this.W || H !== this.H) { this.W = W; this.H = H; this._size(); }
    const [cx, cy] = [left + w / 2, top + h / 2]; // where the middle of the host is on the canvas: the world's 0, 0
    let near;
    if (this.tilt) {
      const d = this.distance || Math.max(1100, h * 2.4);
      this.far = d;
      this.shift = 0;
      near = d * 0.12;
      this.cam.position.set(0, -Math.sin(this.tilt) * d, Math.cos(this.tilt) * d);
      this.cam.rotation.set(this.tilt, 0, 0);
      const k = near / d;
      this.cam.projectionMatrix.makePerspective(-cx * k, (W - cx) * k, cy * k, -(H - cy) * k, near, d * 9);
      this.cam.far = d * 9;
    } else {
      const far = Math.max(1100, Math.max(w, h) * 1.5) * (this.opts.far || 1); // further away: standing things splay less
      const shift = far * (this.opts.lean ?? 0.5);
      this.far = far;
      this.shift = shift;
      near = far * 0.3;
      const k = near / far;
      this.cam.position.set(0, -shift, far);
      this.cam.rotation.set(0, 0, 0);
      this.cam.projectionMatrix.makePerspective(-cx * k, (W - cx) * k, (cy + shift) * k, (-(H - cy) + shift) * k, near, far * 1.6);
      this.cam.far = far * 1.6;
    }
    this.unit = 1 / this.far;
    this.cam.near = near;
    this.cam.projectionMatrixInverse.copy(this.cam.projectionMatrix).invert();
    this.cam.updateMatrixWorld();
    if (this.paper) { const u = this.paper.material.uniforms; u.uSize.value.set(W, H); u.uAt.value.set(cx / W, 1 - cy / H); }
    this._light();
    this.draw();
  }

  _size() {
    const { W, H } = this;
    const ratio = Math.min(devicePixelRatio || 1, 2, Math.sqrt(MOST / (W * H)));
    this.gl.setPixelRatio(Math.max(0.75, ratio * this.sharp));
    this.gl.setSize(W, H, false);
  }

  _light() {
    const reach = this.reach || Math.hypot(this.W, this.H) * (this.tilt ? 0.66 : 0.52) + 20; // how far from the middle things throw shadows
    const [x, y] = this.bleed && !this.reach ? [this.W / 2 - (this.left + this.w / 2), -(this.H / 2 - (this.top + this.h / 2)) + (this.tilt ? reach * 0.12 : 0)] : [0, 0];
    this.key.target.position.set(x, y, 0);
    this.key.target.updateMatrixWorld();
    this.key.position.copy(this.sun).normalize().multiplyScalar(reach * 1.5).add(this.key.target.position);
    const sc = this.key.shadow.camera;
    sc.left = sc.bottom = -reach;
    sc.right = sc.top = reach;
    sc.near = 1;
    sc.far = reach * 3.2;
    sc.updateProjectionMatrix();
  }

  /** Page position (relative to the host) → world. */
  at(x, y) { return { x: x - this.w / 2, y: this.h / 2 - y }; }

  /** A point on the screen → where that is on the floor. */
  under(x, y) {
    const [sx, sy] = [x - this.left - this.w / 2, y - this.top - this.h / 2];
    if (!this.tilt) return { x: sx, y: -sy };
    const [s, c, d] = [Math.sin(this.tilt), Math.cos(this.tilt), this.far];
    const Y = (-sy * d) / (d * c + sy * s);
    return { x: (sx * (d + Y * s)) / d, y: Y };
  }

  /** The other way, for a point at any height: where in the host it's seen. */
  seen(x, y, z = 0) {
    if (!this.tilt) { const k = this.far / (this.far - z); return { x: this.w / 2 + x * k, y: this.h / 2 - ((y + this.shift) * k - this.shift) }; }
    const [s, c, d] = [Math.sin(this.tilt), Math.cos(this.tilt), this.far];
    const k = d / (d - z * c + y * s);
    return { x: this.w / 2 + x * k, y: this.h / 2 - (y * c + z * s) * k };
  }

  /** The middle of an element, and its real size (even while it's popping in). */
  measure(el) {
    const b = el.getBoundingClientRect();
    const size = { w: el.offsetWidth || b.width, h: el.offsetHeight || b.height };
    if (this.tilt) return { ...this.under(b.left + b.width / 2 + (this.bleed ? 0 : this.left), b.top + b.height / 2), ...size };
    const a = this.host.getBoundingClientRect();
    return { ...this.at(b.left - a.left + b.width / 2, b.top - a.top + b.height / 2), ...size };
  }

  /** Run fn(0…1) over `ms`. Returns a handle that can be cut short. */
  move(ms, fn, { delay = 0, done } = {}) {
    if (this.calm) { fn(1); done?.(); this.draw(); return null; }
    const m = { at: performance.now() + delay, ms, fn, done };
    fn(0);
    this.moves.add(m);
    this.draw();
    return m;
  }

  /** Add something that floats (see air.js). */
  air(style, from, opts, parent = this.scene) {
    if (this.calm) return null;
    const a = new Air(style, from, opts);
    parent.add(a);
    return a;
  }

  /** Confetti from a point, once. */
  party(x, y, z = 40, n = 160, size = 5, parent = this.scene) {
    if (this.calm) return;
    const a = new Air('confetti', { box: [x - 8, y - 8, z, x + 8, y + 8, z], n }, { once: true, life: 3.2, size, scatter: 240, drift: [0, 0, 210], alpha: 1, colors: PARTY });
    parent.add(a);
    this.move(4600, () => {}, { done: () => this.drop(a) });
  }

  /** Ask for a frame. */
  draw() {
    this.stale = true;
    this._ask();
  }

  _ask() {
    if (this.dead || this.raf) return;
    this.raf = requestAnimationFrame(this.frame);
  }

  wake() {
    this.touched = performance.now();
    if (this.opts.breeze && !this.raf && this.breezy) this._ask();
  }

  get breezy() { return this.opts.breeze && !this.calm && !this.still && performance.now() - this.touched < LONELY; }

  frame(now = performance.now()) {
    this.raf = 0;
    if (this.dead || !this.W) return;
    const busy = this.moves.size > 0 || !!this.alive || this.stale;
    this.stale = false;
    if (this.bleed && busy) this.resize(); // whatever has moved it, it's drawn where the page has it now
    this._pace(now);
    if (!this.calm) clock.value = now / 1000;
    const at = performance.now();
    for (const m of [...this.moves]) {
      const t = Math.min(1, Math.max(0, (at - m.at) / m.ms));
      if (at >= m.at) m.fn(t);
      if (t >= 1) { this.moves.delete(m); m.done?.(); }
    }
    this.tick?.(at);
    if (busy || this.shadowy) { this.gl.shadowMap.needsUpdate = true; this.shadowy = false; }
    this.render();
    this.running = !!(this.moves.size || this.alive || this.breezy);
    if (this.running) this._ask();
  }

  /** The picture, and then the ink round things. */
  render() {
    const px = this.gl.getPixelRatio();
    INK.uLit.value.copy(this.ink.lit);
    INK.uShade.value.copy(this.ink.shade);
    INK.uVivid.value = this.ink.vivid;
    INK.uPx.value = px;
    INK.uOrigin.value.set((this.left + this.w / 2 + this.pan.x) * px, (this.H - this.top - this.h / 2 + this.pan.y) * px);
    this.gl.clear();
    this.gl.render(this.scene, this.cam);
    if (this.nib > 0) drawInk(this.gl, this.scene, this.cam, this.pen, this);
  }

  /** Notice when this device can't keep up: a coarser picture first, then no breeze. */
  _pace(now) {
    const gap = now - (this.last || 0);
    this.last = now;
    if (!this.running || gap > 250 || document.hidden) return; // the first after a pause says nothing
    (this.gaps ||= []).push(gap);
    if (this.gaps.length < 50) return;
    const mid = this.gaps.sort((a, b) => a - b)[25];
    this.gaps = [];
    if (mid < 24) return;
    if (this.sharp > 0.5) { this.sharp *= 0.8; this._size(); } else this.still = true;
  }

  /** Free everything under an object (geometries and materials marked `shared` are kept). */
  drop(o) {
    o.removeFromParent();
    o.traverse((n) => {
      if (n.geometry && !n.geometry.userData.shared) n.geometry.dispose();
      for (const m of [n.material].flat()) if (m && !m.userData.shared) { m.map?.dispose(); m.dispose(); }
    });
  }

  dispose() {
    this.dead = true;
    cancelAnimationFrame(this.raf);
    this.moves.clear();
    for (const e of ['pointermove', 'pointerdown', 'keydown', 'wheel']) removeEventListener(e, this.wake);
    removeEventListener('resize', this.onWindow);
    this.scene.traverse((o) => {
      o.geometry?.dispose();
      for (const m of [o.material].flat()) if (m) { m.map?.dispose(); m.dispose(); }
    });
    this.pen.dispose();
    this.kit?.dispose();
    forgetNoise();
    this.gl.dispose();
    this.gl.forceContextLoss();
    this.canvas.remove();
  }
}
