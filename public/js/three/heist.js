// Getaway's corridor: a row of doors ending at the vault, the crew as tokens
// outside the current one, the room's money, and one alarm lamp.
//
//   sync({ rooms, room, cash, diamond, danger: 0…1, alarm, cracked,
//          crew: [{ id, text, color, state: 'in' | 'ran' | 'caught' }] })
import { T, Stage, tint, paint, css, ease, swing } from './stage.js';
import { Kit } from './kit.js';

const WARM = new T.Color(0xffcf8f);

export class View extends Stage {
  constructor(host, opts) {
    super(host, { lean: 1, far: 5, ...opts });
    this.kit = new Kit();
    this.crew = new Map();
    this.key.shadow.radius = 6;
  }

  sync(data) {
    if (!data || !this.w) return;
    const shape = `${this.w}x${this.h}x${data.rooms}`;
    if (shape !== this.shape) { this.shape = shape; this.build(data.rooms); }
    const vault = data.room === data.rooms;
    this.doors.forEach((d, i) => {
      const n = i + 1;
      d.open(n < data.room || (n === data.room && (n < data.rooms || data.cracked)) ? 1 : 0);
      d.lit(n === data.room);
    });
    this.loot(data, vault);
    this.people(data);
    this.lamp(data);
    this.draw();
  }

  x(room) { return this.left + this.gap * (room - 0.5); }

  build(rooms) {
    if (this.hall) this.drop(this.hall);
    this.hall = new T.Group();
    this.scene.add(this.hall);
    this.bars = null;
    this.money = '';
    const { w, h } = this;
    const k = Math.min(1, h / 132, w / 620);
    this.k = Math.max(0.6, k);
    const pad = 52 * this.k;
    this.left = -w / 2 + pad;
    this.gap = (w - pad - 14 * this.k) / rooms;
    this.wall = h / 2 - 70 * this.k;
    const wallMat = new T.MeshStandardMaterial({ color: tint('--felt1'), roughness: 0.95, envMapIntensity: 0.4 });
    const floorMat = new T.MeshStandardMaterial({ color: tint('--panel3'), roughness: 0.9, envMapIntensity: 0.2 });
    const back = new T.Mesh(new T.BoxGeometry(w + 40, 10, 120 * this.k), wallMat);
    back.position.set(0, this.wall + 5, 60 * this.k);
    const floor = new T.Mesh(new T.PlaneGeometry(w + 40, h * 2), floorMat);
    floor.position.y = this.wall - h;
    const skirting = new T.Mesh(new T.BoxGeometry(w + 40, 1.4, 1.6), this.kit.brass);
    skirting.position.set(0, this.wall - 0.7, 1);
    back.receiveShadow = floor.receiveShadow = true;
    this.hall.add(back, floor, skirting);
    this.doors = Array.from({ length: rooms }, (_, i) => (i === rooms - 1 ? this.vault(i + 1) : this.door(i + 1)));

    this.bulbMat = new T.MeshStandardMaterial({ color: 0x33211c, emissive: 0x7fa06c, emissiveIntensity: 0.9, roughness: 0.3 });
    const bulb = new T.Mesh(new T.SphereGeometry(5 * this.k, 20, 14), this.bulbMat);
    this.bulb = new T.Group();
    const cap = new T.Mesh(new T.CylinderGeometry(6.4 * this.k, 6.4 * this.k, 3 * this.k, 24), this.kit.brass);
    cap.position.y = 3 * this.k;
    this.bulb.add(bulb, cap);
    this.bulb.position.set(-w / 2 + pad * 0.46, this.wall - 4 * this.k, 48 * this.k);
    this.hall.add(this.bulb);
  }

  door(n) {
    const k = this.k;
    const w = Math.min(34 * k, this.gap * 0.62);
    const h = 48 * k;
    const g = new T.Group();
    g.position.set(this.x(n), this.wall, 0);
    const wood = tint('--rail1').lerp(tint('--gold'), 0.12);
    const face = paint(96, 144, (x, W, H) => {
      x.fillStyle = css(wood); x.fillRect(0, 0, W, H);
      x.strokeStyle = 'rgba(0,0,0,.28)'; x.lineWidth = 3; x.strokeRect(14, 14, W - 28, H - 28);
      x.fillStyle = css(tint('--gold')); x.font = '600 46px Iowan Old Style, Palatino, Georgia, serif'; x.textAlign = 'center'; x.textBaseline = 'middle';
      x.fillText(String(n), W / 2, H * 0.4);
    });
    const plain = new T.MeshStandardMaterial({ color: wood, roughness: 0.7, envMapIntensity: 0.9 });
    const front = new T.MeshStandardMaterial({ map: face, emissiveMap: face, emissive: 0xffffff, emissiveIntensity: 0.4, roughness: 0.7, envMapIntensity: 0.6 });
    const leaf = new T.Mesh(new T.BoxGeometry(w, 2.4, h), [plain, plain, plain, front, plain, plain]);
    leaf.position.set(w / 2, -1.2, h / 2);
    leaf.castShadow = true;
    const hinge = new T.Group();
    hinge.position.x = -w / 2;
    hinge.add(leaf);
    g.add(hinge, ...this.opening(new T.PlaneGeometry(w, h), h / 2), ...this.jambs(w, h));
    this.hall.add(g);
    return this.leaf(hinge, g, -1.9);
  }

