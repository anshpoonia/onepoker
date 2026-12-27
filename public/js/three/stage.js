// The common ground for every 3D view except Sovereign's sky.
//
// One world unit is one CSS pixel, and the floor (z = 0) lines up exactly with the page, so
// anything flat can be placed with ordinary page coordinates. There are two lenses:
//
//   tilt   a real camera leaning back from the table. The page leans with it: the element
//          holding the buttons gets the same tilt in CSS (see ../lens.js), so they lie in the world.
//   lean   a shifted lens, like an architect's camera: the floor isn't distorted at all, but
//          things that stand up show their front.
//
// With `bleed` the picture fills the whole window, behind the panels, and still lines up with
// its host. How much is drawn follows look.js: contact shadows and glow, glow only, or neither.
// A scene with weather in it keeps moving gently (`breeze`); otherwise nothing is drawn unless
// something moves, and nothing at all is while the page is hidden or has been left alone.
import * as T from '../vendor/three/three.module.min.js';
import { easeOff, graphics, level } from '../look.js';
import { Air, PARTY } from './air.js';
import { clock, forgetNoise } from './craft.js';
import { Post } from './post.js';
import { MOODS, reflections } from './sky.js';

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

const LONELY = 100_000; // after this long without anybody touching anything, the breeze drops

