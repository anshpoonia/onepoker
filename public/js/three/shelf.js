// The front page: a turntable with a small scene on it for every game. Turn it by hand (drag,
// flick, wheel or press a scene) or by choosing a game; whatever comes to the front is chosen.
import { T, Stage, paint, tint } from './stage.js';
import { Heap, place } from './heap.js';
import { craft, toon } from './craft.js';
import { MOODS } from './sky.js';
import { Kit, faceUp } from './kit.js';
import { cardFace, cardGeometry, makeCar } from './karts_kit.js';
import { WORKS, boat, canal, cottage, plinth } from './soot.js';
import { PLACES, WARDENS, lost, scout } from './cairn.js';
import { machine } from './colossus.js';
import { seeded } from '../soot/map.js';

const PI = Math.PI;
const R = 118; // how big a scene is
let ORDER = ['karts', 'soot', 'cairn', 'colossus', 'marshal', 'sovereign', 'poker', 'tycoon', 'blackjack', 'bridge', 'mafia', 'getaway', 'inkling', 'kabom', 'sam', 'dice', 'bluff'];
const RING = 660;
const FELT = { poker: 'cloth:#5e2833', blackjack: 'cloth:#2a5a47', bridge: 'cloth:#34536a', dice: 'cloth:#5a3a2b', bluff: 'cloth:#4a3c60', kabom: 'cloth:#1f6b74', sam: 'cloth:#8f3327' };

const disc = (h, r, z0, z1, c, n = 72, r2 = r) => h.rod([0, 0, z0], [0, 0, z1], r, r2, c, n);
const ringOf = (h, r, thick, z, c, n = 96, x = 0, y = 0) => h.add(new T.TorusGeometry(r, thick, 8, n), c, place(x, y, z, [0, 0, 0]));
const flatRing = (h, a, b, z, c, n = 72) => h.add(new T.RingGeometry(a, b, n), c, place(0, 0, z, [0, 0, 0]));
const pine = (h, x, y, k = 1) => { h.rod([x, y, 0], [x, y, 6 * k], 1.2 * k, 1 * k, 'bark:#6a4c36', 6); for (let i = 0; i < 4; i++) h.rod([x, y, (4 + i * 6) * k], [x, y, (15 + i * 5.6) * k], (8 - i * 1.7) * k, 0.4, ['leaf:#3f6243', 'leaf:#4a6d48', 'leaf:#557a4e', 'leaf:#618657'][i], 9); };
const tree = (h, x, y, k = 1, c = 'leaf:#6c8b4b') => { h.rod([x, y, 0], [x, y, 10 * k], 1.5 * k, 1 * k, 'bark:#6d5039', 6); for (const [a, b, z, r] of [[0, 0, 15, 7], [5, 1, 13, 5], [-4, -2, 13, 5.4], [1, 4, 12, 5]]) h.ball(x + a * k, y + b * k, z * k, r * k, c, [1, 1, 0.88], [a, b, z], 1); };
const put = (h, make, x, y, k = 1, turn = 0, z = 0) => { const g = new Heap(); make(g); h.put(g, new T.Matrix4().compose(new T.Vector3(x, y, z), new T.Quaternion().setFromEuler(new T.Euler(0, 0, turn)), new T.Vector3(k, k, k))); };

