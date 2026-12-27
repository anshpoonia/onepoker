// The toys of House of Karts: cars, suits, chips, cards and other small things.
// Everything is made in code; there are no model or image files.
import { T, paint } from './stage.js';
import { noiseBlock } from './craft.js';

/** A little life in a surface: fibres, grain and wear, worked out from where it is in the world. */
function worn(m, grain) {
  if (!grain) return m;
  m.onBeforeCompile = (s) => {
    s.uniforms.uNoise = { value: noiseBlock() };
    s.uniforms.uGrain = { value: new T.Vector3(...grain) }; // how fine, how deep, how much it varies
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vAt;').replace('#include <project_vertex>', `#include <project_vertex>
      { vec4 q = vec4(transformed, 1.);
        #ifdef USE_INSTANCING
          q = instanceMatrix * q;
        #endif
        vAt = (modelMatrix * q).xyz; }`);
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nuniform highp sampler3D uNoise; uniform vec3 uGrain; varying vec3 vAt; float gFine, gWide;')
      .replace('#include <color_fragment>', `#include <color_fragment>
        gFine = texture(uNoise, vAt * uGrain.x * 8. / 48.).r; gWide = texture(uNoise, vAt * uGrain.x * .9 / 48.).g;
        diffuseColor.rgb *= 1. + uGrain.z * ((gWide - .5) * 1.5 + (gFine - .5) * .5);`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = clamp(roughnessFactor * (.82 + .36 * gWide), .04, 1.);')
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        { vec3 sx = dFdx(-vViewPosition), sy = dFdy(-vViewPosition); float hh = gFine * uGrain.y, hx = dFdx(hh), hy = dFdy(hh); vec3 r1 = cross(sy, normal), r2 = cross(normal, sx); float det = dot(sx, r1);
          normal = normalize(abs(det) * normal - sign(det) * (clamp(hx, -.05, .05) * r1 + clamp(hy, -.05, .05) * r2)); }`);
  };
  m.customProgramCacheKey = () => 'worn';
  return m;
}
export const mat = (color, { grain = [0.9, 0.012, 0.16], ...o } = {}) => worn(new T.MeshStandardMaterial({ color, roughness: 0.75, metalness: 0, envMapIntensity: 0.6, ...o }), grain);
export const flat = (color, { grain = [1.3, 0.03, 0.3], ...o } = {}) => worn(new T.MeshStandardMaterial({ color, roughness: 0.94, metalness: 0, envMapIntensity: 0.3, ...o }), grain);
/** Enamel under a coat of lacquer. */
export const lacquer = (color, o = {}) => new T.MeshPhysicalMaterial({ color, roughness: 0.34, metalness: 0.25, envMapIntensity: 1, clearcoat: 1, clearcoatRoughness: 0.08, ...o });
export const INK = '#2b2523';
export const IVORY = '#f3eadb';
export const BRASS = '#c49a55';
export const RED = '#a5303f';

