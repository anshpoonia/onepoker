// Mafia's village: a green with one cottage per player and light that follows
// the time of day. At night the windows glow; when someone dies, theirs go dark.
// Nothing here depends on roles or moves, so there is nothing to read from it.
//
//   sync({ time, people: [{ x, y, alive }] })    x, y: % of the players' area
import { T, Stage, tint, paint, swing } from './stage.js';

const LIGHT = {
  //        ground    sun      strength  sky      strength  windows
  night: [0x262f38, 0x9db3d6, 1.0, 0x8495b4, 0.95, 1],
  dawn: [0x524a41, 0xffc79c, 1.6, 0xeed3c6, 1.15, 0.45],
  day: [0x54573f, 0xfff0da, 1.9, 0xfff6ea, 1.35, 0],
  dusk: [0x453a3e, 0xeda588, 1.3, 0xc3acc0, 1.05, 0.8],
  blood: [0x47292a, 0xe08c80, 1.3, 0xb58a8a, 1.0, 0],
};

export class View extends Stage {
  constructor(host, opts) {
    super(host, { lean: 0.8, ...opts });
    this.homes = [];
    this.mood = null;
    this.key.shadow.radius = 6;
    this.stone = new T.MeshStandardMaterial({ roughness: 1, envMapIntensity: 0 });
    this.walls = new T.MeshStandardMaterial({ color: 0xd8ccb9, roughness: 0.95, envMapIntensity: 0.9 });
    this.empty = new T.MeshStandardMaterial({ color: 0x6d675f, roughness: 1, envMapIntensity: 0.1 });
    this.leaf = new T.MeshStandardMaterial({ color: 0x4f5f43, roughness: 1, envMapIntensity: 0.2 });
    this.roofs = [tint('--felt1'), tint('--rail1'), new T.Color(0x5d6a5c), new T.Color(0x5b6674)].map((color) => new T.MeshStandardMaterial({ color, roughness: 0.85, envMapIntensity: 0.25 }));
    this.pane = new T.MeshBasicMaterial({ color: 0x3a342f });
    this.dark = new T.MeshBasicMaterial({ color: 0x2b2826 });
    this.glow = new T.MeshBasicMaterial({
      transparent: true, depthWrite: false, blending: T.AdditiveBlending, opacity: 0,
      map: paint(64, 64, (x, W) => {
        const g = x.createRadialGradient(W / 2, W / 2, 0, W / 2, W / 2, W / 2);
        g.addColorStop(0, 'rgba(255,190,110,.55)');
        g.addColorStop(1, 'rgba(255,190,110,0)');
        x.fillStyle = g;
        x.fillRect(0, 0, W, W);
      }),
    });
    for (const m of [this.stone, this.walls, this.empty, this.leaf, this.pane, this.dark, this.glow, ...this.roofs]) m.userData.shared = true;
  }

  sync(data) {
    if (!data || !this.w) return;
    const square = this.host.querySelector('.mf-square');
    const area = this.host.querySelector('.mf-toks');
    const b = this.measure(square);
    const a = this.measure(area);
    const key = [b.w, b.h, a.w, a.h, data.people.length].map(Math.round).join('x');
    if (key !== this.key3) {
      this.key3 = key;
      this.build(b, data.people.map((p) => ({ x: a.x + (p.x / 100 - 0.5) * a.w, y: a.y - (p.y / 100 - 0.5) * a.h })));
    }
    data.people.forEach((p, i) => this.homes[i]?.set(p.alive));
    this.light(data.time);
    this.draw();
  }

