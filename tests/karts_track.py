"""A test track for House of Karts: the real browser code against the real room.

Several browsers' worth of ``public/js/karts/race.js`` run inside the JavaScript
engine that ships with macOS, wired to a ``Room`` on a fake clock through
made-up network delay. Whole grands prix take a few seconds.
"""
import json
import random
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from games.karts.room import Room
from tests.fakes import FakeClock

JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc")
JS = Path(__file__).resolve().parent.parent / "public/js/karts"

HARNESS = """
import { Race } from %s;
import { SHOULDER } from %s;
let seed = 11;
const rng = () => (seed = (seed * 16807) %% 2147483647) / 2147483647;
let now = 0;
const seats = {};
class Seat {
  constructor(pid) { this.pid = pid; this.out = []; this.cues = {}; this.astray = 0; this.gap = 0; this.races = 0; }
  take(m) {
    if (m.t === 'state') {
      const x = m.match;
      if (!x || x.phase === 'over') { this.race = null; return; }
      const again = x.phase === 'load' && this.race && this.race.phase !== 'load'; // the server restarted: same heat, from the top
      if (!this.race || this.race.heat !== x.heat || again) {
        this.races++;
        this.race = new Race(m, { now: () => now, rng, tell: (s) => this.out.push('~' + s), report: (ev) => { this.out.push({ t: 'go', heat: x.heat, ev }); return true; }, cue: (n) => { this.cues[n] = (this.cues[n] || 0) + 1; } });
        if (this.race.mine) this.race.mine.auto = true;
        this.out.push({ t: 'loaded', heat: x.heat });
      } else this.race.update(m);
      if (x.phase === 'results') this.out.push({ t: 'ready', heat: x.heat });
    } else if (m.t === 'fast') this.race?.hear(m.s);
    else if (m.type === 'karts' && this.race && m.heat === this.race.heat) this.race.events(m.ev);
  }
  drive(dt) {
    const r = this.race;
    if (!r) return;
    r.advance(dt);
    for (const k of r.karts) if (r.world.kind === 'race' && Math.abs(k.q.d) > k.q.w + SHOULDER + 0.2) this.astray++;
  }
}
for (let line; (line = readline()) && line !== 'quit';) {
  const q = JSON.parse(line);
  now = q.now;
  const back = {};
  for (const [pid, msgs] of Object.entries(q.to)) {
    const s = seats[pid] ||= new Seat(pid);
    for (const m of msgs) s.take(m);
    if (!q.frozen.includes(pid)) s.drive(q.dt);
    back[pid] = s.out;
    s.out = [];
  }
  const see = q.look ? Object.fromEntries(Object.values(seats).map((s) => [s.pid, { cues: s.cues, astray: s.astray, races: s.races,
    karts: s.race?.karts.map((k) => ({ x: k.x, z: k.z, gates: k.gates, hand: k.hand.join(''), purse: k.purse, done: k.done, owner: k.owner })),
    shots: s.race ? [...s.race.shots.keys()] : [], chips: s.race ? [...s.race.chips.keys()].sort((a, b) => a - b) : [], time: s.race?.time }])) : null;
  print(JSON.stringify({ back, see }));
}
"""


