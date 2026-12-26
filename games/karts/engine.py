"""The referee of a House of Karts grand prix.

Driving happens in the players' browsers. What *counts* happens here: who has
passed which gate and when, which cards everyone holds, whether a dart or trap
is still there to hit anyone, where the chips are, and the points. A browser
can only claim things; every claim is checked against what is possible.

All times are seconds since the start signal of the current heat, on the
server's clock, so pausing is just moving the start signal.

Rulings are appended to ``events`` as short lists for the browsers:

  ["g", k, gate, lap_time|None, is_fastest]   passed a gate (lap_time at the line)
  ["f", k, time, place]                       finished
  ["c", k, box, back_at, hand]                drew a card
  ["p", k, suit, n, hand, shots]              played n cards of a suit
  ["h", shot, k, "hit"|"block"|"miss", shot_still_there, purse, by]
  ["x", shot]                                 a trap was cleared away
  ["$", k, chip, purse]                       picked up a chip
  ["+", chips, is_jackpot]                    chips fell on the table
  ["!", k, gate, hand]                        "that isn't right: here is where you are"
"""
from __future__ import annotations

import math

from .rules import (
    ACHE, ARENAS, BACK, BONUS, BOOST, BOX_AGAIN, BOX_GAP, CARS, CHIPS_OUT, CIRCUITS, COLOURS, EVEN, FRONT, GRACE, HAND,
    JACKPOT, JACKPOT_EVERY, MAX_KARTS, MAX_TRAPS, POINTS, ROBOT_NAMES, SAFE, SHIELD, SHOT_LIFE, SUITS, VMAX,
)


class KartError(Exception):
    pass


