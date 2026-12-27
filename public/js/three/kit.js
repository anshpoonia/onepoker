// The things that lie on Felt's tables: the table itself, chips, dice, a pile
// of cards, the dealer button and round player tokens. All made in code, in the
// colours of the current palette; there are no model or image files.
import { T, tint, css, paint } from './stage.js';
import { craft, dress } from './craft.js';
import { Heap, place } from './heap.js';

const FACES = [3, 4, 2, 5, 1, 6]; // die values in BoxGeometry's face order (+x −x +y −y +z −z)
const NORMALS = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]].map((n) => new T.Vector3(...n));
const PIPS = { 1: [[0, 0]], 2: [[-1, -1], [1, 1]], 3: [[-1, -1], [0, 0], [1, 1]], 4: [[-1, -1], [1, -1], [-1, 1], [1, 1]], 5: [[-1, -1], [1, -1], [0, 0], [-1, 1], [1, 1]], 6: [[-1, -1], [1, -1], [-1, 0], [1, 0], [-1, 1], [1, 1]] };
const Z = new T.Vector3(0, 0, 1);
// The suits, about 100 high and centred.
const SUITS = {
  h: (x) => { x.moveTo(0, 48); x.bezierCurveTo(-14, 24, -48, 6, -48, -20); x.bezierCurveTo(-48, -52, -9, -54, 0, -26); x.bezierCurveTo(9, -54, 48, -52, 48, -20); x.bezierCurveTo(48, 6, 14, 24, 0, 48); },
  d: (x) => { x.moveTo(0, -50); x.quadraticCurveTo(14, -20, 38, 0); x.quadraticCurveTo(14, 20, 0, 50); x.quadraticCurveTo(-14, 20, -38, 0); x.quadraticCurveTo(-14, -20, 0, -50); },
  s: (x) => { x.moveTo(0, -50); x.bezierCurveTo(12, -24, 47, -10, 47, 14); x.bezierCurveTo(47, 41, 15, 41, 6, 21); x.quadraticCurveTo(7, 40, 20, 50); x.lineTo(-20, 50); x.quadraticCurveTo(-7, 40, -6, 21); x.bezierCurveTo(-15, 41, -47, 41, -47, 14); x.bezierCurveTo(-47, -10, -12, -24, 0, -50); },
  c: (x) => { x.arc(0, -25, 23, 0, 7); x.closePath(); x.moveTo(47, 11); x.arc(24, 11, 23, 0, 7); x.closePath(); x.moveTo(-1, 11); x.arc(-24, 11, 23, 0, 7); x.closePath(); x.moveTo(5, -4); x.quadraticCurveTo(5, 38, 20, 50); x.lineTo(-20, 50); x.quadraticCurveTo(-5, 38, -5, -4); x.closePath(); },
};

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

  get brass() { return this.once('brass', () => new T.MeshStandardMaterial({ color: this.c.gold, metalness: 0.95, roughness: 0.28, envMapIntensity: 1.1 })); }
  get made_() { return this.once('craft', () => craft({ envMapIntensity: 0.8 })); }

  // ---------------------------------------------------------------- the table
  /** A card table seen from a chair: cloth, brass, a padded leather rail with stitching, and a wooden apron. */
  table(kind, w, h, portrait) {
    const g = new T.Group();
    const { felt1, felt2, felt3, wood, gold } = this.c;
    const k = Math.min(1, Math.min(w, h) / 380); // small screens get a slimmer rail
    const cloth = paint(Math.min(1600, Math.round(w * 2)), Math.min(1600, Math.round(h * 2)), (x, W, H) => {
      const r = x.createRadialGradient(W / 2, H * 0.42, 0, W / 2, H * 0.42, Math.hypot(W, H) * 0.56);
      r.addColorStop(0, css(felt1.clone().multiplyScalar(1.12)));
      r.addColorStop(0.6, css(felt2));
      r.addColorStop(1, css(felt3));
      x.fillStyle = r;
      x.fillRect(0, 0, W, H);
      // printed on the cloth: two fine lines following the edge
      const [sx, sy] = [W / w, H / h];
      const draw = (inset, width, alpha) => { const pts = outline(kind, w, h, inset, portrait).getPoints(90); x.beginPath(); pts.forEach((p, i) => x[i ? 'lineTo' : 'moveTo']((p.x + w / 2) * sx, (h / 2 - p.y) * sy)); x.closePath(); x.strokeStyle = css(gold); x.globalAlpha = alpha; x.lineWidth = width * sx; x.stroke(); x.globalAlpha = 1; };
      draw(40 * k, 1.6, 0.5); draw(46 * k, 0.7, 0.34);
    });
    const top = new T.Mesh(dress(fitUV(new T.ShapeGeometry(outline(kind, w, h, 2, portrait), 72), w, h), '#ffffff', 'cloth'), craft({ map: cloth, envMapIntensity: 0.2, damp: 0 }));
    top.receiveShadow = true;
    const leather = this.once('leather', () => craft({ envMapIntensity: 0.85, damp: 0 }));
    const tone = `#${wood.clone().multiplyScalar(0.62).lerp(new T.Color('#1a0f0b'), 0.25).getHexString()}`;
    const rail = new T.Mesh(dress(ring(kind, w, h, -30 * k, 5 * k, 3 * k, 11 * k, portrait), tone, 'leather'), leather);
    rail.position.z = 2 * k;
    rail.castShadow = rail.receiveShadow = true;
    const inlay = new T.Mesh(ring(kind, w, h, 5 * k, 9 * k, 1.6, 0.6, portrait), this.brass);
    inlay.receiveShadow = true;
    const skirt = new T.Mesh(dress(ring(kind, w, h, -22 * k, 30 * k, 34, 1, portrait), '#5a3624', 'plank'), leather);
    skirt.position.z = -36;
    skirt.castShadow = true;
    const trim = new T.Mesh(ring(kind, w, h, -26 * k, -20 * k, 3, 0.8, portrait), this.brass);
    trim.position.z = -13;
    // a row of stitches along the top of the rail
    const line = outline(kind, w, h, -13 * k, portrait).getSpacedPoints(Math.round((w + h) / 5));
    const stitch = new T.InstancedMesh(new T.CapsuleGeometry(0.55 * k, 3 * k, 2, 5).rotateZ(Math.PI / 2), new T.MeshStandardMaterial({ color: gold, roughness: 0.7 }), line.length - 1);
    const m = new T.Matrix4();
    const q = new T.Quaternion();
    for (let i = 0; i < line.length - 1; i++) { const [a_, b_] = [line[i], line[i + 1]]; q.setFromAxisAngle(Z, Math.atan2(b_.y - a_.y, b_.x - a_.x)); stitch.setMatrixAt(i, m.compose(new T.Vector3((a_.x + b_.x) / 2, (a_.y + b_.y) / 2, 27.2 * k), q, new T.Vector3(1, 1, 1))); }
    g.add(top, rail, inlay, skirt, trim, stitch);
    // what it stands on
    const leg = new Heap();
    for (const x of kind === 'oval' && !portrait ? [-w * 0.24, w * 0.24] : [0]) { leg.rod([x, 0, -200], [x, 0, -36], 34, 26, 'lacquer:#4a2c1e', 24).rod([x, 0, -214], [x, 0, -200], 78, 60, 'lacquer:#4a2c1e', 32); leg.add(new T.TorusGeometry(30, 3, 8, 32), 'gold:#c9a055', place(x, 0, -120, [0, 0, 0])); }
    const legs = new T.Mesh(leg.geometry(), this.made_);
    legs.castShadow = true;
    g.add(legs);
    g.rail = rail;
    return g;
  }

  /** The room round it: boards, a rug, and nothing to look at but the game. */
  room(w, h) {
    const n = new Heap();
    const c = this.c;
    const hex = (x, k) => `#${x.clone().multiplyScalar(k).getHexString()}`;
    const [a, b] = [w * 0.62 + 150, h * 0.62 + 175];
    const rug = (k, z, tone) => { const s = outline('rect', a * 2 * k, b * 2 * k); n.add(new T.ExtrudeGeometry(s, { depth: 1.5, bevelEnabled: false, curveSegments: 8 }), tone, place(0, 0, z, [0, 0, 0])); };
    const dusk = '#2a2c36';
    rug(1, -216, 'cloth:#1c1d25'); rug(0.965, -215, `cloth:${hex(c.gold, 0.5)}`); rug(0.945, -214, `cloth:${dusk}`); rug(0.86, -213, `cloth:${hex(c.gold, 0.42)}`); rug(0.85, -212, `cloth:#30323d`);
    const m = new T.Mesh(n.geometry(), this.made_);
    const boards = new Heap().box(0, 0, -218, 6400, 6400, 4, 'plank:#38241c'); // wide old floorboards, waxed
    const floor = new T.Mesh(boards.geometry(), this.once('floor', () => craft({ grain: 0.036, damp: 0, roughness: 0.62, envMapIntensity: 0.55 })));
    m.receiveShadow = floor.receiveShadow = true;
    m.add(floor);
    return m;
  }

  /** A leather tub chair, facing +y. */
  chair() {
    const geo = this.once('chair', () => {
      const n = new Heap();
      const hide = `leather:#${this.c.felt3.clone().lerp(new T.Color('#3a1f18'), 0.4).multiplyScalar(1.25).getHexString()}`;
      n.rod([0, 0, -150], [0, 0, -132], 50, 54, hide, 30).ball(0, 0, -130, 50, hide, [1, 1, 0.24], undefined, 3);
      const back = new T.Shape(); back.absarc(0, 0, 66, Math.PI * 0.86, Math.PI * 2.14, false); back.absarc(0, 0, 49, Math.PI * 2.14, Math.PI * 0.86, true);
      n.add(new T.ExtrudeGeometry(back, { depth: 74, bevelEnabled: true, bevelThickness: 8, bevelSize: 6, bevelSegments: 4, curveSegments: 26 }), hide, place(0, 0, -138, [0, 0, 0]));
      for (let i = 0; i <= 16; i++) { const t = Math.PI * (0.87 + (1.26 * i) / 16); n.ball(Math.cos(t) * 72.5, Math.sin(t) * 72.5, -70, 1.9, 'gold:#c9a055', undefined, undefined, 1); }
      for (const [x, y] of [[-36, -34], [36, -34], [-36, 32], [36, 32]]) n.rod([x * 1.14, y * 1.14, -216], [x, y, -148], 4, 6.5, 'lacquer:#2e1b13', 10);
      return n.geometry();
    });
    const m = new T.Mesh(geo, this.made_);
    m.castShadow = m.receiveShadow = true;
    return m;
  }

  // ---------------------------------------------------------------- chips
  chipStyle(i) {
    const { card, felt1, ink, gold, back } = this.c;
    return [[card, back], [felt1.clone().multiplyScalar(1.25), card], [ink, gold], [gold, ink], [new T.Color(0x3f7a5a), card], [new T.Color(0x3f6296), card]][i % 6];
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
      const mat = (map) => new T.MeshStandardMaterial({ map, roughness: 0.42, envMapIntensity: 0.9 });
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
    const m = new T.Mesh(geo, this.once('cup-mat', () => craft({ envMapIntensity: 0.9, grain: 100, damp: 0 })));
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
        color: shade, roughness: 0.24, envMapIntensity: 0.95,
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
  backArt() {
    return this.once('back-art', () => paint(256, 358, (x, W, H) => {
      const { card, back, gold } = this.c;
      x.fillStyle = css(card); x.fillRect(0, 0, W, H);
      const g = x.createLinearGradient(0, 0, W, H); g.addColorStop(0, css(back.clone().multiplyScalar(1.2))); g.addColorStop(1, css(back.clone().multiplyScalar(0.8)));
      x.fillStyle = g; x.beginPath(); x.roundRect(15, 15, W - 30, H - 30, 11); x.fill();
      x.save(); x.clip(); x.strokeStyle = css(gold); x.globalAlpha = 0.34; x.lineWidth = 1.3; // a lattice of small diamonds
      for (let i = -H; i < W + H; i += 17) { x.beginPath(); x.moveTo(i, 0); x.lineTo(i + H * 0.62, H); x.moveTo(i, H); x.lineTo(i + H * 0.62, 0); x.stroke(); }
      x.restore();
      x.globalAlpha = 0.9; x.strokeStyle = css(gold); x.lineWidth = 2.4; x.beginPath(); x.roundRect(24, 24, W - 48, H - 48, 7); x.stroke();
      x.translate(W / 2, H / 2); x.fillStyle = css(back.clone().multiplyScalar(0.72)); x.beginPath(); x.arc(0, 0, 47, 0, 7); x.fill(); x.stroke(); x.beginPath(); x.arc(0, 0, 39, 0, 7); x.lineWidth = 1.2; x.stroke();
      x.fillStyle = css(gold); x.font = '600 46px Palatino, "Iowan Old Style", Georgia, serif'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText('F', 0, 4);
    }));
  }

  /** The face of a card: 'Ah', 'Ts'… Four colours if somebody likes it that way. */
  faceArt(code, four = false) {
    return this.once(`face|${code}|${four && 'dc'.includes(code[1])}`, () => paint(256, 358, (x, W, H) => {
      const [r, s] = [code[0] === 'T' ? '10' : code[0], code[1]];
      const ink = s === 'h' ? '#b02a38' : s === 'd' ? (four ? '#2c5f9e' : '#b02a38') : s === 'c' && four ? '#2f7547' : '#26201f';
      const g = x.createLinearGradient(0, 0, W * 0.4, H); g.addColorStop(0, '#fffcf4'); g.addColorStop(1, '#f3ebdb');
      x.fillStyle = g; x.fillRect(0, 0, W, H);
      x.strokeStyle = 'rgba(70,50,30,.22)'; x.lineWidth = 3; x.strokeRect(1.5, 1.5, W - 3, H - 3);
      const pip = (cx, cy, h, up = 1) => { x.save(); x.translate(cx, cy); x.scale((h / 100) * 1, (h / 100) * up); x.fillStyle = ink; x.beginPath(); SUITS[s](x); x.fill(); x.restore(); };
      const corner = () => { x.fillStyle = ink; x.textAlign = 'center'; x.textBaseline = 'middle'; x.font = `600 ${r === '10' ? 58 : 68}px Palatino, "Iowan Old Style", Georgia, serif`; x.save(); x.translate(37, 45); if (r === '10') x.scale(0.8, 1); x.fillText(r, 0, 0); x.restore(); pip(37, 101, 40); };
      corner(); x.save(); x.translate(W, H); x.rotate(Math.PI); corner(); x.restore();
      const n = Number(r) || (r === 'A' ? 1 : 0);
      if (n === 1) pip(W / 2, H / 2, 142);
      else if (n) {
        const [L, C, R_] = [92, 128, 164];
        const rows = { 2: [[C, 0], [C, 1]], 3: [[C, 0], [C, 0.5], [C, 1]], 4: [[L, 0], [R_, 0], [L, 1], [R_, 1]], 5: [[L, 0], [R_, 0], [C, 0.5], [L, 1], [R_, 1]], 6: [[L, 0], [R_, 0], [L, 0.5], [R_, 0.5], [L, 1], [R_, 1]], 7: [[L, 0], [R_, 0], [C, 0.25], [L, 0.5], [R_, 0.5], [L, 1], [R_, 1]], 8: [[L, 0], [R_, 0], [C, 0.25], [L, 0.5], [R_, 0.5], [C, 0.75], [L, 1], [R_, 1]], 9: [[L, 0], [R_, 0], [L, 0.333], [R_, 0.333], [C, 0.5], [L, 0.667], [R_, 0.667], [L, 1], [R_, 1]], 10: [[L, 0], [R_, 0], [C, 0.167], [L, 0.333], [R_, 0.333], [L, 0.667], [R_, 0.667], [C, 0.833], [L, 1], [R_, 1]] }[n];
        for (const [a_, t] of rows) pip(a_, 66 + t * 226, 47, t > 0.5 ? -1 : 1);
      } else { // jack, queen and king: a framed emblem, the same both ways up
        x.fillStyle = `${ink}14`; x.strokeStyle = '#c39a4e'; x.lineWidth = 3; x.beginPath(); x.roundRect(68, 42, W - 136, H - 84, 9); x.fill(); x.stroke();
        for (const up of [1, -1]) {
          x.save(); x.translate(W / 2, H / 2); x.scale(1, up); x.translate(0, -66);
          x.fillStyle = '#c39a4e'; x.strokeStyle = '#7d5a22'; x.lineWidth = 2;
          x.beginPath();
          if (r === 'K') { x.moveTo(-38, 14); x.lineTo(-44, -26); x.lineTo(-22, -8); x.lineTo(0, -44); x.lineTo(22, -8); x.lineTo(44, -26); x.lineTo(38, 14); } else if (r === 'Q') { x.moveTo(-34, 14); x.bezierCurveTo(-52, -18, -30, -34, -22, -12); x.bezierCurveTo(-18, -44, 18, -44, 22, -12); x.bezierCurveTo(30, -34, 52, -18, 34, 14); } else { x.moveTo(-34, 14); x.quadraticCurveTo(-40, -22, 0, -28); x.quadraticCurveTo(44, -44, 48, -30); x.quadraticCurveTo(30, -14, 34, 14); }
          x.closePath(); x.fill(); x.stroke();
          x.fillStyle = ink; for (const a_ of [-20, 0, 20]) { x.beginPath(); x.arc(a_, 6, 3.6, 0, 7); x.fill(); }
          x.restore();
        }
        pip(W / 2, H / 2 - 21, 40); pip(W / 2, H / 2 + 21, 40, -1);
      }
    }));
  }

  /** A card with a face and a back, lying face up. Its mesh has three materials: face, back, edge. */
  card(w, code, four) {
    const geo = this.once(`card2|${Math.round(w)}`, () => {
      const h = w * 1.4;
      const s = new T.Shape();
      const [r, x, y, t] = [w * 0.085, w / 2, h / 2, Math.max(0.7, w * 0.013)];
      s.absarc(x - r, y - r, r, 0, Math.PI / 2); s.absarc(-x + r, y - r, r, Math.PI / 2, Math.PI); s.absarc(-x + r, -y + r, r, Math.PI, Math.PI * 1.5); s.absarc(x - r, -y + r, r, Math.PI * 1.5, Math.PI * 2);
      const face = fitUV(new T.ShapeGeometry(s, 6), w, h).toNonIndexed().translate(0, 0, t / 2);
      const back = fitUV(new T.ShapeGeometry(s, 6), w, h).toNonIndexed().rotateY(Math.PI).translate(0, 0, -t / 2);
      const edge = new T.ExtrudeGeometry(s, { depth: t, bevelEnabled: false, curveSegments: 6 }).translate(0, 0, -t / 2);
      const sides = edge.groups.find((q) => q.materialIndex === 1);
      const g = new T.BufferGeometry();
      const parts = [[face, 0, face.attributes.position.count], [back, 0, back.attributes.position.count], [edge, sides.start, sides.count]];
      for (const [name, size] of [['position', 3], ['normal', 3], ['uv', 2]]) g.setAttribute(name, new T.Float32BufferAttribute(parts.flatMap(([p_, a_, n_]) => Array.from(p_.attributes[name].array.slice(a_ * size, (a_ + n_) * size))), size));
      let at = 0;
      parts.forEach(([, , n_], i) => { g.addGroup(at, n_, i); at += n_; });
      return g;
    });
    const m = new T.Mesh(geo, this.cardSkin(code, four));
    m.castShadow = m.receiveShadow = true;
    return m;
  }

  cardSkin(code, four, dim = false) {
    return this.once(`skin|${code}|${four}|${dim}`, () => {
      const color = dim ? 0x77706a : 0xffffff;
      const back = this.once(`back-mat|${dim}`, () => new T.MeshStandardMaterial({ map: this.backArt(), color, roughness: 0.42, envMapIntensity: 0.7 }));
      return [code ? new T.MeshStandardMaterial({ map: this.faceArt(code, four), color, roughness: 0.42, envMapIntensity: 0.55 }) : back, back, new T.MeshStandardMaterial({ color: dim ? 0x77706a : 0xeee4d2, roughness: 0.9 })];
    });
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
      return fitUV(slab(s, 0.9, 0, 5), w, h);
    });
    const mats = this.once('card-mats', () => {
      const face = this.backArt();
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