// ===================================================================== the scenes. `h` takes built things; `add` takes meshes of their own
const SCENES = {
  karts(h, { add, kit }) {
    disc(h, R, -1, 0.6, 'grass:#7f9a55');
    flatRing(h, 56, 98, 1, 'earth:#55504f');
    for (let i = 0; i < 44; i++) for (const [r, k] of [[99.5, 1], [54.5, 0.56]]) { if (r < 60 && i % 2) continue; const a = (i / 44) * PI * 2; h.box(Math.cos(a) * r, Math.sin(a) * r, 1.4, 3.6, 14 * k, 1.8, (r < 60 ? i / 2 : i) % 2 ? 'lacquer:#f3ead6' : 'lacquer:#b5353f', [0, 0, a]); }
    for (let i = 0; i < 26; i++) { const a = (i / 26) * PI * 2; h.box(Math.cos(a) * 77, Math.sin(a) * 77, 1.3, 1.4, 9, 0.4, 'plain:#e9dfc9', [0, 0, a]); }
    for (let i = 0; i < 8; i++) for (let j = 0; j < 3; j++) h.box(-19 + i * 5.4 - 60 * 0, -61 - j * 5.4 - 11 * 0, 1.35, 5.4, 5.4, 0.4, (i + j) % 2 ? 'plain:#241f1f' : 'plain:#f3ead6');
    h.both((t) => h.rod([t * 26, -54, 0], [t * 26, -54, 46], 1.7, 1.5, 'gold:#c9a055', 10)); h.box(0, -54, 44, 54, 2.4, 13, 'lacquer:#b5353f').box(0, -55.6, 44, 48, 0.6, 7, 'glow:#ffdf9e');
    for (const [x, y, k] of [[-18, 18, 1.2], [14, 24, 1], [2, -8, 0.9], [-28, -6, 0.8], [30, 0, 1.1]]) tree(h, x, y, k * 0.95);
    for (const [car, color, a, r, turn] of [['roadster', '#b5353f', -1.12, 84, 0.1], ['hotrod', '#d9a441', -0.52, 70, -0.05], ['saloon', '#3f7d86', -2.1, 72, 0]]) {
      const c = makeCar(car, color, false);
      const g = new T.Group();
      g.add(c);
      c.rotation.x = PI / 2;
      g.scale.setScalar(12.5);
      g.position.set(Math.cos(a) * r, Math.sin(a) * r, 1.2);
      g.rotation.z = a + PI + turn;
      add(g);
    }
    for (let i = 0; i < 5; i++) { const c = kit.chip(1); c.scale.set(15, 15, 5); c.position.set(2 + Math.sin(i) * 0.8, 8, 3 + i * 5); add(c); }
  },
  soot(h) {
    disc(h, R, -1, 0.5, 'grass:#7d9152');
    canal(h, [[-112, 58], [-70, 54], [-30, 60], [10, 66], [50, 58], [86, 44], [112, 30]], 'lacquer:#d8c39a');
    const paint_ = (g, k, c, n) => { plinth(g, `lacquer:${c}`); WORKS[k](g, `slate:${c}`, n, true); };
    put(h, (g) => paint_(g, 'm', '#bb4a40', 3), -44, 26, 1.28, 0.05);
    put(h, (g) => paint_(g, 'g', '#dba643', 2), 38, 34, 1.24, -0.06);
    put(h, (g) => paint_(g, 'i', '#3f8799', 2), 4, -18, 1.12, 0);
    put(h, (g) => boat(g, 'lacquer:#bb4a40'), -40, -58, 1, -0.1, 0.5);
    for (const [x, y] of [[-88, -22], [80, -8], [96, 22], [-98, 24]]) put(h, cottageAt(x), x, y, 1.4, x * 0.01);
    for (const [x, y, k] of [[-74, -76, 1], [-20, -92, 0.9], [44, -84, 1.1], [82, -56, 0.8], [-104, -4, 0.8], [70, 74, 1], [-6, 88, 1.2], [-80, 72, 1]]) tree(h, x, y, k);
    return { smoke: [[-44 + 18.5 * 1.28, 26 + 5 * 1.28, 88], [38 - 8 * 1.24, 35, 76], [4 + 20 * 1.12, -8, 54]] };
  },
  cairn(h, { rnd }) {
    disc(h, R, -1, 0.5, 'rock:#8f8b80');
    for (const [r, z] of [[104, 9], [80, 18], [56, 27]]) h.rod([0, 26, 0], [0, 26, z], r * 0.94, r * 0.9, 'stone:#a69d8a', 40);
    put(h, (g) => PLACES.throne(g), 0, 32, 1.05, 0, 27);
    put(h, (g) => lost(g, rnd, 2), -56, 22, 0.74, 0.35, 18);
    put(h, (g) => PLACES.stars(g), 62, 26, 0.62, -0.35, 18);
    for (let i = 0; i < 8; i++) h.box(0, -48 + i * 5.4, 1.5 + i * 1.6, 30, 7, 3 + i * 3.2, 'stone:#bbb199');
    put(h, (g) => WARDENS.owl(g), -66, -34, 0.8, 0.3, 0); put(h, (g) => scout(g, '#b8483f'), 24, -70, 1.3, 0.2, 0.5); put(h, (g) => scout(g, '#d9a441'), 42, -58, 1.3, -0.2, 0.5);
    for (const [x, y, k] of [[-96, 6, 1.1], [92, -14, 1.2], [72, -52, 0.9], [-94, -36, 0.8], [-30, -86, 1], [88, 44, 1.3], [-70, 74, 1.4], [40, 84, 1.2]]) pine(h, x, y, k);
  },
  colossus(h, { rnd }) {
    disc(h, R, -1, 0.5, 'earth:#a98f58');
    for (let i = 0; i < 230; i++) { const [a, r] = [rnd() * PI * 2, 20 + Math.sqrt(rnd()) * 92]; const [x, y] = [Math.cos(a) * r, Math.sin(a) * r]; if (Math.hypot(x, y - 6) < 46 || y < -72) continue; h.rod([x, y, 0], [x + 0.6, y, 7 + rnd() * 3], 0.6, 1.5, 'plain:#f0cd72', 5); }
    put(h, (g) => machine(g, 'thorn', '#7da24e'), 0, 14, 2.35, 0.22);
    put(h, cottageAt(3), 76, -34, 1.7, -0.3); put(h, cottageAt(5), 90, 4, 1.4, 0.2);
    for (const [x, y] of [[-62, -56], [-44, -68], [-74, -40]]) h.rod([x, y, 0], [x, y, 2], 6, 5.6, 'lacquer:#c25548', 14).rod([x, y, 2], [x, y, 12], 4.6, 2, 'lacquer:#c25548', 14).ball(x, y, 15, 3.7, 'lacquer:#c25548', undefined, undefined, 2);
    for (const [x, y, k] of [[-92, 26, 1.3], [-70, 62, 1.1], [62, 72, 1.2], [98, 40, 1]]) tree(h, x, y, k);
  },
  marshal(h) {
    disc(h, R, -1, 0.5, 'water:#3a6a78');
    const land = (pts, c, x, y, k, z = 5) => { const s = new T.Shape(pts.map(([a, b]) => new T.Vector2(a, b))); const g = new T.ExtrudeGeometry(new T.Shape(new T.SplineCurve([...s.getPoints(), s.getPoints()[0]]).getPoints(60)), { depth: z, bevelEnabled: true, bevelSize: 1, bevelThickness: 1, bevelSegments: 2 }); h.add(g, c, place(x, y, 0, [0, 0, 0], [k, k, 1])); };
    land([[-60, 20], [-40, 52], [2, 58], [24, 34], [6, 2], [-24, -14], [-52, -8]], 'earth:#b89a5e', -22, 14, 1);
    land([[0, 0], [30, 14], [52, 40], [40, 74], [10, 70], [-8, 36]], 'earth:#8f9d6a', 34, -4, 1);
    land([[-40, 0], [-8, 18], [34, 8], [46, -20], [12, -38], [-30, -30]], 'earth:#a3705a', -8, -50, 1);
    const man = (x, y, c, k = 1, z = 6) => { h.rod([x, y, z], [x, y, z + 1.5 * k], 5 * k, 4.6 * k, c, 16).rod([x, y, z + 1.5 * k], [x, y, z + 12 * k], 3.3 * k, 2 * k, c, 12).ball(x, y, z + 14.5 * k, 2.9 * k, 'plain:#e6c3a2', undefined, undefined, 2).rod([x, y, z + 15.5 * k], [x, y, z + 21 * k], 3 * k, 3.3 * k, 'plain:#2b2528', 12).rod([x + 3.6 * k, y - 1, z + 2], [x + 4.2 * k, y - 1, z + 24 * k], 0.5, 0.35, 'metal:#8d8a88', 5); };
    for (let i = 0; i < 7; i++) man(-62 + (i % 4) * 13, 44 - Math.floor(i / 4) * 14, 'lacquer:#a5383f', 1.15);
    for (let i = 0; i < 6; i++) man(46 + (i % 3) * 13, 44 - Math.floor(i / 3) * 14, 'lacquer:#3f6f8f', 1.15);
    for (let i = 0; i < 4; i++) man(-34 + i * 13, -48, 'lacquer:#c9973f', 1.05);
    const gun = (x, y, a, c) => put(h, (g) => { g.rod([0, 0, 9], [20, 0, 14], 3, 2, 'metal:#5d5a5c', 12).rod([-3, 0, 8.3], [0, 0, 9], 2, 3, 'metal:#5d5a5c', 12); g.both((t) => { g.add(new T.TorusGeometry(6.5, 1, 6, 20).rotateX(PI / 2), 'plank:#7a5337', place(2, t * 5, 7, [0, 0, 0])); for (let i = 0; i < 4; i++) { const q = (i * PI) / 4; g.rod([2 - Math.cos(q) * 6.3, t * 5, 7 - Math.sin(q) * 6.3], [2 + Math.cos(q) * 6.3, t * 5, 7 + Math.sin(q) * 6.3], 0.5, 0.5, 'plank:#7a5337', 4); } }); g.box(-8, 0, 4.5, 18, 3, 2.4, c, [0, 0.34, 0]); }, x, y, 1.1, a, 6);
    gun(-4, 34, 0, 'lacquer:#a5383f'); gun(40, 22, PI, 'lacquer:#3f6f8f');
    h.rod([-74, 22, 5], [-74, 22, 52], 0.9, 0.7, 'gold:#c9a055', 8).box(-60, 22, 44, 27, 0.9, 14, 'flag:#a5383f').box(-60, 21.3, 44, 27, 0.4, 3, 'flag:#f3ead6').ball(-74, 22, 53, 1.8, 'gold:#c9a055');
  },
  sovereign(h, { add }) {
    disc(h, R, -1, 0.5, 'lacquer:#14131f');
    const rnd = seeded('stars');
    for (let i = 0; i < 90; i++) { const [a, r] = [rnd() * 6.3, Math.sqrt(rnd()) * 114]; h.box(Math.cos(a) * r, Math.sin(a) * r, 0.7, 0.9, 0.9, 0.3, 'glow:#cfdcff'); }
    for (const r of [44, 74, 104]) ringOf(h, r, 0.5, 24, 'gold:#c9a055');
    h.ball(0, 0, 34, 17, 'fire:#b8662a', undefined, undefined, 4); h.rod([0, 0, 0], [0, 0, 16], 2.6, 1.4, 'gold:#c9a055', 12);
    const world = (a, r, s, c, ring) => { const [x, y] = [Math.cos(a) * r, Math.sin(a) * r]; h.rod([x, y, 0], [x, y, 24], 0.9, 0.7, 'gold:#c9a055', 8).ball(x, y, 24, s, c, undefined, [a, a, 0], 4); if (ring) h.add(new T.RingGeometry(s * 1.35, s * 2.1, 48), ring, place(x, y, 24, [0.35, 0.2, 0])).add(new T.RingGeometry(s * 1.35, s * 2.1, 48), ring, place(x, y, 23.9, [0.35 + PI, 0.2, 0])); };
    world(-1.1, 44, 6.5, 'rock:#c47a4e'); world(-2.5, 74, 11, 'water:#3f7fa8'); world(-0.35, 74, 9, 'snow:#cfe0e8'); world(-1.5, 104, 15, 'sand:#d9b06a', 'plain:#e6cf9c'); world(0.5, 104, 10, 'leaf:#6f9a68'); world(2.6, 104, 13, 'rock:#8a6ab0', 'plain:#b9a3d6'); world(1.7, 74, 8, 'rock:#b5564e');
    for (const [x, y, z, a] of [[34, -62, 40, 0.5], [48, -54, 46, 0.5], [30, -46, 48, 0.5], [-60, -20, 50, 2.3], [-50, -8, 56, 2.3]]) h.put(new Heap().rod([-5, 0, 0], [7, 0, 0], 2.2, 0.2, 'metal:#cfd6de', 6).box(-3, 0, 0, 4, 11, 0.6, 'metal:#8f9bb0').ball(-5.5, 0, 0, 1.3, 'fire:#7fc0ff'), place(x, y, z, [0, 0, a]));
  },
  poker(h, { add, kit, card }) {
    disc(h, R, -1, 0.5, FELT.poker); ringOf(h, 108, 0.7, 0.6, 'gold:#c9a055');
    [['T', 'S'], ['J', 'S'], ['Q', 'S'], ['K', 'S'], ['A', 'S']].forEach(([r, s], i) => card(r, s, -40 + i * 20, -38 + Math.abs(i - 2) * -2.5, 1 + i * 0.6, -(i - 2) * -0.12, 46));
    const pile = (x, y, kinds) => kinds.forEach((k, i) => { const c = kit.chip(k); c.scale.set(17, 17, 5.6); c.position.set(x + Math.sin(i * 2.3) * 1, y + Math.cos(i * 1.7) * 1, 3.2 + i * 5.5); c.rotation.z = i * 0.9; add(c); });
    pile(-52, 34, [1, 1, 1, 1, 1, 1, 1, 1]); pile(-16, 46, [2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2]); pile(20, 40, [3, 3, 3, 3, 3, 3]); pile(-34, 66, [0, 0, 0, 0, 0]); pile(3, 76, [1, 1, 1, 1, 1, 1, 1, 1, 1]); pile(50, 24, [0, 0, 0]); pile(74, -16, [4]); pile(-84, -12, [3, 3]);
    const d = kit.disc('D', '#f8f3e9', '#2a2422'); d.scale.set(14, 14, 5); d.position.set(66, 58, 3); add(d);
    h.rod([72, 24, 0], [72, 24, 1.5], 10, 10.5, 'glass:#cfd8da', 24).rod([72, 24, 1.5], [72, 24, 17], 10, 11.5, 'glass:#e6d2b0', 24).rod([72, 24, 1.5], [72, 24, 10], 9.2, 10, 'glow:#c9792e', 24);
  },
  tycoon(h, { add, kit, rnd }) {
    disc(h, R, -1, 0.5, 'earth:#565053');
    const tower = (x, y, w, d, t, c, cap) => { h.box(x, y, t / 2, w, d, t, c); for (let z = 5; z < t - 3; z += 5.4) for (let i = 0; i < Math.floor(w / 4.6); i++) h.box(x - w / 2 + 3 + i * 4.6, y - d / 2 - 0.2, z, 2.6, 0.5, 3.2, rnd() < 0.74 ? 'glow:#ffd48a' : 'glass:#4a5566'); for (let z = 5; z < t - 3; z += 5.4) for (let i = 0; i < Math.floor(d / 4.6); i++) h.both((s) => h.box(x + s * (w / 2 + 0.2), y - d / 2 + 3 + i * 4.6, z, 0.5, 2.6, 3.2, rnd() < 0.6 ? 'glow:#ffd48a' : 'glass:#4a5566')); if (cap === 'dome') { h.rod([x, y, t], [x, y, t + 4], w * 0.34, w * 0.34, c, 20).ball(x, y, t + 6, w * 0.36, 'gold:#d9b25a', [1, 1, 1.1], undefined, 3).rod([x, y, t + 10], [x, y, t + 20], 0.7, 0.3, 'gold:#d9b25a', 6); } else if (cap) h.box(x, y, t + 3, w * 0.6, d * 0.6, 6, c).rod([x, y, t + 6], [x, y, t + 20], 0.7, 0.3, 'metal:#b8b4b0', 6); };
    for (const [x, y, w, d, c] of [[0, 0, 220, 18, 'paving:#8d867e'], [0, 0, 18, 220, 'paving:#8d867e']]) h.box(x, y, 0.8, w * 0.98, d, 0.6, c);
    tower(-52, 52, 34, 28, 84, 'plaster:#c9a58a', 1); tower(-16 - 14, 34 - 16, 0.1, 0.1, 0.1, 'plain:#000'); tower(-34, 26, 26, 20, 48, 'plaster:#d9c3a0'); tower(44, 54, 30, 30, 104, 'plaster:#8f9bab', 1); tower(80, 32, 24, 26, 58, 'plaster:#c98a6a'); tower(34, 26, 22, 18, 36, 'plaster:#e0cda8', 'dome'); tower(-86, 28, 20, 24, 38, 'plaster:#a9b08c'); tower(-58, -44, 30, 24, 30, 'plaster:#e6d3b3', 'dome'); tower(-88, -26, 16, 16, 22, 'plaster:#c4765a');
    for (const [x, y, k] of [[22, -30, 0.9], [40, -86, 0.9], [88, -34, 1], [-26, -80, 1], [-94, 0, 0.7], [30, 92, 1], [-20, 92, 1]]) tree(h, x, y, k, 'leaf:#5f8a4c');
    for (const [x, y, a] of [[-6, -62, 1.57], [6, -28, -1.57], [58, -5, 0]]) h.put(new Heap().box(0, 0, 4, 11, 6, 4.5, 'lacquer:#2f7a4a').box(0, 0, 8.5, 9.5, 5.8, 5, 'lacquer:#e8b83a').box(5.2, 0, 8, 0.4, 5, 3, 'glass:#bcd0d8').ball(5.8, 0, 4, 0.9, 'glow:#fff0c0'), place(x, y, 0, [0, 0, a]));
    for (const [x, y, f, t] of [[52, -56, 5, 0.3], [78, -66, 6, -0.5]]) { const d = kit.die('face'); d.scale.setScalar(23); d.position.set(x, y, 12); d.quaternion.copy(faceUp(f, t)); add(d); }
  },
  blackjack(h, { add, kit, card }) {
    disc(h, R, -1, 0.5, FELT.blackjack); ringOf(h, 108, 0.7, 0.6, 'gold:#c9a055'); h.add(new T.TorusGeometry(150, 0.8, 6, 60, 1.1), 'gold:#c9a055', place(0, 118, 0.7, [0, 0, -2.12]));
    card('A', 'S', -20, -44, 1, 0.12, 58); card('J', 'H', 18, -40, 1.7, -0.1, 58);
    h.put(new Heap().box(0, 0, 13, 34, 56, 26, 'lacquer:#241a1c').box(0, -29, 11, 28, 3, 17, 'plain:#efe6d3').box(0, 0, 27, 36, 58, 2, 'gold:#c9a055').box(0, -30.5, 21, 34, 2, 8, 'gold:#c9a055'), place(62, 44, 0, [0, 0, 0.45]));
    const pile = (x, y, kinds) => kinds.forEach((k, i) => { const c = kit.chip(k); c.scale.set(15, 15, 5); c.position.set(x + Math.sin(i * 2.3), y + Math.cos(i * 1.7), 3 + i * 4.9); c.rotation.z = i; add(c); });
    pile(-66, 26, [3, 3, 3, 3, 3, 3]); pile(-36, 44, [2, 2, 2, 2, 2, 2, 2, 2, 2]); pile(-4, 50, [1, 1, 1, 1]); pile(-56, 58, [0, 0, 0, 0, 0, 0, 0]); pile(-82, -26, [1, 2, 3]);
  },
  bridge(h, { card }) {
    disc(h, R, -1, 0.5, FELT.bridge); ringOf(h, 108, 0.7, 0.6, 'gold:#c9a055');
    for (let i = 0; i < 8; i++) { const a = (i * PI) / 4; const l = i % 2 ? 15 : 27; h.tri([Math.cos(a) * l, Math.sin(a) * l, 0.9], [Math.cos(a + 0.39) * 6, Math.sin(a + 0.39) * 6, 0.9], [0, 0, 1.6], 'gold:#e0ba6c'); h.tri([Math.cos(a) * l, Math.sin(a) * l, 0.9], [0, 0, 1.6], [Math.cos(a - 0.39) * 6, Math.sin(a - 0.39) * 6, 0.9], 'gold:#a97f3a'); }
    const suits = ['S', 'H', 'D', 'C'];
    const ranks = [['A', 'K', 'Q', 'J', 'T'], ['A', 'Q', 'J', '9', '7'], ['K', 'Q', 'T', '8', '4'], ['A', 'K', 'J', '6', '5']];
    for (let s = 0; s < 4; s++) for (let i = 0; i < 5; i++) { const turn = (s * PI) / 2; const [u, v] = [(i - 2) * 13.5, -73 - Math.abs(i - 2) * -1.5]; card(ranks[s][i], suits[s], u * Math.cos(turn) - v * Math.sin(turn), u * Math.sin(turn) + v * Math.cos(turn), 1 + i * 0.7, turn - (i - 2) * 0.09, 36, s === 0 || s === 2 ? false : false); }
  },
  mafia(h, { rnd }) {
    disc(h, R, -1, 0.5, 'grass:#3f4b45');
    flatRing(h, 0.1, 34, 0.8, 'paving:#6f6b70'); for (let i = 0; i < 4; i++) { const a = i * 1.571 + 0.785; h.box(Math.cos(a) * 72, Math.sin(a) * 72, 0.7, 84, 13, 0.5, 'paving:#6f6b70', [0, 0, a]); }
    h.rod([0, 0, 0], [0, 0, 7], 8.5, 8.5, 'stone:#8d8a8e', 18).rod([0, 0, 7], [0, 0, 7.3], 6.5, 6.5, 'water:#1d2a3a', 18); h.both((t) => h.rod([t * 8, 0, 6], [t * 8, 0, 20], 0.9, 0.9, 'plank:#5d4636', 6)); h.tri([-11, -7, 19], [11, -7, 19], [0, 0, 27], 'slate:#4a4450'); h.tri([11, 7, 19], [-11, 7, 19], [0, 0, 27], 'slate:#4a4450');
    const night = ['plaster:#8d8797', 'plaster:#7f7a8c', 'plaster:#948a90'];
    for (let i = 0; i < 11; i++) { const a = -0.1 + (i / 11) * PI * 2; if (Math.abs(((a + PI / 4) % (PI / 2)) - 0) < 0.12) continue; const r = 68 + (i % 2) * 22; put(h, (g) => g.put(cottage(2.25 + rnd() * 0.5, night[i % 3], ['slate:#4b4658', 'slate:#57485a', 'slate:#434a5c'][i % 3]), new T.Matrix4()), Math.cos(a) * r, Math.sin(a) * r, 1, Math.sin(a) > 0 ? -Math.cos(a) * 0.4 : Math.cos(a) * 0.5); }
    put(h, (g) => { g.box(0, 0, 24, 17, 17, 48, 'stone:#8a8794').box(0, -8.8, 34, 5, 0.6, 10, 'glow:#ffcf86'); g.rod([0, 0, 48], [0, 0, 82], 12, 0.3, 'slate:#4b4658', 4); g.box(24, 0, 12, 32, 19, 24, 'stone:#8a8794'); for (const x of [16, 26, 36]) g.box(x, -9.8, 12, 4, 0.6, 11, 'glow:#ffcf86'); g.tri([8, -10.5, 24], [40, -10.5, 24], [40, 0, 37], 'slate:#4b4658'); g.tri([8, -10.5, 24], [40, 0, 37], [8, 0, 37], 'slate:#4b4658'); }, -22, 66, 1, 0);
    for (const [x, y] of [[-26, -30], [28, -26], [-30, 24], [32, 28]]) h.rod([x, y, 0], [x, y, 24], 0.9, 0.7, 'metal:#3a3638', 6).ball(x, y, 26, 2.8, 'fire:#ffc070', undefined, undefined, 2);
    for (const [x, y, k] of [[-104, 8, 1], [100, -20, 1.1], [-60, -86, 1], [52, -92, 0.9], [86, 58, 1.2]]) pine(h, x, y, k);
  },
  getaway(h) {
    disc(h, R, -1, 0.5, 'paving:#6b6870');
    h.box(0, 58, 46, 150, 14, 92, 'metal:#77747c').box(0, 50, 46, 100, 6, 92, 'metal:#5f5c64');
    h.rod([0, 51, 46], [0, 46, 46], 38, 38, 'coal:#17151a', 48); for (const r of [40, 36]) h.add(new T.TorusGeometry(r, 2.6, 10, 56).rotateX(PI / 2), 'metal:#b4b0b8', place(0, 46, 46, [0, 0, 0]));
    h.put(new Heap().rod([0, 0, 0], [0, -11, 0], 36, 34, 'metal:#a9a5ae', 56).rod([0, -11, 0], [0, -13, 0], 27, 26, 'metal:#8d8992', 56).add(new T.TorusGeometry(14, 1.8, 10, 36).rotateX(PI / 2), 'gold:#d9b25a', place(0, -17, 0, [0, 0, 0])).rod([0, -12, 0], [0, -20, 0], 4, 3.4, 'gold:#d9b25a', 16).rod([-14, -17, 0], [14, -17, 0], 1.2, 1.2, 'gold:#d9b25a', 8).rod([0, -17, -14], [0, -17, 14], 1.2, 1.2, 'gold:#d9b25a', 8), place(-52, 34, 46, [0, 0, -0.95]));
    for (let i = 0; i < 14; i++) { const a = (i / 14) * PI * 2; h.rod([Math.cos(a) * 45, 47, 46 + Math.sin(a) * 45 * 0.98], [Math.cos(a) * 45, 45, 46 + Math.sin(a) * 45 * 0.98], 1.8, 1.8, 'metal:#cfccd2', 8); }
    for (const [i, j, k] of [[0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0], [0, 1, 0], [1, 1, 0], [2, 1, 0], [3, 1, 0], [0.5, 0.5, 1], [1.5, 0.5, 1], [2.5, 0.5, 1], [1, 0.5, 2], [2, 0.5, 2]]) h.put(new Heap().add(new T.CylinderGeometry(5.4, 7, 5.6, 4).rotateX(PI / 2).rotateZ(PI / 4).scale(1.9, 0.82, 1), 'gold:#e6bd55', place(0, 0, 0, [0, 0, 0])), place(4 + i * 17, 2 + j * 10, 3.4 + k * 5.8, [0, 0, 0]));
    for (const [x, y, k] of [[-40, -18, 1], [-62, -6, 0.85]]) h.ball(x, y, 11 * k, 13 * k, 'cloth:#c9b78f', [1, 0.9, 0.95], undefined, 3).rod([x, y, 20 * k], [x, y, 27 * k], 4 * k, 6 * k, 'cloth:#c9b78f', 14).rod([x, y, 20.5 * k], [x, y, 22 * k], 4.7 * k, 4.7 * k, 'bark:#7a5a3a', 14).rod([x, y - 11.6 * k, 11 * k], [x, y - 12.2 * k, 11 * k], 5 * k, 5 * k, 'gold:#d9b25a', 20);
    for (const [z, y] of [[14, -44], [30, -60], [46, -52], [22, -80]]) h.rod([-104 + Math.abs(y) * 0.4, y, z], [104 - Math.abs(y) * 0.4, y, z - 6], 0.55, 0.55, 'fire:#ff3a34', 6);
    h.both((t) => h.box(t * 86, -52, 32, 5, 40, 64, 'metal:#4d4a52'));
  },
  inkling(h, { add, rnd }) {
    disc(h, R, -1, 0.5, 'plank:#8d6442');
    const page = paint(512, 384, (x, W, H) => {
      x.fillStyle = '#f8f3e6'; x.fillRect(0, 0, W, H); x.lineCap = x.lineJoin = 'round'; x.lineWidth = 9;
      const line = (c, ...p) => { x.strokeStyle = c; x.beginPath(); p.forEach(([a, b], i) => (i ? x.lineTo(a, b) : x.moveTo(a, b))); x.stroke(); };
      x.fillStyle = '#f0b83e'; x.beginPath(); x.arc(410, 82, 36, 0, 7); x.fill();
      x.fillStyle = '#7fae6a'; x.beginPath(); x.moveTo(0, 330); x.quadraticCurveTo(150, 250, 300, 310); x.quadraticCurveTo(420, 350, W, 290); x.lineTo(W, H); x.lineTo(0, H); x.fill();
      x.fillStyle = '#c4473f'; x.fillRect(120, 200, 120, 100); x.fillStyle = '#4d6f8f'; x.beginPath(); x.moveTo(104, 204); x.lineTo(180, 138); x.lineTo(256, 204); x.fill(); x.fillStyle = '#f8f3e6'; x.fillRect(165, 244, 30, 56);
      line('#2b2523', [120, 200], [120, 300], [240, 300], [240, 200]); line('#2b2523', [104, 204], [180, 138], [256, 204], [104, 204]);
      line('#2b2523', [330, 300], [330, 240]); x.fillStyle = '#5f8f55'; x.beginPath(); x.arc(330, 210, 42, 0, 7); x.fill(); x.stroke();
    });
    const board = new T.Mesh(new T.BoxGeometry(124, 3, 93), [0, 1, 2, 3, 4, 5].map((i) => (i === 3 ? toon('#ffffff', { map: page }) : toon('#e9dfc9'))));
    board.position.set(0, 26, 62); board.rotation.x = -0.18; board.castShadow = board.receiveShadow = true; add(board);
    h.both((t) => h.rod([t * 46, 16, 0], [t * 10, 40, 124], 2.2, 1.8, 'plank:#c79b62', 8)); h.rod([0, 74, 0], [0, 40, 118], 2.2, 1.8, 'plank:#c79b62', 8).box(0, 18, 12, 132, 9, 3.6, 'plank:#c79b62');
    h.put(new Heap().rod([-46, 0, 0], [34, 0, 0], 7, 7, 'lacquer:#e0a83a', 6).rod([34, 0, 0], [48, 0, 0], 7, 1.8, 'plank:#e6cba0', 12).rod([48, 0, 0], [53, 0, 0], 1.8, 0.2, 'coal:#2b2523', 10).rod([-54, 0, 0], [-46, 0, 0], 7, 7, 'metal:#c9c5c0', 14).rod([-63, 0, 0], [-54, 0, 0], 6.4, 6.8, 'plain:#d98a86', 14), place(10, -66, 7, [0.3, 0, 0.22]));
    [['#c4473f', -74, -28], ['#3f7fa8', -52, -44], ['#e0a83a', -84, -54], ['#5f8f55', 74, -34], ['#8a5aa8', 90, -10]].forEach(([c, x, y]) => { h.rod([x, y, 0], [x, y, 15], 10, 10.5, 'glass:#dfe6e4', 20).rod([x, y, 1], [x, y, 12], 9.4, 9.8, `lacquer:${c}`, 20).rod([x, y, 0.5], [x, y, 0.9], 15 + rnd() * 5, 15, `lacquer:${c}`, 18); });
    h.rod([-74, -28, 10], [-62, -6, 40], 1.2, 1, 'plank:#7a5337', 8).ball(-74.6, -29, 9, 2.6, 'lacquer:#c4473f');
  },
  kabom(h, { add, kit }) {
    disc(h, R, -1, 0.5, FELT.kabom); ringOf(h, 108, 0.7, 0.6, 'gold:#c9a055');
    // a comic burst on the cloth, four cards round it (one just turned over) and the bomb in the middle
    const star = (r0, r1, z, c) => { for (let i = 0; i < 14; i++) { const [a, b, d] = [i, i + 0.5, i + 1].map((k) => (k / 14) * PI * 2); h.tri([Math.cos(a) * r0, Math.sin(a) * r0, z], [Math.cos(b) * r1 * (i % 2 ? 1 : 0.84), Math.sin(b) * r1 * (i % 2 ? 1 : 0.84), z], [Math.cos(d) * r0, Math.sin(d) * r0, z], c); h.tri([0, 0, z], [Math.cos(a) * r0, Math.sin(a) * r0, z], [Math.cos(d) * r0, Math.sin(d) * r0, z], c); } };
    star(66, 103, 0.9, 'plain:#e8402f'); star(46, 76, 1.2, 'plain:#ffc22e');
    const face = paint(200, 280, (x, W, H) => { x.fillStyle = '#ffc84a'; x.fillRect(0, 0, W, H); x.strokeStyle = '#1b1210'; x.lineWidth = 12; x.strokeRect(6, 6, W - 12, H - 12); x.fillStyle = '#1b1210'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillRect(34, H / 2 - 9, 46, 20); x.font = '900 190px "Avenir Next Condensed", "Arial Narrow", Impact, sans-serif'; x.fillText('1', W / 2 + 28, H / 2 + 8); });
    for (const [x, y, t] of [[-46, 40, 0.12], [46, 42, -0.1], [-48, -42, -0.08]]) { const c = kit.cardBack(50, 70); c.position.set(x, y, 2); c.rotation.z = t; add(c); }
    const up = new T.Mesh(new T.BoxGeometry(50, 70, 1.4), [0, 1, 2, 3, 4, 5].map((i) => (i === 4 ? toon('#ffffff', { map: face }) : toon('#fff6e0'))));
    up.position.set(48, -42, 2.2); up.rotation.z = 0.14; up.castShadow = up.receiveShadow = true; add(up);
    h.ball(0, 2, 27, 25, 'coal:#2b2633', undefined, undefined, 3).rod([8, 0, 48], [12, 0, 57], 8, 8, 'metal:#8d8992', 18);
    h.rod([12, 0, 57], [18, -2, 68], 1.7, 1.7, 'cloth:#e6cba0', 8).rod([18, -2, 68], [28, -4, 73], 1.7, 1.7, 'cloth:#e6cba0', 8).ball(31, -4, 75, 5.5, 'fire:#ffb03a', undefined, undefined, 1).ball(31, -4, 75, 3, 'glow:#fff3c0', undefined, undefined, 1);
    return { smoke: [[31, -4, 80]] };
  },
  sam(h, { add, card }) {
    disc(h, R, -1, 0.5, FELT.sam); ringOf(h, 108, 0.7, 0.6, 'gold:#c9a055');
    // a ten-card run spread in front of a palm-leaf hat, with two lanterns and tea
    ['3', '4', '5', '6', '7', '8', '9', 'T', 'J', 'Q'].forEach((r, i) => { const a = (i - 4.5) * 0.105; card(r, ['S', 'H', 'C', 'D'][i % 4], Math.sin(a) * 158, -188 + Math.cos(a) * 158 - 14, 1 + i * 0.7, -a, 40); });
    h.rod([0, 38, 1], [0, 38, 44], 54, 0.6, 'plank:#ecd09a', 40); for (const k of [0.16, 0.34, 0.52, 0.7]) h.add(new T.TorusGeometry(54 * (1 - k) + 0.4, 0.9, 6, 48), 'plank:#c79b62', place(0, 38, 1 + 43 * k, [0, 0, 0]));
    h.add(new T.TorusGeometry(54, 1.6, 8, 56), 'plank:#b98a50', place(0, 38, 1.8, [0, 0, 0]));
    h.both((t) => {
      h.rod([t * 86, 34, 0], [t * 86, 34, 92], 1.8, 1.5, 'plank:#7a5337', 8).rod([t * 87, 34, 90], [t * 66, 34, 90], 1.4, 1.2, 'plank:#7a5337', 8).rod([t * 68, 34, 90], [t * 68, 34, 78], 0.6, 0.6, 'coal:#2b2523', 6);
      h.ball(t * 68, 34, 64, 14, 'glow:#ff5a3a', [1, 1, 0.86], undefined, 3).rod([t * 68, 34, 75], [t * 68, 34, 79], 6, 6, 'gold:#d9b25a', 16).rod([t * 68, 34, 49], [t * 68, 34, 53], 6, 6, 'gold:#d9b25a', 16).rod([t * 68, 34, 49], [t * 68, 34, 38], 1.6, 0.8, 'cloth:#e8b83a', 8);
    });
    for (const [x, y] of [[-88, -18], [88, -22]]) h.rod([x, y, 0.5], [x, y, 11], 7, 9.5, 'glass:#f4efe2', 24).rod([x, y, 9], [x, y, 9.6], 8.6, 8.6, 'plain:#9a5a24', 24);
  },
  dice(h, { add, kit }) {
    disc(h, R, -1, 0.5, FELT.dice); ringOf(h, 108, 0.7, 0.6, 'gold:#c9a055');
    const cup = new Heap(); const pts = [[0, 0], [22, 0], [24, 2], [27, 52], [28.5, 54], [28.5, 57], [25.5, 57], [23, 8], [0, 7]].map(([a, b]) => new T.Vector2(a, b));
    cup.add(new T.LatheGeometry(pts, 48).rotateX(PI / 2), 'cloth:#7a4630', place(0, 0, 0, [0, 0, 0])); for (const [z, r] of [[9, 25], [46, 27.6]]) cup.add(new T.TorusGeometry(r, 1.5, 8, 48), 'gold:#c9a055', place(0, 0, z, [0, 0, 0]));
    h.put(cup, place(-46, 42, 27, [1.72, 0, -0.72]));
    h.put(cup, place(58, 50, 57, [PI, 0, 0]));
    [[6, -8, 5, 0.2], [34, -34, 3, -0.4], [-14, -44, 6, 0.7], [-46, -34, 1, 0.1], [62, -10, 4, 0.5]].forEach(([x, y, f, t]) => { const d = kit.die('face'); d.scale.setScalar(25); d.position.set(x, y, 13); d.quaternion.copy(faceUp(f, t)); add(d); });
  },
  bluff(h, { add, kit, card, rnd }) {
    disc(h, R, -1, 0.5, FELT.bluff); ringOf(h, 108, 0.7, 0.6, 'gold:#c9a055');
    for (let i = 0; i < 26; i++) { const c = kit.cardBack(44, 62); c.position.set((rnd() - 0.5) * 60, 18 + (rnd() - 0.5) * 44, 1 + i * 1.05); c.rotation.z = rnd() * 6.3; add(c); }
    card('Q', 'D', 6, -28, 34, 0.2, 60, true); card('7', 'C', -58, -50, 1, 0.5, 44); card('7', 'H', -36, -62, 1.7, 0.25, 44); card('K', 'S', 62, -48, 1, -0.5, 44);
  },
};
const cottageAt = (i) => (g) => g.put(cottage(1.3, ['plaster:#efe2c6', 'brick:#b87a60', 'plaster:#dcc1a2'][Math.abs(Math.round(i)) % 3], ['slate:#a8644c', 'slate:#7f7a78', 'slate:#8f6a5c'][Math.abs(Math.round(i)) % 3]), new T.Matrix4());

