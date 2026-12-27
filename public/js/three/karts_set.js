// The four tables of House of Karts and everything standing on them.
import { T, paint } from './stage.js';
import { Heap } from './heap.js';
import { clock, craft, noiseBlock } from './craft.js';
import { TREES, cottage } from './land.js';
import { SHOULDER, wrap } from '../karts/world.js';
import { BRASS, cardBack, cardFace, cardGeometry, chipGeometry, chipMaterials, dieGeometry, dieMaterials, drawSuit, flat, INK, IVORY, lathe, mat, PAWN, RED } from './karts_kit.js';

const TAU = Math.PI * 2;
export const THEMES = {
  cards: { sky: '#1c1013', fog: [110, 330], ground: '#5b1f2c', ground2: '#4a1722', road: '#3a3233', edge: BRASS, rail: '#5a3a28', rail2: BRASS, kerb: ['#8f2c3e', IVORY], shoulder: '#6d2a38', bank: '#4f1a26', hemi: ['#fff0dc', '#5a2a30', 1.5], sun: ['#ffe2b8', 2.5], dust: '#c9a9a0' },
  study: { sky: '#2a201a', fog: [120, 360], ground: '#6b4a35', ground2: '#5c3e2c', road: '#c4b79d', edge: '#a5303f', rail: '#7a6a5c', rail2: BRASS, kerb: ['#3d5a80', IVORY], shoulder: '#b6a283', bank: '#8f7a62', hemi: ['#fff3e0', '#6b4f3c', 0.95], sun: ['#ffe9c8', 2.2], dust: '#e8dcc6' },
  garden: { film: { shadowTint: [0.9, 0.96, 1.16], lightTint: [1.04, 1, 0.94], glow: 0.11 }, sky: '#16233a', fog: [70, 330], ground: '#47573a', ground2: '#3b4a31', road: '#68665f', edge: '#cfc6b0', rail: '#5f6a4e', rail2: '#cfc6b0', kerb: ['#71834e', IVORY], shoulder: '#6b7050', bank: '#4c5c3d', hemi: ['#9db4e0', '#2f4030', 1.15], sun: ['#cdd9ff', 2.1], dust: '#b9b79a' },
  wheel: { sky: '#150e10', fog: [110, 320], ground: '#4a5b3c', ground2: '#3e4e32', road: '#3a2a22', edge: BRASS, rail: '#4b2f20', rail2: BRASS, kerb: [RED, IVORY], shoulder: '#4b2f20', bank: '#4b2f20', hemi: ['#fff0dc', '#4a3428', 1.6], sun: ['#ffe2b8', 2.5], dust: '#c9b9a0' },
};

// What's beyond the table: a big dim room with the lamps on, out of focus, or a clear night over the garden.
const DOME_V = 'varying vec3 d; void main(){ d = position; vec4 p = projectionMatrix * modelViewMatrix * vec4(position, 1.); gl_Position = p.xyww; }';
const DOME_F = `precision highp float; precision highp sampler3D; varying vec3 d; uniform vec3 uFog, uTop, uGlow; uniform float uNight, uTime; uniform sampler3D uNoise;
float h(vec2 p){ return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
float f(vec3 p){ return texture(uNoise, p * 4. / 48.).g; }
void main(){ vec3 n = normalize(d); float e = n.y, a = atan(n.x, n.z) / 6.28318 + .5; vec3 c;
  if (uNight > .5) {
    c = mix(uFog * 1.5, uTop, pow(clamp(e * 1.5, 0., 1.), .5));
    float band = exp(-pow(dot(n, normalize(vec3(.5, .35, -.62))) * 3.4, 2.)); float mw = f(n * 7.) * f(n * 17. + 3.);
    c += vec3(.20, .22, .34) * band * mw * 1.7 * smoothstep(.02, .3, e);
    float cl = smoothstep(.48, .8, f(vec3(n.xz / max(.12, e + .1) * 1.4 + uTime * .006, 2.))) * smoothstep(.03, .2, e) * (1. - smoothstep(.5, .9, e)); c = mix(c, vec3(.20, .23, .32), cl * .5);
    float hills = .035 + .06 * f(vec3(a * 22., .5, .5)) + .035 * f(vec3(a * 70., 1.5, .5)); c = mix(c, uFog * .55, smoothstep(hills + .004, hills - .004, e));
  } else {
    c = mix(uFog * 1.15, uTop, smoothstep(0., .8, e));
    float k = a * 34., s = floor(k), u = fract(k); float bay = step(.28, h(vec2(floor(a * 8.5), 4.)));   // bookcases, some of the way round
    float shelf = fract(e * 15.), book = h(vec2(floor(a * 460.), floor(e * 15.))); vec3 spine = mix(vec3(.30, .10, .08), mix(vec3(.10, .16, .15), vec3(.34, .25, .12), h(vec2(book, 2.))), h(vec2(book, 1.)));
    float inside = smoothstep(.03, .09, u) * smoothstep(.97, .91, u) * smoothstep(.10, .22, shelf) * smoothstep(1.02 - book * .25, .92 - book * .25, shelf) * smoothstep(.05, .09, e) * smoothstep(.60, .52, e);
    c = mix(c, spine * .26, inside * bay * .85);
    float w = fract(a * 8.5) - .5; float win = (1. - bay) * smoothstep(.30, .27, abs(w)) * smoothstep(.06, .09, e) * smoothstep(.52, .49, e); float bars = max(smoothstep(.018, .008, abs(w)), smoothstep(.012, .005, abs(e - .3))); c = mix(c, vec3(.13, .18, .30) * (.7 + e), win * (1. - bars * .8));
    float lamp = 0.; for (int i = 0; i < 9; i++) { float q = (float(i) + .5) / 9. + .03 * h(vec2(float(i), 7.)); vec2 p = vec2((fract(a - q + .5) - .5) * 5.6, e - .16 - .13 * h(vec2(float(i), 3.))); lamp += exp(-dot(p, p) * 260.) * 1.7 + exp(-dot(p, p) * 16.) * .13; } c += uGlow * lamp;
  }
  c = mix(uFog, c, smoothstep(.0, uNight > .5 ? .03 : .07, e));
  gl_FragColor = vec4(c, 1.); }`;

function seeded(seed) { let s = seed; return () => (s = (s * 16807) % 2147483647) / 2147483647; }

const tile = (map, u, v) => { map.wrapS = map.wrapT = T.RepeatWrapping; map.repeat.set(u, v); return map; };
const speckle = (x, w, h, n, light, dark) => { for (let i = 0; i < n; i++) { x.fillStyle = Math.random() < 0.5 ? light : dark; x.fillRect(Math.random() * w, Math.random() * h, 1.5, 1.5); } };

function groundTexture(theme, c) {
  return paint(512, 512, (x, w, h) => {
    x.fillStyle = c.ground; x.fillRect(0, 0, w, h);
    if (theme === 'study') { // planks
      for (let i = 0; i < 4; i++) {
        x.fillStyle = ['rgba(0,0,0,.06)', 'rgba(255,220,180,.05)', 'rgba(0,0,0,.11)', 'rgba(255,220,180,.02)'][i];
        x.fillRect(0, i * 128, w, 128);
        for (let k = 0; k < 26; k++) { x.strokeStyle = `rgba(35,18,8,${0.05 + Math.random() * 0.09})`; x.lineWidth = 1 + Math.random() * 2; const y = i * 128 + Math.random() * 128; x.beginPath(); x.moveTo(0, y); x.bezierCurveTo(170, y + 6 * Math.random(), 340, y - 6 * Math.random(), w, y); x.stroke(); }
        x.fillStyle = 'rgba(20,10,4,.5)'; x.fillRect(0, i * 128, w, 2);
        x.fillRect((i * 197) % 512, i * 128, 2, 128);
      }
    } else if (theme === 'garden') {
      for (let i = 0; i < 900; i++) { x.fillStyle = `rgba(${Math.random() < 0.5 ? '130,150,95' : '35,50,28'},.16)`; x.beginPath(); x.ellipse(Math.random() * w, Math.random() * h, 3 + Math.random() * 9, 2 + Math.random() * 5, Math.random() * 3, 0, 7); x.fill(); }
      speckle(x, w, h, 5000, 'rgba(190,200,140,.12)', 'rgba(0,0,0,.14)');
    } else speckle(x, w, h, 26000, 'rgba(255,235,215,.05)', 'rgba(0,0,0,.09)');
  });
}

