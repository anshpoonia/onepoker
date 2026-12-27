"""A Cairn table.

``MatchRoom`` supplies the turn clock (every move restarts it), the scoreboard, pausing
and persistence. This class adds the lobby (banners, stairs and robots), the pace robots play
at, seats changing hands when people leave or arrive, a freeze while nobody is around,
and save files for games that outlast an evening.
"""
from __future__ import annotations

import re

from felt.match_room import MatchPlayer, MatchRoom
from felt.room import GameError, as_int

from .engine import CairnError, Game
from .rules import BANNERS, START_GOODS
from .saves import MAX_ENCODED, MAX_PARTS, PART_CHARS, check_save, decode_upload, filename, load_game, make_save
from .world import DAYS, STAIRS

ROBOT_NAMES = ("Aurelia", "Benedikt", "Cosima", "Digby", "Esme", "Florian")
_UPLOAD_ID = re.compile(r"[A-Za-z0-9]{1,16}")
_B64 = re.compile(r"[A-Za-z0-9+/=]*")

DEFAULT_SETTINGS = {"robots": 0, "skill": 1, "turn_seconds": 120, "stair": 0}
_SCHEMA = {
    "robots": (0, 3, "Robots"),
    "skill": (0, 2, "Robot skill"),
    "turn_seconds": (0, 600, "Turn timer"),
    "stair": (0, len(STAIRS), "Stair"),
}
# How long a robot takes over each kind of move, so people can follow what it does.
PACE = {"act": 1.25, "step": 0.9, "done": 0.45}

Player = MatchPlayer