  vault(n) {
    const k = this.k;
    const r = Math.min(27 * k, this.gap * 0.44);
    const g = new T.Group();
    g.position.set(this.x(n), this.wall, 0);
    const steel = new T.MeshStandardMaterial({ color: tint('--gold2'), metalness: 0.5, roughness: 0.5, envMapIntensity: 0.7 });
    const plate = new T.Mesh(new T.CylinderGeometry(r, r, 6 * k, 48), steel);
    const wheel = new T.Group();
    const hoop = new T.Mesh(new T.TorusGeometry(r * 0.5, 1.7 * k, 10, 36).rotateX(Math.PI / 2), this.kit.brass);
    wheel.add(hoop);
    for (let i = 0; i < 3; i++) wheel.add(new T.Mesh(new T.CylinderGeometry(1.3 * k, 1.3 * k, r * 1.25, 8).rotateX(Math.PI / 2).rotateY((i * Math.PI) / 3), this.kit.brass));
    wheel.position.y = -5 * k;
    const disc = new T.Group();
    disc.position.set(r, -3 * k, r + 2);
    disc.add(plate, wheel);
    plate.castShadow = hoop.castShadow = true;
    const hinge = new T.Group();
    hinge.position.x = -r;
    hinge.add(disc);
    const rim = new T.Mesh(new T.TorusGeometry(r + 2 * k, 1.6 * k, 10, 48).rotateX(Math.PI / 2), this.kit.brass);
    rim.position.set(0, -1, r + 2);
    g.add(hinge, ...this.opening(new T.CircleGeometry(r, 40), r + 2), rim);
    this.hall.add(g);
    const leaf = this.leaf(hinge, g, -1.7);
    leaf.wheel = wheel;
    return leaf;
  }

  // The bright room behind a door.
  opening(geo, z) {
    const m = new T.Mesh(geo.rotateX(Math.PI / 2), new T.MeshBasicMaterial({ color: WARM.clone().multiplyScalar(0.32) }));
    m.position.set(0, -0.25, z);
    m.name = 'light';
    return [m];
  }

  // The brass strips around a door.
  jambs(w, h) {
    const t = 1.6 * this.k;
    return [[0, h + t / 2, w + t * 2, t], [-w / 2 - t / 2, h / 2, t, h], [w / 2 + t / 2, h / 2, t, h]].map(([x, z, a, b]) => {
      const m = new T.Mesh(new T.BoxGeometry(a, 1.6, b), this.kit.brass);
      m.position.set(x, -0.8, z);
      return m;
    });
  }

  leaf(hinge, g, angle) {
    const light = g.getObjectByName('light').material;
    let at = null;
    let lit = null;
    const self = {
      open: (to) => {
        if (to === at) return;
        const a = hinge.rotation.z;
        if (at === null) hinge.rotation.z = to * angle;
        else {
          this.move(620, (t) => {
            hinge.rotation.z = a + (to * angle - a) * swing(t);
            if (self.wheel && to) self.wheel.rotation.y = ease(Math.min(1, t * 2)) * 4;
          });
        }
        at = to;
      },
      lit: (on) => {
        if (on === lit) return;
        lit = on;
        light.color.copy(WARM).multiplyScalar(on ? 0.95 : 0.2);
      },
    };
    return self;
  }