function roadTexture(theme, c) { // across the road ×, along it ↓ (one tile is 16 long)
  return paint(512, 512, (x, w, h) => {
    x.fillStyle = c.road; x.fillRect(0, 0, w, h);
    if (theme === 'study') { // a very long sheet of paper
      speckle(x, w, h, 5000, 'rgba(255,255,255,.12)', 'rgba(120,95,60,.09)');
      x.fillStyle = 'rgba(61,90,128,.28)'; for (let i = 0; i < 8; i++) x.fillRect(0, i * 64 + 30, w, 3);
      x.fillStyle = 'rgba(165,48,63,.5)'; x.fillRect(60, 0, 3, h); x.fillRect(w - 63, 0, 3, h);
    } else if (theme === 'garden') { // paving
      const rows = 6;
      for (let r = 0; r < rows; r++) {
        let at = -((r * 73) % 60);
        while (at < w) {
          const l = 70 + ((r * 37 + at * 13) % 60);
          const v = Math.random() * 0.13;
          x.fillStyle = Math.random() < 0.5 ? `rgba(255,250,230,${v})` : `rgba(20,22,14,${v})`;
          x.beginPath(); x.roundRect(at + 3, (r * h) / rows + 3, l - 6, h / rows - 6, 10); x.fill();
          x.strokeStyle = 'rgba(38,46,28,.5)'; x.lineWidth = 4; x.stroke();
          at += l;
        }
      }
      speckle(x, w, h, 5000, 'rgba(255,255,255,.08)', 'rgba(0,0,0,.12)');
    } else {
      speckle(x, w, h, 12000, 'rgba(255,235,215,.05)', 'rgba(0,0,0,.14)');
      x.fillStyle = 'rgba(243,234,219,.5)'; x.fillRect(w / 2 - 4, 0, 8, h * 0.5);
    }
  });
}

/** Stripes along the road, each its own colour from end to end. `section(i)` gives the two edges at sample i. */
function stripes(w, section, material, colorAt) {
  const pos = [];
  const col = [];
  const idx = [];
  for (let i = 0; i < w.n; i++) {
    const c = colorAt(i);
    for (const k of [i, (i + 1) % w.n]) for (const [d, y] of section(i, k)) { pos.push(w.x[k] - w.tz[k] * d, w.y[k] + y, w.z[k] + w.tx[k] * d); col.push(c.r, c.g, c.b); }
    idx.push(i * 4, i * 4 + 1, i * 4 + 2, i * 4 + 2, i * 4 + 1, i * 4 + 3);
  }
  const g = new T.BufferGeometry();
  g.setAttribute('position', new T.Float32BufferAttribute(pos, 3));
  g.setAttribute('color', new T.Float32BufferAttribute(col, 3));
  g.setIndex(idx);
  g.computeVertexNormals();
  const mesh = new T.Mesh(g, material);
  mesh.receiveShadow = true;
  return mesh;
}