class TrackDay:
    def __init__(self, drivers=2, lag=(0.03, 0.09), seed=1, dt=1 / 30, **settings):
        self.rng = random.Random(seed)
        self.clock = FakeClock()
        self.room = Room("KART", Room.clean_settings(settings), clock=self.clock, scheduler=self.clock, rng=random.Random(seed))
        self.lag = lag
        self.dt = dt
        self.post = []  # (arrives, seq, pid, message) on its way to a browser
        self.mail = []  # and on its way to the server
        self.seq = 0
        self.last = defaultdict(float)
        self.offline, self.frozen, self.dirty = set(), set(), False
        self.rulings = []
        self.sent = {"packets": 0, "bytes": 0, "go": 0}
        self._wire()
        self.pids = []
        for i in range(drivers):
            self.join(f"Driver {i + 1}")
        self.dir = tempfile.TemporaryDirectory()
        path = Path(self.dir.name) / "run.mjs"
        path.write_text(HARNESS % (json.dumps(str(JS / "race.js")), json.dumps(str(JS / "world.js"))))
        self.js = subprocess.Popen([str(JSC), "-m", str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def _wire(self):
        self.room.on_change = lambda r: setattr(self, "dirty", True)
        self.room.on_event = self._event
        self.room.on_fast = self._fast

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.js.stdin.close()
        self.js.wait(10)
        self.js.stdout.close()
        self.dir.cleanup()

    def join(self, name):
        p = self.room.join(name)
        self.pids.append(p.id)
        self.room.connect(p.id)
        return p.id

    def _to(self, pid, msg):
        if pid in self.offline:
            return
        # a connection never delivers out of order
        at = self.last[pid] = max(self.last[pid], self.clock() + self.rng.uniform(*self.lag))
        self.seq += 1
        self.post.append((at, self.seq, pid, msg))

    def _event(self, room, e):
        to = e.pop("to", None)
        if e.get("type") == "karts":
            self.rulings += e["ev"]
        for pid in to or self.pids:
            self._to(pid, {"t": "event", **json.loads(json.dumps(e))})

    def _fast(self, room, text):
        self.sent["packets"] += 1
        self.sent["bytes"] += len(text)
        for pid in self.pids:
            self._to(pid, {"t": "fast", "s": text})

    def step(self, look=False):
        self.clock.advance(self.dt)
        now = self.clock()
        if self.dirty:
            self.dirty = False
            for pid in self.pids:
                if pid in self.room.players:
                    self._to(pid, json.loads(json.dumps(self.room.view_for(pid), allow_nan=False)))
        ready = sorted(x for x in self.post if x[0] <= now)
        self.post = [x for x in self.post if x[0] > now]
        to = {pid: [m for _, _, p, m in ready if p == pid] for pid in self.pids}
        self.js.stdin.write(json.dumps({"now": now * 1000, "dt": self.dt, "to": to, "look": look, "frozen": list(self.frozen)}) + "\n")
        self.js.stdin.flush()
        line = self.js.stdout.readline()
        if not line.startswith("{"):
            raise AssertionError(f"the browser code stopped: {line}{self.js.stdout.read()}")
        out = json.loads(line)
        for pid, msgs in out["back"].items():
            for m in msgs:
                if pid not in self.offline:
                    self.seq += 1
                    self.mail.append((now + self.rng.uniform(*self.lag), self.seq, pid, m))
        self.mail.sort(key=lambda x: x[1])
        due = [x for x in self.mail if x[0] <= now]
        self.mail = [x for x in self.mail if x[0] > now]
        for _, _, pid, m in due:
            if pid not in self.room.players:
                continue
            if isinstance(m, str):
                self.room.fast(pid, m[1:])
            else:
                self.sent["go"] += m["t"] == "go"
                self.room.dispatch(pid, m["t"], m)
        return out["see"]

    def run(self, seconds=None, until=None):
        limit = self.clock() + (seconds or 900)
        while self.clock() < limit and not (until and until(self)):
            self.step()
        if until:
            assert until(self), f"still waiting after {seconds or 900} s in phase {self.room.match and self.room.match.phase}"

    def start(self):
        self.room.start(self.room.host_id)
        self.run(60, lambda d: d.room.match.phase == "race")

    @property
    def match(self):
        return self.room.match

    def cut(self, pid):
        """Pull the plug."""
        self.offline.add(pid)
        self.post = [x for x in self.post if x[2] != pid]
        self.room.disconnect(pid)

    def mend(self, pid):
        self.offline.discard(pid)
        self.room.connect(pid)

    def restart_server(self):
        """The host's free server went to sleep and woke up again."""
        saved = json.loads(json.dumps(self.room.to_dict(), allow_nan=False))
        self.room.close()
        self.mail.clear()
        self.post.clear()
        self.room = Room.from_dict(saved, clock=self.clock, scheduler=self.clock, rng=random.Random(5))
        self._wire()
        self.room.restore()
        for pid in self.pids:
            self.room.connect(pid)
        self.dirty = True