class Room(MatchRoom):
    GAME = "cairn"
    TITLE = "Cairn"
    MAX_PLAYERS = 4
    MIN_PLAYERS = 1
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Engine = Game
    ENGINE_ERRORS = (CairnError,)
    LEFT_TEXT = "{name} left. A robot leads their company now"
    PRESENCE_GRACE = 45.0
    IDLE_TTL = 3 * 86400  # a frozen game waits a few days for its players (while the server stays up)

    @classmethod
    def validate_settings(cls, settings: dict) -> None:
        super().validate_settings(settings)

    def setup(self) -> None:
        super().setup()
        self.picks: dict[str, str] = {}  # who has chosen which banner
        self.robots: dict[str, str] = {}  # robot seats in this game: id -> name
        self.idle = False
        self.saved: dict | None = None  # a loaded save waiting in the lobby: {"doc", "info"}
        self.claims: dict[str, str] = {}  # seat in the save -> player here
        self.last_saved: int | None = None
        self.resumed_from: int | None = None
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
            stair = list(STAIRS)[s["stair"] - 1] if s["stair"] else None  # 0: whichever turns up
            return Game.start(ids, rng=self.rng, bots={b: s["skill"] for b in self.robots}, banners=self.picks, stair=stair)
        except CairnError as e:
            raise GameError(str(e)) from None

    def _resume(self, players):
        here = {p.id for p in players}
        claims = {seat: pid for seat, pid in self.claims.items() if pid in here}
        if not claims:
            raise GameError("Someone has to claim a company in the saved game first")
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
        self.resumed_from, self.last_saved = g.day, None
        self.saved, self.claims = None, {}
        self.picks = {p: g.seats[p].banner for p in g.order if p in here}
        return g

    def started_text(self) -> str:
        m = self.match
        if self.resumed_from:
            return f"carrying on from day {self.resumed_from} of a saved game"
        return f"{len(m.order)} companies, {DAYS} days · {STAIRS[m.stair]['name']}"

    def win_text(self, winners: list) -> str | None:
        return None  # the engine announces it, robots included

    def participants(self, seated: list) -> list:
        return [p for p in seated if self.match.has_player(p.id)]

    def match_player_view(self, p, playing: bool) -> dict:
        return {"banner": self.picks.get(p.id)}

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
        pace = PACE["step" if m.todo else "done" if m.acted else "act"] if m else 1.0
        watching = m is None or any(m.is_playing(p) for p in self.players)
        return pace if watching else pace * 0.4  # only robots left: get on with it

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
        self.picks = {p: k for p, k in (data.get("picks") or {}).items() if k in BANNERS}
        self.settings = {k: self.settings.get(k, v) for k, v in DEFAULT_SETTINGS.items()}
        try:
            super().load(data)
        except (CairnError, KeyError, TypeError, ValueError, AttributeError):
            # a game from an older version can't go on: keep the room and its people
            self.match = None
            self.game_no = data.get("game_no", 0)
            if self.status in ("playing", "over"):
                self.status = "lobby"
                self._log("Cairn was updated, so the game in progress was reset. Start a new one!", kind="system")
        saved = data.get("saved")
        try:
            self.saved = {"doc": saved["doc"], "info": check_save(saved["doc"])} if saved else None
        except (CairnError, KeyError, TypeError):
            self.saved = None
        self.claims = dict(data.get("claims") or {}) if self.saved else {}
        self.last_saved, self.resumed_from = data.get("last_saved"), data.get("resumed_from")
        if self.match is not None:
            self.match._rng = self.rng

    # ------------------------------------------------------------ lobby

    def cmd_banner(self, pid, msg):
        if self.status == "playing":
            raise GameError("Pick your banner before the game starts")
        k = msg.get("banner")
        if k is None:
            self.picks.pop(pid, None)
        else:
            if not isinstance(k, str) or k not in BANNERS:
                raise GameError("Unknown banner")
            if any(v == k and p != pid and p in self.players for p, v in self.picks.items()):
                raise GameError(f"Someone already has the {BANNERS[k]}")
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
        except CairnError as e:
            raise GameError(str(e)) from None
        self.robots.pop(seat, None)
        self.picks[pid] = self.match.seats[pid].banner
        p.away, p.missed = None, 0
        p.played += 1
        self._log(f"{p.name} now leads the {BANNERS[self.picks[pid]]} Company", kind="join", pid=pid)
        self._turn_key = None
        self._after_change()
        self._changed()

    # ------------------------------------------------------------ moves

    def cmd_trek(self, pid, msg):
        self.move(pid, msg, lambda m: m.trek(pid, msg.get("site"), msg.get("cards")))

    def cmd_settle(self, pid, msg):
        self.move(pid, msg, lambda m: m.settle(pid, msg.get("site")))

    def cmd_buy(self, pid, msg):
        self.move(pid, msg, lambda m: m.buy(pid, msg.get("card")))

    def cmd_play(self, pid, msg):
        self.move(pid, msg, lambda m: m.play(pid, msg.get("card")))

    def cmd_study(self, pid, msg):
        self.move(pid, msg, lambda m: m.study(pid, msg.get("who"), msg.get("to")))

    def cmd_choose(self, pid, msg):
        self.move(pid, msg, lambda m: m.choose(pid, msg.get("pick"), msg.get("where")))

    def cmd_skip(self, pid, msg):
        self.move(pid, msg, lambda m: m.skip(pid))

    def cmd_use(self, pid, msg):
        self.move(pid, msg, lambda m: m.use(pid, msg.get("i")))

    def cmd_favour(self, pid, msg):
        self.move(pid, msg, lambda m: m.favour(pid, msg.get("i")))

    def cmd_hang(self, pid, msg):
        self.move(pid, msg, lambda m: m.hang(pid, msg.get("hook")))

    def cmd_undo(self, pid, msg):
        self.move(pid, msg, lambda m: m.undo(pid))

    def cmd_done(self, pid, msg):
        self.move(pid, msg, lambda m: m.done(pid))

    def cmd_finish(self, pid, msg):
        self.move(pid, msg, lambda m: m.finish(pid))

    # ------------------------------------------------------------ save & load

    def cmd_save(self, pid, msg):
        self._require_host(pid)
        if not self.live:
            raise GameError("There's no game running to save")
        try:
            doc = make_save(self.code, self.match, {p: self._name(p) for p in self.match.order})
        except CairnError as e:
            raise GameError(str(e)) from None
        self.last_saved = doc["game"]["day"]
        self._emit({"type": "save", "file": doc, "name": filename(doc), "to": [pid]})
        self._log(f"💾 {self._name(pid)} saved the game (day {self.last_saved})", kind="system")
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
            raise GameError("That file is too big to be a Cairn save")
        up = self._upload
        if not up or (up["id"], up["of"], up["pid"]) != (uid, of, pid):
            up = self._upload = {"id": uid, "of": of, "pid": pid, "gz": bool(msg.get("gz")), "parts": {}}
        up["parts"][n] = data
        if sum(map(len, up["parts"].values())) > MAX_ENCODED:
            self._upload = None
            raise GameError("That file is too big to be a Cairn save")
        if len(up["parts"]) < of:
            return
        self._upload = None
        try:
            doc = decode_upload([up["parts"][k] for k in range(of)], up["gz"])
            info = check_save(doc)
        except CairnError as e:
            raise GameError(str(e)) from None
        self.saved, self.claims = {"doc": doc, "info": info}, {}
        for h in info["seats"]:  # friends usually come back under the same names
            p = next((q for q in self.players.values() if q.name.lower() == h["name"].lower() and q.id not in self.claims.values()), None)
            if p and h["human"]:
                self.claims[h["id"]] = p.id
        self._log(f"📂 {self._name(pid)} loaded a saved game (day {info['day']}). Claim your banner", kind="system")
        self._changed()

    def cmd_claim(self, pid, msg):
        if self.status == "playing" or not self.saved:
            raise GameError("There's no saved game to join")
        seat = msg.get("seat")
        rest = {s: p for s, p in self.claims.items() if p != pid}
        if seat is not None:
            if not isinstance(seat, str) or seat not in {h["id"] for h in self.saved["info"]["seats"]}:
                raise GameError("Pick a banner from the saved game")
            if seat in rest:
                raise GameError(f"{self._name(rest[seat])} already claimed that banner")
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


assert len(BANNERS) == len(START_GOODS) == Room.MAX_PLAYERS