/** Pull a cross-section along the road. `section(i)` gives points [d, height, u] at sample i. */
function sweep(w, section, material, { from = 0, to = w.n, long = 16 } = {}) {
  const rings = to - from + 1;
  const m = section(0).length;
  const pos = new Float32Array(rings * m * 3);
  const uv = new Float32Array(rings * m * 2);
  const idx = [];
  for (let r = 0; r < rings; r++) {
    const i = (from + r) % w.n;
    section(i).forEach(([d, y, u = 0], j) => {
      const v = r * m + j;
      pos[v * 3] = w.x[i] - w.tz[i] * d;
      pos[v * 3 + 1] = w.y[i] + y;
      pos[v * 3 + 2] = w.z[i] + w.tx[i] * d;
      uv[v * 2] = u;
      uv[v * 2 + 1] = ((from + r) * w.step) / long;
    });
    if (r) for (let j = 0; j < m - 1; j++) { const a = (r - 1) * m + j; const b = r * m + j; idx.push(a, a + 1, b, b, a + 1, b + 1); }
  }
  const g = new T.BufferGeometry();
  g.setAttribute('position', new T.BufferAttribute(pos, 3));
  g.setAttribute('uv', new T.BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  const mesh = new T.Mesh(g, material);
  mesh.receiveShadow = true;
  return mesh;
}

/** Many copies of one thing. items: {x, y, z, h, s, tilt, color} */
function copies(geo, material, items, cast = true) {
  const m = new T.InstancedMesh(geo, material, Math.max(1, items.length));
  m.count = items.length;
  const o = new T.Object3D();
  const c = new T.Color();
  items.forEach((it, i) => {
    o.position.set(it.x, it.y || 0, it.z);
    o.rotation.set(it.tilt || 0, it.h || 0, it.roll || 0, 'YXZ');
    if (Array.isArray(it.s)) o.scale.set(...it.s); else o.scale.setScalar(it.s || 1);
    o.updateMatrix();
    m.setMatrixAt(i, o.matrix);
    if (it.color) m.setColorAt(i, c.set(it.color));
  });
  m.castShadow = cast;
  m.receiveShadow = true;
  m.computeBoundingSphere();
  return m;
}

export class Scenery {
  constructor(world) {
    this.world = world;
    this.theme = world.def.theme;
    this.c = THEMES[this.theme];
    this.group = new T.Group();
    this.rng = seeded(world.id.length * 7919 + 17);
    this.spin = []; // things that turn: [object, speed]
    this.movers = [];
    this.taken = [];
    const g = this.group;
    const ground = new T.Mesh(new T.PlaneGeometry(1100, 1100).rotateX(-Math.PI / 2), flat('#fff', { map: tile(groundTexture(this.theme, this.c), 28, 28) }));
    ground.position.y = -0.08;
    ground.receiveShadow = true;
    if (world.kind === 'race') { g.add(ground); this.circuit(); } else { ground.position.y = -3.2; g.add(ground); this.wheel(); }
    this[`dress_${this.theme}`]();
    const night = this.theme === 'garden';
    const col = (x) => new T.Color(x);
    this.sky = new T.Mesh(new T.SphereGeometry(600, 48, 32), new T.ShaderMaterial({ side: T.BackSide, depthWrite: false, fog: false, vertexShader: DOME_V, fragmentShader: DOME_F, uniforms: { uFog: { value: col(this.c.sky) }, uTop: { value: col(night ? '#070b1c' : '#0a0606') }, uGlow: { value: col({ cards: '#ffb070', study: '#ffc98c', wheel: '#ffb274' }[this.theme] || '#ffffff') }, uNight: { value: night ? 1 : 0 }, uTime: clock, uNoise: { value: noiseBlock() } } }));
    this.sky.renderOrder = -10;
    this.sky.frustumCulled = false;
    this.add(this.sky);
  }

  /** Models from the other games' workshop (they're built z-up), many at a time. */
  grown(build, items, size = 1, cast = true) {
    const h = new Heap();
    build(h);
    this.stuff ||= craft({ envMapIntensity: 0.5, damp: 0.4, glow: 2.4 });
    return this.add(copies(h.geometry(), this.stuff, items.map((p) => ({ ...p, tilt: -Math.PI / 2, s: (p.s || 1) * size })), cast));
  }

  /** The padded rail round a card table, with brass studs. */
  tableRail(rx, rz, y = 0) {
    const pts = [];
    for (let i = 0; i <= 120; i++) { const a = (i / 120) * TAU; const [c, d] = [Math.cos(a), Math.sin(a)]; pts.push(new T.Vector3(Math.sign(c) * Math.abs(c) ** 0.62 * rx, y, Math.sign(d) * Math.abs(d) ** 0.62 * rz)); }
    const path = new T.CatmullRomCurve3(pts.slice(0, -1), true);
    const pad = new T.Mesh(new T.TubeGeometry(path, 200, 13, 16, true), mat('#4a2a20', { roughness: 0.5, envMapIntensity: 0.9, grain: [2.2, 0.09, 0.22] }));
    pad.scale.y = 0.8;
    pad.receiveShadow = true;
    const trim = new T.Mesh(new T.TubeGeometry(path, 200, 1.1, 8, true), mat(BRASS, { metalness: 0.85, roughness: 0.3, grain: null }));
    trim.scale.set(0.944, 1, 0.93);
    trim.position.y = 1.6;
    const studs = path.getSpacedPoints(150).slice(1).map((p) => ({ x: p.x * 0.968, y: 5.2 + y, z: p.z * 0.96 }));
    this.add(pad, trim, copies(new T.SphereGeometry(0.85, 12, 8), mat(BRASS, { metalness: 0.9, roughness: 0.25, grain: null }), studs, false));
  }

  add(...o) { this.group.add(...o); return o[0]; }
  rand(a, b) { return a + (b - a) * this.rng(); }

  /** Is there room for something r wide at (x, z)? */
  clear(x, z, r) {
    const w = this.world;
    if (w.kind === 'race') for (let i = 0; i < w.n; i += 2) if (Math.hypot(x - w.x[i], z - w.z[i]) < w.w[i] + SHOULDER + 2 + r + w.y[i] * 0.7) return false;
    return this.taken.every((t) => Math.hypot(x - t[0], z - t[1]) > r + t[2]);
  }

  /** n random free spots near the road (or anywhere on the table). */
  spots(n, r, { near = 46, gap = 0 } = {}) {
    const w = this.world;
    const out = [];
    for (let tries = 0; tries < n * 40 && out.length < n; tries++) {
      let x;
      let z;
      if (w.kind === 'race') {
        const p = w.place(this.rng() * w.n, (this.rng() < 0.5 ? -1 : 1) * this.rand(13 + r, 13 + r + near));
        x = p.x; z = p.z;
      } else { const a = this.rng() * TAU; const d = this.rand(74 + r, 74 + near * 1.6); x = Math.sin(a) * d; z = Math.cos(a) * d; }
      if (!this.clear(x, z, r)) continue;
      this.taken.push([x, z, r + gap]);
      out.push({ x, z, h: this.rng() * TAU });
    }
    return out;
  }

  // ---------------------------------------------------------------- the road
  circuit() {
    const w = this.world;
    const c = this.c;
    const edge = (i) => w.w[i] + SHOULDER;
    const roadMat = flat('#fff', { map: tile(roadTexture(this.theme, c), 1, 1), side: T.DoubleSide });
    this.add(sweep(w, (i) => [[-w.w[i], 0.03, 0], [-w.w[i] / 2, 0.05, 0.25], [0, 0.06, 0.5], [w.w[i] / 2, 0.05, 0.75], [w.w[i], 0.03, 1]], roadMat));
    const side = flat(c.shoulder, { side: T.DoubleSide });
    this.add(sweep(w, (i) => [[-edge(i), 0], [-w.w[i], 0.02]], side), sweep(w, (i) => [[w.w[i], 0.02], [edge(i), 0]], side));

    // edge lines, which turn into kerbs in the corners
    const [k1, k2, line] = [...c.kerb, c.edge].map((v) => new T.Color(v));
    const bend = Float32Array.from({ length: w.n }, (_, i) => { let s = 0; for (let k = -3; k <= 3; k++) s += Math.abs(w.k[(i + k + w.n) % w.n]); return s / 7; });
    const stripe = (i) => (bend[i] > 0.014 ? (Math.floor(i / 2) % 2 ? k1 : k2) : line);
    const kerb = flat('#fff', { vertexColors: true, side: T.DoubleSide });
    for (const s of [-1, 1]) this.add(stripes(w, (i, k) => { const wide = bend[i] > 0.014 ? 1 : 0.28; const a = [s * (w.w[k] - wide), 0.075]; const b = [s * w.w[k], 0.1]; return s < 0 ? [b, a] : [a, b]; }, kerb, stripe));

    // the rail
    const rail = mat(c.rail, { roughness: 0.55, side: T.DoubleSide });
    const cap = mat(c.rail2, { metalness: this.theme === 'garden' ? 0 : 0.6, roughness: 0.45, side: T.DoubleSide });
    for (const s of [-1, 1]) {
      const pts = [[0, 0], [0, 0.62], [0.12, 0.8], [0.36, 0.86], [0.6, 0.8], [0.72, 0.62], [0.72, -0.4]];
      const m = sweep(w, (i) => { const p = pts.map(([d, y]) => [s * (edge(i) + d), y]); return s < 0 ? p.reverse() : p; }, rail);
      m.castShadow = true;
      this.add(m, sweep(w, (i) => { const p = [[s * (edge(i) + 0.28), 0.88], [s * (edge(i) + 0.44), 0.88]]; return s < 0 ? p.reverse() : p; }, cap));
    }
    this.banks(edge);
    this.startLine();
    this.pads();
    this.signs(edge);

    this.moverKinds = { die: () => new T.Mesh(dieGeometry(), dieMaterials()), marble: () => new T.Mesh(new T.SphereGeometry(1, 28, 18), this.marble('#3d5a80')), ball: () => new T.Mesh(new T.SphereGeometry(1, 28, 18), this.stripedBall()) };
    for (const m of w.movers) {
      const o = this.moverKinds[m.kind]();
      o.scale.setScalar(m.kind === 'die' ? m.r * 1.7 : m.r);
      o.castShadow = true;
      this.add(o);
      this.movers.push({ m, o, size: m.kind === 'die' ? m.r * 0.85 : m.r });
    }
  }

  marble(color) {
    return mat('#fff', { roughness: 0.08, envMapIntensity: 1.1, map: paint(256, 128, (x, W, H) => {
      x.fillStyle = '#dfe5e6'; x.fillRect(0, 0, W, H);
      for (const [col, y] of [[color, 40], [RED, 66], [BRASS, 88]]) { x.strokeStyle = col; x.lineWidth = 13; x.beginPath(); x.moveTo(0, y); x.bezierCurveTo(W * 0.3, y - 36, W * 0.6, y + 36, W, y); x.stroke(); }
    }) });
  }

  stripedBall() {
    return mat('#fff', { roughness: 0.4, map: paint(256, 128, (x, W, H) => { x.fillStyle = IVORY; x.fillRect(0, 0, W, H); x.fillStyle = '#a5303f'; x.fillRect(0, H * 0.36, W, H * 0.28); }) });
  }

  /** Sides for the raised road: a bank down to the table, or a bridge where another road passes below. */
  banks(edge) {
    const w = this.world;
    const c = this.c;
    const over = (i) => {
      if (w.y[i] < 3) return false;
      for (let j = 0; j < w.n; j += 2) if (Math.abs(wrap(i - j, w.n)) > 30 && w.y[j] < w.y[i] - 3 && Math.hypot(w.x[i] - w.x[j], w.z[i] - w.z[j]) < w.w[i] + w.w[j] + SHOULDER * 2 + 4) return true;
      return false;
    };
    const bridge = Array.from({ length: w.n }, (_, i) => over(i));
    const bank = flat(c.bank, { side: T.DoubleSide });
    let i = 0;
    while (i < w.n) {
      const b = bridge[i];
      let j = i;
      while (j < w.n && bridge[j] === b) j++;
      if (!b) {
        for (const s of [-1, 1]) this.add(sweep(w, (k) => { const y = Math.max(0, w.y[k]); const p = [[s * (edge(k) + 0.7), 0.1], [s * (edge(k) + 0.7 + y * 0.55), -y - 0.1]]; return s < 0 ? p.reverse() : p; }, bank, { from: i, to: Math.min(j, w.n) }));
      } else {
        const wood = mat(c.rail, { roughness: 0.7, side: T.DoubleSide });
        const m = sweep(w, (k) => [[-edge(k) - 0.72, -0.1], [-edge(k) - 0.72, -1.1], [edge(k) + 0.72, -1.1], [edge(k) + 0.72, -0.1]], wood, { from: i, to: j });
        m.castShadow = true;
        this.add(m);
        for (const k of [i, j - 1]) { // what holds it up: two stacks of books
          const dir = k === i ? -1 : 1;
          for (const side of [-1, 1]) {
            const p = w.place(k + dir * 1.5, side * (edge(k) - 3.4));
            const top = w.y[k] - 1.05;
            const n = Math.max(3, Math.round(top / 1.3));
            for (let q = 0; q < n; q++) this.book(p.x, (q * top) / n, p.z, p.h + this.rand(-0.09, 0.09), 8.4, top / n, 5.2, q + side);
          }
          this.add(sweep(w, (q) => [[-edge(q) - 0.7, -0.1], [-edge(q) - 0.7, -w.y[q]], [edge(q) + 0.7, -w.y[q]], [edge(q) + 0.7, -0.1]], bank, { from: k, to: k + 1 }));
        }
      }
      i = j;
    }
    this.bridge = bridge;
  }

  startLine() {
    const w = this.world;
    const map = tile(paint(64, 64, (x) => { x.fillStyle = IVORY; x.fillRect(0, 0, 64, 64); x.fillStyle = INK; x.fillRect(0, 0, 32, 32); x.fillRect(32, 32, 32, 32); }), 9, 1);
    const p = w.place(0, 0);
    const line = new T.Mesh(new T.PlaneGeometry(w.w[0] * 2, 2).rotateX(-Math.PI / 2), flat('#fff', { map, polygonOffset: true, polygonOffsetFactor: -2 }));
    line.position.set(p.x, p.y + 0.09, p.z);
    line.rotation.y = p.h;
    line.receiveShadow = true;
    this.add(line);
    // grid slots
    const slot = new T.Mesh(new T.PlaneGeometry(1, 1), flat('#fff'));
    slot.geometry.rotateX(-Math.PI / 2);
    const marks = [];
    for (let i = 0; i < 10; i++) { const s = w.spawn(i); marks.push({ x: s.x + Math.sin(s.h) * 1.9, z: s.z + Math.cos(s.h) * 1.9, y: s.y + 0.085, h: s.h, s: [2.8, 1, 0.22] }); }
    this.add(copies(slot.geometry, flat(this.theme === 'study' ? '#3d5a80' : IVORY), marks, false));

    // the start gate is a house of cards
    const gate = new T.Group();
    gate.position.set(p.x, p.y, p.z);
    gate.rotation.y = p.h;
    const half = w.w[0] + SHOULDER + 2.6;
    const geo = cardGeometry(5, 7.6, 0.14);
    const faces = [['A', 'S'], ['K', 'H'], ['Q', 'C'], ['J', 'D']].map(([r, s]) => mat('#fff', { map: cardFace(r, s), roughness: 0.6 }));
    const back = mat('#fff', { map: cardBack(), roughness: 0.6 });
    const lean = 0.36;
    for (const s of [-1, 1]) for (const f of [-1, 1]) for (const floor of [0, 1]) {
      const m = new T.Mesh(geo, floor ? back : faces[(s + 1) + (f + 1) / 2]);
      m.position.set(s * half, 3.55 + floor * 7.25, f * 1.33);
      m.rotation.set(-f * lean, f < 0 ? Math.PI : 0, 0, 'XYZ');
      if (f < 0) m.rotation.set(-f * lean, Math.PI, 0);
      m.castShadow = true;
      gate.add(m);
    }
    const flatCard = cardGeometry(7.4, 5, 0.14);
    for (const s of [-1, 1]) { const m = new T.Mesh(flatCard, back); m.rotation.x = -Math.PI / 2; m.position.set(s * half, 7.2, 0); m.castShadow = true; gate.add(m); }
    const wide = half * 2 + 6;
    const banner = new T.Mesh(cardGeometry(wide, 5, 0.16), mat('#fff', { roughness: 0.6, map: paint(1024, 200, (x, W, H) => {
      x.fillStyle = IVORY; x.fillRect(0, 0, W, H);
      x.strokeStyle = RED; x.lineWidth = 5; x.strokeRect(14, 14, W - 28, H - 28);
      ['S', 'H', 'C', 'D'].forEach((s, i) => { drawSuit(x, s, 74 + i * 62, H / 2, 58, i % 2 ? RED : INK); drawSuit(x, s, W - 74 - i * 62, H / 2, 58, i % 2 ? RED : INK); });
      x.fillStyle = INK; x.font = '600 74px Palatino, Georgia, serif'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText('House of Karts', W / 2, H / 2 + 4, 520);
    }) }));
    banner.position.y = 16.6;
    banner.castShadow = true;
    gate.add(banner);
    const roof = new T.Mesh(cardGeometry(wide, 5, 0.16), back);
    roof.rotation.x = -Math.PI / 2;
    roof.position.y = 14.15;
    gate.add(roof);
    this.add(gate);
    this.taken.push([p.x + Math.cos(p.h) * half, p.z - Math.sin(p.h) * half, 6], [p.x - Math.cos(p.h) * half, p.z + Math.sin(p.h) * half, 6]);
  }

  pads() {
    const w = this.world;
    const map = tile(paint(128, 128, (x, W, H) => {
      x.fillStyle = '#7c2836'; x.fillRect(0, 0, W, H);
      x.strokeStyle = '#ffdf9e'; x.lineWidth = 17; x.lineJoin = 'miter';
      for (const y of [0, 64, 128]) { x.beginPath(); x.moveTo(20, y + 44); x.lineTo(64, y + 8); x.lineTo(108, y + 44); x.stroke(); }
    }), 1, 2);
    this.padMap = map;
    for (const p of w.pads) {
      const at = w.place(p.s, p.d);
      const m = new T.Mesh(new T.PlaneGeometry(p.wide * 2, 6.4).rotateX(-Math.PI / 2), new T.MeshBasicMaterial({ map, polygonOffset: true, polygonOffsetFactor: -2 }));
      m.position.set(at.x, at.y + 0.1, at.z);
      m.rotation.set(-Math.atan(w.rise[Math.floor(p.s) % w.n]), at.h, 0, 'YXZ');
      // the arrow points the way you should be going: texture up is −z before turning
      m.geometry.rotateY(Math.PI);
      this.add(m);
    }
  }

  /** Cards with arrows on the outside of the tight corners. */
  signs(edge) {
    const w = this.world;
    const left = [];
    const right = [];
    let last = -99;
    for (let i = 0; i < w.n; i++) {
      if (Math.abs(w.k[i]) < 0.03 || i - last < 26) continue;
      let peak = i;
      while (peak + 1 < w.n && Math.abs(w.k[peak + 1]) > Math.abs(w.k[peak])) peak++;
      last = peak;
      const out = -Math.sign(w.k[peak]);
      for (let q = -2; q <= 2; q++) {
        const p = w.place(peak + q * 3.4, out * (edge(peak) + 2.2));
        const from = w.place(peak - 13, 0);
        (out < 0 ? right : left).push({ x: p.x, y: p.y + 1.7, z: p.z, h: Math.atan2(from.x - p.x, from.z - p.z), tilt: -0.08 });
        this.taken.push([p.x, p.z, 2]);
      }
    }
    const geo = cardGeometry(3, 4, 0.12);
    const face = (dir) => paint(128, 170, (x, W, H) => {
      x.fillStyle = IVORY; x.fillRect(0, 0, W, H);
      x.strokeStyle = RED; x.lineWidth = 21; x.lineJoin = 'miter';
      for (const at of [28, 66]) { x.beginPath(); x.moveTo(dir > 0 ? at : W - at, 34); x.lineTo(dir > 0 ? at + 36 : W - at - 36, H / 2); x.lineTo(dir > 0 ? at : W - at, H - 34); x.stroke(); }
    });
    if (right.length) this.add(copies(geo, mat('#fff', { map: face(1) }), right));
    if (left.length) this.add(copies(geo, mat('#fff', { map: face(-1) }), left));
  }

  // ---------------------------------------------------------------- props
  book(x, y, z, h, w, t, d, i = 0) {
    this.covers ||= ['#7c2836', '#3d5a80', '#71834e', '#b08d52', '#5a3a4e', '#8a5a3c', '#46605e'].map((c) => mat(c, { roughness: 0.7 }));
    this.pages ||= mat('#efe4cd', { roughness: 0.95 });
    this.unit ||= new T.BoxGeometry(1, 1, 1);
    const g = new T.Group();
    const cover = this.covers[((Math.round(i * 3) % 7) + 7) % 7];
    const board = Math.min(0.24, t * 0.16);
    for (const [m, px, py, sx, sy, sz] of [[cover, 0, board / 2, w, board, d], [cover, 0, t - board / 2, w, board, d], [cover, -w / 2 + 0.1, t / 2, 0.22, t, d], [this.pages, 0.1, t / 2, w - 0.6, t - board * 2, d - 0.5]]) {
      const o = new T.Mesh(this.unit, m);
      o.position.set(px, py, 0);
      o.scale.set(sx, sy, sz);
      o.castShadow = o.receiveShadow = true;
      g.add(o);
    }
    g.position.set(x, y, z);
    g.rotation.y = h;
    return this.add(g);
  }

  chipStacks(n, near) {
    const list = [];
    const colors = ['#8f2c3e', '#3a373d', '#71834e', '#cda256', '#3d5a80', '#e8dcc6'];
    for (const s of this.spots(n, 3.4, { near })) {
      const many = 1 + Math.floor(this.rng() * 3);
      for (let q = 0; q < many; q++) {
        const a = (q / many) * TAU + s.h;
        const x = s.x + (many > 1 ? Math.sin(a) * 2.5 : 0);
        const z = s.z + (many > 1 ? Math.cos(a) * 2.5 : 0);
        const high = 2 + Math.floor(this.rng() * 11);
        const color = colors[Math.floor(this.rng() * colors.length)];
        for (let i = 0; i < high; i++) list.push({ x: x + this.rand(-0.09, 0.09), y: 0.28 + i * 0.6, z: z + this.rand(-0.09, 0.09), h: this.rng() * TAU, s: [2.1, 0.58, 2.1], color });
      }
    }
    this.add(copies(chipGeometry(), chipMaterials(), list));
  }

  looseCards(n, near, y = 0.02) {
    const geo = cardGeometry(6, 8.4, 0.06);
    const faces = [['7', 'H'], ['2', 'S'], ['10', 'C'], ['Q', 'D']];
    const at = this.spots(n, 4.6, { near });
    faces.forEach(([r, s], i) => {
      const mine = at.filter((_, k) => k % 4 === i).map((p) => ({ ...p, y: y + i * 0.01, tilt: -Math.PI / 2 }));
      if (mine.length) this.add(copies(geo, flat('#fff', { map: cardFace(r, s) }), mine, false));
    });
  }

  /** A pyramid of cards. */
  houseOfCards(x, z, h, floors = 4) {
    const g = new T.Group();
    const W = 5.4;
    const H = 7.6;
    const lean = 0.42;
    const step = Math.sin(lean) * H * 2 + 0.3;
    const rise = Math.cos(lean) * H + 0.16;
    const geo = cardGeometry(W, H, 0.12);
    const faces = [['A', 'S'], ['K', 'D'], ['9', 'C'], ['J', 'H']].map(([r, s]) => mat('#fff', { map: cardFace(r, s), roughness: 0.65 }));
    const back = mat('#fff', { map: cardBack('#3d5a80'), roughness: 0.65 });
    const lots = [[], [], [], [], []];
    const put = (k, px, py, tilt, turn) => { const m = new T.Matrix4().compose(new T.Vector3(px, py, 0), new T.Quaternion().setFromEuler(new T.Euler(tilt, turn, 0, 'YXZ')), new T.Vector3(1, 1, 1)); lots[k].push(m); };
    for (let f = 0; f < floors; f++) {
      const n = floors - f;
      for (let i = 0; i < n; i++) {
        const cx = (i - (n - 1) / 2) * step;
        for (const s of [-1, 1]) put((f + i + (s > 0 ? 1 : 0)) % 5, cx + (s * step) / 4, f * rise + rise / 2, -lean, (s * Math.PI) / 2);
        if (i < n - 1) put(4, cx + step / 2, (f + 1) * rise - 0.05, -Math.PI / 2, Math.PI / 2);
      }
    }
    lots.forEach((list, k) => {
      if (!list.length) return;
      const m = new T.InstancedMesh(geo, k < 4 ? faces[k] : back, list.length);
      list.forEach((mx, i) => m.setMatrixAt(i, mx));
      m.castShadow = m.receiveShadow = true;
      m.computeBoundingSphere();
      g.add(m);
    });
    g.position.set(x, 0, z);
    g.rotation.y = h;
    this.taken.push([x, z, (floors * step) / 2 + 2]);
    return this.add(g);
  }

  /** The widest open space inside the lap, for a centrepiece. */
  middle(r) {
    const w = this.world;
    let best = null;
    for (let x = -150; x <= 150; x += 6) for (let z = -110; z <= 110; z += 6) {
      let d = Infinity;
      for (let i = 0; i < w.n; i += 4) d = Math.min(d, Math.hypot(x - w.x[i], z - w.z[i]) - w.w[i] - SHOULDER - w.y[i] * 0.6);
      for (const t of this.taken) d = Math.min(d, Math.hypot(x - t[0], z - t[1]) - t[2]);
      const v = Math.min(d, r + 8) - Math.hypot(x, z) * 0.03;
      if (!best || v > best.v) best = { x, z, v, d };
    }
    return best;
  }

  glow(items, color, size) {
    const map = paint(64, 64, (x, w) => { const g = x.createRadialGradient(32, 32, 0, 32, 32, 32); g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.3, 'rgba(255,255,255,.4)'); g.addColorStop(1, 'rgba(255,255,255,0)'); x.fillStyle = g; x.fillRect(0, 0, w, w); });
    const g = new T.BufferGeometry();
    g.setAttribute('position', new T.Float32BufferAttribute(items.flatMap((p) => [p.x, p.y, p.z]), 3));
    return this.add(new T.Points(g, new T.PointsMaterial({ map, color, size, transparent: true, depthWrite: false, blending: T.AdditiveBlending, fog: true })));
  }

  /** Lamps far away in the dark, out of focus. */
  room(color) {
    const list = [];
    for (let i = 0; i < 26; i++) { const a = this.rng() * TAU; const d = this.rand(300, 420); list.push({ x: Math.sin(a) * d, y: this.rand(24, 120), z: Math.cos(a) * d }); }
    const p = this.glow(list, color, 34);
    p.material.fog = false;
    p.material.opacity = 0.3;
  }

  dress_cards() {
    const a = this.middle(18);
    this.houseOfCards(a.x, a.z, 0.5, a.d > 20 ? 5 : 4);
    const b = this.middle(10);
    const dice = [];
    for (const [dx, dz, s] of [[0, 0, 7], [8.5, 3, 5.6]]) if (b.d > 8) dice.push({ x: b.x + dx, z: b.z + dz, y: s / 2 - 0.1, h: this.rng() * 3, s, tilt: dx ? Math.PI / 2 : 0 });
    for (const p of this.spots(6, 4.5, { near: 40 })) { const s = this.rand(4, 7); dice.push({ ...p, y: s / 2 - 0.1, s, tilt: Math.floor(this.rng() * 4) * (Math.PI / 2) }); }
    this.taken.push([b.x, b.z, 10]);
    this.add(copies(dieGeometry(), dieMaterials(), dice.filter((_, i) => i % 3 !== 2)), copies(dieGeometry(), dieMaterials('#8f2c3e', IVORY), dice.filter((_, i) => i % 3 === 2)));
    this.chipStacks(46, 40);
    this.looseCards(26, 80);
    this.tableRail(262, 214);
    // tumblers
    const glass = lathe([[0, 0.3], [2.6, 0.3], [2.6, 0], [3.1, 0], [3.4, 8.4], [3.2, 8.4], [2.9, 0.8], [0, 0.8]], 28);
    const whisky = new T.CylinderGeometry(3.05, 2.88, 3, 28);
    for (const p of this.spots(4, 5, { near: 46 })) {
      const m = new T.Mesh(glass, mat('#dfe9e6', { transparent: true, opacity: 0.26, roughness: 0.05, envMapIntensity: 1.6, side: T.DoubleSide, depthWrite: false }));
      const d = new T.Mesh(whisky, mat('#a8602a', { transparent: true, opacity: 0.75, roughness: 0.1 }));
      m.position.set(p.x, 0, p.z); d.position.set(p.x, 2.4, p.z);
      d.castShadow = true;
      this.add(d, m);
    }
    this.room('#ffc98a');
  }

  dress_study() {
    const c = this.middle(16);
    for (let i = 0, y = 0; i < 5; i++) { const t = this.rand(2.2, 3.4); this.book(c.x + this.rand(-1, 1), y, c.z + this.rand(-1, 1), this.rand(-0.4, 0.4) + 0.6, 22 - i * 1.6, t, 15 - i, i); y += t; }
    this.taken.push([c.x, c.z, 15]);
    for (const p of this.spots(13, 9, { near: 44 })) { const n = 1 + Math.floor(this.rng() * 4); for (let i = 0, y = 0; i < n; i++) { const t = this.rand(1.3, 2.7); this.book(p.x + this.rand(-0.7, 0.7), y, p.z + this.rand(-0.7, 0.7), p.h + this.rand(-0.3, 0.3), this.rand(11, 14), t, this.rand(8, 10), i + p.x); y += t; } }
    // pencils
    const spots = this.spots(16, 8, { near: 46 });
    const lay = (y, dz, s) => spots.map((p, i) => ({ x: p.x + Math.sin(p.h) * dz, y, z: p.z + Math.cos(p.h) * dz, h: p.h, s, color: ['#cda256', '#8f2c3e', '#71834e', '#3d5a80'][i % 4] }));
    this.add(copies(new T.CylinderGeometry(0.62, 0.62, 13, 6).rotateX(Math.PI / 2), mat('#fff', { roughness: 0.5 }), lay(0.52, 0, 1)));
    this.add(copies(new T.ConeGeometry(0.62, 1.9, 6).rotateX(Math.PI / 2), mat('#e0c69a'), lay(0.52, 7.45, 1).map((q) => ({ ...q, color: null }))));
    this.add(copies(new T.ConeGeometry(0.24, 0.72, 6).rotateX(Math.PI / 2), mat(INK), lay(0.52, 8.06, 1).map((q) => ({ ...q, color: null }))));
    this.add(copies(new T.CylinderGeometry(0.66, 0.66, 1.1, 10).rotateX(Math.PI / 2), mat('#d79a9c'), lay(0.52, -7, 1).map((q) => ({ ...q, color: null }))));
    // ink bottles and mugs
    const bottle = lathe([[0, 0], [3, 0], [3.2, 0.4], [3.2, 3.4], [2.4, 4.4], [1.3, 4.7], [1.3, 5.6], [1.6, 5.7], [1.6, 6.2], [0, 6.2]], 24);
    this.add(copies(bottle, mat('#1f2c44', { roughness: 0.12, envMapIntensity: 1.3 }), this.spots(4, 4.4)));
    const mug = lathe([[0, 0], [3, 0], [3.5, 0.5], [3.6, 6.6], [3.25, 6.6], [3.1, 5.6], [0, 5.6]], 28);
    const cups = this.spots(3, 5);
    this.add(copies(mug, mat(IVORY, { roughness: 0.35 }), cups), copies(new T.TorusGeometry(1.7, 0.42, 10, 20), mat(IVORY, { roughness: 0.35 }), cups.map((p) => ({ x: p.x + 4 * Math.cos(p.h), y: 3.4, z: p.z - 4 * Math.sin(p.h), h: p.h }))));
    this.add(copies(new T.CylinderGeometry(3.12, 3.12, 0.1, 24), mat('#3b2417', { roughness: 0.25 }), cups.map((p) => ({ ...p, y: 5.7 })), false));
    // loose sheets
    const sheet = paint(128, 170, (x, w, h) => { x.fillStyle = '#efe5cf'; x.fillRect(0, 0, w, h); x.fillStyle = 'rgba(43,37,35,.4)'; for (let i = 0; i < 13; i++) x.fillRect(16, 20 + i * 11, 60 + ((i * 37) % 36), 2); });
    this.add(copies(new T.PlaneGeometry(13, 17), flat('#fff', { map: sheet }), this.spots(16, 7, { near: 70, gap: -4 }).map((p, i) => ({ ...p, y: 0.01 + i * 0.004, tilt: -Math.PI / 2 })), false));
    this.lamp(this.spots(2, 8, { near: 24 }));
    this.room('#ffdca8');
    // the back of the desk: a long row of very large books
    const row = [];
    for (let i = 0; i < 92; i++) { const a = (i / 92) * TAU; const [c_, d] = [Math.cos(a), Math.sin(a)]; row.push({ x: Math.sign(c_) * Math.abs(c_) ** 0.6 * 268, y: 0, z: Math.sign(d) * Math.abs(d) ** 0.6 * 224, h: Math.atan2(-c_, -d) + this.rand(-0.05, 0.05), s: [this.rand(9, 15), this.rand(26, 48), 20], color: ['#7c2836', '#2f4a66', '#5f7040', '#a0793c', '#4a3048', '#7a4a30', '#34504a'][Math.floor(this.rng() * 7)] }); }
    this.add(copies(new T.BoxGeometry(1, 1, 1).translate(0, 0.5, 0), mat('#fff', { roughness: 0.6, grain: [1.2, 0.05, 0.3] }), row, false));
    this.add(copies(new T.BoxGeometry(1.02, 0.03, 1.02).translate(0, 0.5, 0), mat(BRASS, { metalness: 0.8, roughness: 0.35, grain: null }), row.flatMap((b) => [0.22, 0.3, 0.74].map((k) => ({ ...b, color: null, y: b.s[1] * (k - 0.5) }))), false));
  }

  lamp(at) {
    const brass = mat(BRASS, { metalness: 0.7, roughness: 0.35 });
    const shade = mat('#4a5b3c', { roughness: 0.4, side: T.DoubleSide, emissive: '#2c3a20', emissiveIntensity: 0.4 });
    for (const p of at) {
      const g = new T.Group();
      const part = (geo, m, x, y, z, turn = 0) => { const o = new T.Mesh(geo, m); o.position.set(x, y, z); o.rotation.z = turn; o.castShadow = true; g.add(o); return o; };
      part(lathe([[0, 0], [5, 0], [5, 0.6], [3, 1.2], [0.8, 1.8], [0, 1.8]]), brass, 0, 0, 0);
      part(new T.CylinderGeometry(0.5, 0.5, 20, 12), brass, 0, 11, 0);
      part(new T.CylinderGeometry(3, 6, 5, 28, 1, true), shade, 0, 22.5, 0);
      part(new T.SphereGeometry(1.7, 16, 12), new T.MeshBasicMaterial({ color: '#fff0cd' }), 0, 21.2, 0).castShadow = false;
      g.position.set(p.x, 0, p.z);
      this.add(g);
      this.glow([{ x: p.x, y: 20, z: p.z }], '#ffd9a0', 40);
    }
  }

  dress_garden() {
    const c = this.middle(14);
    this.houseOfCards(c.x, c.z, 1.1, 3);
    // grass, pebbles, mushrooms
    const blade = new T.ConeGeometry(0.16, 1.7, 4).translate(0, 0.8, 0);
    const tufts = this.spots(620, 0.6, { near: 58, gap: -0.5 }).flatMap((p) => Array.from({ length: 6 }, () => ({ x: p.x + this.rand(-0.8, 0.8), z: p.z + this.rand(-0.8, 0.8), h: this.rng() * 6, tilt: this.rand(-0.3, 0.3), roll: this.rand(-0.3, 0.3), s: this.rand(0.8, 1.9), color: ['#6f8450', '#86995e', '#59703f'][Math.floor(this.rng() * 3)] })));
    this.add(copies(blade, flat('#fff'), tufts, false));
    this.add(copies(new T.IcosahedronGeometry(1, 1), mat('#fff', { roughness: 0.9 }), this.spots(80, 1.4, { near: 40 }).map((p) => ({ ...p, y: 0.2, s: [this.rand(0.6, 2.4), this.rand(0.4, 1.1), this.rand(0.6, 2)], color: ['#8f8776', '#a39b88', '#77705f'][Math.floor(this.rng() * 3)] }))));
    const at = this.spots(26, 2.4, { near: 34 }).map((p) => ({ ...p, s: this.rand(0.7, 2.1) }));
    this.add(copies(lathe([[0, 0], [0.62, 0], [0.5, 0.5], [0.4, 1.6], [0.5, 2.6], [0, 2.6]], 12), mat(IVORY), at));
    const cap = lathe([[0.3, -0.1], [1.7, -0.15], [1.85, 0.12], [1.5, 0.8], [0.8, 1.3], [0, 1.45]], 18);
    this.add(copies(cap, mat('#fff', { roughness: 0.5, side: T.DoubleSide }), at.map((p, i) => ({ ...p, y: 2.4 * p.s, color: ['#8f2c3e', '#c76a45', '#a5303f'][i % 3] }))));
    // flowers as tall as houses, ferns, and at the end of the lawn a fence, trees and somebody's window
    const flower = (tone, heart) => (h) => { h.rod([0, 0, 0], [0.5, 0, 9], 0.34, 0.24, 'leaf:#5f8a45', 6).ball(1.7, 0, 3.4, 1.5, 'leaf:#6a9a4c', [1.3, 0.5, 0.2], [0, -0.6, 0.3], 1).ball(-1.5, 0.2, 5, 1.4, 'leaf:#5f8f48', [1.3, 0.5, 0.2], [0, 0.6, 2.7], 1); for (let i = 0; i < 11; i++) { const a = (i / 11) * TAU; h.ball(0.5 + Math.cos(a) * 1.7, Math.sin(a) * 1.7, 9.4, 1.25, `leaf:${tone}`, [1.25, 0.48, 0.2], [0, -0.28, a], 1); } h.ball(0.5, 0, 9.6, 1.05, `leaf:${heart}`, [1, 1, 0.55], undefined, 2); };
    const beds = this.spots(120, 1.8, { near: 60 }).map((p) => ({ ...p, s: this.rand(0.6, 1.5) }));
    [['#f4efe2', '#f0b83c'], ['#d8566a', '#f6d27a'], ['#8a78d0', '#f4e6b0'], ['#f0a04a', '#7a3a24']].forEach(([a, b], i) => this.grown(flower(a, b), beds.filter((_, k) => k % 4 === i)));
    this.grown((h) => { for (let i = 0; i < 9; i++) { const a = (i / 9) * TAU; h.rod([0, 0, 0], [Math.cos(a) * 2, Math.sin(a) * 2, 3.6], 0.16, 0.1, 'leaf:#4a6f3a', 4); for (let k = 0; k < 4; k++) h.ball(Math.cos(a) * (0.9 + k * 0.72), Math.sin(a) * (0.9 + k * 0.72), 1.9 + k * 0.8 - k * k * 0.12, 0.72 - k * 0.1, 'leaf:#5c8547', [1.4, 0.75, 0.25], [0, -0.7 + k * 0.3, a], 0); } }, this.spots(70, 2.4, { near: 60 }).map((p) => ({ ...p, s: this.rand(0.8, 1.8) })));
    const round = (n, rx, rz, j = 0) => Array.from({ length: n }, (_, i) => { const a = (i / n) * TAU; return { x: Math.cos(a) * rx + this.rand(-j, j), z: Math.sin(a) * rz + this.rand(-j, j), h: -a - Math.PI / 2 }; });
    const pale = round(300, 214, 176);
    this.add(copies(new T.BoxGeometry(3, 20, 0.8).translate(0, 10, 0), mat('#cfd2cc', { roughness: 0.8 }), pale), copies(new T.ConeGeometry(2.1, 2.6, 4).rotateY(Math.PI / 4).scale(1, 1, 0.28).translate(0, 21.2, 0), mat('#cfd2cc'), pale, false), copies(new T.BoxGeometry(4.6, 1.6, 0.8), mat('#c2c6c0'), pale.flatMap((p) => [5, 15].map((y) => ({ ...p, y }))), false));
    this.grown((h) => TREES.oak(h), round(34, 268, 230, 22), 5.6, false);
    this.grown((h) => TREES.fir(h), round(22, 300, 262, 24), 5.2, false);
    this.grown((h) => h.put(cottage(1, 'brick:#8a5a48', 'slate:#4a4448'), new T.Matrix4()), [{ x: -120, z: -262, h: 0.35 }, { x: 232, z: 148, h: -2.2 }], 7.5, false);
    // chessmen left out overnight
    const men = this.spots(9, 4, { near: 34 });
    const rook = lathe([[0, 0], [2, 0], [2, 0.6], [1.4, 1.2], [1.1, 4.6], [1.5, 5], [1.6, 6.4], [1.1, 6.4], [1.1, 5.9], [0, 5.9]], 20);
    const bishop = lathe([[0, 0], [2, 0], [2, 0.6], [1.3, 1.3], [0.7, 4.6], [1.2, 5], [0.6, 5.3], [1.2, 6.6], [0.8, 7.8], [0.25, 8.4], [0.35, 8.8], [0, 9.1]], 20);
    const pawn = lathe(PAWN.map(([x, y]) => [x * 4.4, y * 4.4]), 20);
    [pawn, rook, bishop].forEach((geo, i) => this.add(copies(geo, mat('#fff', { roughness: 0.35 }), men.filter((_, k) => k % 3 === i).map((p, k) => ({ ...p, s: 1.25, color: k % 2 ? '#3a373d' : IVORY })))));
    // lanterns along the road
    const w = this.world;
    const posts = [];
    for (let i = 0; i < w.n; i += 21) { const s = (i / 21) % 2 ? 1 : -1; const p = w.place(i, s * (w.w[i] + SHOULDER + 1.8)); posts.push({ x: p.x, y: p.y - 0.2, z: p.z, h: p.h }); }
    this.add(copies(new T.CylinderGeometry(0.14, 0.2, 5, 8).translate(0, 2.5, 0), mat('#3a332c'), posts));
    this.add(copies(new T.BoxGeometry(1.15, 1.5, 1.15), new T.MeshBasicMaterial({ color: new T.Color('#ffcf80').multiplyScalar(2.6) }), posts.map((p) => ({ ...p, y: p.y + 5.5 })), false));
    this.add(copies(new T.ConeGeometry(1.15, 0.9, 4).rotateY(Math.PI / 4), mat('#3a332c'), posts.map((p) => ({ ...p, y: p.y + 6.7 }))));
    this.glow(posts.map((p) => ({ ...p, y: p.y + 5.5 })), '#ffbe6a', 15);
    this.flies = this.glow(Array.from({ length: 90 }, () => ({ x: this.rand(-160, 160), y: this.rand(1, 9), z: this.rand(-120, 120) })), '#d8e58a', 1.6);
    this.stars();
  }

  stars() {
    const list = Array.from({ length: 420 }, () => { const a = this.rng() * TAU; const e = this.rand(0.05, 1.3); return { x: Math.sin(a) * Math.cos(e) * 480, y: Math.sin(e) * 480, z: Math.cos(a) * Math.cos(e) * 480 }; });
    const p = this.glow(list, '#dfe8ff', 5);
    p.material.fog = false;
    p.material.opacity = 0.8;
    const moon = new T.Mesh(new T.CircleGeometry(17, 40), new T.MeshBasicMaterial({ color: new T.Color('#f3ecd6').multiplyScalar(1.7), fog: false }));
    moon.position.set(-250, 170, -330);
    moon.lookAt(0, 0, 0);
    this.add(moon);
  }

  // ---------------------------------------------------------------- the roulette wheel
  wheel() {
    const w = this.world;
    const d = w.def;
    const R = w.radius;
    const brass = mat(BRASS, { metalness: 0.7, roughness: 0.35 });
    const wood = paint(2048, 2048, (x) => {
      const W = 1024;
      x.scale(2, 2);
      const m = W / 2;
      const px = m / R;
      x.fillStyle = this.c.road; x.fillRect(0, 0, W, W);
      for (let i = 0; i < 260; i++) { x.strokeStyle = `rgba(${Math.random() < 0.5 ? '255,205,150' : '0,0,0'},${Math.random() * 0.08})`; x.lineWidth = 1 + Math.random() * 3; x.beginPath(); x.arc(m, m, Math.random() * m, Math.random() * 7, Math.random() * 7 + 2); x.stroke(); }
      x.strokeStyle = BRASS; x.lineWidth = 5; for (const r of [d.disc + 0.6, 36.5, R - 3]) { x.beginPath(); x.arc(m, m, r * px, 0, 7); x.stroke(); }
      for (let i = 0; i < 16; i++) { x.save(); x.translate(m, m); x.rotate((i / 16) * TAU); drawSuit(x, 'SHCD'[i % 4], 0, -31.5 * px, 48, i % 2 ? '#a5303f' : '#cda256'); x.restore(); }
      for (let i = 0; i < 24; i++) { x.save(); x.translate(m, m); x.rotate(((i + 0.5) / 24) * TAU); x.fillStyle = 'rgba(205,162,86,.5)'; x.beginPath(); x.moveTo(0, -(R - 5) * px); x.lineTo(7, -(R - 8) * px); x.lineTo(0, -(R - 11) * px); x.lineTo(-7, -(R - 8) * px); x.fill(); x.restore(); }
    });
    const floor = new T.Mesh(new T.CircleGeometry(R + 0.5, 72).rotateX(-Math.PI / 2), flat('#fff', { map: wood }));
    floor.receiveShadow = true;
    const nums = [0, 32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10, 5, 24, 16, 33, 1, 20, 14, 31, 9, 22, 18, 29, 7, 28, 12, 35, 3, 26];
    const disc = new T.Mesh(new T.CircleGeometry(d.disc, 74).rotateX(-Math.PI / 2), flat('#fff', { polygonOffset: true, polygonOffsetFactor: -1, map: paint(1024, 1024, (x, W) => {
      const m = W / 2;
      x.fillStyle = '#2a1b14'; x.fillRect(0, 0, W, W);
      nums.forEach((n, i) => {
        const a = (i / 37) * TAU;
        const b = ((i + 1) / 37) * TAU;
        x.fillStyle = n === 0 ? '#5f7a48' : i % 2 ? '#8f2c3e' : '#2b2523';
        x.beginPath(); x.moveTo(m, m); x.arc(m, m, m * 0.985, a, b); x.fill();
        x.save(); x.translate(m, m); x.rotate((a + b) / 2 + Math.PI / 2); x.fillStyle = IVORY; x.font = '600 36px Palatino, Georgia, serif'; x.textAlign = 'center'; x.fillText(n, 0, -m * 0.885); x.restore();
        x.strokeStyle = BRASS; x.lineWidth = 3; x.beginPath(); x.moveTo(m, m); x.lineTo(m + Math.cos(a) * m, m + Math.sin(a) * m); x.stroke();
      });
      for (const r of [0.985, 0.84, 0.56]) { x.strokeStyle = BRASS; x.lineWidth = 5; x.beginPath(); x.arc(m, m, m * r, 0, 7); x.stroke(); }
      x.fillStyle = '#4b2f20'; x.beginPath(); x.arc(m, m, m * 0.555, 0, 7); x.fill();
      for (let i = 0; i < 8; i++) { x.save(); x.translate(m, m); x.rotate((i / 8) * TAU); x.fillStyle = 'rgba(205,162,86,.55)'; x.beginPath(); x.moveTo(-7, -m * 0.3); x.lineTo(0, -m * 0.54); x.lineTo(7, -m * 0.3); x.fill(); x.restore(); }
    }) }));
    disc.position.y = 0.05;
    disc.receiveShadow = true;
    this.spin.push([disc, d.turn]);
    const hub = new T.Mesh(lathe([[0, 0], [d.hub, 0], [d.hub, 1.2], [d.hub * 0.8, 1.9], [d.hub * 0.45, 2.5], [1.5, 4.5], [1.2, 7], [2.1, 8], [1.7, 9.4], [0, 10]], 40), brass);
    hub.castShadow = hub.receiveShadow = true;
    const arms = new T.Group();
    for (let i = 0; i < 4; i++) { const a = new T.Mesh(new T.CylinderGeometry(0.42, 0.42, 5.4, 10).rotateZ(Math.PI / 2).translate(2.7, 0, 0), brass); a.rotation.y = (i / 4) * TAU; const knob = new T.Mesh(new T.SphereGeometry(0.85, 16, 12), brass); knob.position.set(Math.cos(a.rotation.y) * 5.5, 0, -Math.sin(a.rotation.y) * 5.5); a.castShadow = knob.castShadow = true; arms.add(a, knob); }
    arms.position.y = 6.2;
    this.spin.push([arms, d.turn]);
    const bowl = new T.Mesh(lathe([[R, -0.1], [R, 1.2], [R + 1.2, 2.4], [R + 3, 2.9], [R + 6, 2.6], [R + 7, 1.4], [R + 7, -3.2]], 90), mat(this.c.rail, { roughness: 0.42, side: T.DoubleSide }));
    bowl.castShadow = bowl.receiveShadow = true;
    const trim = new T.Mesh(new T.TorusGeometry(R + 0.6, 0.24, 8, 90).rotateX(Math.PI / 2), brass);
    trim.position.y = 1.9;
    this.add(floor, disc, hub, arms, bowl, trim);
    const chips = [];
    for (const p of w.posts.slice(1)) for (let i = 0; i < 9; i++) chips.push({ x: p.x + this.rand(-0.1, 0.1), y: 0.35 + i * 0.72, z: p.z + this.rand(-0.1, 0.1), h: this.rng() * 6, s: [p.r, 0.7, p.r], color: i % 3 === 1 ? '#cda256' : '#8f2c3e' });
    this.add(copies(chipGeometry(), chipMaterials(), chips));
  }

  dress_wheel() {
    // the betting table all round it
    const map = tile(paint(512, 512, (x) => {
      x.strokeStyle = 'rgba(243,234,219,.5)'; x.lineWidth = 4;
      for (let i = 0; i < 3; i++) for (let j = 0; j < 4; j++) { x.strokeRect(i * 170 + 2, j * 128 + 2, 168, 126); x.fillStyle = (i + j) % 2 ? '#8f2c3e' : '#2b2523'; x.beginPath(); x.ellipse(i * 170 + 86, j * 128 + 65, 52, 42, 0, 0, 7); x.fill(); x.fillStyle = IVORY; x.font = '600 46px Palatino, Georgia, serif'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText(1 + i + j * 3, i * 170 + 86, j * 128 + 67); }
    }), 1, 3);
    const cloth = new T.Mesh(new T.PlaneGeometry(60, 240).rotateX(-Math.PI / 2), flat('#fff', { map, transparent: true }));
    cloth.position.set(118, -3.1, 0);
    this.add(cloth);
    const lift = this.group.children.length;
    this.chipStacks(30, 40);
    this.looseCards(14, 60);
    for (const o of this.group.children.slice(lift)) o.position.y -= 3.2;
    this.tableRail(250, 210, -3.2);
    this.room('#ffc98a');
  }

  // ---------------------------------------------------------------- every frame
  tick(t, now) {
    for (const [o, speed] of this.spin) o.rotation.y = speed * t;
    if (this.padMap) this.padMap.offset.y = -(now * 0.0012) % 1;
    for (const { m, o, size } of this.movers) {
      const p = this.world.moverAt(m, t);
      o.position.set(p.x, p.y + size, p.z);
      if (m.kind === 'die') {
        // tumbles in quarter turns, and hops as it goes
        const roll = (m.amp * Math.sin(TAU * (t / m.secs + m.phase))) / (size * 2);
        const step = Math.floor(roll) + smooth(roll - Math.floor(roll));
        o.position.y += Math.abs(Math.sin(roll * Math.PI)) * size * 0.42;
        o.rotation.set(0, p.h, step * (Math.PI / 2), 'YXZ');
      } else { o.rotation.set(0, p.h, (m.amp * Math.sin(TAU * (t / m.secs + m.phase))) / size, 'YXZ'); }
    }
    if (this.flies) { this.flies.position.y = Math.sin(now * 0.0006) * 1.2; this.flies.position.x = Math.sin(now * 0.0003) * 3; }
  }

  dispose() {
    this.stuff?.dispose();
    const seen = new Set();
    this.group.traverse((o) => {
      if (o.geometry && !seen.has(o.geometry)) { seen.add(o.geometry); o.geometry.dispose(); }
      for (const m of [o.material].flat()) if (m && !seen.has(m)) { seen.add(m); m.map?.dispose(); m.dispose(); }
      if (o.isInstancedMesh) o.dispose();
    });
    this.group.removeFromParent();
  }
}
const smooth = (f) => { const u = Math.min(1, Math.max(0, (f - 0.2) / 0.6)); return u * u * (3 - 2 * u); };
