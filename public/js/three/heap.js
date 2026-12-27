// Many small shapes glued into one mesh. Colossus and Cairn build everything they show this way.
import { T } from './stage.js';

const colour = new Map();
export const col = (c) => { if (typeof c !== 'string') return c; if (!colour.has(c)) colour.set(c, new T.Color(c)); return colour.get(c); };
const UP = new T.Vector3(0, 0, 1);

/** Many small shapes glued into one mesh, each face with its own colour. */
export class Heap {
  constructor() { this.pos = []; this.col = []; }

  tri(a, b, c, color) {
    const k = col(color);
    this.pos.push(...a, ...b, ...c);
    for (let i = 0; i < 3; i++) this.col.push(k.r, k.g, k.b);
  }

  add(geo, color, m) {
    const g = geo.index ? geo.toNonIndexed() : geo;
    if (m) g.applyMatrix4(m);
    const k = col(color);
    const p = g.attributes.position.array;
    for (let i = 0; i < p.length; i += 3) { this.pos.push(p[i], p[i + 1], p[i + 2]); this.col.push(k.r, k.g, k.b); }
    if (g !== geo) g.dispose();
    geo.dispose();
    return this;
  }

  box(x, y, z, w, d, h, color, turn = [0, 0, 0]) {
    return this.add(new T.BoxGeometry(w, d, h), color, place(x, y, z, turn));
  }

  ball(x, y, z, r, color, squash = [1, 1, 1], turn = [0, 0, 0], detail = 1) {
    return this.add(new T.IcosahedronGeometry(r, detail), color, place(x, y, z, turn, squash));
  }

  /** A rod (or a cone) from one point to another. */
  rod(a, b, r1, r2, color, sides = 6) {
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

  geometry() {
    const g = new T.BufferGeometry();
    g.setAttribute('position', new T.Float32BufferAttribute(this.pos, 3));
    g.setAttribute('color', new T.Float32BufferAttribute(this.col, 3));
    g.computeVertexNormals(); // no shared corners, so every face stays flat
    return g;
  }
}
export function place(x, y, z, turn, squash = [1, 1, 1]) {
  return new T.Matrix4().compose(new T.Vector3(x, y, z), new T.Quaternion().setFromEuler(new T.Euler(...turn)), new T.Vector3(...squash));
}
export const shade = (hex, k) => col(hex).clone().multiplyScalar(k);