let N = ORDER.length;
let SLOT = (PI * 2) / N;

export class View extends Stage {
  constructor(host, opts) {
    super(host, { bleed: true, breeze: true, tilt: 1.2, nib: 2.2, ...opts, mood: mood() });
    ORDER = (opts.order || ORDER).filter((id) => SCENES[id]); // the same order as the strip below it
    N = ORDER.length;
    SLOT = (PI * 2) / N;
    this.kit = new Kit();
    this.build = craft({ glow: 1.6 });
    this.stand = new T.Group();
    this.scene.add(this.stand);
    this.table = new T.Group();
    this.table.position.y = RING;
    this.stand.add(this.table);
    this.scenes = new Map();
    this.turn = 0; // how far round the table is, and how fast it's going (radians a second)
    this.speed = 0;
    this._ring();
    this._hands();
  }

  /** The turntable itself, in the colours of the palette. */
  _ring() {
    const h = new Heap();
    const dye = (name, k = 1) => `#${tint(name).multiplyScalar(k).getHexString()}`;
    h.rod([0, 0, -64], [0, 0, -21], RING + 186, RING + 196, `plain:${dye('--felt2')}`, 160);
    for (let i = 0; i < N * 2; i++) { // a sunburst, two rays to a scene
      const [a, b, c] = [i * SLOT / 2, (i + 0.5) * SLOT / 2, (i + 1) * SLOT / 2].map((q) => q - PI / 2 - SLOT / 4);
      const at = (q, r) => [Math.cos(q) * r, Math.sin(q) * r, -20];
      const tone = `plain:${dye(i % 2 ? '--felt2' : '--felt1')}`;
      for (const [p, q] of [[a, b], [b, c]]) h.tri([0, 0, -20], at(p, RING + 196), at(q, RING + 196), tone);
    }
    for (const [r, t] of [[RING + 190, 5], [RING - 170, 4]]) h.add(new T.TorusGeometry(r, t, 8, 200), `plain:${dye('--gold')}`, place(0, 0, -19, [0, 0, 0]));
    for (let i = 0; i < N * 4; i++) { const a = (i / (N * 4)) * PI * 2; if (i % 4 === 2) h.rod([Math.cos(a) * RING, Math.sin(a) * RING, -20], [Math.cos(a) * RING, Math.sin(a) * RING, -15], 11, 11, `plain:${dye('--gold')}`, 24); }
    const m = new T.Mesh(h.geometry(), this.build);
    m.receiveShadow = m.castShadow = true;
    this.table.add(m);
  }