/** The four suits as outlines about one unit high, standing on y = −0.5. */
export function suitShape(s) {
  const p = new T.Shape();
  if (s === 'D') { p.moveTo(0, 0.5); p.quadraticCurveTo(0.14, 0.2, 0.38, 0); p.quadraticCurveTo(0.14, -0.2, 0, -0.5); p.quadraticCurveTo(-0.14, -0.2, -0.38, 0); p.quadraticCurveTo(-0.14, 0.2, 0, 0.5); }
  if (s === 'H') { p.moveTo(0, -0.5); p.bezierCurveTo(-0.14, -0.26, -0.5, -0.08, -0.5, 0.2); p.bezierCurveTo(-0.5, 0.54, -0.1, 0.56, 0, 0.26); p.bezierCurveTo(0.1, 0.56, 0.5, 0.54, 0.5, 0.2); p.bezierCurveTo(0.5, -0.08, 0.14, -0.26, 0, -0.5); }
  if (s === 'S') { p.moveTo(0, 0.5); p.bezierCurveTo(-0.12, 0.24, -0.48, 0.1, -0.48, -0.14); p.bezierCurveTo(-0.48, -0.4, -0.16, -0.42, -0.06, -0.22); p.quadraticCurveTo(-0.07, -0.4, -0.2, -0.5); p.lineTo(0.2, -0.5); p.quadraticCurveTo(0.07, -0.4, 0.06, -0.22); p.bezierCurveTo(0.16, -0.42, 0.48, -0.4, 0.48, -0.14); p.bezierCurveTo(0.48, 0.1, 0.12, 0.24, 0, 0.5); }
  if (s === 'C') { p.moveTo(0.05, -0.12); p.absarc(0.25, -0.08, 0.225, Math.PI + 0.2, Math.PI * 2.62, false); p.absarc(0, 0.27, 0.225, -0.5, Math.PI + 0.5, false); p.absarc(-0.25, -0.08, 0.225, Math.PI * 0.38, Math.PI * 2 - 0.2, false); p.quadraticCurveTo(-0.05, -0.4, -0.18, -0.5); p.lineTo(0.18, -0.5); p.quadraticCurveTo(0.05, -0.4, 0.05, -0.12); }
  return p;
}
export function suitGeometry(s, deep = 0.16) {
  const g = new T.ExtrudeGeometry(suitShape(s), { depth: deep, bevelEnabled: true, bevelThickness: 0.05, bevelSize: 0.05, bevelOffset: -0.03, bevelSegments: 2, curveSegments: 10 });
  g.translate(0, 0, -deep / 2);
  return g;
}

/** Draw a suit on a 2D canvas, h pixels high. */
export function drawSuit(x, s, cx, cy, h, color) {
  const pts = suitShape(s).getPoints(10);
  x.fillStyle = color;
  x.beginPath();
  pts.forEach((p, i) => x[i ? 'lineTo' : 'moveTo'](cx + p.x * h, cy - p.y * h));
  x.closePath();
  x.fill();
}

function roundRect(w, h, r) {
  const s = new T.Shape();
  const x = w / 2;
  const y = h / 2;
  s.absarc(x - r, y - r, r, 0, Math.PI / 2);
  s.absarc(-x + r, y - r, r, Math.PI / 2, Math.PI);
  s.absarc(-x + r, -y + r, r, Math.PI, Math.PI * 1.5);
  s.absarc(x - r, -y + r, r, Math.PI * 1.5, Math.PI * 2);
  return s;
}
export function cardGeometry(w, h, thick = 0.12) {
  const g = new T.ExtrudeGeometry(roundRect(w, h, Math.min(w, h) * 0.09), { depth: thick, bevelEnabled: false, curveSegments: 4 });
  g.translate(0, 0, -thick / 2);
  const p = g.attributes.position;
  const uv = g.attributes.uv;
  const n = g.attributes.normal;
  for (let i = 0; i < p.count; i++) { const f = n.getZ(i) < -0.5 ? -1 : 1; uv.setXY(i, 0.5 + (f * p.getX(i)) / w, p.getY(i) / h + 0.5); }
  return g;
}

