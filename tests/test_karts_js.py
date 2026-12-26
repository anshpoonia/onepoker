"""House of Karts, the browser's half: the tracks, the driving, and whole grands prix
between several browsers and the real room over a pretend bad network.

Runs public/js/karts/ in the JavaScript engine that ships with macOS. Skipped
on machines without it.
"""
import json
import math
import subprocess
import tempfile
import unittest
from pathlib import Path

from games.karts.rules import ARENAS, BOOST, CARS, CIRCUITS, COLOURS, HAND, MAX_KARTS, SAFE, SHOT_LIFE, TRACK_NAMES, VMAX
from tests.karts_track import JS, JSC, TrackDay


def run_js(code: str):
    """Run a module whose imports are written as './race.js' and give back what it prints as JSON."""
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "t.mjs"
        path.write_text(code.replace("'./", f"'{JS}/"))
        out = subprocess.run([str(JSC), "-m", str(path)], capture_output=True, text=True, timeout=60)
    if out.returncode or not out.stdout.strip():
        raise AssertionError(out.stdout + out.stderr)
    return json.loads(out.stdout.strip().splitlines()[-1])


@unittest.skipUnless(JSC.exists(), "needs the JavaScript engine that ships with macOS")
class Tracks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = run_js("""
import { TRACKS } from './tracks.js';
import { makeWorld, SHOULDER, SIZE } from './world.js';
import { CAR_IDS, PAINT, TOP_SPEED } from './kart.js';
import { HAND } from './race.js';
const out = { cars: CAR_IDS, paints: PAINT.length - 1, top: TOP_SPEED, hand: HAND, size: SIZE, shoulder: SHOULDER, tracks: {} };
for (const id of Object.keys(TRACKS)) {
  const w = makeWorld(id);
  const t = out.tracks[id] = { name: w.def.name, kind: w.kind, length: w.length, boxes: w.boxes.length, gates: w.gates,
    grid: Array.from({ length: 10 }, (_, i) => w.spawn(i, 10)).map((p) => [p.x, p.z, p.d]), radius: w.def.radius, hub: w.def.hub, posts: w.def.posts };
  if (w.kind !== 'race') { t.spots = w.boxes.map((b) => [b.x, b.z]); continue; }
  t.room = Math.min(...Array.from(w.k, (k, i) => 1 / Math.max(1e-6, Math.abs(k)) - w.w[i] - SHOULDER)); // the inside rail must not fold over itself
  t.steep = Math.max(...Array.from(w.rise, Math.abs));
  // no two bits of road at the same height run into each other
  let gap = Infinity;
  for (let i = 0; i < w.n; i += 2) for (let j = i + 30; j < w.n - (i < 30 ? 30 - i : 0); j += 2) {
    if (Math.abs(w.y[i] - w.y[j]) < 4) gap = Math.min(gap, Math.hypot(w.x[i] - w.x[j], w.z[i] - w.z[j]) - w.w[i] - w.w[j]);
  }
  t.gap = gap;
  t.box_d = Math.max(...w.boxes.map((b) => { const q = w.locate({}, b.x, b.z, b.s ?? w.find(b.x, b.z)); return Math.abs(q.d) - q.w; }));
}
print(JSON.stringify(out));
""")

    def test_the_server_and_the_browser_agree(self):
        t = self.t
        self.assertEqual(sorted(t["tracks"]), sorted([*CIRCUITS, *ARENAS]))
        for tid, c in t["tracks"].items():
            self.assertEqual(c["name"], TRACK_NAMES[tid])
            if tid in CIRCUITS:
                want = CIRCUITS[tid]
                self.assertEqual(c["kind"], "race")
                self.assertAlmostEqual(c["length"], want["length"], delta=0.1)
                self.assertEqual((c["gates"], c["boxes"]), (want["gates"], want["boxes"]))
            else:
                want = ARENAS[tid]
                self.assertEqual((c["radius"], c["hub"], c["boxes"]), (want["radius"], want["hub"], want["boxes"]))
                self.assertEqual((c["posts"]["n"], c["posts"]["at"], c["posts"]["r"]), (want["posts"], want["posts_at"], want["post_r"]))
        self.assertEqual(tuple(t["cars"]), CARS)
        self.assertEqual(t["paints"], COLOURS)
        self.assertEqual(t["hand"], HAND)

    def test_nobody_honest_can_trip_the_speed_check(self):
        self.assertLess(self.t["top"], VMAX * 0.95)

    def test_the_roads_can_be_driven(self):
        for tid, c in self.t["tracks"].items():
            if tid in CIRCUITS:
                self.assertGreater(c["room"], 1, tid)
                self.assertGreater(c["gap"], 0, tid)
                self.assertLess(c["steep"], 0.4, tid)
                self.assertLess(c["box_d"], -1, tid)

    def test_a_full_grid_fits(self):
        self.assertEqual(MAX_KARTS, 10)
        for tid, c in self.t["tracks"].items():
            for i, a in enumerate(c["grid"]):
                for b in c["grid"][:i]:
                    self.assertGreater(math.dist(a[:2], b[:2]), self.t["size"] * 2, tid)
                if tid in ARENAS:
                    a_ = ARENAS[tid]
                    self.assertLess(math.hypot(*a[:2]), a_["radius"] - 2)
                    self.assertGreater(math.hypot(*a[:2]), a_["hub"] + 2)


