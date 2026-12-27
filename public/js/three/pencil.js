// Inkling's pencil: while someone draws, a pencil in their colour follows the
// line across everyone else's paper. When they pause it is lifted off the page.
//
//   sync({ x, y, color })  x, y: 0…1 on the paper      sync(null)  put it away
import { T, Stage, tint, ease } from './stage.js';
import { bare, toon } from './craft.js';

const LONG = 170;

export class View extends Stage {
  constructor(host, opts) {
    super(host, { lean: 0.55, above: true, ...opts });
    this.floor = new T.Mesh(new T.PlaneGeometry(1, 1), new T.ShadowMaterial({ opacity: 0.4 }));
    this.floor.receiveShadow = true;
    this.canvas.style.visibility = 'hidden'; // nothing at all lies over the paper until there's a pencil
    this.scene.add(this.floor);

    const wood = toon('#ffd9a0');
    this.paint = toon(tint('--felt1'));
    this.lead = toon('#2a2422');
    const part = (geo, mat, y) => { const m = new T.Mesh(bare(geo), mat); m.position.y = y; m.castShadow = true; return m; };
    const pencil = new T.Group();
    pencil.add(
      part(new T.ConeGeometry(2, 6, 12).rotateX(Math.PI), this.lead, 3),
      part(new T.CylinderGeometry(6, 2, 15, 6), wood, 13.4),
      part(new T.CylinderGeometry(6, 6, LONG - 46, 6), this.paint, 21 + (LONG - 46) / 2),
      part(new T.CylinderGeometry(6.3, 6.3, 12, 20), toon(tint('--gold')), LONG - 19),
      part(new T.CylinderGeometry(5.8, 5.8, 11, 20), toon('#ff8fa0'), LONG - 8),
    );
    // lean it back the way a right hand holds it
    pencil.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), new T.Vector3(0.5, 0.18, 0.85).normalize());
    this.pencil = pencil;
    pencil.visible = false;
    this.scene.add(pencil);
    this.goal = new T.Vector3();
  }

  resize() {
    super.resize();
    this.floor?.scale.set(this.w, this.h, 1);
  }

  sync(d) {
    clearTimeout(this.rest);
    if (!d) { this.lift(); return; }
    const b = this.measure(this.host.querySelector('.ik-board'));
    this.goal.set(b.x + (d.x - 0.5) * b.w, b.y - (d.y - 0.5) * b.h, 0);
    this.paint.color.set(d.color);
    this.lead.color.set(d.color);
    if (!this.pencil.visible) { this.pencil.visible = true; this.canvas.style.visibility = ''; this.pencil.position.copy(this.goal).add(new T.Vector3(40, 20, 90)); }
    this.moves.delete(this.away);
    this.alive = true;
    this.rest = setTimeout(() => this.lift(), 1100);
    this.draw();
  }

  tick() {
    if (!this.alive) return;
    this.pencil.position.lerp(this.goal, this.calm ? 1 : 0.42);
  }

  lift() {
    if (!this.pencil.visible || !this.alive) return;
    this.alive = false;
    const a = this.pencil.position.clone();
    this.away = this.move(420, (t) => {
      const e = ease(t);
      this.pencil.position.set(a.x + 60 * e, a.y + 26 * e, a.z + 150 * e);
      if (t >= 1) { this.pencil.visible = false; this.canvas.style.visibility = 'hidden'; }
    });
  }

  dispose() {
    clearTimeout(this.rest);
    super.dispose();
  }
}
