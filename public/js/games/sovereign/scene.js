// The star system in 3D. This file knows how to draw a sky, glide it to any
// round, point at things and act out a finished round; it knows no rules.
// Everything runs on the player's own graphics card.
import * as THREE from '../../vendor/three/three.module.min.js';
import * as FX from './shaders.js';

const ORBIT_R = [8.4, 12.9, 17.3, 21.7, 26.1];
const STAR_R = [3.3, 7.0, 10.6];
const PLANET_R = { ore: 0.92, ice: 0.98, gas: 1.32, throne: 1.45 };
const SURFACE = {
  ore: [['#5d3524', '#b26a3c', '#ff7a22'], ['#4b3a37', '#a57b5a', '#ff5a1c'], ['#6b2f22', '#c9824a', '#ff9a3a']],
  ice: [['#d3efff', '#3f97dc', '#134a8c'], ['#c4fbff', '#2fb3cc', '#0c5f80'], ['#dfe6ff', '#5f86ea', '#2438a0']],
  gas: [['#5b3c8f', '#c79bff', '#ffd1f4'], ['#3d3f96', '#9aa8ff', '#e6d8ff'], ['#7a3a78', '#e79ad8', '#ffe3c2']],
  throne: [['#33405e', '#7f86a8', '#ffcf7a']],
};
const AIR = { ore: '#ff9a55', ice: '#8fdcff', gas: '#c79bff', throne: '#ffd98a' };
const NEUTRAL = '#8d97ab';
const TAU = Math.PI * 2;
const UP = new THREE.Vector3(0, 1, 0);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
const out = (t) => 1 - (1 - t) ** 3;
const rnd = (i) => { const x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };

const additive = (o) => new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, ...o });

export function supported() {
  try { return !!document.createElement('canvas').getContext('webgl2'); } catch { return false; }
}

export class Scene {
  /** `on` hears: tap(worldId|null), hover(worldId|null), frame(), caption(text, kind), note(worldId, html, cls), tally(seat, points), battle(fight), lost(). */
  constructor(canvas, on) {
    this.canvas = canvas;
    this.on = on;
    this.lite = matchMedia('(pointer: coarse)').matches || Math.min(innerWidth, innerHeight) < 600;
    this.calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.gl = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance', alpha: false });
    this.gl.autoClear = false;
    this.gl.toneMapping = THREE.NoToneMapping;
    this.maxDpr = this.lite ? 1.75 : 1.5;
    this.dpr = Math.min(devicePixelRatio || 1, this.maxDpr);
    this.world = new THREE.Scene();
    this.cam = new THREE.PerspectiveCamera(38, 1, 0.5, 900);
    this.look = { theta: Math.PI / 2, phi: 0.8, dist: 70, x: 0, z: 0 };
    this.aim = { ...this.look };
    this.inset = { l: 0, r: 0, t: 0, b: 0 };
    this.shift = { x: 0, y: 0 };
    this.showing = false; // the lobby's display sky drifts by itself
    this.time = 0;
    this.tweens = new Set();
    this.bits = new Set(); // short-lived effects: {tick(dt) -> keep?, end()}
    this.planets = [];
    this.marks = [0, 0, 0, 0, 0]; // how far each orbit has turned, in hour-marks (glides)
    this.spokes = 12;
    this.star = { r: STAR_R[0], death: 0, flash: 0, gone: 0 };
    this.flash = 0;
    this.dim = 1;
    this.shake = 0;
    this.busy = 0;
    this.act = 0; // id of the cinematic being played
    this.slow = 0;
    this.dead = false;
    this.tmp = { v: new THREE.Vector3(), m: new THREE.Matrix4(), q: new THREE.Quaternion(), s: new THREE.Vector3(), e: new THREE.Euler() };
    this.uTime = { value: 0 };
    this.uPx = { value: 1 };
    this.uStar = { value: new THREE.Color(1, 0.86, 0.62) };
    this._lens();
    this._backdrop();
    this._star();
    this._orbits();
    this._ships();
    this._controls();
    this.handlers.webglcontextlost = (e) => { e.preventDefault(); if (!this.dead) this.on.lost?.(); };
    canvas.addEventListener('webglcontextlost', this.handlers.webglcontextlost);
    this.clock = performance.now();
    this._loop = this._loop.bind(this);
    this.raf = requestAnimationFrame(this._loop);
  }

