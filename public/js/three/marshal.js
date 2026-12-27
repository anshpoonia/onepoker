// Marshal's table: the world carved out of card and set in a dark sea, little turned
// pieces for the armies, and dice that really tumble. The land's surface sits exactly at
// floor level (z = 0), so the SVG on top (outlines, counters) always lines up with it.
import { T, Stage, css, ease, drop, paint, tint } from './stage.js';
import { Kit, faceUp } from './kit.js';
import { IDS, LAKES, SIZE, at, pale, rings } from '../marshal/board.js';

const DEEP = 9; // how far the land stands out of the sea, in map units
const [W, H] = SIZE;
const FACES = [3, 4, 2, 5, 1, 6]; // which value is on which side of the cube, as in the shared dice
const spin = new T.Quaternion();

function outline(pts, C = T.Shape) {
  const s = new C();
  s.moveTo(pts[0], -pts[1]);
  for (let i = 2; i < pts.length; i += 2) s.lineTo(pts[i], -pts[i + 1]);
  s.closePath();
  return s;
}

/** Glue simple geometries together (positions and normals are all we need). */
function weld(parts) {
  const pos = [];
  const nor = [];
  for (const p of parts) {
    const g = p.index ? p.toNonIndexed() : p;
    pos.push(...g.attributes.position.array);
    nor.push(...g.attributes.normal.array);
    g.dispose();
    p.dispose();
  }
  const out = new T.BufferGeometry();
  out.setAttribute('position', new T.Float32BufferAttribute(pos, 3));
  out.setAttribute('normal', new T.Float32BufferAttribute(nor, 3));
  return out;
}

// The pieces, about one unit wide, standing on z = 0.
const turned = (points, n = 20) => new T.LatheGeometry(points.map(([x, y]) => new T.Vector2(x, y)), n).rotateX(Math.PI / 2);
const PIECES = {
  foot: () => weld([
    turned([[0, 0], [0.46, 0], [0.46, 0.12], [0.36, 0.2], [0.2, 0.42], [0.15, 0.78], [0.25, 0.86], [0.12, 0.92], [0, 0.92]]),
    new T.SphereGeometry(0.25, 16, 12).translate(0, 0, 1.1),
  ]),
  horse: () => {
    const head = new T.Shape();
    [[-0.3, 0], [0.32, 0], [0.36, 0.5], [0.26, 0.92], [0.02, 1.16], [-0.06, 1.3], [-0.14, 1.12], [-0.34, 0.92], [-0.56, 0.72], [-0.5, 0.54], [-0.24, 0.6], [-0.12, 0.5], [-0.3, 0.26]]
      .forEach(([x, y], i) => (i ? head.lineTo(x, y) : head.moveTo(x, y)));
    head.closePath();
    return weld([
      turned([[0, 0], [0.52, 0], [0.52, 0.13], [0.42, 0.24], [0.34, 0.3], [0, 0.3]]),
      new T.ExtrudeGeometry(head, { depth: 0.24, bevelEnabled: true, bevelSize: 0.06, bevelThickness: 0.07, bevelSegments: 2 }).translate(0, 0, -0.12).rotateX(Math.PI / 2).translate(0.04, 0, 0.26),
    ]);
  },
  cannon: () => weld([
    new T.CylinderGeometry(0.17, 0.25, 1.35, 16).rotateZ(Math.PI / 2).rotateY(0.32).translate(-0.08, 0, 0.66),
    ...[-0.36, 0.36].map((y) => new T.CylinderGeometry(0.42, 0.42, 0.13, 20).translate(0.1, y, 0.42)),
    new T.BoxGeometry(0.95, 0.2, 0.16).rotateY(-0.42).translate(0.5, 0, 0.24),
  ]),
};
const SIZES = { foot: 0.92, horse: 1.06, cannon: 1.05 };
const MANY = 160;

/** Up to three pieces that say roughly how big an army is; the counter has the exact number. */
function pieces(n) {
  const out = [];
  for (const [kind, worth] of [['cannon', 10], ['horse', 5], ['foot', 1]]) while (n >= worth && out.length < 3) { out.push(kind); n -= worth; }
  return out;
}