  /** Build one scene and stand it in its place on the turntable. */
  _scene(id) {
    if (this.scenes.has(id) || this.dead) return this.scenes.get(id);
    const g = new T.Group();
    const h = new Heap();
    disc(h, R + 9, -20, -4, `plain:#${tint('--rail1').getHexString()}`, 96, R + 6); disc(h, R + 6, -4, -1, `plain:#${tint('--gold').getHexString()}`, 96, R + 5);
    const add = (o) => { o.traverse((n) => { if (n.isMesh) n.castShadow = n.receiveShadow = true; }); g.add(o); };
    const card = (rank, suit, x, y, z, turn, w, tipped) => {
      const m = new T.Mesh(this.kit.once(`cg${w}`, () => cardGeometry(w, w * 1.4, 0.7)), this.kit.once(`cf${rank}${suit}`, () => [toon('#ffffff', { map: cardFace(rank === 'T' ? '10' : rank, suit) }), toon('#f3eadb')]));
      m.position.set(x, y, z + 1.6);
      m.rotation.set(tipped ? 0.95 : 0, 0, turn);
      add(m);
    };
    const extra = SCENES[id](h, { add, kit: this.kit, card, rnd: seeded(id) }) || {};
    const m = new T.Mesh(h.geometry(), this.build);
    m.castShadow = m.receiveShadow = true;
    g.add(m);
    if (extra.smoke) this.air('smoke', extra.smoke, { each: 5, life: 5, size: 7, grow: 2.2, drift: [5, 2, 9], scatter: 5, color: '#f1ece2' }, g);
    const a = ORDER.indexOf(id) * SLOT - PI / 2;
    const seat = new T.Group();
    seat.position.set(Math.cos(a) * RING, Math.sin(a) * RING, 0);
    seat.rotation.z = a + PI / 2;
    seat.add(g);
    this.table.add(seat);
    const s = { g, seat, up: 0 };
    this.scenes.set(id, s);
    this.draw();
    return s;
  }