  // ============================================================== building blocks
  _backdrop() {
    const bake = new THREE.Scene();
    const ball = new THREE.SphereGeometry(10, 48, 32);
    const mat = new THREE.ShaderMaterial({ vertexShader: FX.planetVert, fragmentShader: FX.nebulaFrag, side: THREE.BackSide });
    bake.add(new THREE.Mesh(ball, mat));
    this.nebula = new THREE.WebGLCubeRenderTarget(this.lite ? 512 : 1024, { type: THREE.HalfFloatType });
    new THREE.CubeCamera(0.1, 50, this.nebula).update(this.gl, bake);
    ball.dispose();
    mat.dispose();
    this.skyMat = new THREE.ShaderMaterial({ vertexShader: FX.planetVert, fragmentShader: FX.skyFrag, side: THREE.BackSide, depthWrite: false,
      uniforms: { uMap: { value: this.nebula.texture }, uFlash: { value: 0 } } });
    const sky = new THREE.Mesh(new THREE.SphereGeometry(600, 32, 20), this.skyMat);
    sky.renderOrder = -10;
    this.world.add(sky);
    const n = this.lite ? 1300 : 2800;
    const pos = [], size = [], tint = [], phase = [];
    for (let i = 0; i < n; i++) {
      const v = new THREE.Vector3().setFromSphericalCoords(420, Math.acos(2 * rnd(i) - 1), TAU * rnd(i + 0.5));
      pos.push(v.x, v.y, v.z);
      const mag = rnd(i + 0.21) ** 9;
      size.push(1.1 + mag * 4.6);
      const c = new THREE.Color().setHSL([0.6, 0.58, 0.08, 0.04, 0.11][Math.floor(rnd(i + 0.7) * 5)], 0.6, 0.72).multiplyScalar(0.35 + mag * 3);
      tint.push(c.r, c.g, c.b);
      phase.push(rnd(i + 0.33));
    }
    this.world.add(new THREE.Points(this._points({ position: [pos, 3], size: [size, 1], tint: [tint, 3], phase: [phase, 1] }),
      additive({ vertexShader: FX.dotsVert, fragmentShader: FX.dotsFrag, uniforms: { uTime: this.uTime, uPx: this.uPx } })));
    // a belt of rubble, for depth
    const rocks = this.lite ? 170 : 420;
    this.belt = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.085, 0),
      new THREE.ShaderMaterial({ vertexShader: FX.shipVert, fragmentShader: FX.rockFrag }), rocks);
    for (let i = 0; i < rocks; i++) {
      const a = TAU * rnd(i + 0.1), r = 31.5 + 5.5 * rnd(i + 0.2) ** 0.6, s = 0.5 + 2.4 * rnd(i + 0.3) ** 4;
      this.tmp.m.compose(new THREE.Vector3(Math.cos(a) * r, (rnd(i + 0.4) - 0.5) * 1.6, Math.sin(a) * r),
        new THREE.Quaternion().setFromEuler(new THREE.Euler(i, i * 2, i * 3)), new THREE.Vector3(s, s * 0.7, s));
      this.belt.setMatrixAt(i, this.tmp.m);
      this.belt.setColorAt(i, new THREE.Color(0.20, 0.155, 0.13).multiplyScalar(0.5 + rnd(i + 0.6)));
    }
    this.world.add(this.belt);
  }

  _points(attrs) {
    const g = new THREE.BufferGeometry();
    for (const [k, [a, n]] of Object.entries(attrs)) g.setAttribute(k, new THREE.Float32BufferAttribute(a, n));
    g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e4);
    return g;
  }

  _star() {
    const u = (this.starU = { uTime: this.uTime, uDeath: { value: 0 }, uFlash: { value: 0 }, uSize: { value: STAR_R[0] } });
    this.sun = new THREE.Mesh(new THREE.SphereGeometry(1, 96, 64),
      new THREE.ShaderMaterial({ vertexShader: FX.planetVert, fragmentShader: FX.starFrag(this.lite ? 3 : 5), uniforms: u }));
    this.world.add(this.sun);
    this.coronaU = { uTime: this.uTime, uDeath: u.uDeath, uFlash: u.uFlash, uScale: { value: 1 }, uInner: { value: 0.3 } };
    this.corona = new THREE.Mesh(new THREE.PlaneGeometry(2, 2),
      additive({ vertexShader: FX.quadVert, fragmentShader: FX.coronaFrag, uniforms: this.coronaU }));
    this.corona.frustumCulled = false;
    this.corona.renderOrder = -2;
    this.world.add(this.corona);
  }

  _orbits() {
    this.orbits = ORBIT_R.map((r) => {
      const w = 1.05;
      const u = { uTime: this.uTime, uR: { value: r }, uW: { value: w }, uMarks: { value: 12 }, uAlpha: { value: 0.5 }, uTurn: { value: 0 }, uGlow: { value: 0 },
        uColor: { value: new THREE.Color('#7f93c8') } };
      const mesh = new THREE.Mesh(new THREE.RingGeometry(r - w, r + w, 192, 1), additive({ vertexShader: FX.flatVert, fragmentShader: FX.orbitFrag, uniforms: u, side: THREE.DoubleSide }));
      mesh.rotation.x = Math.PI / 2; // +mark runs clockwise seen from above, like a clock
      this.world.add(mesh);
      return { mesh, u, r };
    });
  }

  _ships() {
    const body = new THREE.ConeGeometry(0.115, 0.62, 5).toNonIndexed().rotateX(Math.PI / 2);
    const wing = new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(
      [0, 0.03, 0.12, -0.34, 0, -0.34, 0, 0, -0.24, 0, 0.03, 0.12, 0, 0, -0.24, 0.34, 0, -0.34, 0, 0.02, 0, 0, 0.24, -0.36, 0, 0, -0.2], 3));
    wing.computeVertexNormals();
    const pos = [...body.attributes.position.array, ...wing.attributes.position.array];
    const nor = [...body.attributes.normal.array, ...wing.attributes.normal.array];
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
    this.fleetMax = 420;
    this.fleet = new THREE.InstancedMesh(g, new THREE.ShaderMaterial({ vertexShader: FX.shipVert, fragmentShader: FX.shipFrag, side: THREE.DoubleSide }), this.fleetMax);
    this.fleet.setColorAt(0, new THREE.Color(1, 1, 1));
    this.fleet.frustumCulled = false;
    this.world.add(this.fleet);
    this.flights = new Set(); // fleets on their way during a cinematic
  }

  // ============================================================== the sky
  /** Lay out a new set of worlds (a new game, or the lobby's display sky). */
  build(worlds, spokes, colors) {
    for (const p of this.planets) { this.world.remove(p.group); p.group.traverse((o) => { if (o !== p.ball) o.geometry?.dispose?.(); o.material?.dispose?.(); }); }
    this.ballGeo ||= new THREE.SphereGeometry(1, this.lite ? 40 : 64, this.lite ? 28 : 44);
    this.airGeo ||= new THREE.SphereGeometry(1.36, 32, 22);
    this.spokes = spokes;
    this.colors = colors.map((c) => new THREE.Color(c));
    this.cache = {};
    this.planets = worlds.map((w) => this._planet(w));
    for (const o of this.orbits) o.u.uMarks.value = spokes;
    this.clearLines();
    this.clearLanes();
    this.skyTween?.cancel();
    this.marks = [0, 0, 0, 0, 0];
    Object.assign(this.star, { r: STAR_R[0], death: 0, flash: 0, gone: 0 });
    this.flash = this.shake = 0;
    this.place();
  }

  /** Slowly wheel around, for the lobby. */
  show_off(on) { this.showing = on; if (!on) this.aim.theta = this.look.theta; }

  /** After the supernova only an ember is left. */
  setDead(on) { this.star.gone = on ? 1 : 0; }

  _planet(w) {
    const seed = rnd(w.id * 3.17 + w.mark), set = SURFACE[w.kind][Math.floor(seed * SURFACE[w.kind].length)];
    const r = PLANET_R[w.kind] * (0.9 + 0.22 * rnd(w.id + 0.61));
    const col = (h) => new THREE.Color(h);
    const u = { uTime: this.uTime, uSeed: { value: seed * 9 }, uOwned: { value: 0 }, uHot: { value: 0 }, uBurn: { value: 0 }, uFocus: { value: 0 },
      uA: { value: col(set[0]) }, uB: { value: col(set[1]) }, uC: { value: col(set[2]) }, uOwner: { value: col(NEUTRAL) }, uStar: this.uStar };
    // identical shader text means three.js compiles each kind of planet just once
    const ball = new THREE.Mesh(this.ballGeo, new THREE.ShaderMaterial({ vertexShader: FX.planetVert, fragmentShader: FX.planetFrag(w.kind, this.lite ? 3 : 5), uniforms: u }));
    ball.scale.setScalar(r);
    ball.rotation.set((rnd(w.id + 0.8) - 0.5) * 0.9, seed * TAU, 0);
    const airU = { uColor: { value: col(AIR[w.kind]).multiplyScalar(0.75) }, uR: { value: r }, uPower: { value: w.kind === 'gas' ? 0.8 : 1 }, uBurn: u.uBurn };
    const air = new THREE.Mesh(this.airGeo, additive({ vertexShader: FX.planetVert, fragmentShader: FX.airFrag, uniforms: airU, side: THREE.BackSide }));
    air.scale.setScalar(r);
    const group = new THREE.Group();
    group.add(ball, air);
    const halo = new THREE.Mesh(new THREE.TorusGeometry(r * 1.62, 0.035, 6, 72), new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true }));
    halo.rotation.x = Math.PI / 2;
    halo.visible = false;
    group.add(halo);
    if (w.kind === 'gas' && seed > 0.45) {
      const rings = new THREE.Mesh(new THREE.RingGeometry(r * 1.32, r * 1.95, 80, 1), additive({ vertexShader: FX.flatVert, side: THREE.DoubleSide,
        uniforms: { uR: { value: r }, uC: u.uC, uBurn: u.uBurn, uStar: this.uStar },
        fragmentShader: `uniform float uR, uBurn; uniform vec3 uC, uStar; varying vec2 vP;
          void main(){ float x = (length(vP) / uR - 1.32) / 0.63; float b = 0.45 + 0.55 * sin(x * 38.0) * sin(x * 13.0 + 2.0);
          gl_FragColor = vec4(uC * uStar * b * smoothstep(0.0, 0.08, x) * smoothstep(1.0, 0.8, x) * 0.42 * (1.0 - uBurn), 1.0); }` }));
      rings.rotation.set(Math.PI / 2 - 0.42, 0.25, 0);
      group.add(rings);
    }
    this.world.add(group);
    return { id: w.id, w, r, u, ball, air, airU, halo, group, lift: (rnd(w.id + 0.44) - 0.5) * 0.7, spin: 0.05 + 0.08 * seed, pos: new THREE.Vector3(),
      owner: null, ships: 0, shown: 0, structure: null, prop: null, gone: false };
  }

  /** Show who holds what. Counts of -1 mean "veiled". */
  show(worlds) {
    for (const w of worlds) this._dress(this.planets[w.id], w.owner, w.ships, w.structure);
  }

  _dress(p, owner, ships, structure) {
    if (p.owner !== owner) {
      p.owner = owner;
      p.u.uOwner.value.copy(owner == null ? new THREE.Color(NEUTRAL) : this.colors[owner]);
      p.u.uOwned.value = owner == null ? 0 : 1;
      p.halo.visible = owner != null;
      if (owner != null) p.halo.material.color.copy(this.colors[owner]).multiplyScalar(1.5);
      if (p.prop) { this._undress(p); }
    }
    p.ships = ships;
    if (p.structure !== structure || (structure && !p.prop)) {
      this._undress(p);
      p.structure = structure;
      if (structure) this._raise(p, structure);
    }
  }

  _undress(p) {
    if (!p.prop) return;
    p.group.remove(p.prop.node);
    p.prop.node.traverse((o) => { o.geometry?.dispose?.(); o.material?.dispose?.(); });
    p.prop = null;
    p.structure = null;
  }

  _raise(p, kind) {
    const node = new THREE.Group(), r = p.r, tint = p.owner == null ? new THREE.Color(NEUTRAL) : this.colors[p.owner];
    const uIn = { value: 1 };
    const u = { uTime: this.uTime, uIn, uColor: { value: tint.clone().lerp(new THREE.Color(1, 1, 1), 0.15) } };
    const metal = (k = 1) => new THREE.MeshBasicMaterial({ color: tint.clone().lerp(new THREE.Color(1, 1, 1), 0.35).multiplyScalar(k) });
    if (kind === 'bastion') {
      const shield = new THREE.Mesh(this.airGeo.clone(), additive({ vertexShader: FX.planetVert, fragmentShader: FX.shieldFrag, uniforms: u }));
      shield.scale.setScalar(r * 0.98);
      node.add(shield);
    } else if (kind === 'gate') {
      const arch = new THREE.Group();
      arch.add(new THREE.Mesh(new THREE.TorusGeometry(1.72, 0.07, 8, 64), metal(1.5)));
      arch.add(new THREE.Mesh(new THREE.CircleGeometry(1.72, 48), additive({ vertexShader: FX.flatVert, fragmentShader: FX.portalFrag, uniforms: u, side: THREE.DoubleSide })));
      for (let i = 0; i < 6; i++) {
        const fin = new THREE.Mesh(new THREE.BoxGeometry(0.10, 0.34, 0.16), metal(0.7));
        fin.position.set(Math.cos(i / 6 * TAU) * 1.84, Math.sin(i / 6 * TAU) * 1.84, 0);
        fin.rotation.z = i / 6 * TAU - Math.PI / 2;
        arch.add(fin);
      }
      arch.scale.setScalar(r * 0.92);
      node.add(arch);
      node.userData.face = true;
    } else if (kind === 'siphon') {
      const beam = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.17, 1.7, 14, 1, true), additive({
        vertexShader: 'varying vec2 vUv2; void main(){ vUv2 = vec2(uv.y, uv.x * 2.0 - 1.0); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
        fragmentShader: FX.columnFrag, side: THREE.DoubleSide, uniforms: { ...u, uColor: { value: new THREE.Color(AIR[p.w.kind]) } } }));
      beam.position.y = r + 0.72;
      const cap = new THREE.Mesh(new THREE.OctahedronGeometry(0.19), metal(1.4));
      cap.position.y = r + 1.5;
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.34, 0.03, 6, 28), metal(1.2));
      ring.position.y = r + 1.25;
      ring.rotation.x = Math.PI / 2;
      node.add(beam, cap, ring);
      node.rotation.z = -0.22;
    } else {
      const lens = new THREE.Group();
      lens.add(new THREE.Mesh(new THREE.TorusGeometry(0.56, 0.045, 8, 40), metal(1.7)));
      const glass = new THREE.Mesh(new THREE.SphereGeometry(0.54, 24, 16), additive({ vertexShader: FX.planetVert, uniforms: u,
        fragmentShader: 'uniform float uIn, uTime; uniform vec3 uColor; varying vec3 vObj, vN, vW, vC; void main(){ vec3 V = normalize(cameraPosition - vW); float f = clamp(1.0 - abs(dot(vN, V)), 0.0, 1.0); gl_FragColor = vec4((uColor * pow(f, 1.5) * 1.2 + vec3(1.0, 0.95, 0.8) * pow(1.0 - f, 9.0) * (1.1 + 0.4 * sin(uTime * 2.0))) * uIn, 1.0); }' }));
      glass.scale.z = 0.3;
      lens.add(glass);
      for (let i = 0; i < 3; i++) {
        const wing = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.42, 0.05), metal(1));
        wing.position.set(Math.cos(i / 3 * TAU + 0.5) * 0.76, Math.sin(i / 3 * TAU + 0.5) * 0.76, 0);
        wing.rotation.z = i / 3 * TAU + 0.5 - Math.PI / 2;
        lens.add(wing);
      }
      node.add(lens);
      node.userData.lens = lens;
    }
    p.group.add(node);
    p.prop = { node, uIn };
  }

  angle(mark) { return (mark / this.spokes) * TAU; }

  /** Glide to a sky: `marks` per orbit, how many orbits have burned, over `ms`. */
  glide(marks, burned, ms = 900) {
    const from = [...this.marks], star = { ...this.star };
    const goal = STAR_R[Math.min(burned, 2)], death = [0, 0.55, 1][Math.min(burned, 2)];
    const burn = this.planets.map((p) => p.u.uBurn.value);
    this.skyTween?.cancel();
    return (this.skyTween = this.tween(ms, (t) => {
      const e = ease(t);
      marks.forEach((m, i) => { this.marks[i] = from[i] + (m - from[i]) * e; });
      if (this.star.gone === 0) {
        this.star.r = star.r + (goal - star.r) * e;
        this.star.death = star.death + (death - star.death) * e;
      }
      this.planets.forEach((p, i) => { p.u.uBurn.value = burn[i] + ((p.w.orbit < burned ? 1 : 0) - burn[i]) * e; });
    }));
  }

  place() {
    for (const p of this.planets) {
      const a = this.angle(p.w.mark + this.marks[p.w.orbit]), r = ORBIT_R[p.w.orbit];
      p.pos.set(Math.cos(a) * r, p.lift, Math.sin(a) * r);
      p.group.position.copy(p.pos);
      p.gone = p.u.uBurn.value > 0.98;
      p.group.visible = !p.gone;
    }
  }

  spot(id) { return this.planets[id].pos; }

  // ============================================================== marks on the map
  /** Light worlds up: {id: strength}. */
  focus(levels) { for (const p of this.planets) p.focus = levels[p.id] || 0; }

  clearLanes() { for (const l of this.lanes || []) { this.world.remove(l); l.geometry.dispose(); l.material.dispose(); } this.lanes = []; }

  /** Draw routes: [{from, to, color, mode}] where mode 0 is a lane you could take and 1 an order you've given. */
  setLanes(list) {
    this.laneSpec = list;
    this.clearLanes();
    for (const l of list) {
      const mesh = this._ribbon(this._arc(this.spot(l.from), this.spot(l.to), l.mode ? 1.8 : 0.7), l.color, l.mode ? 0.16 : 0.07, l.mode);
      mesh.material.uniforms.uAlpha.value = l.mode ? 1.25 : 0.7;
      this.lanes.push(mesh);
    }
  }

  _arc(a, b, lift = 1.6) {
    const mid = a.clone().add(b).multiplyScalar(0.5), len = a.distanceTo(b);
    mid.y += lift + len * 0.10;
    // bow around the star rather than through it
    const flat = Math.hypot(mid.x, mid.z), safe = this.star.r + 2.4;
    if (flat < safe) { const k = flat < 0.5 ? null : safe / flat; if (k) { mid.x *= k; mid.z *= k; } mid.y += 2.5; }
    return new THREE.QuadraticBezierCurve3(a.clone(), mid, b.clone());
  }

  _ribbon(curve, color, width, mode) {
    const n = 48, pos = [], tan = [], side = [], along = [], idx = [];
    for (let i = 0; i <= n; i++) {
      const t = i / n, p = curve.getPoint(t), d = curve.getTangent(t);
      for (const s of [-1, 1]) { pos.push(p.x, p.y, p.z); tan.push(d.x, d.y, d.z); side.push(s); along.push(t); }
      if (i < n) { const k = i * 2; idx.push(k, k + 1, k + 2, k + 1, k + 3, k + 2); }
    }
    const g = this._points({ position: [pos, 3], tangent3: [tan, 3], side: [side, 1], along: [along, 1] });
    g.setIndex(idx);
    const m = new THREE.Mesh(g, additive({ vertexShader: FX.ribbonVert, fragmentShader: FX.ribbonFrag, side: THREE.DoubleSide,
      uniforms: { uTime: this.uTime, uAspect: this.uAspect, uWidth: { value: width }, uMode: { value: mode }, uP: { value: 0 }, uAlpha: { value: 1 },
        uLen: { value: curve.getLength() }, uColor: { value: new THREE.Color(color) } } }));
    m.frustumCulled = false;
    this.world.add(m);
    return m;
  }

  clearLines() { for (const l of this.lines || []) { this.world.remove(l); l.geometry.dispose(); l.material.dispose(); } this.lines = []; }

  /** Glow along the marks that line up in the sky being shown: [{mark, color, power}]. */
  setLines(list) {
    this.clearLines();
    this.lines = list.map((l) => this._beam(l.mark, l.color, l.power, 1.0, 1));
  }

  _beam(mark, color, power, width, reach) {
    const len = ORBIT_R[4] + 5;
    const g = new THREE.PlaneGeometry(len, width * 2, 1, 1);
    g.rotateX(-Math.PI / 2);
    g.translate(len / 2, 0, 0);
    const m = new THREE.Mesh(g, additive({ vertexShader: FX.beamVert, fragmentShader: FX.beamFrag, side: THREE.DoubleSide,
      uniforms: { uTime: this.uTime, uColor: { value: new THREE.Color(color) }, uPower: { value: power }, uReach: { value: reach * 1.1 }, uSeed: { value: mark } } }));
    m.rotation.y = -this.angle(mark);
    m.renderOrder = 2;
    this.world.add(m);
    return m;
  }

  /** Mark an orbit as about to be turned (way 1 or -1), or clear it with 0. */
  hintTurns(ways, color) {
    this.orbits.forEach((o, i) => {
      o.u.uTurn.value = ways[i] || 0;
      o.u.uColor.value.set(ways[i] ? color : '#7f93c8');
    });
  }

  glowOrbit(i, v) { this.orbits.forEach((o, k) => { o.want = k === i ? v : 0; }); }

  // ============================================================== effects
  tween(ms, fn) {
    let stop;
    const t = { t: 0, ms: Math.max(1, ms), fn };
    const done = new Promise((r) => { stop = r; });
    t.stop = stop;
    this.tweens.add(t);
    done.cancel = () => { this.tweens.delete(t); stop(); };
    return done;
  }

  wait(ms) { return this.tween(ms, () => {}); }

  _bit(node, secs, tick) {
    this.world.add(node);
    this.bits.add({ node, t: 0, secs, tick });
  }

  burst(at, colors, { n = 120, speed = 5, secs = 1.1, size = 5, drag = 2.2 } = {}) {
    if (this.lite) n = Math.round(n * 0.55);
    const vel = [], tint = [], sz = [], pos = new Array(n * 3).fill(0), c = colors.map((x) => new THREE.Color(x));
    for (let i = 0; i < n; i++) {
      const v = new THREE.Vector3().randomDirection().multiplyScalar(speed * (0.25 + Math.random() ** 1.6 * 1.1));
      vel.push(v.x, v.y, v.z);
      const k = c[i % c.length];
      tint.push(k.r, k.g, k.b);
      sz.push(size * (0.5 + Math.random()));
    }
    const u = { uT: { value: 0 }, uPx: this.uPx, uDrag: { value: drag } };
    const pts = new THREE.Points(this._points({ position: [pos, 3], vel: [vel, 3], tint: [tint, 3], size: [sz, 1] }),
      additive({ vertexShader: FX.burstVert, fragmentShader: FX.burstFrag, uniforms: u }));
    pts.position.copy(at);
    this._bit(pts, secs, (t) => { u.uT.value = t; });
  }

  ring(at, color, radius = 4, secs = 0.8) {
    const u = { uT: { value: 0 }, uColor: { value: new THREE.Color(color) } };
    const m = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), additive({ vertexShader: FX.flatVert, fragmentShader: FX.ringFrag, uniforms: u, side: THREE.DoubleSide }));
    m.rotation.x = -Math.PI / 2;
    m.position.copy(at);
    m.scale.setScalar(radius);
    this._bit(m, secs, (t) => { u.uT.value = out(t); });
  }

  // ============================================================== acting out a round
  /**
   * Play a finished round from the table as it was to the table as it is.
   * `R` is the server's report, `info` = {drift, burned, palette, cost:(s)=>…}.
   * Resolves when the curtain falls (or at once if skipped).
   */
  async play(R, info) {
    const id = ++this.act, live = () => id === this.act && !this.dead;
    const quick = this.calm ? 0.45 : 1;
    const beat = async (ms) => { if (live()) await this.wait(ms * quick); };
    const col = (s) => this.colors[s];
    this.busy++;
    this.clearLanes();
    this.clearLines();
    this.hintTurns([]);
    const b = R.before;
    this.planets.forEach((p, i) => this._dress(p, ...b.worlds[i]));
    this.glide(b.turned, b.burned, 500);
    try {
      await beat(520);
      if (R.drips.length + R.harvest.length && live()) {
        this.on.caption('Harvest', 'harvest');
        const rows = [...R.drips.map(([s, w, r]) => [s, w, r, 1]), ...R.harvest];
        rows.forEach(([s, w, r, n], i) => this.wait(Math.min(700, i * 70) * quick).then(() => {
          if (!live()) return;
          this.burst(this.spot(w), [info.palette[r], '#ffffff'], { n: 26 + n * 14, speed: 2.4, secs: 0.8, size: 3.2 });
          this.on.note(w, `+${n} ${r}`, `res-${r}`);
        }));
        await beat(1250);
      }
      if (R.forge.length + R.raise.length && live()) {
        this.on.caption(R.raise.length ? 'Forge & raise' : 'Forge', 'forge');
        for (const [s, w, n] of R.forge) {
          const p = this.planets[w];
          this._dress(p, p.owner, p.ships < 0 || n < 0 ? -1 : p.ships + n, p.structure);
          this.ring(this.spot(w), col(s), 2.6);
          this.on.note(w, n < 0 ? 'ships' : `+${n} ship${n > 1 ? 's' : ''}`, `s${s}`);
        }
        for (const [s, w, kind] of R.raise) {
          const p = this.planets[w];
          this._dress(p, p.owner, p.ships, kind);
          const { uIn, node } = p.prop;
          this.tween(900, (t) => { uIn.value = 1 + (1 - t) * 5; node.scale.setScalar(0.2 + 0.8 * out(t)); });
          this.ring(this.spot(w), col(s), 4.5, 1);
          this.on.note(w, info.structures[kind], `s${s}`);
        }
        await beat(1250);
      }
      if (R.moves.length && live()) await this._sail(R, live, beat, col);
      // the heavens turn
      if (!live()) return;
      const spun = R.spin.some(Boolean);
      this.on.caption(spun ? 'The heavens are turned' : 'The heavens turn', 'turn');
      R.spin.forEach((way, o) => { if (way) this.orbits[o].want = 1.3; });
      const ways = [0, 0, 0, 0, 0];
      for (const [, o, way] of R.turns) ways[o] += way;
      const pushers = Object.fromEntries(R.turns.map(([s, o]) => [o, s]));
      this.orbits.forEach((o, i) => { o.u.uTurn.value = Math.sign(ways[i]) * 1.4; o.u.uColor.value.set(pushers[i] != null ? col(pushers[i]) : '#7f93c8'); });
      const sky = b.turned.map((t, o) => t + info.drift[o] + R.spin[o]);
      await this.glide(sky, b.burned, 2500 * quick);
      this.hintTurns([]);
      this.glowOrbit(-1, 0);
      if (!live()) return;
      const paid = R.lines.filter((l) => Object.keys(l.points).length);
      if (R.lines.length) {
        this.on.caption(R.final ? 'The final conjunction' : 'Conjunction', 'line');
        const gap = Math.min(950, 4600 / Math.max(1, paid.length)) * quick;
        for (const l of [...R.lines.filter((x) => !paid.includes(x)), ...paid]) {
          if (!live()) return;
          await this._shine(l, col, gap, paid.includes(l), info);
        }
        await beat(900);
      }
      if (R.burned.length && live() && !R.final) await this._swell(R, sky, b.burned + 1, live, beat);
      if (R.exiles.length && live()) {
        for (const [s, w] of R.exiles) { this.ring(this.spot(w), col(s), 5, 1.2); this.on.note(w, 'Returns from exile', `s${s}`); }
        await beat(1100);
      }
      if (R.final && live()) await this._supernova(live, beat);
    } finally {
      this.busy--;
      if (id === this.act) this.on.caption(null);
    }
  }

  /** Stop whatever is being acted out; the caller then sets the final state itself. */
  skip() {
    this.act++;
    for (const t of [...this.tweens]) { t.fn(1); this.tweens.delete(t); t.stop(); }
    for (const f of this.flights) this._land(f);
    for (const b of this.bits) this._drop(b);
    this.flash = this.shake = 0;
    if (this.star.gone < 1) this.star.gone = 0;
    this.star.flash = 0;
    this.hintTurns([]);
    this.glowOrbit(-1, 0);
    this.on.caption(null);
  }

  async _sail(R, live, beat, col) {
    this.on.caption('Fleets sail', 'sail');
    for (const [s, a, , n] of R.moves) {
      const p = this.planets[a];
      this._dress(p, p.owner, p.ships < 0 || n < 0 ? p.ships : p.ships - n, p.structure);
      void s;
    }
    await Promise.all(R.moves.map(([s, a, b, n], i) => {
      const curve = this._arc(this.spot(a), this.spot(b), 2.2), trail = this._ribbon(curve, col(s), 0.24, 2);
      const f = { curve, trail, n: clamp(n < 0 ? 3 : n, 1, 9), color: col(s), t: 0 };
      this.flights.add(f);
      return this.wait(Math.min(350, i * 60)).then(() => this.tween(1650, (t) => { f.t = ease(t); trail.material.uniforms.uP.value = f.t; })).then(() => this._land(f));
    }));
    if (!live()) return;
    const landed = {};
    for (const [s, , b, n] of R.moves) (landed[b] ||= []).push([s, n]);
    const fights = Object.fromEntries(R.battles.map((x) => [x.world, x]));
    for (const [w, who] of Object.entries(landed)) {
      const p = this.planets[w], f = fights[w];
      if (!f) { // a quiet landing
        const [s] = who[0], sum = who.reduce((t, [, n]) => (t < 0 || n < 0 ? -1 : t + n), 0);
        const had = p.owner === s ? p.ships : 0;
        this._dress(p, s, had < 0 || sum < 0 ? -1 : had + sum, p.structure);
        this.ring(p.pos, col(s), 3);
      }
    }
    if (R.battles.length) {
      await beat(180);
      if (!live()) return;
      this.on.caption('Battle', 'battle');
      for (const f of R.battles) {
        if (!live()) return;
        const p = this.planets[f.world], sides = Object.keys(f.force).map(Number);
        const palette = sides.map((s) => `#${col(s).getHexString()}`);
        this.shake = Math.max(this.shake, 0.55);
        this.burst(p.pos, [...palette, '#fff3d6', '#ffb56b'], { n: 190, speed: 7.5, secs: 1.3, size: 6 });
        this.burst(p.pos, ['#ffffff'], { n: 24, speed: 1.6, secs: 0.45, size: 26 });
        this.ring(p.pos, '#ffd9a8', 6.5, 0.9);
        this._dress(p, f.winner, f.left, f.winner === f.owner || f.owner != null || !p.structure ? p.structure : p.structure);
        this.on.battle(f);
        await beat(Math.max(520, 1100 - R.battles.length * 90));
      }
      await beat(300);
    }
  }

  _land(f) {
    if (!this.flights.delete(f)) return;
    this.world.remove(f.trail);
    f.trail.geometry.dispose();
    f.trail.material.dispose();
  }

  async _shine(l, col, gap, paid, info) {
    const ids = l.worlds, first = this.planets[ids[0]];
    const mark = first.w.mark + this.marks[first.w.orbit];
    const top = Object.entries(l.points).sort((a, b) => b[1] - a[1])[0];
    const color = top ? col(Number(top[0])) : new THREE.Color('#aab6d8');
    const beam = this._beam(mark, color, 0, paid ? 2.1 : 1.2, 0), u = beam.material.uniforms;
    const power = paid ? 1.7 : 0.55, secs = paid ? 2.1 : 1.0;
    this._bit(beam, secs, (t) => { u.uReach.value = out(Math.min(1, t * 3.4)) * 1.1; u.uPower.value = power * (t < 0.6 ? 1 : 1 - (t - 0.6) / 0.4); });
    if (paid) {
      this.star.flash = 0.35;
      ids.forEach((w, i) => this.wait(60 + i * 70).then(() => { this.burst(this.spot(w), [color, '#fff4d8'], { n: 36, speed: 3, secs: 0.8, size: 4 }); this.planets[w].pop = 1; }));
      for (const [s, p] of Object.entries(l.points)) this.on.tally(Number(s), p);
      const outer = ids[ids.length - 1];
      this.on.note(outer, Object.entries(l.points).sort((a, b) => b[1] - a[1]).map(([s, p]) => `<i class="s${s}">+${p}</i>`).join(' '), 'points');
      void info;
    }
    await this.wait(paid ? gap : 160);
  }

  async _swell(R, sky, burned, live, beat) {
    this.on.caption('The star swells', 'burn');
    this.star.flash = 0.8;
    const doomed = this.planets.filter((p) => R.burned.includes(p.id));
    for (const p of doomed) this.wait(300 + 500 * rnd(p.id)).then(() => { if (live()) this.burst(p.pos, ['#ff8a3c', '#ffd27a', '#ff4a1c'], { n: 90, speed: 4.5, secs: 1.8, size: 5, drag: 1.2 }); });
    for (const [s, a, b] of R.escapes) {
      const curve = this._arc(this.spot(a), this.spot(b), 2.5), trail = this._ribbon(curve, this.colors[s], 0.24, 2);
      const f = { curve, trail, n: 2, color: this.colors[s], t: 0 };
      this.flights.add(f);
      this.tween(1500, (t) => { f.t = ease(t); trail.material.uniforms.uP.value = f.t; }).then(() => this._land(f));
    }
    this.shake = 1.1;
    this.ring(new THREE.Vector3(), '#a3501f', ORBIT_R[4] + 10, 2.4);
    await this.glide(sky, burned, 2600);
    for (const p of doomed) this._dress(p, null, 0, null);
    await beat(500);
  }

  async _supernova(live, beat) {
    this.on.caption('The star dies', 'burn');
    const r0 = this.star.r;
    this.shake = 0.8;
    await this.tween(1500, (t) => { this.star.r = r0 * (1 - ease(t) * 0.97); this.star.flash = t * 2.2; });
    if (!live()) return;
    this.star.gone = 1;
    this.shake = 2.6;
    const u = { uT: { value: 0 }, uTime: this.uTime };
    const shell = new THREE.Mesh(new THREE.SphereGeometry(1, 64, 40), additive({ vertexShader: FX.planetVert, fragmentShader: FX.shellFrag, uniforms: u, side: THREE.DoubleSide }));
    this._bit(shell, 3.4, (t) => { u.uT.value = t; shell.scale.setScalar(1 + out(t) * 62); });
    this.burst(new THREE.Vector3(), ['#ffffff', '#ffb98a', '#ff6fa8', '#8fd0ff'], { n: 900, speed: 42, secs: 3.2, size: 7, drag: 1.0 });
    this.ring(new THREE.Vector3(), '#ffffff', 60, 2.2);
    this.tween(1700, (t) => { this.flash = (1 - t) ** 2.2; });
    await beat(3000);
  }

  // ============================================================== camera
  /** Room taken by panels, in CSS pixels, so the star sits in the middle of what's left. */
  setInset(inset) {
    Object.assign(this.inset, inset);
    if (!this.h) { this.resize(); return; }
    this._frame();
  }

  resize() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    const key = `${w}x${h}@${this.dpr}`;
    if (!w || !h || key === this.sized) return;
    this.sized = key;
    this.w = w;
    this.h = h;
    this.gl.setPixelRatio(this.dpr);
    this.gl.setSize(w, h, false);
    this.cam.aspect = w / h;
    this.cam.setViewOffset(w, h, this.shift.x, this.shift.y, w, h);
    this.uAspect.value = this.cam.aspect;
    this.uPx.value = this.dpr * (h / 760) ** 0.5;
    this._sizeLens(Math.round(w * this.dpr), Math.round(h * this.dpr));
    this._frame();
    if (!this.settled) { this.settled = true; this.look.dist = this.fit * 1.25; }
    else { this.step(0); this._draw(); } // resizing wipes the canvas: don't leave it black until the next frame
  }

  /** Pick the best angle and distance for the free space: nearly top-down when it's tall, lower when it's wide. */
  _frame() {
    if (!this.touched) {
      const w = this.w - this.inset.l - this.inset.r, h = this.h - this.inset.t - this.inset.b;
      this.aim.phi = Math.acos(clamp((h - 50) / Math.max(1, w), 0.68, w > 440 ? 0.8 : 0.94));
    }
    this.fit = this._fit();
    if (!this.touched) this.aim.dist = this.fit;
  }

  /** How far back the camera must be for the whole system to fit, labels included. */
  _fit() {
    const w = Math.max(160, this.w - this.inset.l - this.inset.r) / this.h, h = Math.max(150, this.h - this.inset.t - this.inset.b - 62) / this.h;
    const tan = Math.tan((this.cam.fov * Math.PI) / 360), R = ORBIT_R[4] + 1.6, c = R * Math.cos(this.aim.phi), s = R * Math.sin(this.aim.phi);
    const near = (d) => c / (d - s) / tan, far = (d) => c / (d + s) / tan; // the ring's near and far edge, in half screen heights
    let lo = R * 1.1, hi = 400;
    for (let i = 0; i < 24; i++) { const d = (lo + hi) / 2; if (near(d) + far(d) > 2 * h) lo = d; else hi = d; }
    const wide = Math.hypot(R / (tan * w), s);
    const d = clamp(Math.max(hi, wide), 40, 230);
    // the near half looks bigger than the far half: lift the picture so both have the same margin, and leave room for labels
    this.lift = ((near(d) - far(d)) * this.h) / 4 + 3;
    return d;
  }

  /** Turn the view so this House's Throneworld sits nearest the viewer. */
  faceMark(mark) { this.aim.theta = this.look.theta = this.angle(mark); }

  recenter() { Object.assign(this.aim, { x: 0, z: 0 }); this.touched = false; this._frame(); }

  _controls() {
    const c = this.canvas, ptr = new Map();
    let moved = 0, pinch = null, start = 0;
    const xy = (e) => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    this.handlers = {
      pointerdown: (e) => {
        try { c.setPointerCapture(e.pointerId); } catch { /* a synthetic pointer */ }
        ptr.set(e.pointerId, xy(e));
        if (ptr.size === 1) { moved = 0; start = performance.now(); }
        pinch = null;
      },
      pointermove: (e) => {
        const p = xy(e), was = ptr.get(e.pointerId);
        if (!was) { if (e.pointerType === 'mouse') this.on.hover?.(this.pick(...p, 30)); return; }
        const dx = p[0] - was[0], dy = p[1] - was[1];
        ptr.set(e.pointerId, p);
        moved += Math.abs(dx) + Math.abs(dy);
        if (moved < 7) return;
        this.touched = true;
        if (ptr.size === 1 && !(e.buttons & 2)) {
          this.aim.theta += dx * 0.0052;
          this.aim.phi = clamp(this.aim.phi - dy * 0.004, 0.12, 1.32);
        } else {
          const [a, b] = [...ptr.values()], q = b ? { d: Math.hypot(a[0] - b[0], a[1] - b[1]), x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2 } : { d: 1, x: p[0], y: p[1] };
          if (pinch && b) this.aim.dist = clamp(this.aim.dist * (pinch.d / Math.max(20, q.d)), 16, 230);
          const mx = pinch ? q.x - pinch.x : dx, my = pinch ? q.y - pinch.y : dy, k = this.aim.dist * 0.0011;
          const s = Math.sin(this.aim.theta), co = Math.cos(this.aim.theta);
          this.aim.x = clamp(this.aim.x + (mx * s - my * co) * k * 1.0, -26, 26);
          this.aim.z = clamp(this.aim.z + (-mx * co - my * s) * k * 1.0, -26, 26);
          pinch = q;
        }
      },
      pointerleave: () => this.on.hover?.(null),
      pointerup: (e) => {
        const p = ptr.get(e.pointerId);
        ptr.delete(e.pointerId);
        pinch = null;
        if (p && !ptr.size && moved < 7 && performance.now() - start < 600) this.on.tap(this.pick(...p, this.lite ? 34 : 28));
      },
      pointercancel: (e) => { ptr.delete(e.pointerId); pinch = null; },
      wheel: (e) => { e.preventDefault(); this.touched = true; this.aim.dist = clamp(this.aim.dist * Math.exp(clamp(e.deltaY, -120, 120) * 0.0014), 16, 230); },
      contextmenu: (e) => e.preventDefault(),
    };
    for (const [k, f] of Object.entries(this.handlers)) c.addEventListener(k, f, { passive: k !== 'wheel' && k !== 'contextmenu' });
  }

  _camera(dt) {
    const k = 1 - Math.exp(-dt * 7), L = this.look, A = this.aim;
    for (const key of ['theta', 'phi', 'dist', 'x', 'z']) L[key] += (A[key] - L[key]) * k;
    const sx = (this.inset.r - this.inset.l) / 2, sy = (this.inset.b - this.inset.t) / 2 + (this.touched ? 0 : this.lift || 0), S = this.shift;
    if (Math.abs(sx - S.x) + Math.abs(sy - S.y) > 0.3) {
      S.x += (sx - S.x) * k;
      S.y += (sy - S.y) * k;
      this.cam.setViewOffset(this.w, this.h, S.x, S.y, this.w, this.h);
      this.moving = true;
    }
    const sway = this.calm ? 0 : Math.sin(this.time * 0.13) * 0.012, ph = L.phi, th = L.theta + sway;
    this.cam.position.set(L.x + Math.cos(th) * Math.sin(ph) * L.dist, Math.cos(ph) * L.dist, L.z + Math.sin(th) * Math.sin(ph) * L.dist);
    if (this.shake > 0.01 && !this.calm) {
      const s = this.shake * 0.5;
      this.cam.position.x += (Math.random() - 0.5) * s;
      this.cam.position.y += (Math.random() - 0.5) * s;
      this.shake *= Math.exp(-dt * 3.2);
    }
    this.cam.lookAt(L.x, 0, L.z);
    this.cam.updateMatrixWorld();
  }

  /** Where a world is on screen: {x, y, r (its radius in pixels), behind}. */
  project(id, up = 0) {
    const p = this.planets[id], v = this.tmp.v.copy(p.pos);
    v.y += up * p.r;
    const depth = v.distanceTo(this.cam.position);
    // hidden when the line of sight passes through the star
    const D = v.clone().sub(this.cam.position).normalize(), C = this.cam.position.clone().negate(), along = C.dot(D);
    const miss = C.sub(D.multiplyScalar(along)).length();
    v.project(this.cam);
    const px = this.h / (2 * Math.tan((this.cam.fov * Math.PI) / 360)) / depth;
    return { x: (v.x * 0.5 + 0.5) * this.w, y: (-v.y * 0.5 + 0.5) * this.h, r: p.r * px, behind: along > 0 && along < depth - 1 && miss < this.star.r * 0.96 && this.star.gone < 1 };
  }

  pick(x, y, slack) {
    let best = null;
    for (const p of this.planets) {
      if (p.gone) continue;
      const q = this.project(p.id), d = Math.hypot(q.x - x, q.y - y), lim = Math.max(slack, q.r + 8);
      if (!q.behind && d < lim && (!best || d / lim < best.d)) best = { id: p.id, d: d / lim };
    }
    return best ? best.id : null;
  }

  // ============================================================== the lens
  _lens() {
    this.uAspect = { value: 1 };
    const type = THREE.HalfFloatType, opt = { type, depthBuffer: false, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter };
    this.rt = new THREE.WebGLRenderTarget(4, 4, { type, samples: this.lite ? 2 : 4 });
    this.mips = Array.from({ length: this.lite ? 5 : 6 }, () => new THREE.WebGLRenderTarget(4, 4, opt));
    this.rayRt = new THREE.WebGLRenderTarget(4, 4, opt);
    const tri3 = this._points({ position: [[-1, -1, 0, 3, -1, 0, -1, 3, 0], 3], uv: [[0, 0, 2, 0, 0, 2], 2] });
    this.passMesh = new THREE.Mesh(tri3);
    this.passMesh.frustumCulled = false;
    this.passScene = new THREE.Scene();
    this.passScene.add(this.passMesh);
    this.passCam = new THREE.Camera();
    const pass = (frag, uniforms, extra) => new THREE.ShaderMaterial({ vertexShader: FX.passVert, fragmentShader: frag, uniforms, depthTest: false, depthWrite: false, ...extra });
    this.down = pass(FX.downFrag, { tMap: { value: null }, uTexel: { value: new THREE.Vector2() }, uCut: { value: 0 } });
    this.up = pass(FX.upFrag, { tMap: { value: null }, uTexel: { value: new THREE.Vector2() }, uGain: { value: 1 } }, { transparent: true, blending: THREE.AdditiveBlending });
    this.rays = pass(FX.raysFrag, { tMap: { value: null }, uSun: { value: new THREE.Vector2(0.5, 0.5) }, uSunR: { value: 0.1 }, uAsp: this.uAspect });
    this.film = pass(FX.filmFrag, { tMap: { value: null }, tBloom: { value: null }, tRays: { value: null }, uTime: this.uTime, uBloom: { value: 0.5 }, uRays: { value: 0.9 },
      uFlash: { value: 0 }, uDim: { value: 1 }, uSize: { value: new THREE.Vector2() } });
  }

  _sizeLens(w, h) {
    this.rt.setSize(w, h);
    let [a, b] = [w, h];
    for (const m of this.mips) { a = Math.max(2, a >> 1); b = Math.max(2, b >> 1); m.setSize(a, b); }
    this.rayRt.setSize(Math.max(2, w >> 2), Math.max(2, h >> 2));
    this.film.uniforms.uSize.value.set(w, h);
  }

  _pass(mat, to) {
    this.passMesh.material = mat;
    this.gl.setRenderTarget(to);
    this.gl.render(this.passScene, this.passCam);
  }

  _draw() {
    const gl = this.gl;
    gl.setRenderTarget(this.rt);
    gl.clear();
    gl.render(this.world, this.cam);
    const d = this.down.uniforms, u = this.up.uniforms;
    let src = this.rt;
    this.mips.forEach((m, i) => {
      d.tMap.value = src.texture;
      d.uTexel.value.set(1 / src.width, 1 / src.height);
      d.uCut.value = i === 0 ? 0.72 : 0;
      this._pass(this.down, m);
      src = m;
    });
    const sun = this.tmp.v.set(0, 0, 0).project(this.cam);
    this.rays.uniforms.uSun.value.set(sun.x * 0.5 + 0.5, sun.y * 0.5 + 0.5);
    this.rays.uniforms.uSunR.value = this.star.r / (2 * Math.tan((this.cam.fov * Math.PI) / 360) * this.cam.position.length());
    this.rays.uniforms.tMap.value = this.mips[1].texture;
    this._pass(this.rays, this.rayRt);
    for (let i = this.mips.length - 1; i > 0; i--) {
      u.tMap.value = this.mips[i].texture;
      u.uTexel.value.set(0.5 / this.mips[i].width, 0.5 / this.mips[i].height);
      u.uGain.value = 0.82;
      this._pass(this.up, this.mips[i - 1]);
    }
    const f = this.film.uniforms;
    f.tMap.value = this.rt.texture;
    f.tBloom.value = this.mips[0].texture;
    f.tRays.value = this.rayRt.texture;
    f.uFlash.value = clamp(this.flash, 0, 1);
    f.uDim.value = this.dim;
    f.uRays.value = this.star.gone ? 0 : 0.75;
    this._pass(this.film, null);
  }

  // ============================================================== every frame
  _loop(now) {
    if (this.dead) return;
    this.raf = requestAnimationFrame(this._loop);
    const raw = (now - this.clock) / 1000;
    // nothing is happening: half the frame rate saves a laptop's battery and looks the same
    const resting = !this.busy && !this.tweens.size && !this.bits.size && !this.moving;
    if (resting && raw < 0.029) return;
    this.clock = now;
    if (!this.w || document.hidden) return;
    this.step(Math.min(0.1, raw));
    this._draw();
    this._tune(raw, resting);
    this.on.frame();
  }

  step(dt) {
    this.time += dt;
    this.uTime.value = this.time;
    for (const t of [...this.tweens]) {
      t.t += dt * 1000;
      t.fn(Math.min(1, t.t / t.ms));
      if (t.t >= t.ms) { this.tweens.delete(t); t.stop(); }
    }
    for (const b of [...this.bits]) {
      b.t += dt / b.secs;
      if (b.t >= 1) this._drop(b); else b.tick(b.t);
    }
    const S = this.star;
    S.flash *= Math.exp(-dt * 2.4);
    const breathe = 1 + Math.sin(this.time * 0.7) * 0.006;
    const ember = S.gone >= 1, size = ember ? 0.42 : S.r;
    this.sun.scale.setScalar(Math.max(0.01, size * breathe));
    this.sun.rotation.y = this.time * 0.02;
    this.starU.uDeath.value = ember ? 0 : S.death;
    this.starU.uFlash.value = ember ? 1.4 + 0.3 * Math.sin(this.time * 9) : S.flash;
    this.starU.uSize.value = size;
    const reach = ember ? 7 : size * 2.3 + 7;
    this.coronaU.uScale.value = reach;
    this.coronaU.uInner.value = (size / reach) * 0.97;
    this.uStar.value.setRGB(1, 0.86 - 0.26 * S.death, 0.62 - 0.34 * S.death);
    this.skyMat.uniforms.uFlash.value = this.flash;
    this.belt.rotation.y = -this.time * 0.006;
    if (this.showing) {
      if (!this.touched) this.aim.theta += dt * 0.035;
      for (let o = 0; o < 5; o++) this.marks[o] += dt * 0.09 * (3 - o * 0.9);
    }
    this.place();
    const A = this.aim, L = this.look;
    this.moving = Math.abs(A.theta - L.theta) + Math.abs(A.phi - L.phi) + Math.abs(A.dist - L.dist) * 0.05 + Math.abs(A.x - L.x) + Math.abs(A.z - L.z) > 0.002;
    this._camera(dt);
    this.orbits.forEach((o, i) => {
      const want = o.want || 0, dead = ORBIT_R[i] < S.r + 1.6 ? 0 : 1;
      o.u.uGlow.value += (want * 0.8 - o.u.uGlow.value) * Math.min(1, dt * 8);
      o.u.uAlpha.value += (0.5 * dead - o.u.uAlpha.value) * Math.min(1, dt * 4);
    });
    let n = 0;
    const put = (pos, dir, scale, color) => {
      if (n >= this.fleetMax) return;
      this.tmp.m.lookAt(dir, this.tmp.s.set(0, 0, 0), UP);
      this.tmp.q.setFromRotationMatrix(this.tmp.m);
      this.tmp.m.compose(pos, this.tmp.q, this.tmp.s.setScalar(scale));
      this.fleet.setMatrixAt(n, this.tmp.m);
      this.fleet.setColorAt(n++, color);
    };
    const pos = new THREE.Vector3(), dir = new THREE.Vector3();
    for (const p of this.planets) {
      if (p.gone) continue;
      p.ball.rotation.y += dt * p.spin;
      const goal = (p.focus || 0) + (p.pop || 0) * 2.5;
      p.pop = Math.max(0, (p.pop || 0) - dt * 1.6);
      p.u.uFocus.value += (goal - p.u.uFocus.value) * Math.min(1, dt * 9);
      p.u.uHot.value = 1 - clamp((ORBIT_R[p.w.orbit] - S.r - 2) / 9, 0, 1);
      p.halo.material.opacity = 0.9 * (1 - p.u.uBurn.value);
      p.halo.scale.setScalar(1 + p.u.uFocus.value * 0.06);
      if (p.prop) {
        const node = p.prop.node, lens = node.userData.lens;
        const inward = Math.atan2(-p.pos.x, -p.pos.z);
        if (lens) { lens.position.set(Math.sin(inward) * p.r * 1.95, p.r * 0.5, Math.cos(inward) * p.r * 1.95); lens.rotation.set(0, inward, this.time * 0.4, 'YXZ'); }
        if (node.userData.face) node.rotation.y = inward + Math.PI / 2;
      }
      if (p.owner == null || !p.ships) continue;
      const count = p.ships < 0 ? 3 : Math.min(p.ships, 9), rad = p.r * 1.62;
      for (let i = 0; i < count; i++) {
        const a = (i / count) * TAU + this.time * 0.34 + p.id, y = Math.sin(a * 2 + p.id) * 0.07;
        pos.set(Math.cos(a) * rad, y, Math.sin(a) * rad).add(p.pos);
        dir.set(-Math.sin(a), 0, Math.cos(a));
        put(pos, dir, 0.95 * (1 - p.u.uBurn.value), this.colors[p.owner]);
      }
    }
    for (const f of this.flights) {
      const d = f.curve.getTangent(clamp(f.t, 0.001, 0.999)).clone(), side = new THREE.Vector3().crossVectors(d, UP).normalize();
      for (let i = 0; i < f.n; i++) {
        const row = Math.ceil(i / 2), t = clamp(f.t - row * 0.022, 0.0005, 0.9995);
        f.curve.getPoint(t, pos).addScaledVector(side, (i % 2 ? 1 : -1) * row * 0.34);
        put(pos, f.curve.getTangent(t, dir), 1.35, f.color);
      }
    }
    this.fleet.count = n;
    this.fleet.instanceMatrix.needsUpdate = true;
    if (this.fleet.instanceColor) this.fleet.instanceColor.needsUpdate = true;
  }

  _drop(b) {
    this.bits.delete(b);
    this.world.remove(b.node);
    b.node.geometry.dispose();
    b.node.material.dispose();
  }

  /** Struggling? Draw fewer pixels. Better a softer picture than a stuttering one. */
  _tune(raw, resting) {
    const slow = raw > (resting ? 0.048 : 0.027);
    this.slow = clamp(this.slow + (slow ? 1 : -0.6), 0, 60);
    if (this.slow >= 45 && this.dpr > 0.8) {
      this.dpr = Math.max(0.8, this.dpr * 0.8);
      this.slow = 0;
      this.resize();
    }
  }

  dispose() {
    this.dead = true;
    cancelAnimationFrame(this.raf);
    for (const [k, f] of Object.entries(this.handlers)) this.canvas.removeEventListener(k, f);
    for (const t of this.tweens) t.stop();
    this.world.traverse((o) => { o.geometry?.dispose?.(); o.material?.dispose?.(); });
    for (const r of [this.rt, this.rayRt, this.nebula, ...this.mips]) r.dispose();
    this.gl.dispose();
    this.gl.forceContextLoss();
  }
}
