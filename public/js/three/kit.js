// The things that lie on Felt's tables: the table itself, chips, dice, a pile
// of cards, the dealer button and round player tokens. All made in code, in the
// colours of the current palette; there are no model or image files.
import { T, tint, css, paint } from './stage.js';
import { bare, craft, dress, toon } from './craft.js';
import { Heap, place } from './heap.js';

const FACES = [3, 4, 2, 5, 1, 6]; // die values in BoxGeometry's face order (+x −x +y −y +z −z)
const NORMALS = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]].map((n) => new T.Vector3(...n));
const PIPS = { 1: [[0, 0]], 2: [[-1, -1], [1, 1]], 3: [[-1, -1], [0, 0], [1, 1]], 4: [[-1, -1], [1, -1], [-1, 1], [1, 1]], 5: [[-1, -1], [1, -1], [0, 0], [-1, 1], [1, 1]], 6: [[-1, -1], [1, -1], [-1, 0], [1, 0], [-1, 1], [1, 1]] };
const Z = new T.Vector3(0, 0, 1);
/** The turn that puts `value` on top, with a little skew so no two dice lie alike. */
export function faceUp(value, skew = 0) {
  const q = new T.Quaternion().setFromUnitVectors(NORMALS[FACES.indexOf(value)], Z);
  return new T.Quaternion().setFromAxisAngle(Z, skew).multiply(q);
}