  loot(data, vault) {
    const key = `${data.room}|${data.cash}|${data.diamond}`;
    if (key === this.money) return;
    this.money = key;
    if (this.bars) this.drop(this.bars);
    this.bars = new T.Group();
    this.hall.add(this.bars);
    if (!data.cash) return;
    const k = this.k;
    const n = Math.max(1, Math.min(6, Math.round(data.cash / 7000)));
    const geo = new T.BoxGeometry(15 * k, 8 * k, 5.5 * k);
    const x0 = this.x(data.room) + (vault ? -8 * k : 0);
    for (let i = 0; i < n; i++) {
      const row = i < 3 ? 0 : i < 5 ? 1 : 2;
      const inRow = [3, 2, 1][row];
      const j = i - [0, 3, 5][row];
      const count = Math.min(inRow, n - [0, 3, 5][row]);
      const m = new T.Mesh(geo, this.kit.brass);
      m.castShadow = m.receiveShadow = true;
      const z = (2.9 + row * 5.7) * k;
      m.position.set(x0 + (j - (count - 1) / 2) * 17 * k, this.wall - 12 * k, z);
      this.bars.add(m);
      this.move(300, (t) => { m.position.z = z + 24 * (1 - ease(t)); m.visible = t > 0; }, { delay: 120 + i * 45 });
    }
    if (data.diamond) {
      const gem = new T.Mesh(new T.OctahedronGeometry(7 * k), new T.MeshStandardMaterial({ color: 0xbfd8e6, roughness: 0.08, metalness: 0.1, envMapIntensity: 2.2, flatShading: true }));
      gem.position.set(x0 + 34 * k, this.wall - 13 * k, 7 * k);
      gem.rotation.z = 0.5;
      gem.castShadow = true;
      this.bars.add(gem);
    }
  }

  people(data) {
    const k = this.k;
    const r = 10 * k;
    const step = 22 * k;
    const inside = data.crew.filter((c) => c.state !== 'ran');
    const out = data.crew.filter((c) => c.state === 'ran');
    const per = Math.max(6, Math.ceil(inside.length / 2));
    const half = this.w / 2 - r - 4;
    const seen = new Set();
    const put = (c, x, y, small) => {
      seen.add(c.id);
      let p = this.crew.get(c.id);
      if (!p) {
        p = { node: this.kit.disc(c.text, c.color, '#f7f1e6', false) };
        p.node.position.set(x, y, 0);
        this.crew.set(c.id, p);
        this.scene.add(p.node);
      }
      const s = r * (small ? 0.72 : 1);
      p.node.scale.set(s, s, s * 0.5);
      p.node.position.z = s * 0.25;
      const a = p.node.position.clone();
      const d = Math.hypot(a.x - x, a.y - y);
      if (d < 0.5) return;
      this.moves.delete(p.move);
      p.move = this.move(Math.min(900, 320 + d), (t) => {
        const e = swing(t);
        p.node.position.set(a.x + (x - a.x) * e, a.y + (y - a.y) * e, s * 0.25 + Math.abs(Math.sin(t * Math.PI * Math.max(1, Math.round(d / 60)))) * 5 * k);
      });
    };
    const rows = Math.ceil(inside.length / per);
    const width = (Math.min(per, inside.length) - 1) * step;
    const cx = Math.max(-half + width / 2, Math.min(half - width / 2, this.x(data.room)));
    inside.forEach((c, i) => {
      const row = Math.floor(i / per);
      const count = Math.min(per, inside.length - row * per);
      put(c, cx + ((i % per) - (count - 1) / 2) * step, this.wall - (rows > 1 ? 32 : 40) * k - row * step);
    });
    out.forEach((c, i) => put(c, -this.w / 2 + (12 + (i % 2) * 16) * k, this.wall - (20 + Math.floor(i / 2) * 16) * k, true));
    for (const [id, p] of this.crew) if (!seen.has(id)) { this.drop(p.node); this.crew.delete(id); }
    const caught = data.crew.some((c) => c.state === 'caught');
    for (const c of inside) this.crew.get(c.id).node.rotation.z = caught ? Math.sin(c.id.length + inside.indexOf(c)) * 0.6 : 0;
  }

  lamp(data) {
    const calm = new T.Color(0x7f9f6c);
    const tense = new T.Color(0xd9a253);
    const loud = new T.Color(0xd4505a);
    const d = Math.max(0, Math.min(1, data.danger || 0));
    const c = d < 0.5 ? calm.lerp(tense, d * 2) : tense.lerp(loud, (d - 0.5) * 2);
    this.bulbMat.emissive.copy(data.alarm ? loud : c);
    if (data.alarm && !this.ringing) {
      const white = new T.Color(0xfff1dc);
      this.move(2400, (t) => {
        const p = t >= 1 ? 0 : Math.abs(Math.sin(t * Math.PI * 4));
        this.bulbMat.emissiveIntensity = 0.9 + p * 2;
        this.key.color.copy(white).lerp(loud, p * 0.75);
        this.fill.intensity = 1.35 - p * 0.55;
      });
    }
    this.ringing = !!data.alarm;
  }
}