export class View extends Stage {
  constructor(host, opts) {
    super(host, { lean: 0.42, far: 1.1, ...opts });
    this.kit = new Kit();
    this.scene.environmentIntensity = 0.4;
    this.world = new T.Group();
    this.scene.add(this.world);
    this.lands = {};
    this.hues = new Map();
    this.dice = [];
    this._sea();
    for (const r of IDS) this._land(r);
    this.army = {};
    for (const kind of Object.keys(PIECES)) {
      const mesh = new T.InstancedMesh(PIECES[kind](), new T.MeshStandardMaterial({ color: 0xffffff, roughness: 0.42, metalness: 0.08, envMapIntensity: 0.9 }), MANY);
      mesh.castShadow = true;
      mesh.count = 0;
      mesh.frustumCulled = false;
      mesh.setColorAt(0, new T.Color(1, 1, 1));
      this.army[kind] = mesh;
      this.scene.add(mesh);
    }
    this.hop = {}; // territory -> how high its pieces are off the board right now
    this.shown = {};
  }

  _sea() {
    const deep = tint('--felt3').lerp(new T.Color('#1b272c'), 0.62);
    const light = tint('--felt3').lerp(new T.Color('#2b3b42'), 0.66);
    const gold = css(tint('--gold'));
    const map = paint(W, H, (x, w, h) => {
      const g = x.createRadialGradient(w / 2, h * 0.42, 0, w / 2, h * 0.42, w * 0.62);
      g.addColorStop(0, css(light));
      g.addColorStop(1, css(deep));
      x.fillStyle = g;
      x.fillRect(0, 0, w, h);
      x.strokeStyle = gold;
      x.globalAlpha = 0.07;
      x.lineWidth = 1;
      for (let i = 1; i < 12; i++) { x.beginPath(); x.moveTo((w * i) / 12, 0); x.lineTo((w * i) / 12, h); x.stroke(); }
      for (let i = 1; i < 7; i++) { x.beginPath(); x.moveTo(0, (h * i) / 7); x.lineTo(w, (h * i) / 7); x.stroke(); }
    });
    // clamped edges carry the colour on past the map, so there's never a hard end to the sea
    const geo = new T.PlaneGeometry(W * 9, H * 9);
    const uv = geo.attributes.uv;
    for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * 9 - 4, uv.getY(i) * 9 - 4);
    const sea = new T.Mesh(geo, new T.MeshStandardMaterial({ map, roughness: 0.92, envMapIntensity: 0.15 }));
    sea.position.set(W / 2, -H / 2, -DEEP);
    sea.receiveShadow = true;
    this.world.add(sea);
  }

  _land(r) {
    const shapes = rings(r).map((p) => outline(p));
    const lakes = LAKES.map((l) => ({ l, x: l[0], y: l[1] }));
    const main = rings(r)[0];
    for (const { l, x, y } of lakes) if (within(x, y, main) && l.every((v, i) => i % 2 || within(v, l[i + 1], main))) shapes[0].holes.push(outline(l, T.Path));
    const geo = new T.ExtrudeGeometry(shapes, { depth: DEEP - 1.6, bevelEnabled: true, bevelThickness: 1.6, bevelSize: 1.1, bevelOffset: -1.1, bevelSegments: 2, curveSegments: 1 });
    geo.translate(0, 0, -(DEEP - 1.6) - 1.6);
    const top = new T.MeshStandardMaterial({ color: 0x8d8378, roughness: 0.78, envMapIntensity: 0.4 });
    const side = new T.MeshStandardMaterial({ color: 0x55493f, roughness: 0.9, envMapIntensity: 0.2 });
    const mesh = new T.Mesh(geo, [top, side]);
    mesh.castShadow = mesh.receiveShadow = true;
    this.world.add(mesh);
    this.lands[r] = { mesh, top, side, now: null };
  }

  hue(c) {
    if (!this.hues.has(c)) this.hues.set(c, new T.Color(c));
    return this.hues.get(c);
  }

  sync(d) {
    if (!d?.view || !this.w) return;
    const { x, y, k } = d.view;
    this.view = { x, y, k };
    this.world.position.set(x - this.w / 2, this.h / 2 - y, 0); // the window may have changed size too
    this.world.scale.set(k, k, k);
    for (const r of IDS) this._paint(r, d.looks[r] || '#8d8378', d.from === r || d.to === r);
    // new arrivals drop in from a little above
    for (const [r, [n, c]] of Object.entries(d.armies)) {
      const was = this.shown[r];
      if (this.ready && was && (was[0] < n || was[1] !== c)) this._drop(r);
      this.shown[r] = [n, c];
    }
    for (const r of Object.keys(this.shown)) if (!d.armies[r]) delete this.shown[r];
    this.ready = true;
    this._stand();
    const fight = d.battle ? `${d.battle.n}|${this.w}x${this.h}` : null;
    if (fight !== this.fight) { this.fight = fight; this._battle(d.battle); }
    this.draw();
  }

  _paint(r, color, up) {
    const l = this.lands[r];
    if (l.up !== up) {
      l.up = up;
      const z0 = l.mesh.position.z;
      this.move(180, (t) => { l.mesh.position.z = z0 + ((up ? 5 : 0) - z0) * ease(t); });
    }
    if (l.now === color) return;
    const first = l.now === null;
    l.now = color;
    const goal = this.hue(color);
    const edge = goal.clone().multiplyScalar(0.42);
    if (first) { l.top.color.copy(goal); l.side.color.copy(edge); return; }
    const a = l.top.color.clone();
    const b = l.side.color.clone();
    this.move(520, (t) => { l.top.color.lerpColors(a, goal, ease(t)); l.side.color.lerpColors(b, edge, ease(t)); });
  }

  _drop(r) {
    this.move(420, (t) => { this.hop[r] = 34 * (1 - drop(t)); this.stirred = true; }, { done: () => { delete this.hop[r]; this.stirred = true; } });
  }

  tick() {
    if (this.stirred) { this.stirred = false; this._stand(); }
  }

  /** Put every piece where it belongs, at a size that suits the zoom. */
  _stand() {
    const { x, y, k } = this.view;
    const size = Math.min(34, Math.max(13, 10 + 18 * k));
    const m = new T.Matrix4();
    const q = new T.Quaternion();
    const used = { foot: 0, horse: 0, cannon: 0 };
    for (const [r, [n, c]] of Object.entries(this.shown)) {
      const [ax, ay] = at(r);
      const list = k < 0.36 ? pieces(n).slice(0, 1) : pieces(n);
      const wide = size * 0.82;
      list.forEach((kind, i) => {
        const mesh = this.army[kind];
        if (used[kind] >= MANY) return;
        const s = size * SIZES[kind];
        const px = x + ax * k + (i - (list.length - 1) / 2) * wide;
        const py = y + ay * k + size * 0.18 - (list.length === 3 && i === 1 ? size * 0.3 : 0);
        spin.setFromAxisAngle(new T.Vector3(0, 0, 1), kind === 'foot' ? 0 : -0.18);
        q.copy(spin);
        m.compose(new T.Vector3(px - this.w / 2, this.h / 2 - py, (this.hop[r] || 0) * (0.7 + i * 0.25) + (this.lands[r].up ? 5 * k : 0)), q, new T.Vector3(s, s, s));
        mesh.setMatrixAt(used[kind], m);
        mesh.setColorAt(used[kind], this.hue(c));
        used[kind]++;
      });
    }
    for (const [kind, mesh] of Object.entries(this.army)) {
      mesh.count = used[kind];
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
  }

  // ---------------------------------------------------------------- dice
  _skin(color, lost) {
    if (!color) return this.kit.dieSkin(lost ? 'dim' : 'face');
    return this.kit.once(`war-${color}-${lost}`, () => {
      const pips = { 1: [[0, 0]], 2: [[-1, -1], [1, 1]], 3: [[-1, -1], [0, 0], [1, 1]], 4: [[-1, -1], [1, -1], [-1, 1], [1, 1]], 5: [[-1, -1], [1, -1], [0, 0], [-1, 1], [1, 1]], 6: [[-1, -1], [1, -1], [-1, 0], [1, 0], [-1, 1], [1, 1]] };
      return FACES.map((v) => new T.MeshStandardMaterial({
        color: lost ? 0x6b625c : 0xffffff, roughness: 0.4, envMapIntensity: 0.6,
        map: paint(128, 128, (x, w) => {
          x.fillStyle = color; x.fillRect(0, 0, w, w);
          x.fillStyle = css(pale(color) ? this.kit.c.ink : this.kit.c.card);
          for (const [a, b] of pips[v]) { x.beginPath(); x.arc(w / 2 + a * w * 0.23, w / 2 + b * w * 0.23, w * (v === 1 ? 0.13 : 0.09), 0, 7); x.fill(); }
        }),
      }));
    });
  }

  /** Where something `z` above the floor has to be, to be seen at (x, y) on the page. */
  above(x, y, z) {
    const f = (this.far - z) / this.far;
    return { x: x * f, y: (y + this.shift) * f - this.shift, f };
  }

  /** The dice roll on a small tray above the map, so no piece is ever in their way. */
  _battle(b) {
    for (const d of this.dice) d.removeFromParent();
    this.dice = [];
    if (!b) return;
    const slots = [...this.host.querySelectorAll('.ma-battle .die')];
    const values = b.roll.flat();
    if (slots.length !== values.length) return;
    const level = 50;
    const flat = this.host.querySelector('.ma-battle .dice');
    const tray = this.measure(flat);
    const board = this._tray(tray.w, tray.h);
    const mid = this.above(tray.x, tray.y, level);
    board.position.set(mid.x, mid.y, level);
    board.scale.set(mid.f, mid.f, 1);
    this.scene.add(board);
    this.dice.push(board);
    slots.forEach((el, i) => {
      const mine = i < b.roll[0].length;
      // by layout, not by where it's drawn: the flat dice are mid-tumble themselves
      const bx = tray.x - tray.w / 2 + el.offsetLeft - flat.offsetLeft + el.offsetWidth / 2;
      const by = tray.y + tray.h / 2 - (el.offsetTop - flat.offsetTop) - el.offsetHeight / 2;
      const die = this.kit.die('face');
      const color = mine ? b.colour : null;
      die.material = this._skin(color, false);
      const s = el.offsetWidth * 0.96;
      die.scale.setScalar(s);
      this.scene.add(die);
      this.dice.push(die);
      const rest = faceUp(values[i], (((i * 37 + b.n * 13) % 9) - 4) * 0.04);
      const axis = new T.Vector3(mine ? 0.3 : -0.4, mine ? 0.9 : -0.8, 0.3).normalize();
      const from = mine ? -1 : 1;
      const turn = new T.Quaternion();
      const lost = el.classList.contains('lost');
      this.move(620, (t) => {
        const e = ease(t);
        const z = level + s / 2 + 60 * (1 - drop(t));
        const p = this.above(bx + from * 26 * (1 - e), by - 2, z);
        die.quaternion.multiplyQuaternions(turn.setFromAxisAngle(axis, 9 * (1 - e)), rest);
        die.position.set(p.x, p.y, z);
      }, { delay: i * 45, done: () => { if (lost) die.material = this._skin(color, true); } });
    });
  }

  _tray(w, h) {
    const r = 12;
    const s = new T.Shape();
    s.moveTo(-w / 2 + r, -h / 2);
    s.lineTo(w / 2 - r, -h / 2).quadraticCurveTo(w / 2, -h / 2, w / 2, -h / 2 + r);
    s.lineTo(w / 2, h / 2 - r).quadraticCurveTo(w / 2, h / 2, w / 2 - r, h / 2);
    s.lineTo(-w / 2 + r, h / 2).quadraticCurveTo(-w / 2, h / 2, -w / 2, h / 2 - r);
    s.lineTo(-w / 2, -h / 2 + r).quadraticCurveTo(-w / 2, -h / 2, -w / 2 + r, -h / 2);
    const geo = this.kit.once(`tray-${w}-${h}`, () => new T.ExtrudeGeometry(s, { depth: 3, bevelEnabled: true, bevelSize: 1.5, bevelThickness: 1.5, bevelSegments: 2 }).translate(0, 0, -4.5));
    const mats = this.kit.once('tray', () => [new T.MeshStandardMaterial({ color: tint('--felt3'), roughness: 0.95, envMapIntensity: 0.2 }), new T.MeshStandardMaterial({ color: tint('--gold2'), roughness: 0.4, metalness: 0.6 })]);
    const m = new T.Mesh(geo, mats);
    m.castShadow = m.receiveShadow = true;
    return m;
  }
}

function within(x, y, ring) {
  let hit = false;
  for (let i = 0, j = ring.length - 2; i < ring.length; j = i, i += 2) {
    if ((ring[i + 1] > y) !== (ring[j + 1] > y) && x < ((ring[j] - ring[i]) * (y - ring[i + 1])) / (ring[j + 1] - ring[i + 1]) + ring[i]) hit = !hit;
  }
  return hit;
}