  // ------------------------------------------------------------------ turning it by hand
  /** Drag it, flick it, roll it with the wheel, or press the scene you want. */
  _hands() {
    const on = (e, f, o) => { this.host.addEventListener(e, f, o); (this.off ||= []).push(() => this.host.removeEventListener(e, f, o)); };
    const reach = () => 1 / (RING * this.k * 0.92); // how far round a pixel is, at the front
    on('pointerdown', (e) => {
      if (e.button) return;
      this.held = { id: e.pointerId, x: e.clientX, y: e.clientY, from: this.turn, far: 0, trail: [[e.timeStamp, e.clientX]] };
      this.goal = null; this.speed = 0;
      this.host.setPointerCapture(e.pointerId);
    });
    on('pointermove', (e) => {
      const g = this.held;
      if (!g || g.id !== e.pointerId) return;
      const dx = e.clientX - g.x;
      g.far = Math.max(g.far, Math.abs(dx));
      if (g.far < 6) return;
      this.host.classList.add('dragging');
      this.turn = g.from + dx * reach();
      g.trail.push([e.timeStamp, e.clientX]);
      while (g.trail.length > 2 && e.timeStamp - g.trail[0][0] > 90) g.trail.shift();
      this._near();
      this.draw();
    });
    const up = (e) => {
      const g = this.held;
      if (!g || g.id !== e.pointerId) return;
      this.held = null;
      this.host.classList.remove('dragging');
      if (g.far < 6) { const id = this._hit(e.clientX, e.clientY); if (e.type === 'pointerup' && id) this.go(id); else this._settle(); return; }
      const [[t0, x0], [t1, x1]] = [g.trail[0], g.trail[g.trail.length - 1]];
      this.speed = e.timeStamp - t1 > 60 ? 0 : ((x1 - x0) / Math.max(1, t1 - t0)) * 1000 * reach();
      this._settle(g.from);
    };
    on('pointerup', up); on('pointercancel', up);
    on('wheel', (e) => {
      e.preventDefault();
      const d = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
      if (!this.rolled) this.rolled = { from: this.turn };
      this.goal = null; this.speed = 0;
      this.turn -= Math.max(-60, Math.min(60, e.deltaMode ? d * 24 : d)) * reach() * 0.9;
      this._near();
      clearTimeout(this.rest); this.rest = setTimeout(() => { const { from } = this.rolled; this.rolled = null; this._settle(from); }, 120);
      this.draw();
    }, { passive: false });
  }