  build(b, spots) {
    if (this.town) this.drop(this.town);
    this.town = new T.Group();
    this.homes = [];
    this.scene.add(this.town);

    // the green: a soft-cornered slab, with a paler clearing in the middle
    const round = (w, h, n) => {
      const pts = [];
      for (let i = 0; i < 96; i++) {
        const t = (i / 96) * Math.PI * 2;
        const c = Math.cos(t);
        const s = Math.sin(t);
        pts.push(new T.Vector2(Math.sign(c) * Math.abs(c) ** (2 / n) * (w / 2), Math.sign(s) * Math.abs(s) ** (2 / n) * (h / 2)));
      }
      return new T.Shape(pts);
    };
    const land = new T.Mesh(new T.ExtrudeGeometry(round(b.w - 8, b.h - 22, 3.4), { depth: 5, bevelEnabled: true, bevelThickness: 4, bevelSize: 4, bevelSegments: 4 }), this.stone);
    land.position.set(b.x, b.y + 5, -9);
    land.receiveShadow = true;
    const clearing = new T.Mesh(new T.ShapeGeometry(round(b.w * 0.6, b.h * 0.6, 2.6), 1), new T.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.035, depthWrite: false }));
    clearing.position.set(b.x, b.y, 0.4);
    this.town.add(land, clearing);

    // cottages beside the players, or tucked behind them when it's crowded
    const many = spots.length > 8;
    const slim = b.w < 500;
    const size = slim ? 0.72 : spots.length > 10 ? 0.8 : 1;
    const plots = spots.map((s) => {
      const side = s.x < b.x - 4 ? 1 : -1;
      if (many) return { x: s.x + side * 21 * size, y: s.y + 34 * size };
      return slim ? { x: s.x + side * 29, y: s.y + 22 } : { x: s.x + side * 62, y: s.y + 14 };
    });
    plots.forEach((p, i) => this.homes.push(this.cottage(p, size, i)));

    // a few trees along the edge, wherever there is room
    const rand = (i) => { const v = Math.sin(i * 127.1) * 43758.5; return v - Math.floor(v); };
    for (let i = 0; i < 34; i++) {
      const t = (i / 34) * Math.PI * 2 + rand(i) * 0.1;
      const r = 0.84 + rand(i + 50) * 0.1;
      const c = Math.cos(t);
      const s = Math.sin(t);
      const x = b.x + Math.sign(c) * Math.abs(c) ** 0.6 * (b.w / 2) * r;
      const y = b.y + Math.sign(s) * Math.abs(s) ** 0.6 * (b.h / 2) * r * 0.96;
      const free = spots.every((p) => Math.abs(p.x - x) > 62 * Math.max(0.8, size) || y - p.y > 60 || p.y - y > 62) && plots.every((p) => Math.hypot(p.x - x, p.y - y) > 46 * size) && b.y + b.h / 2 - y > 34;
      if (!free) continue;
      const k = (0.8 + rand(i + 9) * 0.5) * size;
      for (const [w, h, z] of [[11, 22, 11], [8, 17, 25]]) {
        const cone = new T.Mesh(new T.ConeGeometry(w * k, h * k, 7).rotateX(Math.PI / 2), this.leaf);
        cone.position.set(x, y, z * k);
        cone.castShadow = true;
        this.town.add(cone);
      }
    }
  }

  cottage(p, k, i) {
    const g = new T.Group();
    g.position.set(p.x, p.y, 0);
    g.scale.setScalar(k);
    const body = new T.Mesh(new T.BoxGeometry(38, 26, 22), this.walls);
    body.position.z = 11;
    const gable = new T.Shape([new T.Vector2(-15.5, 0), new T.Vector2(15.5, 0), new T.Vector2(0, 15)]);
    const roof = new T.Mesh(new T.ExtrudeGeometry(gable, { depth: 44, bevelEnabled: false }).rotateX(Math.PI / 2).rotateZ(Math.PI / 2), this.roofs[i % this.roofs.length]);
    roof.position.set(-22, 0, 21.6);
    const pipe = new T.Mesh(new T.BoxGeometry(5, 5, 14), this.walls);
    pipe.position.set(11, 5, 33);
    for (const m of [body, roof, pipe]) m.castShadow = m.receiveShadow = true;
    const upright = (w, h) => new T.PlaneGeometry(w, h).rotateX(Math.PI / 2);
    const panes = [-11, 11].map((x) => { const m = new T.Mesh(upright(8, 9), this.pane); m.position.set(x, -13.3, 12); return m; });
    const door = new T.Mesh(upright(8, 14), this.dark);
    door.position.set(0, -13.3, 7);
    const halo = new T.Mesh(new T.PlaneGeometry(90, 54), this.glow);
    halo.position.set(0, -26, 0.8);
    g.add(body, roof, pipe, door, halo, ...panes);
    this.town.add(g);
    let on = null;
    return {
      set: (alive) => {
        if (alive === on) return;
        on = alive;
        body.material = pipe.material = alive ? this.walls : this.empty;
        roof.material = alive ? this.roofs[i % this.roofs.length] : this.empty;
        halo.visible = alive;
        for (const m of panes) m.material = alive ? this.pane : this.dark;
      },
    };
  }

  light(time) {
    if (time === this.mood) return;
    const [ground, sun, a, sky, c, lit] = LIGHT[time] || LIGHT.dusk;
    const first = !this.mood;
    this.mood = time;
    const from = { ground: this.stone.color.clone(), sun: this.key.color.clone(), a: this.key.intensity, sky: this.fill.color.clone(), c: this.fill.intensity, lit: this.glow.opacity };
    const to = { ground: new T.Color(ground), sun: new T.Color(sun), sky: new T.Color(sky) };
    const off = new T.Color(0x4a453f);
    const warm = new T.Color(0xffc987);
    const set = (k) => {
      this.stone.color.lerpColors(from.ground, to.ground, k);
      this.key.color.lerpColors(from.sun, to.sun, k);
      this.key.intensity = from.a + (a - from.a) * k;
      this.fill.color.lerpColors(from.sky, to.sky, k);
      this.fill.intensity = from.c + (c - from.c) * k;
      this.glow.opacity = from.lit + (lit - from.lit) * k;
      this.pane.color.lerpColors(off, warm, this.glow.opacity);
    };
    if (first) set(1); else this.move(1400, (t) => set(swing(t)));
  }
}