export function cardBack(color = '#7c2836') {
  return paint(192, 270, (x, w, h) => {
    x.fillStyle = IVORY; x.fillRect(0, 0, w, h);
    x.fillStyle = color; x.fillRect(12, 12, w - 24, h - 24);
    x.strokeStyle = BRASS; x.lineWidth = 3; x.strokeRect(20, 20, w - 40, h - 40);
    x.save(); x.beginPath(); x.rect(24, 24, w - 48, h - 48); x.clip();
    x.strokeStyle = 'rgba(243,234,219,.2)'; x.lineWidth = 2;
    for (let i = -h; i < w + h; i += 16) { x.beginPath(); x.moveTo(i, 0); x.lineTo(i + h, h); x.moveTo(i, h); x.lineTo(i + h, 0); x.stroke(); }
    x.restore();
    x.fillStyle = color; x.beginPath(); x.arc(w / 2, h / 2, 40, 0, 7); x.fill();
    x.strokeStyle = BRASS; x.lineWidth = 3; x.stroke();
    drawSuit(x, 'S', w / 2, h / 2, 48, BRASS);
  });
}
export function cardFace(rank, suit) {
  const ink = suit === 'H' || suit === 'D' ? RED : INK;
  return paint(192, 270, (x, w, h) => {
    x.fillStyle = IVORY; x.fillRect(0, 0, w, h);
    x.strokeStyle = 'rgba(43,37,35,.18)'; x.lineWidth = 3; x.strokeRect(1, 1, w - 2, h - 2);
    const corner = () => {
      x.fillStyle = ink; x.font = '600 46px Palatino, Georgia, serif'; x.textAlign = 'center'; x.textBaseline = 'middle';
      x.fillText(rank, 28, 34); drawSuit(x, suit, 28, 74, 28, ink);
    };
    corner();
    x.save(); x.translate(w, h); x.rotate(Math.PI); corner(); x.restore();
    drawSuit(x, suit, w / 2, h / 2, 112, ink);
  });
}

// ------------------------------------------------------------------ chips and dice
export function chipGeometry() { return new T.CylinderGeometry(1, 1, 1, 28); }
/** White where the colour goes, so one texture does for every colour of chip. */
export function chipMaterials() {
  const side = paint(256, 16, (x, w, h) => {
    x.fillStyle = '#fff'; x.fillRect(0, 0, w, h);
    x.fillStyle = '#f3eadb'; for (let k = 0; k < 6; k++) x.fillRect(((k + 0.3) / 6) * w, 0, w * 0.07, h);
    x.fillStyle = 'rgba(0,0,0,.4)'; x.fillRect(0, 0, w, 1.6); x.fillRect(0, h - 1.6, w, 1.6);
  });
  const top = paint(128, 128, (x, w) => {
    const m = w / 2;
    x.fillStyle = '#fff'; x.fillRect(0, 0, w, w);
    x.fillStyle = 'rgba(0,0,0,.18)'; x.beginPath(); x.arc(m, m, m * 0.72, 0, 7); x.fill();
    x.fillStyle = '#fff'; x.beginPath(); x.arc(m, m, m * 0.64, 0, 7); x.fill();
    x.strokeStyle = 'rgba(0,0,0,.35)'; x.lineWidth = 2; x.beginPath(); x.arc(m, m, m * 0.5, 0, 7); x.stroke();
    drawSuit(x, 'S', m, m, 34, 'rgba(0,0,0,.4)');
  });
  const m = (map) => new T.MeshLambertMaterial({ map });
  return [m(side), m(top), m(top)];
}

export function dieGeometry(r = 0.14, n = 6) {
  const g = new T.BoxGeometry(1, 1, 1, n, n, n);
  const pos = g.attributes.position;
  const nor = g.attributes.normal;
  const p = new T.Vector3();
  const q = new T.Vector3();
  const lim = 0.5 - r;
  for (let i = 0; i < pos.count; i++) {
    p.fromBufferAttribute(pos, i);
    q.copy(p).clampScalar(-lim, lim);
    p.sub(q).normalize();
    nor.setXYZ(i, p.x, p.y, p.z);
    p.multiplyScalar(r).add(q);
    pos.setXYZ(i, p.x, p.y, p.z);
  }
  return g;
}
const PIPS = [[[-1, -1], [0, 0], [1, 1]], [[-1, -1], [1, -1], [-1, 1], [1, 1]], [[-1, -1], [1, 1]], [[-1, -1], [1, -1], [0, 0], [-1, 1], [1, 1]], [[0, 0]], [[-1, -1], [1, -1], [-1, 0], [1, 0], [-1, 1], [1, 1]]];
export function dieMaterials(base = IVORY, ink = INK) {
  return PIPS.map((pips) => mat('#ffffff', {
    roughness: 0.4,
    map: paint(96, 96, (x, w) => {
      x.fillStyle = base; x.fillRect(0, 0, w, w);
      x.fillStyle = pips.length === 1 ? RED : ink;
      for (const [a, b] of pips) { x.beginPath(); x.arc(w / 2 + a * w * 0.24, w / 2 + b * w * 0.24, w * (pips.length === 1 ? 0.13 : 0.09), 0, 7); x.fill(); }
    }),
  }));
}

