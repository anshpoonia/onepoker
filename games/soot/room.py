"""A Soot table.

``MatchRoom`` supplies the turn clock (every move restarts it), the scoreboard, pausing
and persistence. This class adds the lobby (houses and robots), the pace robots play at,
seats changing hands when people leave or arrive, a freeze while nobody is around, exact
bills for whoever is choosing, and save files for games that outlast an evening.
"""
from __future__ import annotations

import re

from felt.match_room import MatchPlayer, MatchRoom
from felt.room import GameError, as_int

from .engine import Game, SootError
from .rules import ERAS, HOUSES
from .saves import MAX_ENCODED, MAX_PARTS, PART_CHARS, check_save, decode_upload, filename, load_game, make_save

ROBOT_NAMES = ("Augusta", "Barnaby", "Clement", "Dorothea", "Edmund", "Florence")
_UPLOAD_ID = re.compile(r"[A-Za-z0-9]{1,16}")
_B64 = re.compile(r"[A-Za-z0-9+/=]*")

DEFAULT_SETTINGS = {"robots": 0, "skill": 1, "turn_seconds": 180}
_SCHEMA = {
    "robots": (0, 3, "Robots"),
    "skill": (0, 2, "Robot skill"),
    "turn_seconds": (0, 600, "Turn timer"),
}
# How long a robot takes over each kind of move, so people can follow what it does.
PACE = {"act": 1.5, "done": 0.35}

Player = MatchPlayer


def when(g: Game) -> str:
    return f"round {g.round_no} of {ERAS[g.era].lower()}"


