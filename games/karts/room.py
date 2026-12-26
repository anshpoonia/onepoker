"""A House of Karts room: the grid, the clock and the message relay.

Free hosting has very little processor to spare, so the browsers do the work:
each one drives its own kart and one of them (the *keeper*) also drives the
robots. This room only

* passes positions on, through the fast lane: every kart's newest position,
  bundled ``TICK`` seconds apart into one packet that is built once for everybody;
* referees through ``engine.Game``: short claims come in, rulings go out;
* decides who drives what. If someone's connection drops, their phone locks or
  their browser stops sending, the keeper's autopilot takes their wheel until
  they're back. If the keeper itself goes quiet, somebody else is picked.

Nothing here runs on a clock unless a heat is on, and then once a second.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from felt.match_room import MatchPlayer
from felt.phase_room import PhaseRoom
from felt.room import GameError

from .engine import Game, KartError
from .rules import (
    CARS, CIRCUITS, CLOSING, COLOURS, GRID_SECONDS, LOAD_SECONDS, MAX_KARTS, RACE_LIMIT, RESULTS_SECONDS, TRACK_CHOICE, TRACK_NAMES,
)

TICK = 1 / 12  # positions go out this often at most
WATCH = 1.0
QUIET_AFTER = 2.5  # a browser that should be driving but hasn't said where for this long isn't
MAX_CLAIMS = 24
_POSE = re.compile(r"(\d{1,2}):-?\d{1,7}(?:,-?\d{1,7}){9}", re.ASCII)

DEFAULT_SETTINGS = {
    "mode": 2,  # 0 races, 1 chip battles, 2 a mix
    "heats": 3,
    "laps": 3,
    "track": 0,
    "robots": 6,  # fill the grid up to this many karts
    "skill": 2,
    "secs": 90,
    "cards": True,
}

_SCHEMA = {
    "mode": (0, 2, "What you play"),
    "heats": (1, 9, "Races"),
    "laps": (1, 6, "Laps"),
    "track": (0, len(TRACK_CHOICE) - 1, "Track"),
    "robots": (0, MAX_KARTS, "Karts on the grid"),
    "skill": (1, 3, "Robot drivers"),
    "secs": (45, 240, "Chip battle length"),
    "cards": bool,
}


@dataclass
class Player(MatchPlayer):
    car: str = "roadster"
    color: int = 0


class Room(PhaseRoom):
    GAME = "karts"
    TITLE = "House of Karts"
    MAX_PLAYERS = MAX_KARTS
    MIN_PLAYERS = 1
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Player = Player
    Engine = Game
    ENGINE_ERRORS = (KartError,)
    LEFT_TEXT = "{name} left. A robot is bringing their kart home"
    QUICK = {"load": 0.3, "race": 3.0, "results": 0.6}
    PRESENCE_GRACE = 12.0

    def setup(self) -> None:
        super().setup()
        self.go_at = 0.0
        self.paused_at: float | None = None
        self.closing_at: float | None = None  # race time when the stragglers are out of time
        self.poses: dict[int, str] = {}  # newest position of every kart, exactly as sent
        self.fresh: set[int] = set()
        self.sent_at = 0.0
        self.owners: list = []
        self.turns: list[int] = []  # how often each kart has changed drivers: a browser that missed one can tell
        self.asleep: set = set()  # tabs that told us they're in the background
        self.heard: dict[str, float] = {}

    # ------------------------------------------------------------ the race clock

    def race_time(self) -> float:
        return (self.paused_at if self.paused_at is not None else self.clock()) - self.go_at

    def phase_seconds(self, phase: str) -> float:
        m = self.match
        return {"load": LOAD_SECONDS, "grid": GRID_SECONDS, "results": RESULTS_SECONDS,
                "race": RACE_LIMIT if m is None or m.mode == "race" else float(m.secs)}.get(phase, 5.0)

    def resolve_phase(self, m) -> None:
        now = self.clock()
        if m.phase == "load" and not self.present_ids(now):  # nobody's here: hold the grid until somebody is
            self._phase_key = None
            return
        if m.phase == "grid":
            self.go_at = self.turn_deadline or now  # the moment everyone counted down to, not when this ran
        m.resolve(self.rng)
        if m.phase == "load":
            self._new_heat()
        elif m.phase == "race":
            self._assign(quiet=True)
        elif m.phase == "results":
            r = m.results
            if r:
                self._log(f"{self._who(r[0]['id'])} wins heat {m.heat} at {TRACK_NAMES[m.track]}", kind="win")
        # the race clock on screen counts from go_at, so keep it honest between heats too
        if m.phase in ("load", "over"):
            self.go_at = now

    def _new_heat(self) -> None:
        self.closing_at = None
        self.poses.clear()
        self.fresh.clear()
        self._clear_timer("fast")
        self._assign(quiet=True)

    def _who(self, kid) -> str:
        if kid.startswith("bot:"):
            return kid[4:]
        return self._name(kid)

    def _sync_timers(self) -> None:
        if self.live and not self.paused and self.closing_at and self._phase_base is not None and self.match.round == self._phase_key:
            self._phase_base = min(self._phase_base, self.go_at + self.closing_at)
        super()._sync_timers()
        m = self.match
        if self.live and m.phase == "grid" and self.turn_deadline:
            self.go_at = self.turn_deadline
        if self.live and m.phase in ("grid", "race") and not self.paused:
            if "watch" not in self._timers:
                self._set_timer("watch", WATCH, self._watch)
        else:
            self._clear_timer("watch")

    def set_paused(self, pid, paused: bool) -> None:
        self._require_host(pid)
        now = self.clock()
        if self.live and paused and not self.paused:
            self.paused_at = now
        elif not paused and self.paused_at is not None:
            self.go_at += now - self.paused_at  # the race clock stood still
            self.paused_at = None
            for p in self.heard:
                self.heard[p] = now
        super().set_paused(pid, paused)

    # ------------------------------------------------------------ who drives what

    def _awake(self, pid) -> bool:
        p = self.players.get(pid)
        return p is not None and p.connected and pid not in self.asleep

    def _drives_itself(self, pid, now) -> bool:
        p = self.players.get(pid)
        if p is None or pid in self.asleep:
            return False
        if not p.connected:  # a blip: they're still driving, we just can't hear it yet
            return p.disconnected_at is not None and now - p.disconnected_at < QUIET_AFTER
        return True

    def _keeper(self):
        """The browser that drives the robots: the one already doing it, else the host's, else anyone's."""
        already = [o for o, kart in zip(self.owners, self.match.karts) if o and o != kart["id"]]
        for pid in (*already, self.host_id, *(p.id for p in sorted(self.players.values(), key=lambda q: q.seat))):
            if pid and self._awake(pid):
                return pid
        return None

    def _assign(self, quiet: bool = False) -> None:
        m = self.match
        if m is None or m.phase == "over":
            return
        now = self.clock()
        if len(self.owners) != len(m.karts):
            self.owners = [None] * len(m.karts)
            self.turns = [0] * len(m.karts)
        keeper = self._keeper()
        want = [c["id"] if not c["away"] and self._drives_itself(c["id"], now) else keeper for c in m.karts]
        if want == self.owners:
            return
        changed = {k: self.poses[k] for k, (a, b) in enumerate(zip(self.owners, want)) if a != b and k in self.poses}
        for pid in set(want) - set(self.owners) - {None}:
            self.heard[pid] = now  # give them a moment to start
        self.turns = [n + (a != b) for n, a, b in zip(self.turns, self.owners, want)]
        self.owners = want
        if not quiet:
            self._rulings([["o", want, changed, self.turns]])

    def _watch(self) -> None:
        m = self.match
        if not self.live or self.paused or m.phase not in ("grid", "race"):
            return
        now = self.clock()
        t = self.race_time()
        if t > 1:
            for pid in {o for o in self.owners if o}:
                if self._awake(pid) and now - self.heard.get(pid, now) > QUIET_AFTER:
                    self.asleep.add(pid)  # until we hear from them again
        self._assign()
        m.tick(t, self.rng)
        self._drain_events()
        self._set_timer("watch", WATCH, self._watch)

    # ------------------------------------------------------------ the fast lane

    def fast(self, pid, text: str) -> None:
        m = self.match
        if not self.live or m.phase not in ("grid", "race", "results") or self.paused or len(text) > 80 * MAX_KARTS:
            return
        now = self.clock()
        woke = pid in self.asleep and self.players[pid].connected
        self.heard[pid] = now
        for part in text.split("|"):
            hit = _POSE.fullmatch(part)
            k = int(hit.group(1)) if hit else -1
            if 0 <= k < len(self.owners) and self.owners[k] == pid:
                self.poses[k] = part
                self.fresh.add(k)
        if woke:
            self.asleep.discard(pid)
            self._assign()
        if self.fresh and "fast" not in self._timers:
            # the first one after a lull goes straight out; after that they gather for the next bundle
            self._set_timer("fast", max(0.004, min(TICK, self.sent_at + TICK - now)), self._relay)

    def _relay(self) -> None:
        self.sent_at = self.clock()
        if self.fresh and self.on_fast:
            self.on_fast(self, "|".join(self.poses[k] for k in sorted(self.fresh)))
        self.fresh.clear()

    # ------------------------------------------------------------ rulings

    def _rulings(self, events: list, to=None) -> None:
        if events:
            out = {"type": "karts", "heat": self.match.heat, "ev": events}
            if to:
                out["to"] = to
            self._emit(out)

    def _drain_events(self) -> None:
        m = self.match
        events, m.events = m.events, []
        self._rulings(events)
        if m.finished and self.closing_at is None:
            self.closing_at = min(RACE_LIMIT, self.race_time() + CLOSING)
        if any(e[0] == "f" for e in events):
            self._after_change()
            self._changed()

    def cmd_go(self, pid, msg):
        """A bundle of claims from one browser: ``{"t": "go", "heat": 2, "ev": [[…], …]}``."""
        self._player(pid)
        m = self.match
        if not self.live or m.phase != "race" or self.paused or msg.get("heat") != m.heat:
            return
        claims = msg.get("ev")
        if not isinstance(claims, list):
            return
        t = self.race_time()
        for item in claims[:MAX_CLAIMS]:
            m.claim(item, t, self.rng, lambda k: self.owners[k] == pid)
        self._drain_events()

    def cmd_clock(self, pid, msg):
        """What time is it? Asked a few times so browsers can agree on the start signal."""
        c = msg.get("c")
        if isinstance(c, (int, float)) and not isinstance(c, bool) and abs(c) < 1e15:
            self._emit({"type": "clock", "c": c, "s": self.clock() * 1000, "to": [pid]})

    def cmd_here(self, pid, msg):
        """The tab went into the background, or came back."""
        self._player(pid)
        if msg.get("on"):
            self.heard[pid] = self.clock()
            self.asleep.discard(pid)
        else:
            self.asleep.add(pid)
        if self.live:
            self._assign()

    def cmd_loaded(self, pid, msg):
        m = self.match
        if self.live and m.phase == "load" and msg.get("heat") == m.heat and pid not in m.loaded:
            m.loaded.add(pid)
            self._after_change()
            self._changed()

    def cmd_ready(self, pid, msg):
        m = self.match
        if self.live and m.phase == "results" and msg.get("heat") == m.heat and pid not in m.ready:
            m.ready.add(pid)
            self._after_change()
            self._changed()

    def cmd_car(self, pid, msg):
        p = self._player(pid)
        car, color = msg.get("car", p.car), msg.get("color", p.color)
        if car not in CARS or isinstance(color, bool) or not isinstance(color, int) or not 1 <= color <= COLOURS:
            raise GameError("That car isn't in the garage")
        if any(q.color == color for q in self.players.values() if q is not p):
            if not msg.get("gently"):
                raise GameError("Somebody already has that colour")
            color = p.color  # a remembered favourite that's taken today
        if (car, color) == (p.car, p.color):
            return
        p.car, p.color = car, color
        if self.live:
            self.match.dress(pid, car, color)
        self._changed()

    # ------------------------------------------------------------ MatchRoom hooks

    def _paint(self, p) -> None:
        taken = {q.color for q in self.players.values() if q is not p}
        if p.color < 1 or p.color in taken:
            p.color = next((c for c in range(1, COLOURS + 1) if c not in taken), 1)

    def programme(self) -> list[str]:
        s = self.settings
        n = s["heats"]
        order = [k for k in CIRCUITS]
        self.rng.shuffle(order)
        pick = TRACK_CHOICE[s["track"]]
        out = []
        for i in range(n):
            battle = s["mode"] == 1 or (s["mode"] == 2 and (i % 3 == 1 if n > 1 else False))
            races = sum(1 for x in out if x in CIRCUITS)
            out.append("wheel" if battle else pick if pick in CIRCUITS else order[races % len(order)])
        return out

    def new_match(self, players):
        s = self.settings
        self.paused_at = None
        self.go_at = self.clock()
        game = Game.start([{"pid": p.id, "car": p.car, "color": p.color} for p in players], programme=self.programme(), laps=s["laps"],
                          fill=s["robots"], secs=s["secs"], cards=s["cards"], rng=self.rng)
        self.match = game
        self.owners = []
        self._new_heat()
        return game

    def started_text(self) -> str:
        m = self.match
        n = len(m.programme)
        robots = sum(1 for c in m.karts if c["id"].startswith("bot:"))
        return f"{n} {'heat' if n == 1 else 'heats'} · {len(m.karts)} karts" + (f" ({robots} {'robot' if robots == 1 else 'robots'})" if robots else "")

    def match_winners(self, m) -> list:
        return [p for p in (m.winners if m else []) if p in self.players]

    def win_text(self, winners: list) -> str | None:
        m = self.match
        if m is None or not m.winners:
            return None
        names = " and ".join(self._who(w) for w in m.winners)
        points = m.table()[0]["points"]
        return f"🏆 {names} {'tie for' if len(m.winners) > 1 else 'wins'} the grand prix with {points} points!"

    def on_join(self, p, adopted: bool = False) -> None:
        self._paint(p)
        if adopted:
            return
        if self.live:
            self.match.add(p.id, p.car, p.color)
            self._log(f"{p.name} pulled into the pits and drives from the next heat", kind="join", pid=p.id)
        else:
            self._log(f"{p.name} rolled up", kind="join", pid=p.id)

    def on_connect(self, p) -> None:
        super().on_connect(p)
        self.asleep.discard(p.id)
        self.heard[p.id] = self.clock()
        if self.live:
            if not self.match.has_player(p.id):
                self.match.add(p.id, p.car, p.color)
            self._assign()

    def on_disconnect(self, p) -> None:
        if self.live:
            self._assign()  # the robots can't wait; the player's own kart gets a moment

    def on_leave(self, p, kicked: bool) -> bool:
        out = super().on_leave(p, kicked)
        self.asleep.add(p.id)
        if self.live:
            self._assign()
        return out

    def _remove(self, p) -> None:
        super()._remove(p)
        self.asleep.discard(p.id)
        self.heard.pop(p.id, None)

    def match_player_view(self, p, playing: bool) -> dict:
        return {"car": p.car, "color": p.color}

    def settings_changed(self, old: dict, new: dict) -> None:
        if self.live and new != old:
            self._log("New settings apply from the next grand prix", kind="system")

    # ------------------------------------------------------------ views

    def game_view(self, pid, view: dict) -> None:
        super().game_view(pid, view)
        m = self.match
        v = view.get("match")
        if v is None:
            return
        now = self.clock()
        start = now + LOAD_SECONDS + GRID_SECONDS if m.phase == "load" else self.go_at  # still loading: no start signal yet
        v["go_at"] = int((start + (now - self.paused_at if self.paused_at is not None else 0)) * 1000)
        v["limit"] = self.phase_seconds("race")
        v["ends"] = round(self.closing_at, 1) if self.closing_at else None
        v["poses"] = {str(k): t for k, t in self.poses.items()}
        for k, row in enumerate(v["karts"]):
            row["owner"] = self.owners[k] if k < len(self.owners) else None
            row["turn"] = self.turns[k] if k < len(self.turns) else 0
            row["name"] = row["name"] or self._name(row["pid"])
        for row in v["table"]:
            row["name"] = row["name"] or self._name(row["pid"])

    # ------------------------------------------------------------ after a restart

    def on_restore(self, now: float) -> None:
        self._turn_key = None
        m = self.match
        self.paused = False
        self.paused_at = None
        self.go_at = now
        if self.status != "playing" or m is None:
            return
        if m.phase == "over":
            self._finish()
            return
        if m.phase != "results":
            m.restart_heat(self.rng)
            self._log("The server restarted, so this heat starts again", kind="system")
        self.owners = []
        self._new_heat()
        self._sync_timers()