# One browser with nobody else about: karts, a clock and no server.
ALONE = """
import { Race } from './race.js';
import { makeWorld, SHOULDER, angle } from './world.js';
import { CAR_IDS, pack, unpack, Kart } from './kart.js';
let seed = 7; const rng = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
let now = 0; const said = [], told = [], cues = [];
function race(over = {}, n = 4, me = null) {
  const karts = Array.from({ length: n }, (_, k) => ({ k, pid: k === 0 ? me : null, name: 'B' + k, car: CAR_IDS[k % 4], hand: '', gates: 0, shield: 0, solid: 0, purse: 0, done: null, owner: 'me' }));
  const st = { me: 'me', room: { paused: false, settings: { skill: 3 } }, match: { heat: 1, mode: 'race', laps: 3, track: 'cardroom', phase: 'race', go_at: 0, cards: false, karts, grid: karts.map((k) => k.k), boxes: [], shots: [], chips: [], ...over } };
  return new Race(st, { now: () => now, rng, tell: (s) => told.push(s), cue: (n, k, x) => cues.push([n, k?.k, x]), report: (ev) => { said.push(...ev); return true; } });
}
const go = (r, secs, dt = 1 / 60) => { for (let i = 0; i < secs / dt; i++) { now += dt * 1000; r.advance(dt); } };
"""