  /** Come to rest on a scene: the one it would have rolled to, and always the next one if it was clearly on its way there. */
  _settle(from = this.turn) {
    const start = Math.round(-from / SLOT);
    const gone = -(this.turn + Math.max(-1.1, Math.min(1.1, this.speed * 0.24)) - from) / SLOT;
    let i = Math.round(start + gone);
    if (i === start && Math.abs(gone) > 0.06) i += Math.sign(gone);
    this.goal = -i * SLOT;
    this._tell(ORDER[((i % N) + N) % N]);
    this.draw();
  }

  _near() { const i = Math.round(-this.turn / SLOT); const id = ORDER[((i % N) + N) % N]; if (id !== this.front) { this.front = id; this.opts.near?.(id); } }
  _tell(id) { this.front = this.game = id; this.opts.pick?.(id); }

  /** Which scene is under a point of the window? */
  _hit(x, y) {
    let best = null;
    const v = new T.Vector3();
    for (const [id, s] of this.scenes) {
      s.g.getWorldPosition(v);
      const c = this.seen(v.x, v.y, v.z);
      const [px, py] = [c.x + this.left, c.y + this.top];
      const size = this.k * R * (this.far / (this.far + v.y * Math.sin(this.tilt)));
      const d = Math.hypot((x - px) / size, (y - py + size * 0.2) / (size * 0.8));
      if (v.y < RING * this.k * 0.8 && d < 1.15 && (!best || d < best.d)) best = { id, d };
    }
    return best?.id;
  }

