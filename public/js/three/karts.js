// House of Karts in 3D: draws whatever the Race says, sixty times a second.
// It decides nothing. If it can't keep up it lowers its own resolution, then
// turns shadows off, until it can.
import { T, paint } from './stage.js';
import { level } from '../look.js';
import { clock, forgetNoise } from './craft.js';
import { Post } from './post.js';
import { angle, clamp } from '../karts/world.js';
import { paintOf } from '../karts/kart.js';
import { Scenery, THEMES } from './karts_set.js';
import { BRASS, cardBack, cardGeometry, chipGeometry, chipMaterials, forgetShared, makeCar, mat, nameTag, RED, suitGeometry } from './karts_kit.js';

const PUFFS = 220;
const SKIDS = 420;
const TIER = ['#f3eadb', '#ffc65c', '#ff5d4a'];
const lerp = (a, b, f) => a + (b - a) * f;
const V = new T.Vector3();
const O = new T.Object3D();
const C = new T.Color();
O.rotation.order = 'YXZ';

export class View {
  constructor(host, { lost } = {}) {
    this.host = host;
    this.canvas = document.createElement('canvas');
    this.canvas.className = 'kt-canvas';
    host.prepend(this.canvas);
    this.calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.small = matchMedia('(pointer: coarse)').matches;
    this.level = level();
    this.gl = new T.WebGLRenderer({ canvas: this.canvas, antialias: this.level < 2, powerPreference: 'high-performance' });
    this.canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); if (!this.dead) lost?.(); });
    this.gl.shadowMap.enabled = true;
    this.gl.shadowMap.type = T.PCFSoftShadowMap;
    this.sharp = Math.min(devicePixelRatio || 1, this.small ? 1.4 : 1.6, Math.sqrt(3.2e6 / Math.max(1, innerWidth * innerHeight)));
    if (this.level > 1 && Post.can(this.gl)) {
      this.post = new Post(this.gl, { shade: this.level > 2 && !this.small });
      Object.assign(this.post.look, { reach: 1.1, dark: 1.2, shade: 0.75, glow: 0.075, vignette: 0.42, tiltShift: 0, exposure: 1.06, contrast: 1.06, saturation: 1.1 });
    } else { this.gl.toneMapping = T.NeutralToneMapping; this.gl.toneMappingExposure = 1.05; }
    this.gl.setPixelRatio(this.sharp);
    this.scene = new T.Scene();
    this.scene.environment = this.reflections();
    this.hemi = new T.HemisphereLight(0xffffff, 0x444444, 1.5);
    this.sun = new T.DirectionalLight(0xffffff, 2.4);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.setScalar(this.small ? 1024 : 2048);
    this.sun.shadow.radius = 3;
    this.sun.shadow.bias = -0.0008;
    this.sun.shadow.normalBias = 0.05;
    const s = this.sun.shadow.camera;
    s.left = s.bottom = -58; s.right = s.top = 58; s.near = 1; s.far = 240;
    this.scene.add(this.hemi, this.sun, this.sun.target);
    this.cam = new T.PerspectiveCamera(62, 1, 0.3, 900);
    this.look = { h: 0, x: 0, y: 0, z: 0, at: new T.Vector3(), fov: 62, shake: 0, set: false };
    this.karts = new Map();
    this.shots = new Map();
    this.chips = new Map();
    this.rings = [];
    this.slow = 0;
    this.frames = 0;
    this.makeThings();
    this.resize();
  }

  reflections() {
    const room = new T.Scene();
    room.background = new T.Color(0x231a18);
    const geo = new T.PlaneGeometry(1, 1);
    for (const [x, y, z, w, h, k] of [[0, 5, 0, 5, 5, 4], [-5, 2, 2, 3, 2, 2.2], [5, 2.5, -1, 2, 4, 1.8], [0, 1.5, -5, 6, 1, 1.2], [0, 1, 5, 4, 1, 1]]) {
      const p = new T.Mesh(geo, new T.MeshBasicMaterial({ color: new T.Color(k, k * 0.93, k * 0.82), side: T.DoubleSide }));
      p.position.set(x, y, z); p.scale.set(w, h, 1); p.lookAt(0, 0, 0);
      room.add(p);
    }
    const gen = new T.PMREMGenerator(this.gl);
    const map = gen.fromScene(room, 0.03).texture;
    gen.dispose();
    room.traverse((o) => { o.material?.dispose(); });
    geo.dispose();
    return map;
  }

  makeThings() {
    const S = this.scene;
    this.dyn = new T.Group();
    S.add(this.dyn);
    // cards to pick up
    this.cardMesh = new T.InstancedMesh(cardGeometry(1.7, 2.4, 0.1), new T.MeshStandardMaterial({ map: cardBack(), roughness: 0.5, emissive: '#5a2a20', emissiveIntensity: 0.5 }), 40);
    this.cardMesh.castShadow = true;
    this.cardMesh.frustumCulled = false;
    // one soft dot for halos
    this.dot = paint(64, 64, (x, w) => { const g = x.createRadialGradient(32, 32, 0, 32, 32, 32); g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.4, 'rgba(255,255,255,.35)'); g.addColorStop(1, 'rgba(255,255,255,0)'); x.fillStyle = g; x.fillRect(0, 0, w, w); });
    this.pool = new T.InstancedMesh(new T.PlaneGeometry(3.4, 3.4).rotateX(-Math.PI / 2), new T.MeshBasicMaterial({ map: this.dot, color: BRASS, transparent: true, opacity: 0.5, depthWrite: false }), 40);
    this.pool.frustumCulled = false;
    // puffs of dust, sparks and confetti: all one mesh
    const pg = new T.BufferGeometry();
    for (const [name, n] of [['position', 3], ['tone', 3], ['look', 3]]) pg.setAttribute(name, new T.BufferAttribute(new Float32Array(PUFFS * n), n).setUsage(T.DynamicDrawUsage));
    this.puffMesh = new T.Points(pg, new T.ShaderMaterial({
      transparent: true, depthWrite: false, uniforms: { tall: { value: 1 } },
      // look: size, how solid, how soft (dust is all edge, sparks have none)
      vertexShader: 'attribute vec3 tone; attribute vec3 look; uniform float tall; varying vec3 vT; varying vec3 vL; void main() { vT = tone; vL = look; vec4 p = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * p; gl_PointSize = look.x > 0.0 ? clamp(look.x * tall * projectionMatrix[1][1] / max(0.1, -p.z), 1.5, tall * 0.2) : 0.0; }',
      fragmentShader: 'varying vec3 vT; varying vec3 vL; void main() { float d = length(gl_PointCoord - 0.5) * 2.0; float a = vL.y * (1.0 - smoothstep(mix(0.82, 0.0, vL.z), 1.0, d)); if (a < 0.01) discard; gl_FragColor = vec4(vT, a);\n#include <colorspace_fragment>\n }',
    }));
    this.puffMesh.frustumCulled = false;
    this.puffs = Array.from({ length: PUFFS }, () => ({ life: 0 }));
    this.nextPuff = 0;
    // tyre marks
    const g = new T.BufferGeometry();
    this.skidPos = new Float32Array(SKIDS * 12);
    g.setAttribute('position', new T.BufferAttribute(this.skidPos, 3).setUsage(T.DynamicDrawUsage));
    const idx = [];
    for (let i = 0; i < SKIDS; i++) idx.push(i * 4, i * 4 + 1, i * 4 + 2, i * 4 + 2, i * 4 + 1, i * 4 + 3);
    g.setIndex(idx);
    this.skid = new T.Mesh(g, new T.MeshBasicMaterial({ color: '#120b0b', transparent: true, opacity: 0.3, depthWrite: false, side: T.DoubleSide, polygonOffset: true, polygonOffsetFactor: -3 }));
    this.skid.frustumCulled = false;
    this.nextSkid = 0;
    // weapons are the suits themselves
    this.geo = { S: suitGeometry('S', 0.22), C: suitGeometry('C', 0.3), H: suitGeometry('H', 0.2), D: suitGeometry('D', 0.2), chip: chipGeometry(), bubble: new T.SphereGeometry(1, 24, 16), ring: new T.TorusGeometry(1, 0.05, 8, 60).rotateX(Math.PI / 2), blob: new T.PlaneGeometry(3.6, 4.4).rotateX(-Math.PI / 2) };
    this.mats = {
      S: mat('#2b2523', { roughness: 0.25, metalness: 0.4, envMapIntensity: 1.3, emissive: '#5a1420', emissiveIntensity: 0.6 }),
      C: mat('#26302a', { roughness: 0.3, metalness: 0.3, envMapIntensity: 1.2, emissive: '#1d3a22', emissiveIntensity: 0.8 }),
      H: mat('#c8475a', { roughness: 0.3, emissive: '#8a1c30', emissiveIntensity: 0.6 }),
      D: mat('#ffc65c', { roughness: 0.25, metalness: 0.4, emissive: '#b06a10', emissiveIntensity: 0.6 }),
      bubble: new T.MeshPhysicalMaterial({ color: '#e58a98', transparent: true, opacity: 0.13, roughness: 0.05, envMapIntensity: 1.6, depthWrite: false }),
      ring: new T.MeshBasicMaterial({ color: '#ff9aa8', transparent: true, depthWrite: false }),
      blob: new T.MeshBasicMaterial({ map: this.dot, color: '#000000', transparent: true, opacity: 0.55, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4 }),
    };
    for (const [name, color, glow] of [['red', '#c94a5c', '#3a0f18'], ['gold', '#ffc65c', '#6a4210']]) this.mats[name] = chipMaterials().map((m) => { m.color.set(color); m.emissive.set(glow); return m; });
    S.add(this.cardMesh, this.pool, this.puffMesh, this.skid);
  }

  resize() {
    const w = this.host.clientWidth;
    const h = this.host.clientHeight;
    if (!w || !h) return;
    this.w = w; this.h = h;
    this.gl.setSize(w, h, false);
    this.post?.setSize(w * this.sharp, h * this.sharp);
    this.cam.aspect = w / h;
    this.puffMesh.material.uniforms.tall.value = h * this.sharp * 0.5;
    // an upright phone sees less to the sides: open the lens up
    this.wide = w / h < 0.8 ? 20 : w / h < 1.2 ? 9 : 0;
    this.lift = null;
    this.cam.updateProjectionMatrix();
  }

  /** Point the view at a race (or at the garage, which is a race that never starts). */
  load(race) {
    if (this.set?.world.id !== race.world.id) {
      this.set?.dispose();
      this.set = new Scenery(race.world);
      this.scene.add(this.set.group);
      const c = THEMES[race.world.def.theme];
      this.theme = c;
      this.scene.background = new T.Color(c.sky);
      this.scene.fog = new T.Fog(c.sky, c.fog[0], c.fog[1]);
      this.hemi.color.set(c.hemi[0]); this.hemi.groundColor.set(c.hemi[1]); this.hemi.intensity = c.hemi[2];
      this.sun.color.set(c.sun[0]); this.sun.intensity = c.sun[1];
      if (this.post) Object.assign(this.post.look, c.film || { shadowTint: [0.97, 0.97, 1.05], lightTint: [1.03, 1, 0.95], glow: 0.075 });
    }
    if (this.race !== race) {
      for (const m of this.shots.values()) this.dyn.remove(m);
      for (const m of this.chips.values()) this.dyn.remove(m);
      this.shots.clear(); this.chips.clear();
      this.skidPos.fill(0);
      this.skid.geometry.attributes.position.needsUpdate = true;
      this.look.set = false;
    }
    this.race = race;
    const seen = new Set();
    for (const kart of race.karts) {
      const key = `${kart.k}|${kart.pid || kart.name}|${kart.car}|${kart.color}|${kart.name}`;
      seen.add(key);
      let v = this.karts.get(key);
      if (!v) {
        const color = paintOf(kart.color);
        const g = makeCar(kart.car, color, kart.bot);
        const tag = nameTag(kart.name, color);
        tag.position.y = g.userData.height + 0.75;
        const bubble = new T.Mesh(this.geo.bubble, this.mats.bubble);
        bubble.position.y = 0.8; bubble.scale.set(1.75, 1.45, 2.1); bubble.visible = false;
        const heart = new T.Mesh(this.geo.H, this.mats.H);
        heart.visible = false;
        const blob = new T.Mesh(this.geo.blob, this.mats.blob);
        const ram = new T.Mesh(this.geo.D, this.mats.D);
        ram.position.set(0, 0.7, 2.5); ram.rotation.x = Math.PI / 2; ram.scale.setScalar(1.5); ram.visible = false;
        g.add(tag, bubble, heart, ram);
        this.dyn.add(g, blob);
        v = { g, tag, bubble, heart, blob, ram, roll: 0, spin: 0, lean: 0, color, lastSkid: null };
        this.karts.set(key, v);
      }
      v.kart = kart;
      kart.look = v;
    }
    for (const [key, v] of [...this.karts]) if (!seen.has(key)) { this.dropKart(v); this.karts.delete(key); }
  }

  dropKart(v) {
    this.dyn.remove(v.g, v.blob);
    v.tag.material.map.dispose();
    v.tag.material.dispose();
    v.g.userData.enamel.dispose();
  }

  // ---------------------------------------------------------------- effects
  puff(x, y, z, o = {}) {
    const p = this.puffs[this.nextPuff];
    const tone = this.puffMesh.geometry.attributes.tone;
    C.set(o.color || this.theme.dust).toArray(tone.array, this.nextPuff * 3);
    tone.needsUpdate = true;
    this.nextPuff = (this.nextPuff + 1) % PUFFS;
    Object.assign(p, { x, y, z, vx: o.vx || 0, vy: o.vy ?? 1.5, vz: o.vz || 0, fall: o.fall || 0, size: o.size || 0.5, grow: o.grow ?? 1.6, life: o.life || 0.5, all: o.life || 0.5, soft: o.soft ?? (o.color ? 0 : 1), solid: o.solid ?? (o.color ? 1 : 0.34) });
  }

  burst(x, y, z, n, colors, speed = 9, size = 0.28) {
    if (this.calm) n = Math.ceil(n / 4);
    for (let i = 0; i < n; i++) {
      const a = Math.random() * 6.3;
      const v = speed * (0.35 + Math.random() * 0.65);
      this.puff(x, y, z, { vx: Math.sin(a) * v, vz: Math.cos(a) * v, vy: 3 + Math.random() * speed * 0.7, fall: 22, size: size * (0.6 + Math.random() * 0.8), grow: 0.4, life: 0.5 + Math.random() * 0.5, color: colors[i % colors.length] });
    }
  }

  ring(x, y, z, to, color, ms = 450) {
    const m = new T.Mesh(this.geo.ring, this.mats.ring.clone());
    m.material.color.set(color);
    m.position.set(x, y + 0.4, z);
    this.dyn.add(m);
    this.rings.push({ m, at: performance.now(), ms, to });
  }

  cue(name, kart, extra) {
    if (!this.race || !this.set) return;
    const near = kart && kart === this.target;
    const at = kart && [kart.x, kart.y + 0.8, kart.z];
    if (name === 'hurt') { this.burst(...at, 22, [kart.look?.color || RED, '#f3eadb', BRASS], 10); if (near) this.look.shake = 0.7; } else if (name === 'block') { this.ring(kart.x, kart.y, kart.z, 3.4, '#ff9aa8', 320); this.burst(...at, 10, ['#e58a98', '#f3eadb'], 7); } else if (name === 'bump') { this.burst(...at, 5, ['#ffd58c', BRASS], 6, 0.16); if (near) this.look.shake = Math.max(this.look.shake, Math.min(0.35, extra * 0.02)); } else if (name === 'nudge') this.burst(...at, 3, ['#ffd58c'], 5, 0.14);
    else if (name === 'draw' && extra > 0) this.burst(...at, 6, [BRASS, '#f3eadb'], 5, 0.18);
    else if (name === 'chip') this.burst(...at, 3, [BRASS], 4, 0.16);
    else if (name === 'land') for (let i = 0; i < 8; i++) { const a = (i / 8) * 6.3; this.puff(kart.x, kart.y + 0.2, kart.z, { vx: Math.sin(a) * 5, vz: Math.cos(a) * 5, vy: 0.6, size: 0.9 }); } else if (name === 'play' && extra.suit === 'H') this.ring(kart.x, kart.y, kart.z, extra.n === 2 ? 11 : 4, '#ff9aa8', extra.n === 2 ? 480 : 380);
    else if (name === 'finish') { for (let i = 0; i < 3; i++) this.burst(kart.x, kart.y + 3 + i, kart.z, 14, [kart.look?.color || RED, BRASS, '#f3eadb', '#71834e'], 9, 0.24); } else if (name === 'ache') this.burst(...at, 6, ['#74303b'], 4, 0.22);
    else if (name === 'ping') this.burst(extra.x, extra.y + 0.7, extra.z, 4, ['#ffd58c'], 6, 0.13);
    else if (name === 'jackpot') this.ring(0, 0.4, 0, 18, BRASS, 900);
  }

  drawEffects(dt) {
    const { position, look } = this.puffMesh.geometry.attributes;
    this.puffs.forEach((p, i) => {
      if (p.life <= 0) return;
      p.life -= dt;
      if (p.life <= 0) { look.setXYZ(i, 0, 0, 0); return; }
      p.vy -= p.fall * dt;
      p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt;
      const f = 1 - p.life / p.all;
      position.setXYZ(i, p.x, p.y, p.z);
      look.setXYZ(i, p.size * (1 + p.grow * f), p.solid * Math.min(1, (1 - f) * 2), p.soft);
    });
    position.needsUpdate = look.needsUpdate = true;
    const now = performance.now();
    this.rings = this.rings.filter((r) => {
      const f = (now - r.at) / r.ms;
      if (f >= 1) { this.dyn.remove(r.m); r.m.material.dispose(); return false; }
      r.m.scale.setScalar(0.5 + r.to * (1 - (1 - f) ** 3));
      r.m.material.opacity = 1 - f;
      return true;
    });
  }

  // ---------------------------------------------------------------- things on the track
  drawKarts(dt, alpha) {
    const race = this.race;
    const w = race.world;
    for (const v of this.karts.values()) {
      const kart = v.kart;
      const mine = race.drives(kart) && kart.old;
      const f = mine ? alpha : 1;
      const x = lerp(mine ? kart.old.x : kart.x, kart.x, f);
      const y = lerp(mine ? kart.old.y : kart.y, kart.y, f);
      const z = lerp(mine ? kart.old.z : kart.z, kart.z, f);
      const h = mine ? angle(kart.old.h + angle(kart.h - kart.old.h) * f) : kart.h;
      v.x = x; v.y = y; v.z = z; v.h = h;
      const { lean, wheels, flame, pawn } = v.g.userData;
      const speed = kart.forward;
      v.g.position.set(x, y, z);
      // sit along the slope
      let pitch = 0;
      if (w.kind === 'race' && !kart.air) pitch = -Math.atan(w.rise[kart.q.i] * (Math.sin(h) * kart.q.tx + Math.cos(h) * kart.q.tz));
      else if (kart.air) pitch = clamp(-kart.vy * 0.02, -0.25, 0.25);
      v.pitch = lerp(v.pitch || 0, pitch, Math.min(1, 10 * dt));
      v.lean = lerp(v.lean, kart.slide ? kart.slide * 0.42 : 0, Math.min(1, 9 * dt));
      v.spin = kart.hurt > 0 ? v.spin + dt * 13 : v.spin * Math.max(0, 1 - 10 * dt);
      v.g.rotation.set(v.pitch, h - v.lean + v.spin, 0, 'YXZ');
      lean.rotation.z = lerp(lean.rotation.z, clamp(kart.yaw * speed * 0.0045, -0.16, 0.16), Math.min(1, 8 * dt));
      lean.position.y = Math.abs(speed) > 2 ? Math.sin(performance.now() * 0.03 + kart.k) * 0.012 : 0;
      pawn.rotation.z = lean.rotation.z * -1.4;
      v.roll += (speed * dt) / 0.4;
      wheels.forEach((wh, i) => { wh.spin.rotation.x = v.roll * (0.4 / wh.r); if (i < 2) wh.hub.rotation.y = -kart.steer * 0.42 + v.lean * 0.6; });
      const boosting = kart.boost > 0;
      flame.visible = boosting;
      if (boosting) flame.scale.set(1, 1, 0.7 + Math.random() * 0.8);
      const t = race.time;
      const shield = kart.shield > t || kart.solid > t;
      v.bubble.visible = shield;
      if (shield) { const ending = kart.shield - t < 2 && kart.solid < t; v.bubble.visible = !ending || Math.floor(t * 8) % 2 === 0; v.bubble.scale.setScalar(1.72 + Math.sin(t * 5) * 0.03); }
      v.heart.visible = kart.slow > 0;
      if (kart.slow > 0) { v.heart.position.set(0, v.g.userData.height + 0.2 + Math.sin(t * 6) * 0.1, 0); v.heart.rotation.set(0, t * 4, Math.PI); }
      v.ram.visible = kart.ram > t;
      v.ram.rotation.y = t * 7;
      v.tag.visible = kart !== this.target && race.phase !== 'garage' ? true : race.phase === 'garage';
      const gap = Math.hypot(x - this.cam.position.x, z - this.cam.position.z);
      v.tag.material.opacity = clamp((80 - gap) / 20, 0, 1) * clamp((gap - 4) / 4, 0.0, 1);
      const size = clamp(gap * 0.042, 0.5, 1.9);
      v.tag.scale.set(4 * size, size, 1);
      v.blob.position.set(x, kart.q.y + 0.12, z);
      v.blob.rotation.set(0, h, 0);
      v.blob.scale.setScalar(clamp(1 - (y - kart.q.y) * 0.12, 0.4, 1));
      this.trail(v, kart, dt, speed);
    }
  }

  trail(v, kart, dt, speed) {
    const sin = Math.sin(v.h);
    const cos = Math.cos(v.h);
    const back = (s) => [v.x - sin * 1.1 - cos * s * 0.85, kart.y, v.z - cos * 1.1 + sin * s * 0.85];
    const grounded = !kart.air;
    if (kart.slide && grounded) {
      v.puffed = (v.puffed || 0) - dt;
      const tier = kart.tier;
      if (v.puffed <= 0) {
        v.puffed = this.small ? 0.07 : 0.035;
        for (const s of [-1, 1]) {
          const [x, y, z] = back(s);
          if (tier) this.puff(x, y + 0.15, z, { vx: -sin * 3 + (Math.random() - 0.5) * 5, vz: -cos * 3 + (Math.random() - 0.5) * 5, vy: 2 + Math.random() * 3, fall: 14, size: 0.16 + tier * 0.03, grow: 0, life: 0.3, color: TIER[tier - 1] });
          else this.puff(x + (Math.random() - 0.5) * 0.5, y + 0.05, z + (Math.random() - 0.5) * 0.5, { vx: Math.random() - 0.5, vz: Math.random() - 0.5, vy: 0.7 + Math.random(), size: 0.5 + Math.random() * 0.4, grow: 2.2, life: 0.35 + Math.random() * 0.3 });
        }
      }
    } else if (kart.q.rough && grounded && speed > 8 && Math.random() < dt * 24) { const [x, y, z] = back(Math.random() < 0.5 ? -1 : 1); this.puff(x, y + 0.1, z, { vy: 2, size: 0.8, solid: 0.5, life: 0.5 }); }
    if (kart.boost > 0 && Math.random() < dt * 40) this.puff(v.x - sin * 2 + (Math.random() - 0.5) * 0.3, kart.y + 0.5, v.z - cos * 2 + (Math.random() - 0.5) * 0.3, { vy: 0.5, size: 0.7, grow: 0.8, life: 0.28, color: '#ffc774', soft: 1, solid: 0.55 });
    // tyre marks while sliding or spinning
    const mark = grounded && (kart.slide || kart.hurt > 0) && speed > 3;
    if (mark) {
      const now = [back(-1), back(1)];
      if (v.lastSkid && Math.hypot(now[0][0] - v.lastSkid[0][0], now[0][2] - v.lastSkid[0][2]) > 0.7) {
        for (const i of [0, 1]) this.addSkid(v.lastSkid[i], now[i], cos, sin);
        v.lastSkid = now;
      } else if (!v.lastSkid) v.lastSkid = now;
    } else v.lastSkid = null;
  }

  addSkid(a, b, cos, sin) {
    const o = this.nextSkid * 12;
    const p = this.skidPos;
    const wx = cos * 0.13;
    const wz = -sin * 0.13;
    [[a, 1], [a, -1], [b, 1], [b, -1]].forEach(([q, s], i) => { p[o + i * 3] = q[0] + wx * s; p[o + i * 3 + 1] = q[1] + 0.11; p[o + i * 3 + 2] = q[2] + wz * s; });
    this.nextSkid = (this.nextSkid + 1) % SKIDS;
    this.skid.geometry.attributes.position.needsUpdate = true;
  }

  drawThings(now) {
    const race = this.race;
    const w = race.world;
    const t = race.time;
    // cards
    const show = race.cards !== false;
    this.cardMesh.count = this.pool.count = show ? w.boxes.length : 0;
    if (show) w.boxes.forEach((b, i) => {
      const wait = (race.boxes[i] || 0) - t;
      const grow = wait > 0 ? 0 : clamp(1 + wait * -2.5, 0.001, 1);
      O.position.set(b.x, b.y + 1.55 + Math.sin(now * 0.002 + i) * 0.14, b.z);
      O.rotation.set(0.12, now * 0.0016 + i * 0.7, 0);
      O.scale.setScalar(Math.max(0.0001, grow));
      O.updateMatrix();
      this.cardMesh.setMatrixAt(i, O.matrix);
      O.position.y = b.y + 0.13;
      O.rotation.set(0, 0, 0);
      O.updateMatrix();
      this.pool.setMatrixAt(i, O.matrix);
    });
    this.cardMesh.instanceMatrix.needsUpdate = this.pool.instanceMatrix.needsUpdate = true;
    // darts and traps
    for (const [id, m] of this.shots) if (!race.shots.has(id)) { this.dyn.remove(m); this.shots.delete(id); }
    for (const s of race.shots.values()) {
      if (s.kind !== 'dart' && s.kind !== 'homer' && s.kind !== 'trap') continue;
      let m = this.shots.get(s.id);
      if (!m) {
        const suit = s.kind === 'trap' ? 'C' : 'S';
        m = new T.Mesh(this.geo[suit], this.mats[suit]);
        m.castShadow = true;
        m.scale.setScalar(s.kind === 'trap' ? 2.1 : 1.8);
        this.dyn.add(m);
        this.shots.set(s.id, m);
        m.userData.born = now;
      }
      if (s.kind === 'trap') {
        const age = Math.min(1, (now - m.userData.born) / 260);
        m.position.set(s.x, s.y + 1.12 + Math.sin(age * Math.PI) * 0.8, s.z);
        m.rotation.set(0, now * 0.0012 + s.id, 0);
        m.scale.setScalar(2.1 * age + 0.01);
      } else {
        m.position.set(s.x, s.y + 0.85, s.z);
        m.rotation.set(Math.PI / 2, s.h, now * 0.012, 'YXZ');
        if (Math.random() < 0.6) this.puff(s.x, s.y + 0.8, s.z, { vy: 0.4, size: 0.5, life: 0.35, soft: 1, solid: 0.5, color: s.kind === 'homer' ? '#d8566a' : '#a0908a' });
      }
    }
    // chips
    for (const [id, m] of this.chips) if (!race.chips.has(id)) { this.dyn.remove(m); this.chips.delete(id); }
    for (const c of race.chips.values()) {
      let m = this.chips.get(c.id);
      if (!m) {
        m = new T.Mesh(this.geo.chip, c.v >= 5 ? this.mats.gold : this.mats.red);
        m.scale.set(c.v >= 5 ? 1.5 : 1, 0.3, c.v >= 5 ? 1.5 : 1);
        m.castShadow = true;
        m.userData.born = now;
        this.dyn.add(m);
        this.chips.set(c.id, m);
      }
      const f = Math.min(1, (now - m.userData.born) / 480);
      const from = c.from || [c.x, c.z];
      m.position.set(lerp(from[0], c.x, f), 1.1 + Math.sin(f * Math.PI) * (c.from ? 3.4 : 6 * (1 - f)), lerp(from[1], c.z, f));
      m.rotation.set(1.25, now * 0.0022 + c.id, 0, 'YXZ');
    }
  }

  // ---------------------------------------------------------------- the camera
  /** mode: 'garage' | 'sweep' (the whole track) | 'drive'. `back` looks behind. */
  camera(mode, target, dt, back) {
    const cam = this.cam;
    const L = this.look;
    const race = this.race;
    this.target = mode === 'drive' ? target : null;
    const now = performance.now() * 0.001;
    let fov = 62;
    if (mode === 'garage') {
      const v = target?.look;
      const x = v?.x ?? 0;
      const z = v?.z ?? 0;
      const h = (v?.h ?? 0) + 0.55 + Math.sin(now * 0.22) * 0.5;
      const d = this.w / this.h < 1 ? 10.5 : 9.2;
      cam.position.set(x + Math.sin(h) * d, (v?.y ?? 0) + 3.1, z + Math.cos(h) * d);
      // leave room for the panel: aim a little to one side, or above on a phone
      const side = this.w / this.h < 1 ? 0 : 2.4;
      V.set(x - Math.cos(h) * -side, (v?.y ?? 0) + (this.w / this.h < 1 ? -0.6 : 0.7), z + Math.sin(h) * -side);
      cam.lookAt(V);
      fov = 48;
      L.set = false;
    } else if (mode === 'sweep' || !target?.look) {
      const r = race.world.kind === 'race' ? 150 : 96;
      const a = now * 0.16;
      cam.position.set(Math.sin(a) * r, race.world.kind === 'race' ? 92 : 58, Math.cos(a) * r * 0.86);
      cam.lookAt(0, 0, 0);
      fov = 50;
      L.set = false;
    } else {
      const v = target.look;
      const t = race.time;
      const want = v.h - (target.slide ? target.slide * 0.13 : 0);
      if (!L.set) { L.h = want; L.y = v.y; L.set = true; L.fov = 62; }
      L.h = angle(L.h + angle(want - L.h) * (1 - Math.exp(-(target.hurt > 0 ? 1.5 : 6.5) * dt)));
      L.y += (v.y - L.y) * (1 - Math.exp(-9 * dt));
      // before the start: swing round from the front of the car
      const swing = race.phase === 'grid' && t < -2.6 ? clamp((-2.6 - t) / 3.6, 0, 1) : 0;
      const ease = swing * swing * (3 - 2 * swing);
      const h = L.h + (back ? Math.PI : 0) + ease * 2.5;
      const fast = clamp(target.speed / 30, 0, 1.45);
      const d = 6.9 + fast * 1.1 + ease * 1.5;
      const up = 3.05 + fast * 0.15 - ease * 0.8;
      cam.position.set(v.x - Math.sin(h) * d, L.y + up, v.z - Math.cos(h) * d);
      const world = race.world;
      if (world.kind === 'arena') { const r = Math.hypot(cam.position.x, cam.position.z); if (r > world.radius + 1) cam.position.y += (r - world.radius) * 0.35; }
      for (const p of world.posts) { // never look out from inside a stack of chips
        const dx = cam.position.x - p.x;
        const dz = cam.position.z - p.z;
        const gap = Math.hypot(dx, dz) || 0.01;
        const room = p.r + 1.6;
        if (gap < room) { cam.position.x = p.x + (dx / gap) * room; cam.position.z = p.z + (dz / gap) * room; }
      }
      const ahead = lerp(5.2, 0.5, ease);
      V.set(v.x + Math.sin(h) * ahead, L.y + 1.15, v.z + Math.cos(h) * ahead);
      if (L.shake > 0 && !this.calm) { L.shake = Math.max(0, L.shake - dt * 1.6); const s = L.shake * L.shake * 0.9; V.x += (Math.random() - 0.5) * s; V.y += (Math.random() - 0.5) * s; V.z += (Math.random() - 0.5) * s; }
      cam.lookAt(V);
      fov = 60 + (this.calm ? 0 : (target.boost > 0 ? 13 : 0) + fast * 4);
    }
    L.fov += (fov + this.wide - L.fov) * Math.min(1, (mode === 'drive' ? 6 : 60) * dt);
    if (Math.abs(cam.fov - L.fov) > 0.02) { cam.fov = L.fov; cam.updateProjectionMatrix(); }
    // phones keep the pedals and cards at the bottom: slide the picture up out of their way
    const lift = this.wide === 20 ? { drive: 0.1, garage: 0.17 }[mode] || 0.06 : this.h < 440 && mode === 'drive' ? 0.09 : 0;
    if (lift !== this.lift) { this.lift = lift; if (lift) cam.setViewOffset(this.w, this.h, 0, this.h * lift, this.w, this.h); else cam.clearViewOffset(); }
    // the light follows whoever we're watching, in steps so shadows don't crawl
    const f = target?.look && mode !== 'sweep' ? target.look : { x: 0, z: 0 };
    const ahead = mode === 'drive' ? 22 : 0;
    const lx = Math.round((f.x + Math.sin(L.h) * ahead) / 4) * 4;
    const lz = Math.round((f.z + Math.cos(L.h) * ahead) / 4) * 4;
    this.sun.target.position.set(lx, 0, lz);
    this.sun.position.set(lx - 42, 78, lz + 30);
  }

  frame(dt, { mode, target, back }) {
    if (!this.race || !this.w || this.dead) return;
    const now = performance.now();
    this.drawKarts(dt, clamp(this.race.alpha ?? 1, 0, 1));
    this.drawThings(now);
    this.drawEffects(dt);
    this.camera(mode, target, dt, back);
    this.set.tick(this.race.time, now);
    clock.value = now / 1000;
    this.set.sky.position.copy(this.cam.position);
    if (this.post) this.post.render(this.scene, this.cam, now / 1000); else this.gl.render(this.scene, this.cam);
    this.pace(dt);
  }

  /** Too slow for a while? Draw fewer pixels, then no shadows. */
  pace(dt) {
    this.frames++;
    if (this.frames < 90 || document.hidden) return; // ignore the first moments, when shaders are compiling
    this.slow = this.slow * 0.97 + dt * 0.03;
    if (this.slow < 1 / 40 || this.frames - (this.tuned || 0) < 90) return;
    this.tuned = this.frames;
    this.slow = 1 / 60;
    if (this.post?.shade) { this.post.shade = false; return; }
    if (this.sharp > 0.8) { this.sharp = Math.max(0.75, this.sharp * 0.78); this.gl.setPixelRatio(this.sharp); this.resize(); } else if (this.sun.castShadow) this.sun.castShadow = false;
  }

  dispose() {
    this.dead = true;
    this.set?.dispose();
    for (const v of this.karts.values()) this.dropKart(v);
    this.karts.clear();
    this.scene.traverse((o) => { o.geometry?.dispose(); for (const m of [o.material].flat()) if (m) { m.map?.dispose(); m.dispose(); } });
    forgetShared();
    for (const g of Object.values(this.geo)) g.dispose();
    for (const m of Object.values(this.mats).flat()) { m.map?.dispose(); m.dispose(); }
    this.scene.environment?.dispose();
    this.dot.dispose();
    this.post?.dispose();
    forgetNoise();
    this.gl.dispose();
    this.gl.forceContextLoss();
    this.canvas.remove();
  }
}