@unittest.skipUnless(JSC.exists(), "needs the JavaScript engine that ships with macOS")
class Driving(unittest.TestCase):
    def test_robots_lap_every_circuit_cleanly_and_harder_ones_are_faster(self):
        out = run_js(ALONE + """
const res = {};
for (const track of ['cardroom', 'study', 'garden']) for (const skill of [1, 3]) {
  now = -100; said.length = 0; let bad = 0;
  const r = race({ track }); r.skill = skill;
  for (let i = 0; i < 60 * 130; i++) { now += 1000 / 60; r.advance(1 / 60); for (const k of r.karts) if (!(Math.abs(k.q.d) <= k.q.w + SHOULDER + 0.1)) bad++; }
  const g = said.filter((e) => e[0] === 'g');
  const inOrder = r.karts.every((k) => g.filter((e) => e[1] === k.k).every((e, i) => e[2] === i + 1));
  const lap = r.karts.map((k) => g.find((e) => e[1] === k.k && e[2] === r.world.gates * 2)?.[3]);
  res[track + skill] = { bad, inOrder, two: lap };
}
print(JSON.stringify(res));
""")
        for name, r in out.items():
            self.assertEqual(r["bad"], 0, name)
            self.assertTrue(r["inOrder"], name)
            self.assertNotIn(None, r["two"], name)
        for track in CIRCUITS:
            self.assertLess(min(out[track + "3"]["two"]), min(out[track + "1"]["two"]))

    def test_an_ordinary_driver_gets_a_race(self):
        """Somebody who keeps to the middle of the road, never drifts and reacts in an eighth of a second."""
        out = run_js(ALONE + """
const places = {};
for (const skill of [1, 2, 3]) for (const track of ['cardroom', 'study', 'garden']) for (let run = 0; run < 2; run++) {
  now = 0; said.length = 0; const r = race({ track, grid: [3, 1, 0, 2, 4, 5] }, 6, 'me'); r.skill = skill;
  const me = r.mine, off = [], last = r.world.gates * 3; let line = 0;
  while (!line && now < 240000) {
    const p = r.world.place(me.q.s + (6 + me.speed * 0.38) / r.world.step, 0);
    off.push(angle(Math.atan2(p.x - me.x, p.z - me.z) - me.h));
    const o = off[Math.max(0, off.length - 8)];
    r.input.gas = true; r.input.steer = o > 0.06 ? -1 : o < -0.06 ? 1 : 0;
    go(r, 1 / 60); line = said.some((e) => e[0] === 'g' && e[1] === 0 && e[2] === last);
  }
  (places[skill] ||= []).push(1 + said.filter((e) => e[0] === 'g' && e[1] && e[2] === last).length);
}
print(JSON.stringify(places));
""")
        mean = {k: sum(v) / len(v) for k, v in out.items()}
        self.assertLess(mean["1"], 2.6, out)  # easy: usually on the podium
        self.assertTrue(1.5 < mean["2"] < 5, out)  # medium: in the thick of it
        self.assertGreater(mean["3"], 4, out)  # hard is hard

    def test_a_slow_machine_goes_just_as_far_as_a_fast_one(self):
        out = run_js(ALONE + """
const far = {};
for (const dt of [1 / 144, 1 / 60, 1 / 25, 0.5, 1]) { now = 0; seed = 7; const r = race(); go(r, 20, dt); far[dt] = r.karts.reduce((s, k) => s + k.prog, 0); }
print(JSON.stringify(Object.values(far)));
""")
        for d in out:
            self.assertAlmostEqual(d, out[1], delta=0.12 * out[1])

    def test_a_freeze_costs_you_time_but_never_the_road(self):
        out = run_js(ALONE + """
now = 0; const r = race({}, 4, 'me'); r.input.gas = true; go(r, 1);
const before = r.mine.prog, bots = r.karts[1].prog; now += 1000; r.advance(1);
print(JSON.stringify({ me: (r.mine.prog - before) * r.world.length, bot: (r.karts[1].prog - bots) * r.world.length }));
""")
        self.assertLess(out["me"], 14)
        self.assertGreater(out["bot"], 14)

    def test_the_wheel_pulls_everyone_in_but_not_through_its_posts(self):
        out = run_js(ALONE + """
now = -100; const r = race({ mode: 'arena', track: 'wheel', chips: [[1, 20, 20, 1], [2, -30, 5, 1]] }, 8); let bad = 0;
for (let i = 0; i < 60 * 60; i++) { now += 1000 / 60; r.advance(1 / 60); for (const k of r.karts) { if (Math.hypot(k.x, k.z) > 64) bad++; for (const p of r.world.posts) if (Math.hypot(k.x - p.x, k.z - p.z) < p.r) bad++; } }
const chips = said.filter((e) => e[0] === '$').map((e) => e[2]);
print(JSON.stringify({ bad, chips: [...new Set(chips)].sort() }));
""")
        self.assertEqual(out, {"bad": 0, "chips": [1, 2]})

    def test_a_position_survives_the_trip(self):
        out = run_js(ALONE + """
const w = makeWorld('study'); let worst = 0, odd = 0;
const k = new Kart(3, { car: 'buggy' });
for (let i = 0; i < 400; i++) {
  k.put(w.place(i * 1.03, 3)); k.vx = 40 * Math.sin(i); k.vz = 40 * Math.cos(i);
  const text = pack(k, i / 7); const p = unpack(text);
  if (!/^\\d{1,2}:-?\\d{1,7}(?:,-?\\d{1,7}){9}$/.test(text)) odd++;
  worst = Math.max(worst, Math.abs(p.x - k.x), Math.abs(p.z - k.z), Math.abs(angle(p.h - k.h)), Math.abs(p.t - i / 7), Math.abs(p.vx - k.vx) / 10, p.k === 3 ? 0 : 99);
}
const junk = ['', '3', '3:', '3:1,2', 'x:1,2,3,4,5,6,7,8,9,0', '3:a,b,c,d,e,f,g,h,i,j', null, '~'].map((t) => { try { return !unpack(String(t)); } catch { return false; } });
print(JSON.stringify({ worst, odd, junk }));
""")
        self.assertLess(out["worst"], 0.06)
        self.assertEqual(out["odd"], 0)
        self.assertNotIn(False, out["junk"])

    def test_drifting_builds_sparks_and_pays_out(self):
        out = run_js(ALONE + """
now = 0; const r = race({}, 1, 'me'); r.karts[0].put(r.world.place(0, 0)); r.input.gas = true; go(r, 2.5);
r.input.drift = true; let tier = 0; for (let i = 0; i < 84; i++) { r.input.steer = i < 8 ? -1 : 0.4; go(r, 1 / 60); tier = Math.max(tier, r.mine.tier); }
r.input.drift = false; r.input.steer = 0; go(r, 0.05);
print(JSON.stringify({ tier, boost: r.mine.boost }));
""")
        self.assertGreaterEqual(out["tier"], 1)
        self.assertGreater(out["boost"], 0)

    def test_the_start(self):
        out = run_js(ALONE + """
const res = {};
for (const [name, at] of [['asleep', 99], ['flying', -0.3], ['early', -3]]) {
  now = -4000; const r = race({ phase: 'grid' }, 1, 'me'); cues.length = 0; const x0 = [r.mine.x, r.mine.z];
  while (now < 0) { r.input.gas = now / 1000 >= at; go(r, 1 / 60); }
  const still = Math.hypot(r.mine.x - x0[0], r.mine.z - x0[1]);
  r.phase = 'race'; r.input.gas = true; go(r, 1);
  res[name] = { still, far: Math.hypot(r.mine.x - x0[0], r.mine.z - x0[1]), cue: cues.find((c) => c[0] === 'launch')?.[2] };
}
print(JSON.stringify(res));
""")
        for r in out.values():
            self.assertLess(r["still"], 1.0)
        self.assertGreater(out["flying"]["far"], out["asleep"]["far"] * 1.2)
        self.assertLess(out["early"]["far"], out["asleep"]["far"])
        self.assertEqual((out["flying"]["cue"], out["early"]["cue"]), (2, 0))

    def test_darts_traps_and_shields(self):
        out = run_js(ALONE + """
const res = {};
now = 5000; let r = race({}, 2);
const [a, b] = r.karts; for (const k of r.karts) r.drivers.set(k.k, { think: () => ({ steer: 0, gas: false, brake: false, drift: false }) });
a.put(r.world.place(5, 0)); b.put(r.world.place(13, 0)); r.time = 5;
r.events([['p', 0, 'S', 1, '', [[7, 'dart', 0, 5, 5 + %f, a.x, a.z, a.h, a.q.s, 0, null]]]]);
go(r, 1); res.dart = said.filter((e) => e[0] === 'h').map((e) => e.slice(1, 3)); res.spun = b.hurt > 0;
r.events([['h', 7, 1, 'hit', 0, null, 0]]); res.gone = !r.shots.has(7); res.safe = b.safe - r.time;
said.length = 0; r.events([['p', 0, 'C', 1, '', [[8, 'trap', 0, r.time, r.time + 45, b.x, b.z, b.h, b.q.s, 0, 1]]]]);
b.safe = 0; b.hurt = 0; const t = r.shots.get(8); b.put({ ...r.world.place(t.q.s, t.q.d) }); go(r, 0.2); res.trap = said.filter((e) => e[0] === 'h').map((e) => e.slice(1, 3));
print(JSON.stringify(res));
""" % SHOT_LIFE["dart"])
        self.assertEqual(out["dart"], [[1, 7]])  # kart 1 says dart 7 hit it
        self.assertTrue(out["spun"] and out["gone"])
        self.assertAlmostEqual(out["safe"], SAFE, delta=0.1)
        self.assertEqual(out["trap"], [[1, 8]])

    def test_boosts_last_as_long_as_the_server_thinks(self):
        text = (JS / "race.js").read_text()
        self.assertEqual(text.count(str([1.4, 2.4, 4])), 2)
        self.assertEqual(BOOST, (1.4, 2.4, 4.0))


