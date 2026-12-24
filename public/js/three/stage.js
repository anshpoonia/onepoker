// The common ground for every 3D view except Sovereign's sky.
//
// One world unit is one CSS pixel, and the floor (z = 0) lines up exactly with
// the page, so anything flat can be placed with ordinary page coordinates. The
// camera looks straight down through a shifted lens, like an architect's camera:
// the floor isn't distorted at all, but things that stand up show their front.
//
// Nothing is drawn unless something moves, so a quiet table costs no battery.
import * as T from '../vendor/three/three.module.min.js';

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

export class Stage {
  constructor(host, opts = {}) {
    this.host = host;
    this.opts = opts;
    this.calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.canvas = document.createElement('canvas');
    this.canvas.className = 'stage3d';
    if (opts.above) host.append(this.canvas); else host.prepend(this.canvas);
    this.gl = new T.WebGLRenderer({ canvas: this.canvas, antialias: true, alpha: true });
    this.gl.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
    this.gl.shadowMap.enabled = true;
    this.gl.shadowMap.type = T.PCFSoftShadowMap;
    this.canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); if (!this.dead) opts.lost?.(); });

    this.scene = new T.Scene();
    this.scene.environment = this._reflections();
    this.scene.environmentIntensity = 0.55;
    this.fill = new T.HemisphereLight(0xfff6ea, 0x4a3a30, 1.35);
    this.key = new T.DirectionalLight(0xfff1dc, 1.9);
    this.key.castShadow = true;
    this.key.shadow.mapSize.set(1024, 1024);
    this.key.shadow.radius = 5;
    this.key.shadow.bias = -0.0006;
    this.key.shadow.normalBias = 0.6;
    this.scene.add(this.fill, this.key, this.key.target);
    this.cam = new T.PerspectiveCamera();
    this.moves = new Set();
    this.frame = this.frame.bind(this);
    this.resize();
  }

  // A few soft white panels, so brass has something to catch.
  _reflections() {
    const room = new T.Scene();
    room.background = new T.Color(0x14100e);
    const geo = new T.PlaneGeometry(1, 1);
    for (const [x, y, z, w, h, k] of [[-3, 4, 3, 5, 2, 5], [4, 1, 4, 2, 5, 2.5], [0, -5, 2, 7, 1.4, 1.6], [0, 0, 7, 3, 3, 2]]) {
      const p = new T.Mesh(geo, new T.MeshBasicMaterial({ color: new T.Color(k, k * 0.94, k * 0.84), side: T.DoubleSide }));
      p.position.set(x, y, z);
      p.scale.set(w, h, 1);
      p.lookAt(0, 0, 0);
      room.add(p);
    }
    const gen = new T.PMREMGenerator(this.gl);
    const map = gen.fromScene(room, 0.04).texture;
    gen.dispose();
    room.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); });
    return map;
  }

  resize() {
    const w = this.host.clientWidth;
    const h = this.host.clientHeight;
    if (!w || !h || (w === this.w && h === this.h)) return;
    this.w = w;
    this.h = h;
    this.gl.setSize(w, h, false);
    const far = Math.max(900, Math.max(w, h) * 1.35) * (this.opts.far || 1); // further away: standing things splay less
    const shift = far * (this.opts.lean ?? 0.5);
    this.far = far;
    this.shift = shift;
    const near = far * 0.3;
    const k = near / far;
    this.cam.position.set(0, -shift, far);
    this.cam.projectionMatrix.makePerspective((-w / 2) * k, (w / 2) * k, (h / 2 + shift) * k, (-h / 2 + shift) * k, near, far * 1.4);
    this.cam.projectionMatrixInverse.copy(this.cam.projectionMatrix).invert();
    this.cam.updateMatrixWorld();
    const reach = Math.hypot(w, h) / 2 + 20;
    this.key.position.set(-0.32 * reach, 0.5 * reach, 1.25 * reach);
    const sc = this.key.shadow.camera;
    sc.left = sc.bottom = -reach;
    sc.right = sc.top = reach;
    sc.near = 1;
    sc.far = reach * 3;
    sc.updateProjectionMatrix();
    this.draw();
  }

  /** Page position (relative to the host) → world. */
  at(x, y) { return { x: x - this.w / 2, y: this.h / 2 - y }; }

  /** The middle of an element, and its real size (even while it's popping in). */
  measure(el) {
    const a = this.host.getBoundingClientRect();
    const b = el.getBoundingClientRect();
    return { ...this.at(b.left - a.left + b.width / 2, b.top - a.top + b.height / 2), w: el.offsetWidth || b.width, h: el.offsetHeight || b.height };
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

  /** Ask for a frame. */
  draw() {
    if (this.dead || this.raf) return;
    this.raf = requestAnimationFrame(this.frame);
  }

  frame() {
    this.raf = 0;
    if (this.dead) return;
    const now = performance.now();
    for (const m of [...this.moves]) {
      const t = Math.min(1, Math.max(0, (now - m.at) / m.ms));
      if (now >= m.at) m.fn(t);
      if (t >= 1) { this.moves.delete(m); m.done?.(); }
    }
    this.tick?.(now);
    this.gl.render(this.scene, this.cam);
    if (this.moves.size || this.alive) this.draw();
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
    this.scene.traverse((o) => {
      o.geometry?.dispose();
      for (const m of [o.material].flat()) if (m) { m.map?.dispose(); m.dispose(); }
    });
    this.scene.environment?.dispose();
    this.kit?.dispose();
    this.gl.dispose();
    this.gl.forceContextLoss();
    this.canvas.remove();
  }
}
