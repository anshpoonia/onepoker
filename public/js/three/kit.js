// The things that lie on Felt's tables: the table itself, chips, dice, a pile
// of cards, the dealer button and round player tokens. All made in code, in the
// colours of the current palette; there are no model or image files.
import { T, tint, css, paint } from './stage.js';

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
    this.c = { felt1: c('--felt1'), felt2: c('--felt2'), felt3: c('--felt3'), wood: c('--rail1'), gold: c('--gold'), card: c('--card'), ink: c('--card-black'), red: c('--card-red'), back: c('--back'), info: c('--info') };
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

  get brass() { return this.once('brass', () => new T.MeshStandardMaterial({ color: this.c.gold, metalness: 0.5, roughness: 0.62, envMapIntensity: 0.55 })); }

  // ---------------------------------------------------------------- the table
  table(kind, w, h, portrait) {
    const g = new T.Group();
    const { felt1, felt2, felt3, wood } = this.c;
    const cloth = paint(Math.max(64, Math.round(w)), Math.max(64, Math.round(h)), (x, W, H) => {
      const r = x.createRadialGradient(W / 2, H * 0.4, 0, W / 2, H * 0.4, Math.hypot(W, H) * 0.56);
      r.addColorStop(0, css(felt1));
      r.addColorStop(0.62, css(felt2));
      r.addColorStop(1, css(felt3));
      x.fillStyle = r;
      x.fillRect(0, 0, W, H);
      // the nap of the cloth: barely there
      for (let i = 0; i < W * H * 0.05; i++) {
        x.fillStyle = Math.random() < 0.5 ? 'rgba(255,255,255,.035)' : 'rgba(0,0,0,.05)';
        x.fillRect(Math.random() * W, Math.random() * H, 1.4, 1.4);
      }
    });
    const top = new T.Mesh(fitUV(new T.ShapeGeometry(outline(kind, w, h, 10, portrait), 48), w, h), new T.MeshStandardMaterial({ map: cloth, roughness: 1, envMapIntensity: 0 }));
    top.receiveShadow = true;
    const rail = new T.Mesh(ring(kind, w, h, 0, 14, 5, 4.5, portrait), new T.MeshStandardMaterial({ color: wood, roughness: 0.62, envMapIntensity: 0.35 }));
    rail.position.z = -1;
    rail.castShadow = rail.receiveShadow = true;
    const inlay = new T.Mesh(ring(kind, w, h, 14, 16, 3, 0, portrait), this.brass);
    g.add(top, rail, inlay);
    g.rail = rail;
    return g;
  }

  // ---------------------------------------------------------------- chips
  chipStyle(i) {
    const { card, felt1, ink, gold, back } = this.c;
    return [[card, back], [felt1, card], [ink, gold], [gold, ink], [new T.Color(0x5d6f63), card], [new T.Color(0x56667c), card]][i % 6];
  }

  chip(i) {
    const geo = this.once('chip', () => new T.CylinderGeometry(1, 1, 1, 40).rotateX(Math.PI / 2));
    const mats = this.once(`chip${i}`, () => {
      const [base, mark] = this.chipStyle(i);
      const side = paint(256, 16, (x, W, H) => {
        x.fillStyle = css(base); x.fillRect(0, 0, W, H);
        x.fillStyle = css(mark);
        for (let k = 0; k < 6; k++) x.fillRect(((k + 0.3) / 6) * W, 0, W * 0.066, H);
        x.fillStyle = 'rgba(0,0,0,.28)'; x.fillRect(0, 0, W, 1.6); x.fillRect(0, H - 1.6, W, 1.6);
      });
      const face = paint(128, 128, (x, W) => {
        const m = W / 2;
        x.fillStyle = css(base); x.fillRect(0, 0, W, W);
        x.fillStyle = css(mark);
        for (let k = 0; k < 6; k++) {
          const a = ((k + 0.5) / 6) * Math.PI * 2;
          x.beginPath(); x.arc(m, m, m, a - 0.2, a + 0.2); x.arc(m, m, m * 0.76, a + 0.2, a - 0.2, true); x.fill();
        }
        x.strokeStyle = css(mark); x.lineWidth = 2.5; x.globalAlpha = 0.75;
        x.beginPath(); x.arc(m, m, m * 0.62, 0, 7); x.stroke();
      });
      const mat = (map) => new T.MeshStandardMaterial({ map, roughness: 0.55, envMapIntensity: 0.6 });
      return [mat(side), mat(face), mat(face)];
    });
    const m = new T.Mesh(geo, mats);
    m.castShadow = m.receiveShadow = true;
    return m;
  }

  /** A disc with a letter on it: the dealer button, or a player's token. */
  disc(text, color, ink, serif = true) {
    const geo = this.once('disc', () => new T.CylinderGeometry(1, 1, 1, 48).rotateX(Math.PI / 2));
    const key = `disc|${text}|${color}`;
    const mats = this.once(key, () => {
      const face = paint(128, 128, (x, W) => {
        x.translate(W / 2, W / 2); x.rotate(-Math.PI / 2); // cylinder caps are turned a quarter
        x.fillStyle = color; x.fillRect(-W, -W, W * 2, W * 2);
        x.strokeStyle = ink; x.globalAlpha = 0.45; x.lineWidth = 2.5; x.beginPath(); x.arc(0, 0, W * 0.4, 0, 7); x.stroke();
        x.globalAlpha = 1; x.fillStyle = ink; x.textAlign = 'center'; x.textBaseline = 'middle';
        x.font = `600 ${text.length > 1 ? 52 : 64}px ${serif ? 'Iowan Old Style, Palatino, Georgia, serif' : 'system-ui, sans-serif'}`;
        x.fillText(text, 0, 4);
      });
      return [new T.MeshStandardMaterial({ color, roughness: 0.5 }), new T.MeshStandardMaterial({ map: face, roughness: 0.55, envMapIntensity: 0.5 }), new T.MeshStandardMaterial({ color })];
    });
    const m = new T.Mesh(geo, mats);
    m.castShadow = m.receiveShadow = true;
    return m;
  }

  // ---------------------------------------------------------------- dice
  dieSkin(look) { // 'face' | 'dim' | 'blank'
    return this.once(`die-${look}`, () => {
      if (look === 'blank') {
        const face = paint(64, 64, (x, W) => {
          x.fillStyle = css(this.c.back); x.fillRect(0, 0, W, W);
          x.strokeStyle = css(this.c.gold); x.globalAlpha = 0.6; x.lineWidth = 2; x.strokeRect(W * 0.24, W * 0.24, W * 0.52, W * 0.52);
        });
        return FACES.map(() => new T.MeshStandardMaterial({ map: face, roughness: 0.5, envMapIntensity: 0.6 }));
      }
      const shade = look === 'dim' ? 0x6b625c : 0xffffff;
      return FACES.map((v) => new T.MeshStandardMaterial({
        color: shade, roughness: 0.42, envMapIntensity: 0.6,
        map: paint(128, 128, (x, W) => {
          x.fillStyle = css(this.c.card); x.fillRect(0, 0, W, W);
          for (const [a, b] of PIPS[v]) {
            x.fillStyle = css(v === 1 ? this.c.red : this.c.ink);
            x.beginPath(); x.arc(W / 2 + a * W * 0.23, W / 2 + b * W * 0.23, W * (v === 1 ? 0.13 : 0.09), 0, 7); x.fill();
          }
        }),
      }));
    });
  }

  die(look) {
    const m = new T.Mesh(this.once('die', () => dieGeometry()), this.dieSkin(look));
    m.castShadow = m.receiveShadow = true;
    return m;
  }

  // ---------------------------------------------------------------- cards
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
      return fitUV(slab(s, 0.9, 0, 5), w, h);
    });
    const mats = this.once('card-mats', () => {
      const face = paint(160, 224, (x, W, H) => {
        x.fillStyle = css(this.c.card); x.fillRect(0, 0, W, H);
        x.fillStyle = css(this.c.back); x.fillRect(W * 0.07, W * 0.07, W * 0.86, H - W * 0.14);
        x.strokeStyle = css(this.c.gold); x.globalAlpha = 0.7; x.lineWidth = 2; x.strokeRect(W * 0.13, W * 0.13, W * 0.74, H - W * 0.26);
      });
      return [new T.MeshStandardMaterial({ map: face, roughness: 0.7, envMapIntensity: 0.4 }), new T.MeshStandardMaterial({ color: this.c.card, roughness: 0.9, envMapIntensity: 0.3 })];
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