class Room(MatchRoom):
    GAME = "soot"
    TITLE = "Soot"
    MAX_PLAYERS = 4
    MIN_PLAYERS = 1
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Engine = Game
    ENGINE_ERRORS = (SootError,)
    LEFT_TEXT = "{name} left. A robot runs their house now"
    PRESENCE_GRACE = 45.0
    IDLE_TTL = 3 * 86400  # a frozen game waits a few days for its players (while the server stays up)

    def setup(self) -> None:
        super().setup()
        self.picks: dict[str, str] = {}  # who has chosen which house
        self.robots: dict[str, str] = {}  # robot seats in this game: id -> name
        self.idle = False
        self.saved: dict | None = None  # a loaded save waiting in the lobby: {"doc", "info"}
        self.claims: dict[str, str] = {}  # seat in the save -> player here
        self.last_saved: str | None = None
        self.resumed_from: str | None = None
        self._upload: dict | None = None

    def _name(self, pid) -> str:
        return self.robots.get(pid) or super()._name(pid)

    # ------------------------------------------------------------ a new game

    def _robots(self, n: int, players) -> None:
        names = [x for x in ROBOT_NAMES if x.lower() not in {p.name.lower() for p in players}]
        self.rng.shuffle(names)
        self.robots = {f"b07{k:05x}": names[k] for k in range(n)}

    def new_match(self, players):
        if self.saved:
            return self._resume(players)
        s = self.settings
        n = min(s["robots"], self.MAX_PLAYERS - len(players))
        if len(players) + n < 2:
            raise GameError("Add a robot, or wait for a friend")
        self.resumed_from = self.last_saved = None
        self._robots(n, players)
        ids = [p.id for p in players] + list(self.robots)
        try:
            return Game.start(ids, rng=self.rng, bots={b: s["skill"] for b in self.robots}, houses=self.picks)
        except SootError as e:
            raise GameError(str(e)) from None

    def _resume(self, players):
        here = {p.id for p in players}
        claims = {seat: pid for seat, pid in self.claims.items() if pid in here}
        if not claims:
            raise GameError("Someone has to claim a house in the saved game first")
        g = load_game(self.saved["doc"]["game"])
        g._rng = self.rng
        seats = list(g.order)
        self._robots(len(seats) - len(claims), players)
        spare, skill = list(self.robots), self.settings["skill"]
        # new names for everybody first, so an old id can't clash with somebody in this room
        for k, seat in enumerate(seats):
            g.rename(seat, f"tmp{k:05x}")
        g.bots = {f"tmp{k:05x}": g.bots.get(f"tmp{k:05x}", skill) for k in range(len(seats))}
        g.gone = []
        for k, seat in enumerate(seats):
            if seat in claims:
                g.take_over(f"tmp{k:05x}", claims[seat])
            else:
                g.rename(f"tmp{k:05x}", spare.pop(0))
        g.log = []
        self.resumed_from, self.last_saved = when(g), None
        self.saved, self.claims = None, {}
        self.picks = {p: g.seats[p].house for p in g.order if p in here}
        return g

    def started_text(self) -> str:
        m = self.match
        if self.resumed_from:
            return f"carrying on a saved game from {self.resumed_from}"
        return f"{len(m.order)} houses, {m.rounds} rounds in each age"

    def win_text(self, winners: list) -> str | None:
        return None  # the engine announces it, robots included

    def participants(self, seated: list) -> list:
        return [p for p in seated if self.match.has_player(p.id)]

    def match_player_view(self, p, playing: bool) -> dict:
        return {"house": self.picks.get(p.id)}

    def departure(self, p) -> tuple[dict, str]:
        self.picks.pop(p.id, None)
        self.claims = {s: q for s, q in self.claims.items() if q != p.id}
        return super().departure(p)

    def settings_changed(self, old: dict, new: dict) -> None:
        super().settings_changed(old, new)
        if self.live and any(old[k] != new[k] for k in new if k != "turn_seconds"):
            self._log("The host changed the game settings (from the next game)", kind="system")

    # ------------------------------------------------------------ the clock

    @property
    def BOT_DELAY(self) -> float:  # noqa: N802 (a constant in MatchRoom)
        m = self.match
        pace = PACE["act" if m.left or m.todo or m.debts else "done"] if m else 1.0
        watching = m is None or any(m.is_playing(p) for p in self.players)
        return pace if watching else pace * 0.4  # only robots left: get on with it

    def _on_turn_timeout(self) -> None:
        if self.match is not None:  # somebody who's been away a while has a robot minding things until they're back
            self.match.minded = {p.id for p in self.players.values() if p.away}
        super()._on_turn_timeout()

    def _someone_here(self) -> bool:
        now = self.clock()
        return any(p.connected or (p.disconnected_at is not None and now - p.disconnected_at < self.PRESENCE_GRACE)
                   for p in self.players.values())

    def _sync_timers(self) -> None:
        was, self.idle = self.idle, False
        if self.live and not self.paused and not self._someone_here():
            # nobody is around: freeze the clock, exactly like a pause
            self.idle = self.paused = True
            try:
                super()._sync_timers()
            finally:
                self.paused = False
            self._clear_timer("empty")
            return
        if was:
            self._turn_key = None  # whoever comes back gets a full turn
        super()._sync_timers()
        if self.live and not any(p.connected for p in self.players.values()):
            self._set_timer("empty", self.PRESENCE_GRACE + 0.5, self._sync_timers)
        else:
            self._clear_timer("empty")

    def waiting_reason(self) -> str | None:
        return "Frozen until someone comes back" if self.idle and self.live else super().waiting_reason()

    # ------------------------------------------------------------ persistence

    def dump(self) -> dict:
        return {**super().dump(), "picks": self.picks, "robots": self.robots, "saved": self.saved, "claims": self.claims,
                "last_saved": self.last_saved, "resumed_from": self.resumed_from}

    def load(self, data: dict) -> None:
        self.robots = dict(data.get("robots") or {})
        self.picks = {p: k for p, k in (data.get("picks") or {}).items() if k in HOUSES}
        self.settings = {k: self.settings.get(k, v) for k, v in DEFAULT_SETTINGS.items()}
        try:
            super().load(data)
        except (SootError, KeyError, TypeError, ValueError, AttributeError):
            # a game from an older version can't go on: keep the room and its people
            self.match = None
            self.game_no = data.get("game_no", 0)
            if self.status in ("playing", "over"):
                self.status = "lobby"
                self._log("Soot was updated, so the game in progress was reset. Start a new one!", kind="system")
        saved = data.get("saved")
        try:
            self.saved = {"doc": saved["doc"], "info": check_save(saved["doc"])} if saved else None
        except (SootError, KeyError, TypeError):
            self.saved = None
        self.claims = dict(data.get("claims") or {}) if self.saved else {}
        self.last_saved, self.resumed_from = data.get("last_saved"), data.get("resumed_from")
        if self.match is not None:
            self.match._rng = self.rng

    # ------------------------------------------------------------ lobby

    def cmd_house(self, pid, msg):
        if self.status == "playing":
            raise GameError("Pick your house before the game starts")
        k = msg.get("house")
        if k is None:
            self.picks.pop(pid, None)
        else:
            if not isinstance(k, str) or k not in HOUSES:
                raise GameError("There's no such house")
            if any(v == k and p != pid and p in self.players for p, v in self.picks.items()):
                raise GameError(f"Somebody is already running {HOUSES[k][0]}")
            self.picks = {p: v for p, v in self.picks.items() if v != k or p == pid}
            self.picks[pid] = k
        self._changed()

    def cmd_takeover(self, pid, msg):
        """Someone watching steps in for a robot."""
        p = self._player(pid)
        seat = msg.get("seat")
        if not self.live:
            raise GameError("There's no game running", "stale")
        try:
            self.match.take_over(seat, pid)
        except SootError as e:
            raise GameError(str(e)) from None
        self.robots.pop(seat, None)
        self.picks[pid] = self.match.seats[pid].house
        p.away, p.missed = None, 0
        p.played += 1
        self._log(f"{p.name} now runs {HOUSES[self.picks[pid]][0]}", kind="join", pid=pid)
        self._turn_key = None
        self._after_change()
        self._changed()

    # ------------------------------------------------------------ moves

    def cmd_build(self, pid, msg):
        self.move(pid, msg, lambda m: m.build(pid, msg.get("card"), msg.get("works"), msg.get("at"), msg.get("src")))

    def cmd_link(self, pid, msg):
        self.move(pid, msg, lambda m: m.link(pid, msg.get("card"), msg.get("ways"), msg.get("src")))

    def cmd_develop(self, pid, msg):
        self.move(pid, msg, lambda m: m.develop(pid, msg.get("card"), msg.get("works"), msg.get("src")))

    def cmd_favour(self, pid, msg):
        self.move(pid, msg, lambda m: m.favour(pid, msg.get("works")))

    def cmd_sell(self, pid, msg):
        self.move(pid, msg, lambda m: m.sell(pid, msg.get("card"), msg.get("at"), msg.get("stall"), msg.get("src")))

    def cmd_loan(self, pid, msg):
        self.move(pid, msg, lambda m: m.loan(pid, msg.get("card")))

    def cmd_scout(self, pid, msg):
        self.move(pid, msg, lambda m: m.scout(pid, msg.get("cards")))

    def cmd_rest(self, pid, msg):
        self.move(pid, msg, lambda m: m.rest(pid, msg.get("card")))

    def cmd_liquidate(self, pid, msg):
        self.move(pid, msg, lambda m: m.liquidate(pid, msg.get("at")))

    def cmd_undo(self, pid, msg):
        self.move(pid, msg, lambda m: m.undo(pid))

    def cmd_done(self, pid, msg):
        self.move(pid, msg, lambda m: m.done(pid))

    def cmd_ask(self, pid, msg):
        """What would this cost, exactly? Nothing changes, and only the one who asked hears the answer."""
        m = self._stale_guard(msg)
        key = msg.get("key")
        if not isinstance(key, str) or len(key) > 60:
            raise GameError("There's nothing to add up")
        try:
            bill = m.quote(pid, msg)
        except SootError as e:
            bill = {"no": str(e)}
        self._emit({"type": "bill", "key": key, "seq": m.seq, "bill": bill, "to": [pid]})

    # ------------------------------------------------------------ save & load

    def cmd_save(self, pid, msg):
        self._require_host(pid)
        if not self.live:
            raise GameError("There's no game running to save")
        try:
            doc = make_save(self.code, self.match, {p: self._name(p) for p in self.match.order})
        except SootError as e:
            raise GameError(str(e)) from None
        self.last_saved = when(self.match)
        self._emit({"type": "save", "file": doc, "name": filename(doc), "to": [pid]})
        self._log(f"💾 {self._name(pid)} saved the game ({self.last_saved})", kind="system")
        self._changed()

    def cmd_loadpart(self, pid, msg):
        """One piece of an uploaded save (the server takes at most 8 KB per message)."""
        self._require_host(pid)
        if self.status == "playing":
            raise GameError("End the current game before loading a save")
        uid, data = msg.get("id"), msg.get("data")
        of, n = as_int(msg.get("of"), "Part count"), as_int(msg.get("n"), "Part")
        if not (isinstance(uid, str) and _UPLOAD_ID.fullmatch(uid) and isinstance(data, str) and len(data) <= PART_CHARS
                and _B64.fullmatch(data)):
            raise GameError("The upload got scrambled. Try again")
        if not (1 <= of <= MAX_PARTS and 0 <= n < of):
            raise GameError("That file is too big to be a Soot save")
        up = self._upload
        if not up or (up["id"], up["of"], up["pid"]) != (uid, of, pid):
            up = self._upload = {"id": uid, "of": of, "pid": pid, "gz": bool(msg.get("gz")), "parts": {}}
        up["parts"][n] = data
        if sum(map(len, up["parts"].values())) > MAX_ENCODED:
            self._upload = None
            raise GameError("That file is too big to be a Soot save")
        if len(up["parts"]) < of:
            return
        self._upload = None
        try:
            doc = decode_upload([up["parts"][k] for k in range(of)], up["gz"])
            info = check_save(doc)
        except SootError as e:
            raise GameError(str(e)) from None
        self.saved, self.claims = {"doc": doc, "info": info}, {}
        for h in info["seats"]:  # friends usually come back under the same names
            p = next((q for q in self.players.values() if q.name.lower() == h["name"].lower() and q.id not in self.claims.values()), None)
            if p and h["human"]:
                self.claims[h["id"]] = p.id
        self._log(f"📂 {self._name(pid)} loaded a saved game ({info['when']}). Claim your house", kind="system")
        self._changed()

    def cmd_claim(self, pid, msg):
        if self.status == "playing" or not self.saved:
            raise GameError("There's no saved game to join")
        seat = msg.get("seat")
        rest = {s: p for s, p in self.claims.items() if p != pid}
        if seat is not None:
            if not isinstance(seat, str) or seat not in {h["id"] for h in self.saved["info"]["seats"]}:
                raise GameError("Pick a house from the saved game")
            if seat in rest:
                raise GameError(f"{self._name(rest[seat])} already claimed that house")
            rest[seat] = pid
        self.claims = rest
        self._changed()

    def cmd_dropsave(self, pid, msg):
        self._require_host(pid)
        self.saved, self.claims = None, {}
        self._changed()

    # ------------------------------------------------------------ views

    def room_view(self) -> dict:
        return {**super().room_view(), "picks": dict(self.picks), "robots": dict(self.robots), "idle": self.idle, "last_saved": self.last_saved,
                "save": {**self.saved["info"], "claims": dict(self.claims)} if self.saved else None}


assert len(HOUSES) == Room.MAX_PLAYERS