export const lathe = (pts, segs = 20) => new T.LatheGeometry(pts.map(([x, y]) => new T.Vector2(x, y)), segs);
export const PAWN = [[0, 0], [0.42, 0], [0.42, 0.1], [0.3, 0.2], [0.2, 0.42], [0.15, 0.62], [0.24, 0.68], [0.24, 0.74], [0.13, 0.77], [0.25, 0.92], [0.27, 1.05], [0.22, 1.2], [0.1, 1.29], [0, 1.31]];

// ------------------------------------------------------------------ cars
// Each body is its side view, pushed out sideways with soft edges, like a tin toy.
const BODY = {
  roadster: { side: [[-1.3, 0.3], [1.32, 0.3], [1.5, 0.42], [1.42, 0.66], [0.55, 0.86], [0.42, 0.72], [-0.62, 0.72], [-0.75, 0.9], [-1.2, 0.84], [-1.42, 0.58]], wide: 1.12, seat: [0, 0.62, -0.18], wheels: [0.36, 0.4, 0.92, -0.92, 0.74] },
  saloon: { side: [[-1.42, 0.32], [1.42, 0.32], [1.56, 0.46], [1.5, 0.82], [0.72, 0.94], [0.3, 1.42], [-0.78, 1.46], [-1.12, 1.0], [-1.5, 0.94], [-1.54, 0.5]], wide: 1.24, seat: [0, 1.08, -0.22], wheels: [0.38, 0.38, 0.98, -0.96, 0.78] },
  buggy: { side: [[-0.98, 0.42], [1.02, 0.42], [1.3, 0.6], [1.22, 0.78], [0.5, 0.9], [0.34, 0.76], [-0.6, 0.78], [-0.72, 1.02], [-1.08, 0.98], [-1.14, 0.62]], wide: 0.96, seat: [0, 0.68, -0.14], wheels: [0.44, 0.5, 0.92, -0.84, 0.82] },
  hotrod: { side: [[-1.2, 0.34], [1.5, 0.3], [1.66, 0.4], [1.62, 0.76], [0.42, 0.84], [0.3, 0.72], [-0.5, 0.72], [-0.6, 1.0], [-1.06, 0.94], [-1.3, 0.62]], wide: 0.84, seat: [0, 0.62, -0.12], wheels: [0.34, 0.52, 1.16, -0.86, 0.74] },
};

const shared = new Map();
const once = (k, fn) => { if (!shared.has(k)) { const v = fn(); for (const one of [v].flat()) one.userData.shared = true; shared.set(k, v); } return shared.get(k); };
export function forgetShared() { for (const v of shared.values()) for (const one of [v].flat()) { one.map?.dispose(); one.dispose(); } shared.clear(); }

function bodyGeometry(car) {
  return once(`body-${car}`, () => {
    const b = BODY[car];
    const s = new T.Shape();
    const pts = b.side.map(([x, y]) => new T.Vector2(x, y));
    const mid = (a, c) => new T.Vector2((a.x + c.x) / 2, (a.y + c.y) / 2);
    const n = pts.length;
    // corners rounded off by curving through the middles of the edges
    const start = mid(pts[n - 1], pts[0]);
    s.moveTo(start.x, start.y);
    pts.forEach((p, i) => {
      const a = pts[(i + n - 1) % n];
      const c = pts[(i + 1) % n];
      const k = (q) => { const d = Math.min(0.13, p.distanceTo(q) / 2); return p.clone().add(q.clone().sub(p).setLength(d)); };
      const inn = k(a);
      const out = k(c);
      s.lineTo(inn.x, inn.y);
      s.quadraticCurveTo(p.x, p.y, out.x, out.y);
    });
    const g = new T.ExtrudeGeometry(s, { depth: b.wide - 0.24, bevelEnabled: true, bevelThickness: 0.12, bevelSize: 0.1, bevelOffset: -0.1, bevelSegments: 3, curveSegments: 3 });
    g.translate(0, 0, -(b.wide - 0.24) / 2);
    g.rotateY(-Math.PI / 2);
    return g;
  });
}