  /** Turn to a game, the short way round. */
  go(id) {
    let to = -ORDER.indexOf(id) * SLOT;
    to += Math.round((this.turn - to) / (PI * 2)) * PI * 2;
    this.goal = to;
    this._tell(id);
    this.draw();
  }

  sync(d = {}) {
    this.resize();
    this.k = Math.min(this.w / 330, this.h / 250, 2.3);
    this.stand.scale.setScalar(this.k);
    this.stand.position.set(0, -26 * this.k, -34 * this.k);
    this.reach = R * this.k * 1.5; // shadows are for the scene in front
    this._light();
    const id = ORDER.includes(d.game) ? d.game : ORDER[0];
    if (!this.game) { // the first time: the one that's wanted, then the rest, nearest first, a few at a time
      this.game = this.front = id;
      this.goal = -ORDER.indexOf(id) * SLOT;
      this.turn = this.calm ? this.goal : this.goal + 0.7;
      this._scene(id);
      const from = ORDER.indexOf(id);
      const rest = Array.from({ length: N - 1 }, (_, i) => ORDER[(from + (i % 2 ? -1 : 1) * (Math.floor(i / 2) + 1) + N) % N]);
      const next = () => { if (this.dead || !rest.length) return; if (!this.held) this._scene(rest.shift()); this.later = setTimeout(next, 45); };
      this.later = setTimeout(next, 260);
    } else if (id !== this.game) this.go(id);
    this.draw();
  }