export class Stage {
  constructor(host, opts = {}) {
    this.host = host;
    this.opts = opts;
    this.level = opts.above ? 1 : level();
    this.calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.canvas = document.createElement('canvas');
    this.canvas.className = 'stage3d';
    this.canvas.stage = this; // handy from the console
    this.bleed = !!opts.bleed && !opts.above;
    if (this.bleed) document.getElementById('backdrop').append(this.canvas);
    else if (opts.above) host.append(this.canvas); else host.prepend(this.canvas);
    this.gl = new T.WebGLRenderer({ canvas: this.canvas, antialias: this.level < 2, alpha: !this.bleed, powerPreference: 'high-performance' });
    this.gl.shadowMap.enabled = true;
    this.gl.shadowMap.type = T.PCFSoftShadowMap;
    this.gl.shadowMap.autoUpdate = !this.bleed; // otherwise shadows are redrawn when something has moved, and now and then for the breeze
    this.canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); if (!this.dead) opts.lost?.(); });
    if (this.bleed && this.level > 1 && Post.can(this.gl)) this.post = new Post(this.gl, { shade: this.level > 2 });

    this.scene = new T.Scene();
    this.fill = new T.HemisphereLight(0xfff6ea, 0x4a3a30, 1);
    this.key = new T.DirectionalLight(0xfff1dc, 2);
    this.key.castShadow = true;
    const size = this.level > 2 ? 2048 : 1024;
    this.key.shadow.mapSize.set(size, size);
    this.key.shadow.bias = -0.0005;
    this.key.shadow.normalBias = 0.9;
    this.scene.add(this.fill, this.key, this.key.target);
    this.cam = new T.PerspectiveCamera();
    this.moves = new Set();
    this.tilt = opts.tilt || 0;
    this.setMood(opts.mood || 'lounge');
    this.frame = this.frame.bind(this);
    this.wake = this.wake.bind(this);
    this.touched = performance.now();
    if (opts.breeze) for (const e of ['pointermove', 'pointerdown', 'keydown', 'wheel']) addEventListener(e, this.wake, { passive: true });
    this.onWindow = () => this.resize();
    if (this.bleed) addEventListener('resize', this.onWindow);
    this.resize();
  }

  /** The light, the sky things reflect, the haze, and how the film is developed. Give it a time to get there gradually. */
  setMood(name, ms = 0) {
    const m = typeof name === 'string' ? MOODS[name] : name;
    if (m === this.mood) return;
    const old = this.mood;
    this.mood = m;
    const env = reflections(this.gl, m);
    this.env?.dispose();
    this.env = env;
    this.scene.environment = env.texture;
    if (this.bleed) this.scene.background = new T.Color(m.fog?.[0] || m.horizon);
    const c = (x) => new T.Color(x);
    const to = { sun: c(m.sun), sky: c(m.sky), ground: c(m.ground) };
    const from = { sun: this.key.color.clone(), sky: this.fill.color.clone(), ground: this.fill.groundColor.clone(), p: this.key.intensity, f: this.fill.intensity, e: this.scene.environmentIntensity, dir: new T.Vector3(...(old || m).from) };
    const dir = new T.Vector3(...m.from);
    const film = this.post?.look;
    const was = film && { ...film };
    const list = (a, b, k) => a.map((x, i) => x + (b[i] - x) * k);
    const go = (k) => {
      this.key.color.lerpColors(from.sun, to.sun, k);
      this.fill.color.lerpColors(from.sky, to.sky, k);
      this.fill.groundColor.lerpColors(from.ground, to.ground, k);
      this.key.intensity = from.p + (m.power - from.p) * k;
      this.fill.intensity = from.f + (m.fill - from.f) * k;
      this.scene.environmentIntensity = from.e + (m.env - from.e) * k;
      this.sun = from.dir.clone().lerp(dir, k);
      this.key.shadow.radius = m.soft;
      if (film) for (const [n, v] of Object.entries(m.film)) film[n] = Array.isArray(v) ? list(was[n], v, k) : was[n] + (v - was[n]) * k;
      if (this.W) this._light();
    };
    if (old && ms) this.move(ms, (t) => go(swing(t))); else go(1);
    if (!this.post) { this.gl.toneMapping = this.bleed ? T.NeutralToneMapping : T.NoToneMapping; this.gl.toneMappingExposure = (m.film.exposure || 1); }
  }

  /** The tilted camera: how far it leans (radians) and how far away it is. Must match the page's own tilt. */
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
    if (W !== this.W || H !== this.H) {
      this.W = W;
      this.H = H;
      const most = [1, 1.6e6, 2.4e6, graphics() === 'best' ? 5.6e6 : 3.3e6][this.level]; // pixels, so a big screen can't sink a small graphics card
      const ratio = Math.min(devicePixelRatio || 1, this.level > 2 ? 2 : this.level > 1 ? 1.6 : 1.5, Math.sqrt((this.bleed ? most : 1e9) / (W * H)));
      this.gl.setPixelRatio(this.bleed ? Math.max(0.8, ratio) : Math.min(devicePixelRatio || 1, 2));
      this.gl.setSize(W, H, false);
      this.slow = 0;
      const px = this.gl.getPixelRatio();
      this.post?.setSize(W * px, H * px);
    }
    // where the middle of the host is on the canvas: the world's 0, 0
    const [cx, cy] = [left + w / 2, top + h / 2];
    if (this.post) this.post.look.centre = [cx / W, 1 - cy / H];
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
      const far = Math.max(900, Math.max(w, h) * 1.35) * (this.opts.far || 1); // further away: standing things splay less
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
    this.cam.near = near;
    this.cam.projectionMatrixInverse.copy(this.cam.projectionMatrix).invert();
    this.cam.updateMatrixWorld();
    if (this.post) this.post.look.focus = this.far;
    const fog = this.mood.fog;
    this.scene.fog = this.bleed && fog ? new T.Fog(fog[0], this.far * fog[1], this.far * fog[2]) : null;
    this._light();
    this.draw();
  }

  _light() {
    const reach = Math.hypot(this.W, this.H) * (this.tilt ? 0.66 : 0.52) + 20;
    const [x, y] = this.bleed ? [this.W / 2 - (this.left + this.w / 2), -(this.H / 2 - (this.top + this.h / 2)) + (this.tilt ? reach * 0.12 : 0)] : [0, 0];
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

  /** Add something that floats (see air.js). Left out where the device is taking it easy. */
  air(style, from, opts, parent = this.scene) {
    if (this.calm || this.level < 2) return null;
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
    if (this.opts.breeze && !this.raf) this._ask();
  }

  get breezy() { return this.opts.breeze && !this.calm && this.level > 1 && performance.now() - this.touched < LONELY; }

  frame(now = performance.now()) {
    this.raf = 0;
    if (this.dead) return;
    const busy = this.moves.size > 0 || !!this.alive || this.stale;
    if (!busy && this.breezy && now - (this.drawn || 0) < 30) { this._ask(); return; } // the breeze needs only half as many pictures
    this.stale = false;
    this._pace(now, busy);
    if (!this.calm) clock.value = now / 1000;
    const at = performance.now();
    for (const m of [...this.moves]) {
      const t = Math.min(1, Math.max(0, (at - m.at) / m.ms));
      if (at >= m.at) m.fn(t);
      if (t >= 1) { this.moves.delete(m); m.done?.(); }
    }
    this.tick?.(at);
    this.count = (this.count || 0) + 1;
    if (this.bleed && (busy || this.shadowy || this.count % 5 === 0)) { this.gl.shadowMap.needsUpdate = true; this.shadowy = false; }
    if (this.post) this.post.render(this.scene, this.cam, clock.value); else this.gl.render(this.scene, this.cam);
    this.drawn = now;
    if (this.moves.size || this.alive || this.breezy) this._ask();
  }

  /** On Auto, notice when this device can't keep up, and draw less. */
  _pace(now, busy) {
    if (!this.post || graphics() !== 'auto' || document.hidden) return;
    const gap = now - (this.last || 0);
    this.last = now;
    if (!busy || gap > 250) return; // the first after a pause says nothing
    (this.gaps ||= []).push(gap);
    if (this.gaps.length < 80) return;
    const mid = this.gaps.sort((a, b) => a - b)[40];
    this.gaps = [];
    this.slow = mid > 40 ? (this.slow || 0) + 1 : 0; // twice running, so one busy moment isn't held against anybody
    if (this.slow > 1 && easeOff()) {
      this.slow = 0; this.post.shade = level() > 2; if (level() < 2) this.opts.lost?.('slow'); }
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
    this.env?.dispose();
    this.post?.dispose();
    this.kit?.dispose();
    forgetNoise();
    this.gl.dispose();
    this.gl.forceContextLoss();
    this.canvas.remove();
  }
}