/** A car with its driver. Returns a group; `parts` holds what moves. */
export function makeCar(car, color, robot) {
  const b = BODY[car];
  const g = new T.Group();
  const lean = new T.Group();
  g.add(lean);
  const enamel = lacquer(color);
  const brass = once('brass', () => mat(BRASS, { metalness: 0.75, roughness: 0.35, envMapIntensity: 1 }));
  const dark = once('dark', () => mat('#241f1f', { roughness: 0.6 }));
  const tyre = once('tyre', () => mat('#2a2626', { roughness: 0.95 }));
  const glass = once('glass', () => mat('#332c2f', { roughness: 0.06, metalness: 0.3, envMapIntensity: 1.6 }));
  const lamp = once('lamp', () => mat('#fff3d6', { emissive: '#ffdf9e', emissiveIntensity: 5 }));
  const tail = once('tail', () => mat('#b3323f', { emissive: '#ff2436', emissiveIntensity: 2.6 }));
  const add = (geo, m, x, y, z, to = lean) => { const o = new T.Mesh(geo, m); o.position.set(x, y, z); to.add(o); return o; };
  const box = (w, h, d) => once(`box${w},${h},${d}`, () => new T.BoxGeometry(w, h, d));

  const body = add(bodyGeometry(car), enamel, 0, 0, 0);
  body.castShadow = true;
  const nose = Math.max(...b.side.map((p) => p[0]));
  const back = Math.min(...b.side.map((p) => p[0]));
  const ball = once('ball', () => new T.SphereGeometry(0.115, 12, 8));
  for (const s of [-1, 1]) {
    add(ball, lamp, s * b.wide * 0.34, 0.56, nose - 0.07);
    add(ball, tail, s * b.wide * 0.34, 0.6, back + 0.06).scale.setScalar(0.72);
  }
  add(box(1.1, 0.09, 0.1), brass, 0, 0.36, nose + 0.05).scale.x = b.wide / 1.06;
  add(box(1.1, 0.09, 0.1), brass, 0, 0.38, back - 0.05).scale.x = b.wide / 1.06;
  // a stripe of ivory enamel down the bonnet
  if (car === 'roadster' || car === 'hotrod') add(box(0.2, 0.03, 0.86), once('stripe', () => mat(IVORY, { roughness: 0.4 })), 0, car === 'roadster' ? 0.79 : 0.815, 0.98).rotation.x = car === 'roadster' ? 0.225 : 0.055;
  if (car === 'saloon') {
    for (const s of [-1, 1]) { add(box(0.03, 0.3, 0.42), glass, s * (b.wide / 2 + 0.005), 1.19, 0.12); add(box(0.03, 0.3, 0.42), glass, s * (b.wide / 2 + 0.005), 1.19, -0.42); }
    const w = add(box(1, 0.44, 0.03), glass, 0, 1.19, 0.56);
    w.rotation.x = -0.72;
    const r = add(box(0.94, 0.36, 0.03), glass, 0, 1.22, -0.98);
    r.rotation.x = 0.66;
  } else {
    const w = add(box(0.86, 0.26, 0.03), once('screen', () => mat('#dfe6e4', { transparent: true, opacity: 0.42, roughness: 0.1 })), 0, 0.94, car === 'buggy' ? 0.42 : 0.47);
    w.rotation.x = -0.45;
    w.scale.x = b.wide / 1.1;
  }
  if (car === 'buggy') {
    const bar = once('bar', () => new T.TorusGeometry(0.42, 0.045, 8, 16, Math.PI));
    add(bar, brass, 0, 0.98, -0.62).scale.y = 1.5;
    const spare = add(once('spare', () => new T.TorusGeometry(0.26, 0.11, 8, 16)), tyre, 0, 0.84, back - 0.12);
    spare.scale.z = 0.8;
  }
  if (car === 'hotrod') {
    const pipe = once('pipe', () => new T.CylinderGeometry(0.055, 0.055, 0.5, 8));
    for (const s of [-1, 1]) for (let i = 0; i < 3; i++) { const p = add(pipe, brass, s * 0.36, 0.86, 0.78 + i * 0.22); p.rotation.z = s * -0.9; }
    add(box(0.3, 0.16, 0.6), dark, 0, 0.88, 1.0);
  }
  if (car === 'roadster') { const fin = add(box(0.07, 0.24, 0.5), enamel, 0, 0.98, -1.02); fin.rotation.x = 0.12; }

  // the driver is a pawn
  const pawn = add(once('pawn', () => lathe(PAWN, 16)), robot ? brass : once(`pawn-${color}`, () => mat(IVORY, { roughness: 0.45 })), ...b.seat);
  pawn.scale.setScalar(0.82);
  pawn.castShadow = true;
  if (!robot) { const scarf = add(once('scarf', () => new T.TorusGeometry(0.17, 0.055, 8, 14)), enamel, b.seat[0], b.seat[1] + 0.61, b.seat[2]); scarf.rotation.x = Math.PI / 2; }

  const [front, rear, fz, rz, wx] = b.wheels;
  const rim = once('rim', () => new T.CylinderGeometry(0.55, 0.55, 1.06, 12).rotateZ(Math.PI / 2));
  const tyreGeo = once('tyre-geo', () => new T.CylinderGeometry(1, 1, 1, 18).rotateZ(Math.PI / 2));
  const wheels = [[-wx, front, fz], [wx, front, fz], [-wx, rear, rz], [wx, rear, rz]].map(([x, r, z], i) => {
    const hub = new T.Group();
    hub.position.set(x, r, z);
    const spin = new T.Group();
    const wide = i > 1 && rear > 0.45 ? 0.36 : 0.27;
    const t = add(tyreGeo, tyre, 0, 0, 0, spin);
    t.castShadow = true;
    add(rim, brass, 0, 0, 0, spin);
    spin.scale.set(wide, r, r);
    hub.add(spin);
    g.add(hub);
    return { hub, spin, r };
  });
  // what comes out of the back when you're boosting
  const flame = add(once('flame-geo', () => new T.ConeGeometry(0.24, 1.3, 10).rotateX(-Math.PI / 2).translate(0, 0, -0.65)), once('flame', () => new T.MeshBasicMaterial({ color: '#ffcf83', transparent: true, opacity: 0.85, depthWrite: false })), 0, 0.5, back - 0.02);
  flame.visible = false;
  g.userData = { lean, wheels, flame, enamel, pawn, height: b.seat[1] + 1.1 };
  return g;
}

/** A label that floats above a kart. */
export function nameTag(text, color) {
  const map = paint(256, 64, (x, w, h) => {
    x.font = '600 32px system-ui, sans-serif'; x.textAlign = 'center'; x.textBaseline = 'middle';
    const wide = Math.min(w - 8, x.measureText(text).width + 46);
    x.fillStyle = 'rgba(20,15,15,.62)'; x.beginPath(); x.roundRect((w - wide) / 2, 8, wide, h - 16, 24); x.fill();
    x.fillStyle = color; x.beginPath(); x.arc((w - wide) / 2 + 20, h / 2, 7, 0, 7); x.fill();
    x.fillStyle = '#f7efe3'; x.fillText(text, w / 2 + 9, h / 2 + 1, w - 60);
  });
  const s = new T.Sprite(new T.SpriteMaterial({ map, transparent: true, depthWrite: false }));
  s.scale.set(4, 1, 1);
  return s;
}