function dieGeometry(r = 0.15, n = 12) {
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

/** A closed outline. kind: 'oval' (stadium), 'rect', or 'moon' (Blackjack's half-moon). */
export function outline(kind, w, h, inset = 0, portrait = false) {
  const s = new T.Shape();
  const x = w / 2 - inset;
  const y = h / 2 - inset;
  if (kind === 'moon') {
    const r = 26 - inset / 2;
    const deep = portrait ? h * 0.36 : h - 26;
    s.moveTo(-x, y - r);
    s.absarc(-x + r, y - r, r, Math.PI, Math.PI / 2, true);
    s.absarc(x - r, y - r, r, Math.PI / 2, 0, true);
    const cy = Math.min(-h / 2 + deep, y - r); // the curve starts where the corner ends, never above it
    s.lineTo(x, cy);
    s.absellipse(0, cy, x, cy + h / 2 - inset, 0, -Math.PI, true);
    s.closePath();
    return new T.Shape(s.getPoints(64).reverse()); // counter-clockwise, like the others: holes depend on it
  }
  const r = kind === 'oval' ? Math.min(x, y) : Math.max(6, 44 - inset);
  s.moveTo(-x + r, -y);
  s.lineTo(x - r, -y);
  s.absarc(x - r, -y + r, r, -Math.PI / 2, 0);
  s.lineTo(x, y - r);
  s.absarc(x - r, y - r, r, 0, Math.PI / 2);
  s.lineTo(-x + r, y);
  s.absarc(-x + r, y - r, r, Math.PI / 2, Math.PI);
  s.lineTo(-x, -y + r);
  s.absarc(-x + r, -y + r, r, Math.PI, Math.PI * 1.5);
  return s;
}

function slab(shape, depth, bevel = 0, segs = 48) {
  return new T.ExtrudeGeometry(shape, { depth, bevelEnabled: bevel > 0, bevelThickness: bevel, bevelSize: bevel, bevelOffset: -bevel, bevelSegments: 5, curveSegments: segs });
}

function ring(kind, w, h, a, b, depth, bevel, portrait) {
  const s = outline(kind, w, h, a, portrait);
  s.holes.push(new T.Path(outline(kind, w, h, b, portrait).getPoints(64)));
  return slab(s, depth, bevel);
}

/** Stretch a texture once over a flat geometry. */
function fitUV(g, w, h) {
  const p = g.attributes.position;
  const uv = g.attributes.uv;
  for (let i = 0; i < p.count; i++) uv.setXY(i, p.getX(i) / w + 0.5, p.getY(i) / h + 0.5);
  return g;
}

export class Kit {
  constructor() {
    const c = (n) => tint(n);
    this.c = { felt1: c('--felt1'), felt2: c('--felt2'), felt3: c('--felt3'), wood: c('--rail1'), wood2: c('--rail2'), gold: c('--gold'), card: c('--card'), ink: c('--ink'), red: c('--card-red'), back: c('--back'), pop: c('--pop'), pop2: c('--pop2') };
    this.made = new Map();
  }

  /** Make a geometry, material or texture once and keep it. */
  once(key, fn) {
    let v = this.made.get(key);
    if (!v) {
      v = fn();
      for (const one of [v].flat()) one.userData.shared = true;
      this.made.set(key, v);
    }
    return v;
  }

  get brass() { return this.once('brass', () => toon(this.c.gold)); }
  get made_() { return this.once('craft', () => craft({ glow: 1.6 })); }

  // ---------------------------------------------------------------- the table
  /** A card table: flat cloth with a printed line, a fat rail, and its side showing underneath. */
  table(kind, w, h, portrait) {
    const g = new T.Group();
    const k = Math.min(1, Math.min(w, h) / 380); // small screens get a slimmer rail
    const hex = (c, q = 1) => `#${c.clone().multiplyScalar(q).getHexString()}`;
    const { felt1, felt2, wood, gold } = this.c;
    const cloth = paint(Math.min(2048, Math.round(w * 2)), Math.min(2048, Math.round(h * 2)), (x, W, H) => {
      const [sx, sy] = [W / w, H / h];
      const path = (inset) => { const pts = outline(kind, w, h, inset, portrait).getPoints(90); x.beginPath(); pts.forEach((p, i) => x[i ? 'lineTo' : 'moveTo']((p.x + w / 2) * sx, (h / 2 - p.y) * sy)); x.closePath(); };
      x.fillStyle = css(felt2); x.fillRect(0, 0, W, H);
      path(26 * k); x.fillStyle = css(felt1); x.fill();
      x.save(); x.clip(); // the darker edge is printed on, in dots that shrink towards the middle
      x.fillStyle = css(felt2);
      const step = 9 * k + 2;
      for (let j = 0, row = 0; j < h; j += step * 0.5, row++) for (let i = (row % 2) * step * 0.5; i < w; i += step) {
        const d = Math.hypot((i - w / 2) / (w / 2), (j - h * 0.47) / (h / 2));
        const r = step * 0.42 * Math.min(1, Math.max(0, (d - 0.5) / 0.46));
        if (r > 0.6) { x.beginPath(); x.arc(i * sx, j * sy, r * sx, 0, 7); x.fill(); }
      }
      x.restore();
      path(26 * k); x.strokeStyle = css(gold); x.lineWidth = 3.4 * sx * Math.max(0.7, k); x.stroke();
    });
    const top = new T.Mesh(bare(fitUV(new T.ShapeGeometry(outline(kind, w, h, 2, portrait), 72), w, h)), toon('#ffffff', { map: cloth, outline: false }));
    top.receiveShadow = true;
    const n = new Heap();
    n.add(ring(kind, w, h, -20 * k, 7 * k, 5 * k, 7 * k, portrait), `plain:${hex(wood)}`, place(0, 0, 2 * k, [0, 0, 0]));
    n.add(ring(kind, w, h, 7 * k, 12 * k, 2, 0.6, portrait), `plain:${hex(gold)}`);
    n.add(ring(kind, w, h, -13 * k, 30 * k, 40 * k, 1, portrait), `plain:${hex(this.c.wood2)}`, place(0, 0, -42 * k, [0, 0, 0]));
    const rail = new T.Mesh(n.geometry(), this.made_);
    rail.castShadow = rail.receiveShadow = true;
    // the table's own shadow on the page, thrown to one side like everything else's
    const under = new T.Mesh(new T.ShapeGeometry(outline(kind, w, h, -16 * k, portrait), 48), new T.MeshBasicMaterial({ color: this.c.ink, transparent: true, opacity: 0.55, depthWrite: false }));
    under.position.set(16 * k, -34 * k, -46 * k);
    under.renderOrder = -50;
    g.add(under, top, rail);
    g.rail = rail;
    return g;
  }

  // ---------------------------------------------------------------- chips
  chipStyle(i) {
    const { card, ink, gold, pop, pop2 } = this.c;
    return [[card, new T.Color('#3f79c9')], [new T.Color('#d8333f'), card], [ink, gold], [gold, ink], [new T.Color('#2f9a5a'), card], [new T.Color('#7a4fc0'), card]][i % 6];
  }

  chip(i) {
    const geo = this.once('chip', () => bare(new T.CylinderGeometry(1, 1, 1, 40).rotateX(Math.PI / 2)));
    const mats = this.once(`chip${i}`, () => {
      const [base, mark] = this.chipStyle(i);
      const side = paint(256, 16, (x, W, H) => {
        x.fillStyle = css(base); x.fillRect(0, 0, W, H);
        x.fillStyle = css(mark);
        for (let k = 0; k < 6; k++) x.fillRect(((k + 0.3) / 6) * W, 0, W * 0.066, H);
        x.fillStyle = css(this.c.ink); x.fillRect(0, 0, W, 1.5); x.fillRect(0, H - 1.5, W, 1.5);
      });
      const face = paint(128, 128, (x, W) => {
        const m = W / 2;
        x.fillStyle = css(base); x.fillRect(0, 0, W, W);
        x.fillStyle = css(mark);
        for (let k = 0; k < 6; k++) {
          const a = ((k + 0.5) / 6) * Math.PI * 2;
          x.beginPath(); x.arc(m, m, m, a - 0.2, a + 0.2); x.arc(m, m, m * 0.76, a + 0.2, a - 0.2, true); x.fill();
        }
        x.strokeStyle = css(mark); x.lineWidth = 5;
        x.beginPath(); x.arc(m, m, m * 0.56, 0, 7); x.stroke();
      });
      const mat = (map) => toon('#ffffff', { map });
      return [mat(side), mat(face), mat(face)];
    });
    const m = new T.Mesh(geo, mats);
    m.castShadow = m.receiveShadow = true;
    return m;
  }

  /** A disc with a letter on it: the dealer button, or a player's token. */
  disc(text, color, ink, serif = true) {
    const geo = this.once('disc', () => bare(new T.CylinderGeometry(1, 1, 1, 48).rotateX(Math.PI / 2)));
    const key = `disc|${text}|${color}`;
    const mats = this.once(key, () => {
      const face = paint(128, 128, (x, W) => {
        x.translate(W / 2, W / 2); x.rotate(-Math.PI / 2); // cylinder caps are turned a quarter
        x.fillStyle = color; x.fillRect(-W, -W, W * 2, W * 2);
        x.fillStyle = ink; x.textAlign = 'center'; x.textBaseline = 'middle';
        x.font = `900 ${text.length > 1 ? 58 : 78}px ${serif ? 'Avenir Next Condensed, Arial Narrow, Impact, sans-serif' : 'system-ui, sans-serif'}`;
        x.fillText(text, 0, 4);
      });
      return [toon(color), toon('#ffffff', { map: face }), toon(color)];
    });
    const m = new T.Mesh(geo, mats);
    m.castShadow = m.receiveShadow = true;
    return m;
  }

  /** A leather dice cup, mouth down, one unit wide. */
  cup() {
    const geo = this.once('cup', () => {
      const n = new Heap();
      const hide = 'leather:#6b3d28';
      const side = [[0, 1.06], [0.4, 1.06], [0.44, 1.02], [0.5, 0.05], [0.53, 0.02], [0.53, 0], [0.47, 0], [0.4, 0.92], [0, 0.95]].map(([a, b]) => new T.Vector2(a * 100, b * 100));
      n.add(new T.LatheGeometry(side.reverse(), 40).rotateX(Math.PI / 2), hide, place(0, 0, 0, [0, 0, 0]));
      for (const [z, r] of [[12, 50], [88, 46]]) n.add(new T.TorusGeometry(r, 2.2, 8, 48), 'gold:#c9a055', place(0, 0, z, [0, 0, 0]));
      for (let i = 0; i < 30; i++) { const a = (i / 30) * Math.PI * 2; n.box(Math.cos(a) * 50.4, Math.sin(a) * 50.4, 18, 1, 4, 1, 'plain:#d9b98a', [0, 0, a]); }
      return n.geometry().scale(0.01, 0.01, 0.01);
    });
    const m = new T.Mesh(geo, this.once('cup-mat', () => craft({ grain: 100 })));
    m.castShadow = m.receiveShadow = true;
    return m;
  }

  // ---------------------------------------------------------------- dice
  dieSkin(look) { // 'face' | 'dim' | 'blank'
    return this.once(`die-${look}`, () => {
      if (look === 'blank') {
        const face = paint(64, 64, (x, W) => {
          x.fillStyle = css(this.c.back); x.fillRect(0, 0, W, W);
          x.fillStyle = css(this.c.gold); x.beginPath(); x.arc(W / 2, W / 2, W * 0.2, 0, 7); x.fill();
        });
        return FACES.map(() => toon('#ffffff', { map: face }));
      }
      const shade = look === 'dim' ? 0x6b625c : 0xffffff;
      return FACES.map((v) => toon(shade, {
        map: paint(128, 128, (x, W) => {
          x.fillStyle = css(this.c.card); x.fillRect(0, 0, W, W);
          for (const [a, b] of PIPS[v]) {
            x.fillStyle = css(v === 1 ? this.c.red : this.c.ink);
            x.beginPath(); x.arc(W / 2 + a * W * 0.23, W / 2 + b * W * 0.23, W * (v === 1 ? 0.17 : 0.112), 0, 7); x.fill();
          }
        }),
      }));
    });
  }

  die(look) {
    const m = new T.Mesh(this.once('die', () => bare(dieGeometry())), this.dieSkin(look));
    m.castShadow = m.receiveShadow = true;
    return m;
  }

  // ---------------------------------------------------------------- cards
  /** The same back the page's cards have: a white edge and gold spots. */
  backArt() {
    return this.once('back-art', () => paint(256, 358, (x, W, H) => {
      const { card, back, gold } = this.c;
      x.fillStyle = css(card); x.fillRect(0, 0, W, H);
      x.fillStyle = css(back); x.beginPath(); x.roundRect(20, 20, W - 40, H - 40, 12); x.fill();
      x.fillStyle = css(gold);
      for (let j = 0; j < 7; j++) for (let i = 0; i < 5; i++) { x.beginPath(); x.arc(W / 2 + (i - 2) * 46, H / 2 + (j - 3) * 46, 11, 0, 7); x.fill(); }
    }));
  }

  cardBack(w, h) {
    const geo = this.once(`card${Math.round(w)}`, () => {
      const s = new T.Shape();
      const r = w * 0.1;
      const x = w / 2;
      const y = h / 2;
      s.absarc(x - r, y - r, r, 0, Math.PI / 2);
      s.absarc(-x + r, y - r, r, Math.PI / 2, Math.PI);
      s.absarc(-x + r, -y + r, r, Math.PI, Math.PI * 1.5);
      s.absarc(x - r, -y + r, r, Math.PI * 1.5, Math.PI * 2);
      return bare(fitUV(slab(s, 0.9, 0, 5), w, h));
    });
    const mats = this.once('card-mats', () => {
      const face = this.backArt();
      return [toon('#ffffff', { map: face }), toon(this.c.card)];
    });
    const m = new T.Mesh(geo, mats);
    m.castShadow = m.receiveShadow = true;
    return m;
  }

  dispose() {
    for (const v of this.made.values()) for (const one of [v].flat()) { one.map?.dispose(); one.dispose?.(); }
    this.made.clear();
  }
}