def number(v, lo: float, hi: float) -> float | None:
    """A number in range, or None. JSON from a browser can hold NaN, Infinity and
    integers hundreds of digits long: none of them get past the comparison."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        return None
    return float(v)


def index(v, n: int) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < n else None


class Game:
    """A grand prix: a few heats, each a race or a chip battle."""

    def __init__(self):
        self.phase = "load"  # load | grid | race | results | over
        self.round = 1  # bumps on every phase change
        self.seq = 0
        self.log: list[dict] = []
        self.events: list[list] = []
        self.entrants: list[dict] = []  # everybody with a car and points, people first
        self.karts: list[dict] = []  # this heat's karts; a kart's index is its number
        self.programme: list[str] = []
        self.heat = 1
        self.laps = 3
        self.fill = 6
        self.secs = 90
        self.cards = True
        self.results: list[dict] | None = None
        self.history: list[dict] = []
        self.loaded: set = set()
        self.ready: set = set()
        self.aborted = False
        self._clear_heat()

    # ------------------------------------------------------------ setting up

    @classmethod
    def start(cls, players: list[dict], *, programme: list[str], laps: int, fill: int, secs: int, cards: bool, rng) -> "Game":
        """``players``: [{"pid", "car", "color"}] in seat order."""
        g = cls()
        g.programme = list(programme)
        g.laps, g.fill, g.secs, g.cards = laps, fill, secs, cards
        g.entrants = [g._entrant(p["pid"], p["car"], p["color"]) for p in players]
        g._line_up(rng)
        return g

    def _entrant(self, pid, car, color, name=None) -> dict:
        return {"id": pid or f"bot:{name}", "pid": pid, "name": name, "car": car, "color": color,
                "points": 0, "hits": 0, "taken": 0, "wins": 0, "chips": 0, "gone": False}

    def _clear_heat(self) -> None:
        self.grid: list[int] = []
        self.boxes: list[float] = []
        self.shots: dict[int, dict] = {}
        self.next_id = 1
        self.chips: dict[int, tuple] = {}
        self.fastest: dict | None = None
        self.finished = 0
        self.ends: float | None = None
        self.jackpot_at = JACKPOT_EVERY
        self.chips_due: list[float] = []

    @property
    def track(self) -> str:
        return self.programme[self.heat - 1]

    @property
    def mode(self) -> str:
        return "race" if self.track in CIRCUITS else "arena"

    @property
    def gates(self) -> int:
        return CIRCUITS[self.track]["gates"] if self.mode == "race" else 0

    def _line_up(self, rng) -> None:
        """Karts for this heat: everyone who's here, then robots up to the number asked for."""
        self._clear_heat()
        people = [e for e in self.entrants if e["pid"] and not e["gone"]][:MAX_KARTS]
        robots = [e for e in self.entrants if not e["pid"] and not e["gone"]]
        want = max(0, min(MAX_KARTS, self.fill) - len(people))
        taken = {e["color"] for e in people}
        names = {e["name"] for e in robots}
        while len(robots) < want:
            name = next(n for n in rng.sample(ROBOT_NAMES, len(ROBOT_NAMES)) if n not in names)
            names.add(name)
            e = self._entrant(None, rng.choice(CARS), 0, name)
            robots.append(e)
            self.entrants.append(e)
        robots = robots[:want]
        for e in robots:
            if e["color"] in taken or e["color"] == 0:
                free = [c for c in range(1, COLOURS + 1) if c not in taken]
                e["color"] = rng.choice(free) if free else 1
            taken.add(e["color"])
        field = people + robots
        self.karts = [{"id": e["id"], "gates": 0, "gate_at": 0.0, "lap_at": 0.0, "best": None, "done": None, "place": None,
                       "hand": "", "drew": -9.0, "shield": 0.0, "solid": 0.0, "safe": 0.0, "hits": 0, "taken": 0,
                       "purse": 0, "purse_at": 0.0, "away": False} for e in field]
        order = list(range(len(field)))
        if self.heat == 1:
            rng.shuffle(order)
        else:  # whoever is winning starts at the back
            order.sort(key=lambda k: (field[k]["points"], rng.random()))
        self.grid = order
        self.boxes = [0.0] * (CIRCUITS[self.track]["boxes"] if self.mode == "race" else ARENAS[self.track]["boxes"]) if self.cards else []
        if self.mode == "arena":
            for _ in range(CHIPS_OUT):
                self._drop_chip(rng, 1)
        self.loaded = set()
        self.ready = set()
        self.events = []

    def entrant(self, k: int) -> dict:
        kid = self.karts[k]["id"]
        return next(e for e in self.entrants if e["id"] == kid)

    def kart_of(self, pid) -> int | None:
        for k, kart in enumerate(self.karts):
            if kart["id"] == pid:
                return k
        return None

    # ------------------------------------------------------------ people coming and going

    def has_player(self, pid) -> bool:
        return any(e["pid"] == pid and not e["gone"] for e in self.entrants)

    def is_playing(self, pid) -> bool:
        return self.phase != "over" and self.has_player(pid)

    def add(self, pid, car, color) -> None:
        """Someone arrived mid-game: they drive from the next heat."""
        if not self.has_player(pid):
            self.entrants = [e for e in self.entrants if e["pid"] != pid]
            self.entrants.append(self._entrant(pid, car, color))

    def dress(self, pid, car, color) -> None:
        for e in self.entrants:
            if e["pid"] == pid:
                e["car"], e["color"] = car, color

    def remove(self, pid, rng) -> bool:
        if not self.is_playing(pid):
            return False
        for e in self.entrants:
            if e["pid"] == pid:
                e["gone"] = True
        k = self.kart_of(pid)
        if k is not None:
            self.karts[k]["away"] = True  # a robot brings the kart home
        return True

    # ------------------------------------------------------------ the phase clock

    def on_clock(self):
        return None

    def between(self) -> bool:
        return False

    def legal_for(self, pid):
        return None

    def auto_move(self) -> None:
        pass

    def abort(self) -> None:
        self.phase = "over"
        self.aborted = True
        self.round += 1

    def people(self) -> list[str]:
        """Players with a kart in this heat."""
        return [k["id"] for k in self.karts if not k["id"].startswith("bot:") and not k["away"]]

    def all_in(self, present: set) -> bool:
        here = [p for p in self.people() if p in present]
        if self.phase == "load":
            return bool(here) and all(p in self.loaded for p in here)
        if self.phase == "race" and self.mode == "race":
            return bool(here) and all(self.karts[self.kart_of(p)]["done"] is not None for p in here)
        if self.phase == "results":
            return bool(here) and all(p in self.ready for p in here)
        return False

    def resolve(self, rng) -> None:
        """This phase is over: move on."""
        if self.phase == "load":
            self.phase = "grid"
        elif self.phase == "grid":
            self.phase = "race"
        elif self.phase == "race":
            self._score()
            self.phase = "results"
        elif self.phase == "results":
            if self.heat >= len(self.programme):
                self.phase = "over"
            else:
                self.heat += 1
                self.results = None
                self._line_up(rng)
                self.phase = "load"
        self.round += 1

    def restart_heat(self, rng) -> None:
        """Run this heat again from the grid (the server was restarted)."""
        self._line_up(rng)
        self.phase = "load"
        self.round += 1

    # ------------------------------------------------------------ claims from the browsers

    def claim(self, item, t: float, rng, owns) -> None:
        """One claim, e.g. ``["g", 0, 5, 31.2]``. Anything malformed or impossible
        is ignored; a claim that shows the browser has lost the plot is answered
        with a correction. ``owns(k)`` says whether the sender drives kart k."""
        if self.phase != "race" or t < 0 or not isinstance(item, list) or not 3 <= len(item) <= 10:
            return
        k = index(item[1], len(self.karts))
        if k is None or not owns(k):
            return
        kart = self.karts[k]
        what = item[0]
        if what == "g":
            self._gate(k, kart, item, t)
        elif kart["done"] is not None:
            return
        elif what == "c":
            self._draw(k, kart, item, t, rng)
        elif what == "p":
            self._play(k, kart, item, t)
        elif what == "h":
            self._hit(k, kart, item, t, rng)
        elif what == "$":
            self._chip(k, kart, item, t)

    def _fix(self, k, kart) -> None:
        self.events.append(["!", k, kart["gates"], kart["hand"]])

    def _gate(self, k, kart, item, t) -> None:
        if self.mode != "race" or kart["done"] is not None:
            return
        g = index(item[2], self.gates * self.laps + 1)
        at = number(item[3] if len(item) > 3 else None, 0, 1e5)
        if g is None or at is None or g <= kart["gates"]:
            return  # nonsense, or something we already know
        soonest = kart["gate_at"] + CIRCUITS[self.track]["length"] / self.gates / VMAX
        if g != kart["gates"] + 1 or at > t + GRACE or t + GRACE < soonest:
            return self._fix(k, kart)
        at = max(soonest, min(at, t))  # take the driver's own clock, within reason: it makes photo finishes fair
        kart["gates"] = g
        kart["gate_at"] = at
        lap = None
        best = False
        if g % self.gates == 0:
            lap = round(at - kart["lap_at"], 3)
            kart["lap_at"] = at
            kart["best"] = lap if kart["best"] is None else min(kart["best"], lap)
            if self.fastest is None or lap < self.fastest["secs"]:
                self.fastest = {"k": k, "secs": lap}
                best = True
        self.events.append(["g", k, g, lap, best])
        if g == self.gates * self.laps:
            kart["done"] = round(at, 3)
            self.finished += 1
            order = sorted((c for c in self.karts if c["done"] is not None), key=lambda c: c["done"])
            for i, c in enumerate(order):
                if c["place"] != i + 1:
                    c["place"] = i + 1
                    self.events.append(["f", self.karts.index(c), c["done"], i + 1])

    def rank(self, k: int) -> float:
        """0 for the leader … 1 for last."""
        if len(self.karts) < 2:
            return 0.5
        return self.order().index(k) / (len(self.karts) - 1)

    def order(self) -> list[int]:
        def key(k):
            c = self.karts[k]
            if self.mode == "arena":
                return (-c["purse"], c["purse_at"], k)
            return (0, c["done"], k) if c["done"] is not None else (1, -c["gates"], c["gate_at"], k)
        return sorted(range(len(self.karts)), key=key)

    def _draw(self, k, kart, item, t, rng) -> None:
        b = index(item[2], len(self.boxes))
        if b is None or len(kart["hand"]) >= HAND or t < kart["drew"] + BOX_GAP or self.boxes[b] > t + GRACE:
            return self._fix(k, kart) if b is not None else None
        rank = self.rank(k)
        odds = EVEN if self.mode == "arena" else {s: FRONT[s] + (BACK[s] - FRONT[s]) * rank for s in SUITS}
        n = 2 if rank >= 0.75 and len(self.karts) >= 4 else 1  # the back markers draw two
        for _ in range(min(n, HAND - len(kart["hand"]))):
            kart["hand"] += rng.choices(SUITS, [odds[s] for s in SUITS])[0]
        kart["drew"] = t
        self.boxes[b] = round(t + BOX_AGAIN, 2)
        self.events.append(["c", k, b, self.boxes[b], kart["hand"]])

    def _shoot(self, kind, k, t, until, pose, j=0, extra=None, left=1) -> dict:
        s = {"id": self.next_id, "kind": kind, "by": k, "at": round(t, 3), "until": round(until, 3), "pose": pose, "j": j,
             "extra": extra, "left": left, "met": []}
        self.next_id += 1
        self.shots[s["id"]] = s
        return s

    @staticmethod
    def shot_row(s) -> list:
        return [s["id"], s["kind"], s["by"], s["at"], s["until"], *s["pose"], s["j"], s["extra"]]

    def _play(self, k, kart, item, t) -> None:
        suit = item[2]
        n = kart["hand"].count(suit) if isinstance(suit, str) and len(suit) == 1 else 0
        if not n or len(item) < 9:
            return self._fix(k, kart)
        pose = [number(item[3], -400, 400), number(item[4], -400, 400), number(item[5], -7, 7), number(item[6], 0, 5000)]
        if None in pose:
            return self._fix(k, kart)
        at = number(item[7], t - 2, t + GRACE)
        at = t if at is None else min(at, t)
        kart["hand"] = kart["hand"].replace(suit, "")
        shots = []
        if suit == "D":
            until = at + BOOST[n - 1]
            if n == 3:
                kart["solid"] = until
            if n > 1:
                shots.append(self._shoot("ram", k, at, until, pose, left=99))
        elif suit == "S":
            aims = [a for a in (item[8] if isinstance(item[8], list) else [])[:n] if index(a, len(self.karts)) is not None and a != k
                    and self.karts[a]["done"] is None]
            aims = list(dict.fromkeys(aims))
            if n == 1:
                shots.append(self._shoot("dart", k, at, at + SHOT_LIFE["dart"], pose))
            else:
                for j in range(3 if n == 3 else 1):
                    if j < len(aims):
                        shots.append(self._shoot("homer", k, at, at + SHOT_LIFE["homer"], pose, j, aims[j]))
                    else:  # nobody left to chase: straight ahead, and one behind you
                        shots.append(self._shoot("dart", k, at, at + SHOT_LIFE["dart"], pose, j, "back" if j == 1 else None))
                if n == 2 and not aims:
                    shots.append(self._shoot("dart", k, at, at + SHOT_LIFE["dart"], pose, 1, "back"))
        elif suit == "C":
            count = (1, 3, 6)[n - 1]
            for j in range(count):
                shots.append(self._shoot("trap", k, at, at + SHOT_LIFE["trap"], pose, j, count))
            mine = [s for s in self.shots.values() if s["kind"] == "trap" and s["by"] == k]
            for s in mine[:-MAX_TRAPS]:
                del self.shots[s["id"]]
                self.events.append(["x", s["id"]])
        else:
            kart["shield"] = at + SHIELD[n - 1]
            if n == 2:
                shots.append(self._shoot("wave", k, at, at + SHOT_LIFE["wave"], pose, left=99))
            elif n == 3:
                ahead = [a for a in self.order()[: self.order().index(k)] if self.karts[a]["done"] is None] if self.mode == "race" \
                    else [a for a in range(len(self.karts)) if a != k]
                hurt = []
                for a in ahead:
                    v = self.karts[a]
                    if v["solid"] > t:
                        continue
                    if v["shield"] > t:
                        v["shield"] = 0.0
                        continue
                    hurt.append(a)
                s = self._shoot("ache", k, at, at + ACHE, pose, extra=hurt)
                del self.shots[s["id"]]  # nothing to run into: it has already happened
                shots.append(s)
        self.events.append(["p", k, suit, n, kart["hand"], [self.shot_row(s) for s in shots]])

    def _hit(self, k, kart, item, t, rng) -> None:
        sid = item[2]
        s = self.shots.get(sid) if isinstance(sid, int) and not isinstance(sid, bool) else None
        if s is None or t > s["until"] + 1.5 or k in s["met"] or (s["by"] == k and s["kind"] != "trap"):
            return
        s["met"].append(k)
        if s["left"] <= 1:
            self.shots.pop(sid, None)
        s["left"] -= 1
        if kart["solid"] > t - GRACE:
            self.events.append(["h", sid, k, "block", s["left"], None, s["by"]])
            return
        if kart["shield"] > t - GRACE:
            kart["shield"] = 0.0
            self.events.append(["h", sid, k, "block", s["left"], None, s["by"]])
            return
        if kart["safe"] > t + GRACE:
            self.events.append(["h", sid, k, "miss", s["left"], None, s["by"]])
            return
        kart["safe"] = t + SAFE
        kart["taken"] += 1
        if s["by"] != k:
            self.karts[s["by"]]["hits"] += 1
        spill = None
        if self.mode == "arena" and kart["purse"]:
            lose = min(12, max(1, kart["purse"] // 3))
            kart["purse"] -= lose
            kart["purse_at"] = t
            spill = kart["purse"]
            x = number(item[3] if len(item) > 3 else None, -400, 400) or 0.0
            z = number(item[4] if len(item) > 4 else None, -400, 400) or 0.0
            self._scatter(x, z, lose, rng)
        self.events.append(["h", sid, k, "hit", s["left"], spill, s["by"]])

    # ------------------------------------------------------------ chips on the Wheel

    def _free_spot(self, x, z) -> tuple[float, float]:
        """Somewhere on the table a kart can reach: inside the rail, off the hub and the posts."""
        a = ARENAS[self.track]
        r = math.hypot(x, z)
        if r > a["radius"] - 4:
            x, z = x * (a["radius"] - 4) / r, z * (a["radius"] - 4) / r
        elif r < a["hub"] + 3:
            t = math.atan2(x, z)
            x, z = math.sin(t) * (a["hub"] + 3), math.cos(t) * (a["hub"] + 3)
        for i in range(a["posts"]):
            t = 2 * math.pi * i / a["posts"]
            px, pz = math.sin(t) * a["posts_at"], math.cos(t) * a["posts_at"]
            d = math.hypot(x - px, z - pz)
            clear = a["post_r"] + 2.5
            if d < clear:
                ux, uz = ((x - px) / d, (z - pz) / d) if d > 0.01 else (math.cos(t), -math.sin(t))
                x, z = px + ux * clear, pz + uz * clear
        return round(x, 1), round(z, 1)

    def _drop_chip(self, rng, value) -> list:
        r = ARENAS[self.track]["radius"] * math.sqrt(rng.uniform(0.04, 0.82))
        a = rng.uniform(0, 2 * math.pi)
        return self._put_chip(r * math.sin(a), r * math.cos(a), value)

    def _put_chip(self, x, z, value) -> list:
        x, z = self._free_spot(x, z)
        cid = self.next_id
        self.next_id += 1
        self.chips[cid] = (x, z, value)
        return [cid, x, z, value]

    def _scatter(self, x, z, total, rng) -> None:
        out = []
        while total > 0 and len(out) < 8:
            v = JACKPOT if total >= 2 * JACKPOT else 1
            if len(out) == 7:
                v = total
            total -= v
            a = rng.uniform(0, 2 * math.pi)
            d = rng.uniform(5, 11)
            out.append([*self._put_chip(x + d * math.sin(a), z + d * math.cos(a), v), round(x, 1), round(z, 1)])
        self.events.append(["+", out, False])

    def _chip(self, k, kart, item, t) -> None:
        cid = item[2]
        c = self.chips.pop(cid, None) if isinstance(cid, int) and not isinstance(cid, bool) else None
        if c is None:
            return
        kart["purse"] += c[2]
        kart["purse_at"] = t
        self.events.append(["$", k, cid, kart["purse"]])
        self.chips_due.append(t + 2.0)

    def tick(self, t: float, rng) -> None:
        """Once a second or so while a heat is on: tidy up, and put chips out."""
        if self.phase != "race":
            return
        for sid in [sid for sid, s in self.shots.items() if t > s["until"] + 1.5]:
            del self.shots[sid]
        if self.mode != "arena" or t < 0:
            return
        due = [x for x in self.chips_due if x <= t]
        self.chips_due = [x for x in self.chips_due if x > t]
        fresh = [self._drop_chip(rng, 1) for _ in due if len(self.chips) < CHIPS_OUT + 12]
        if fresh:
            self.events.append(["+", fresh, False])
        if t >= self.jackpot_at and t < self.secs - 4:
            self.jackpot_at += JACKPOT_EVERY
            a = rng.uniform(0, 2 * math.pi)
            self.events.append(["+", [self._put_chip(14 * math.sin(a), 14 * math.cos(a), JACKPOT)], True])

    # ------------------------------------------------------------ points

    def _score(self) -> None:
        order = self.order()
        top = max((c["hits"] for c in self.karts), default=0)
        sharp = [k for k in order if top and self.karts[k]["hits"] == top]
        rows = []
        for i, k in enumerate(order):
            c, e = self.karts[k], self.entrant(k)
            got = POINTS[i] if len(self.karts) > 1 else POINTS[0]
            bonus = []
            if self.mode == "race" and self.fastest and self.fastest["k"] == k:
                bonus.append("lap")
            if len(sharp) == 1 and sharp[0] == k:
                bonus.append("hits")
            gained = got + BONUS * len(bonus)
            e["points"] += gained
            e["hits"] += c["hits"]
            e["taken"] += c["taken"]
            e["chips"] += c["purse"]
            e["wins"] += i == 0
            c["place"] = i + 1
            rows.append({"k": k, "id": c["id"], "place": i + 1, "time": c["done"], "best": c["best"], "hits": c["hits"], "taken": c["taken"],
                         "purse": c["purse"], "gained": gained, "bonus": bonus, "points": e["points"]})
        self.results = rows
        self.history.append({"heat": self.heat, "track": self.track, "mode": self.mode, "winner": rows[0]["id"] if rows else None,
                             "best": self.fastest["secs"] if self.fastest else None,
                             "best_id": self.karts[self.fastest["k"]]["id"] if self.fastest else None})

    def table(self) -> list[dict]:
        """The grand prix so far, best first."""
        rows = [e for e in self.entrants if not e["gone"] or e["points"]]
        return sorted(rows, key=lambda e: (-e["points"], -e["wins"], -e["hits"], e["pid"] is None, e["id"]))

    @property
    def winners(self) -> list[str]:
        if self.aborted or self.phase != "over":
            return []
        t = [e for e in self.table() if not e["gone"]]
        best = [(e["points"], e["wins"]) for e in t]
        return [e["id"] for e, b in zip(t, best) if b == best[0]] if t and best[0][0] else []

    @property
    def winner(self):
        return self.winners[0] if self.winners else None

    def placings(self) -> list[str]:
        return [e["id"] for e in self.table()]

    # ------------------------------------------------------------ views and saving

    def view(self, pid) -> dict:
        """There are no secrets in a race, so everyone sees the same."""
        by_id = {e["id"]: e for e in self.entrants}
        return {
            "phase": self.phase, "round": self.round, "seq": self.seq, "heat": self.heat, "heats": len(self.programme),
            "programme": self.programme, "track": self.track, "mode": self.mode, "laps": self.laps, "gates": self.gates,
            "secs": self.secs, "cards": self.cards,
            "karts": [{"k": k, "id": c["id"], "pid": by_id[c["id"]]["pid"], "name": by_id[c["id"]]["name"], "car": by_id[c["id"]]["car"],
                       "color": by_id[c["id"]]["color"], "points": by_id[c["id"]]["points"],
                       **{f: c[f] for f in ("gates", "hand", "shield", "solid", "purse", "done", "place", "hits", "best")}}
                      for k, c in enumerate(self.karts)],
            "grid": self.grid, "boxes": self.boxes,
            "shots": [self.shot_row(s) for s in self.shots.values()],
            "chips": [[cid, *c] for cid, c in self.chips.items()],
            "fastest": self.fastest, "results": self.results, "history": self.history,
            "table": [{f: e[f] for f in ("id", "pid", "name", "car", "color", "points", "wins", "hits", "taken", "chips", "gone")} for e in self.table()],
            "loaded": sorted(self.loaded), "ready": sorted(self.ready), "winners": self.winners,
        }

    SAVED = ("phase", "round", "seq", "entrants", "karts", "programme", "heat", "laps", "fill", "secs", "cards", "results",
             "history", "aborted", "grid", "fastest")

    def to_dict(self) -> dict:
        """The grand prix is saved, not the inside of a heat: after a restart the heat is run again."""
        return {f: getattr(self, f) for f in self.SAVED}

    @classmethod
    def from_dict(cls, d: dict) -> "Game":
        g = cls()
        for f in cls.SAVED:
            setattr(g, f, d[f])
        return g