@unittest.skipUnless(JSC.exists(), "needs the JavaScript engine that ships with macOS")
class GrandPrix(unittest.TestCase):
    """The browser code and the room, joined up."""

    def assertAgreed(self, d):
        """Every browser has the same idea of what counts as the server."""
        d.run(1.2)
        see = d.step(True)
        m = d.match
        for pid in d.pids:
            if pid in d.offline or pid in d.frozen:
                continue
            for k, c in enumerate(m.karts):
                got = see[pid]["karts"][k]
                self.assertLessEqual(abs(got["gates"] - c["gates"]), 1)
                self.assertEqual(got["owner"], d.room.owners[k])
        return see

    def test_a_whole_mixed_grand_prix(self):
        with TrackDay(3, robots=8, heats=3, mode=2, laps=2, secs=45) as d:
            d.start()
            tracks = d.match.programme
            self.assertEqual([t == "wheel" for t in tracks], [False, True, False])
            won = {e["id"]: 0 for e in d.match.entrants}
            for heat in (1, 2, 3):
                d.run(30, lambda d: d.match.phase == "race")
                self.assertAgreed(d)
                self.assertEqual(sum(1 for o in d.room.owners if o == d.room.host_id), 6)  # five robots and their own
                d.run(400, lambda d: d.match.phase == "results")
                rows = d.match.results
                self.assertEqual([r["place"] for r in rows], list(range(1, 9)))
                for r in rows:
                    won[r["id"]] += r["gained"]
                if tracks[heat - 1] == "wheel":
                    self.assertGreater(rows[0]["purse"], 0)
                    see = d.step(True)
                    for pid in d.pids:
                        self.assertEqual([k["purse"] for k in see[pid]["karts"]], [k["purse"] for k in d.match.karts])
                else:
                    self.assertTrue(all(c["done"] for c in d.match.karts if not c["id"].startswith("bot:")))
                    times = [r["time"] for r in rows if r["time"]]
                    self.assertEqual(times, sorted(times))
                d.run(30, lambda d: d.match.phase != "results")
            self.assertEqual(d.match.phase, "over")
            self.assertEqual({e["id"]: e["points"] for e in d.match.entrants}, won)
            for s in d.step(True).values():
                self.assertEqual(s["astray"], 0)
                self.assertEqual(s["races"], 3)
            kinds = {e[0] for e in d.rulings}
            self.assertLessEqual({"g", "f", "c", "p", "h", "$", "+"}, kinds)
            self.assertLess(sum(1 for e in d.rulings if e[0] == "!"), 25)  # corrections are rare

    def test_a_dropped_connection_gets_its_kart_back(self):
        with TrackDay(2, robots=4, heats=1, mode=0, laps=2) as d:
            d.start()
            d.run(8)
            host, pid = d.pids
            k = d.match.kart_of(pid)
            d.cut(pid)
            d.run(2)
            self.assertEqual(d.room.owners[k], pid)  # a blip is forgiven
            d.run(2)
            self.assertEqual(d.room.owners[k], host)
            was = d.match.karts[k]["gates"]
            d.run(8)
            self.assertGreater(d.match.karts[k]["gates"], was)  # still racing
            d.mend(pid)
            d.run(1)
            self.assertEqual(d.room.owners[k], pid)
            see = self.assertAgreed(d)
            mine, theirs = (see[p]["karts"][k] for p in (pid, host))
            self.assertLess(math.dist((mine["x"], mine["z"]), (theirs["x"], theirs["z"])), 6)  # it carried on from where the stand-in had got to
            was = d.match.karts[k]["gates"]
            d.run(8)
            self.assertGreater(d.match.karts[k]["gates"], was)
            d.run(200, lambda d: d.match.phase == "results")
            self.assertIsNotNone(d.match.karts[k]["done"])

    def test_the_robots_get_a_new_driver_when_theirs_vanishes(self):
        with TrackDay(3, robots=6, heats=1, mode=0, laps=1) as d:
            d.start()
            d.run(5)
            d.cut(d.pids[0])
            d.run(1.2)
            bots = [o for o, c in zip(d.room.owners, d.match.karts) if c["id"].startswith("bot:")]
            self.assertEqual(set(bots), {d.pids[1]})
            was = [c["gates"] for c in d.match.karts]
            d.run(8)
            self.assertTrue(all(c["gates"] > w for c, w in zip(d.match.karts, was)))
            d.run(200, lambda d: d.match.phase == "results")
            self.assertTrue(all(c["done"] for c in d.match.karts if c["id"] in d.pids[1:]))

    def test_a_frozen_tab_is_noticed_and_welcomed_back(self):
        with TrackDay(2, robots=5, heats=1, mode=0, laps=2) as d:
            d.start()
            d.run(5)
            host, other = d.pids
            d.frozen.add(host)  # still connected, but the browser has stopped running
            d.run(5)
            self.assertEqual(set(d.room.owners), {other})
            was = [c["gates"] for c in d.match.karts]
            d.run(8)
            self.assertTrue(all(c["gates"] > w for c, w in zip(d.match.karts, was)))
            d.frozen.discard(host)
            d.run(1.5)
            self.assertEqual(d.room.owners[d.match.kart_of(host)], host)
            self.assertAgreed(d)

    def test_everyone_gone_and_back(self):
        with TrackDay(1, robots=4, heats=1, mode=0, laps=1) as d:
            d.start()
            d.run(5)
            d.cut(d.pids[0])
            d.run(6)
            self.assertEqual(set(d.room.owners), {None})
            d.mend(d.pids[0])
            d.run(1)
            self.assertEqual(set(d.room.owners), {d.pids[0]})
            d.run(200, lambda d: d.match.phase == "results")

    def test_a_latecomer_watches_then_drives(self):
        with TrackDay(1, robots=4, heats=2, mode=0, laps=1) as d:
            d.start()
            d.run(6)
            late = d.join("Late")
            d.run(3)
            see = self.assertAgreed(d)
            self.assertGreater(max(k["gates"] for k in see[late]["karts"]), 0)
            self.assertIsNone(d.match.kart_of(late))
            d.run(300, lambda d: d.match.heat == 2 and d.match.phase == "race")
            k = d.match.kart_of(late)
            self.assertEqual(d.room.owners[k], late)
            d.run(6)
            self.assertGreater(d.match.karts[k]["gates"], 0)

    def test_pausing_stops_the_clock_and_the_karts(self):
        with TrackDay(2, robots=4, heats=1, mode=0, laps=1) as d:
            d.start()
            d.run(8)
            d.room.set_paused(d.room.host_id, True)
            d.run(1)
            a = d.step(True)
            d.run(30)
            b = d.step(True)
            self.assertEqual([[k["x"], k["z"]] for k in a[d.pids[0]]["karts"]], [[k["x"], k["z"]] for k in b[d.pids[0]]["karts"]])
            t = d.room.race_time()
            d.room.set_paused(d.room.host_id, False)
            self.assertAlmostEqual(d.room.race_time(), t, delta=0.01)
            d.run(3)
            self.assertAgreed(d)
            d.run(200, lambda d: d.match.phase == "results")
            self.assertTrue(all(c["done"] for c in d.match.karts if c["id"] in d.pids))
            self.assertLess(sum(1 for e in d.rulings if e[0] == "!"), 10)

    def test_a_server_restart_runs_the_heat_again(self):
        with TrackDay(2, robots=4, heats=2, mode=0, laps=1) as d:
            d.start()
            d.run(200, lambda d: d.match.phase == "results")
            points = {e["id"]: e["points"] for e in d.match.entrants}
            d.run(60, lambda d: d.match.heat == 2 and d.match.phase == "race")
            d.run(9)
            d.restart_server()
            self.assertEqual((d.match.phase, d.match.heat), ("load", 2))
            self.assertEqual({e["id"]: e["points"] for e in d.match.entrants}, points)
            d.run(40, lambda d: d.match.phase == "race")
            d.run(8)
            see = self.assertAgreed(d)
            self.assertEqual({s["races"] for s in see.values()}, {3})
            d.run(200, lambda d: d.match.phase == "over" or d.match.phase == "results")
            self.assertEqual(len(d.match.history), 2)

    def test_a_terrible_network(self):
        with TrackDay(3, lag=(0.12, 0.45), robots=6, heats=1, mode=0, laps=2, seed=4) as d:
            d.start()
            d.run(300, lambda d: d.match.phase == "results")
            self.assertTrue(all(c["done"] for c in d.match.karts if c["id"] in d.pids))
            for s in d.step(True).values():
                self.assertEqual(s["astray"], 0)

    def test_what_it_costs_to_send(self):
        with TrackDay(4, robots=8, heats=1, mode=0, laps=1) as d:
            d.start()
            before = dict(d.sent)
            d.run(10)
            packets = d.sent["packets"] - before["packets"]
            self.assertLessEqual(packets, 125)  # twelve a second, however many are driving
            self.assertLess((d.sent["bytes"] - before["bytes"]) / 10, 6000)  # bytes a second to each player
            self.assertLess((d.sent["go"] - before["go"]) / 10, 4 * 10)


if __name__ == "__main__":
    unittest.main()
