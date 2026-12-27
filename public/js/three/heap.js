// Many small shapes glued into one mesh. Colossus and Cairn build everything they show this way.
// A colour can say what it's made of: 'brick:#a2604c' (see craft.js for the kinds).
import { T } from './stage.js';
import { KINDS } from './craft.js';

const colour = new Map();
export const col = (c) => {
  if (typeof c !== 'string') return c;
  if (!colour.has(c)) { const [kind, hex] = c.includes(':') ? c.split(':') : ['plain', c]; const k = new T.Color(hex); k.kind = KINDS[kind] || 0; colour.set(c, k); }
  return colour.get(c);
};
const UP = new T.Vector3(0, 0, 1);
/** Is this shape meant to look round? Then it keeps its own smooth shading. */
const round = (g) => { const p = g.parameters || {}; return g.type === 'IcosahedronGeometry' ? p.detail > 1 : Math.max(p.radialSegments || 0, p.tubularSegments || 0, p.widthSegments > 3 ? 10 : 0, p.segments || 0) >= 10; };

/** Many small shapes glued into one mesh, each face with its own colour. */
export class Heap {
  /** `fine`: rods and balls are round unless they say otherwise. */
  constructor(fine = false) { this.pos = []; this.col = []; this.kind = []; this.nor = []; this.fine = fine; }

  tri(a, b, c, color) {
    const k = col(color);
    this.pos.push(...a, ...b, ...c);
    for (let i = 0; i < 3; i++) this.col.push(k.r, k.g, k.b);
    this.kind.push(k.kind || 0, k.kind || 0, k.kind || 0);
    const [ux, uy, uz, vx, vy, vz] = [b[0] - a[0], b[1] - a[1], b[2] - a[2], c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    const n = [uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx];
    const l = Math.hypot(...n) || 1;
    for (let i = 0; i < 3; i++) this.nor.push(n[0] / l, n[1] / l, n[2] / l);
    return this;
  }

  add(geo, color, m) {
    const g = geo.index ? geo.toNonIndexed() : geo;
    if (!round(geo)) g.computeVertexNormals(); // few sides: every face stays flat
    if (m) g.applyMatrix4(m);
    for (const n of g.attributes.normal.array) this.nor.push(n);
    const k = col(color);
    const p = g.attributes.position.array;
    for (let i = 0; i < p.length; i += 3) { this.pos.push(p[i], p[i + 1], p[i + 2]); this.col.push(k.r, k.g, k.b); this.kind.push(k.kind || 0); }
    if (g !== geo) g.dispose();
    geo.dispose();
    return this;
  }

  box(x, y, z, w, d, h, color, turn = [0, 0, 0]) {
    return this.add(new T.BoxGeometry(w, d, h), color, place(x, y, z, turn));
  }

  ball(x, y, z, r, color, squash = [1, 1, 1], turn = [0, 0, 0], detail = this.fine ? 3 : 1) {
    return this.add(new T.IcosahedronGeometry(r, detail), color, place(x, y, z, turn, squash));
  }

  /** A rod (or a cone) from one point to another. */
  rod(a, b, r1, r2, color, sides = this.fine ? 12 : 6) {
    const from = new T.Vector3(...a);
    const to = new T.Vector3(...b);
    const way = to.clone().sub(from);
    const g = new T.CylinderGeometry(r2, r1, way.length(), sides).rotateX(Math.PI / 2);
    const q = new T.Quaternion().setFromUnitVectors(UP, way.normalize());
    return this.add(g, color, new T.Matrix4().compose(from.add(to).multiplyScalar(0.5), q, new T.Vector3(1, 1, 1)));
  }

  limb(points, r, color) {
    for (let i = 1; i < points.length; i++) this.rod(points[i - 1], points[i], r, r * 0.86, color);
    for (const p of points.slice(1, -1)) this.ball(...p, r * 1.35, '#4a4648', undefined, undefined, 0);
    return this;
  }

  both(fn) { fn(-1); fn(1); return this; }

  /** Everything in another heap, moved by a matrix. */
  put(other, m) {
    const v = new T.Vector3();
    for (let i = 0; i < other.pos.length; i += 3) { v.set(other.pos[i], other.pos[i + 1], other.pos[i + 2]).applyMatrix4(m); this.pos.push(v.x, v.y, v.z); }
    const turn = new T.Matrix3().getNormalMatrix(m);
    for (let i = 0; i < other.nor.length; i += 3) { v.set(other.nor[i], other.nor[i + 1], other.nor[i + 2]).applyMatrix3(turn).normalize(); this.nor.push(v.x, v.y, v.z); }
    for (const c of other.col) this.col.push(c);
    for (const k of other.kind) this.kind.push(k);
    return this;
  }

  geometry() {
    const g = new T.BufferGeometry();
    g.setAttribute('position', new T.Float32BufferAttribute(this.pos, 3));
    g.setAttribute('color', new T.Float32BufferAttribute(this.col, 3));
    g.setAttribute('kind', new T.Float32BufferAttribute(this.kind, 1));
    g.setAttribute('normal', new T.Float32BufferAttribute(this.nor, 3));
    return g;
  }
}
export function place(x, y, z, turn, squash = [1, 1, 1]) {
  return new T.Matrix4().compose(new T.Vector3(x, y, z), new T.Quaternion().setFromEuler(new T.Euler(...turn)), new T.Vector3(...squash));
}
export const shade = (hex, k) => { const from = col(hex); const c = from.clone().multiplyScalar(k); c.kind = from.kind; return c; };