  tick(now) {
    const dt = Math.min(0.05, (now - (this.then || now)) / 1000);
    this.then = now;
    this.alive = false;
    if (!this.held && this.goal !== null && this.goal !== undefined) { // a spring that doesn't overshoot
      const gap = this.goal - this.turn;
      if (Math.abs(gap) < 0.0004 && Math.abs(this.speed) < 0.004) { this.turn = this.goal; this.speed = 0; } else {
        for (let i = 0; i < 4; i++) { this.speed += ((this.goal - this.turn) * 46 - this.speed * 13.4) * (dt / 4); this.turn += this.speed * (dt / 4); }
        this.alive = true;
      }
    }
    this.table.rotation.z = this.turn;
    for (const [id, s] of this.scenes) { // the one in front steps up and turns to look at you
      const want = id === this.front ? 1 : 0;
      s.up += (want - s.up) * Math.min(1, dt * 7);
      if (Math.abs(want - s.up) > 0.003) this.alive = true;
      s.g.position.z = s.up * 14;
      s.g.scale.setScalar(0.84 + s.up * 0.2);
      s.g.rotation.z = s.up * Math.sin(now / 2600) * 0.32;
    }
  }

  dispose() {
    clearTimeout(this.later); clearTimeout(this.rest);
    for (const f of this.off || []) f();
    super.dispose();
    this.build.dispose();
  }
}

/** The page behind it: rays out of the middle, in the palette's colours. */
function mood() {
  const c = (n) => `#${tint(n).getHexString()}`;
  return { ...MOODS.lounge, rays: 1, paper: [c('--sky1'), c('--sky2')], print: c('--sky3'), amount: 0.62 };
}
