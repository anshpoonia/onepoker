// The front page: a few chips, two cards and a die, set down once and left alone.
import { T, Stage, ease, drop } from './stage.js';
import { Kit, faceUp } from './kit.js';

export class View extends Stage {
  constructor(host, opts) {
    super(host, { lean: 0.8, ...opts });
    this.kit = new Kit();
    this.floor = new T.Mesh(new T.PlaneGeometry(1, 1), new T.ShadowMaterial({ opacity: 0.4 }));
    this.floor.receiveShadow = true;
    this.scene.add(this.floor);
  }

  sync() {
    if (!this.w || this.set) return;
    this.set = true;
    this.floor.scale.set(this.w, this.h, 1);
    const k = this.h / 150;
    const g = new T.Group();
    g.position.y = -7 * k;
    g.scale.setScalar(k * 0.96);
    this.scene.add(g);
    const land = (m, z, delay, high = 70) => {
      g.add(m);
      this.move(520, (t) => { m.position.z = z + high * (1 - drop(t)); m.visible = t > 0; }, { delay });
    };
    const stack = (x, y, kinds, delay) => kinds.forEach((kind, i) => {
      const c = this.kit.chip(kind);
      c.scale.set(29, 29, 9);
      c.position.set(x + Math.sin(i * 2.3) * 1.3, y + Math.cos(i * 1.7) * 1.1, 0);
      c.rotation.z = i * 0.9;
      land(c, 4.7 + i * 9.4, delay + i * 60);
    });
    for (const [x, y, turn, delay] of [[74, 12, -0.5, 40], [92, 6, -0.2, 110]]) {
      const card = this.kit.cardBack(52, 73);
      card.position.set(x, y, 0);
      this.scene.add(card);
      g.add(card);
      this.move(520, (t) => { const e = ease(t); card.position.set(x + 90 * (1 - e), y, delay / 60); card.rotation.z = turn - 0.8 * (1 - e); card.visible = t > 0; }, { delay });
    }
    stack(-58, 8, [1, 1, 1, 1, 1], 120);
    stack(-2, 20, [0, 0, 0], 260);
    stack(-22, -34, [3, 3], 420);
    const die = this.kit.die('face');
    die.scale.setScalar(34);
    die.position.set(44, -30, 0);
    const rest = faceUp(5, 0.42);
    const spin = new T.Quaternion();
    const axis = new T.Vector3(0.7, 0.6, 0.2).normalize();
    g.add(die);
    this.move(820, (t) => {
      const e = ease(t);
      die.quaternion.multiplyQuaternions(spin.setFromAxisAngle(axis, 6 * (1 - e)), rest);
      die.position.set(44 + 120 * (1 - e), -30, 17 + 46 * (1 - drop(t)));
      die.visible = t > 0;
    }, { delay: 480 });
  }

  resize() {
    super.resize();
    this.floor?.scale.set(this.w, this.h, 1);
  }
}
