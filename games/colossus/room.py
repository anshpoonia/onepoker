"""A Colossus table.

``MatchRoom`` supplies the turn clock (every move restarts it), the scoreboard, pausing
and persistence. This class adds the lobby (nations and robots), the pace robots play
at, seats changing hands when people leave or arrive, a freeze while nobody is around,
and save files for games that outlast an evening.
"""
from __future__ import annotations

import re

from felt.match_room import MatchPlayer, MatchRoom
from felt.room import GameError, as_int

from .engine import ColossusError, Game
from .rules import BOARDS, PEOPLES
from .saves import MAX_ENCODED, MAX_PARTS, PART_CHARS, check_save, decode_upload, filename, load_game, make_save

ROBOT_NAMES = ("Ottoline", "Barnaby", "Clementine", "Dashiell", "Effie", "Fitzroy", "Greta", "Horatio", "Isolde")
_UPLOAD_ID = re.compile(r"[A-Za-z0-9]{1,16}")
_B64 = re.compile(r"[A-Za-z0-9+/=]*")

DEFAULT_SETTINGS = {"robots": 0, "skill": 1, "turn_seconds": 120, "rounds": 0}
_SCHEMA = {
    "robots": (0, 5, "Robots"),
    "skill": (0, 2, "Robot skill"),
    "turn_seconds": (0, 600, "Turn timer"),
    "rounds": (0, 40, "Round limit"),
}
# How long a robot takes over each kind of move, so people can follow what it does.
PACE = {"pick": 1.3, "top": 0.9, "battle": 1.4, "meet": 2.0, "blueprint": 1.4, "gift": 1.2, "bottom": 1.3}

Player = MatchPlayer


class Room(MatchRoom):
    GAME = "colossus"
    TITLE = "Colossus"
    MAX_PLAYERS = 6
    MIN_PLAYERS = 1
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Engine = Game
    ENGINE_ERRORS = (ColossusError,)
    LEFT_TEXT = "{name} left. A robot leads their nation now"
    PRESENCE_GRACE = 45.0
    IDLE_TTL = 3 * 86400  # a frozen game waits a few days for its players (while the server stays up)

    @classmethod
    def validate_settings(cls, settings: dict) -> None:
        super().validate_settings(settings)
        if 0 < settings["rounds"] < 8:
            raise GameError("A round limit has to be at least 8 (or 0 for none)")

    def setup(self) -> None:
        super().setup()
        self.picks: dict[str, str] = {}  # who has chosen which people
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
            return Game.start(ids, rng=self.rng, bots={b: s["skill"] for b in self.robots}, peoples=self.picks, rounds=s["rounds"])
        except ColossusError as e:
            raise GameError(str(e)) from None

    def _resume(self, players):
        here = {p.id for p in players}
        claims = {seat: pid for seat, pid in self.claims.items() if pid in here}
        if not claims:
            raise GameError("Someone has to claim a nation in the saved game first")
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
        self.resumed_from, self.last_saved = g.round_no, None
        self.saved, self.claims = None, {}
        self.picks = {p: g.seats[p].people for p in g.order if p in here}
        return g

    def started_text(self) -> str:
        m = self.match
        if self.resumed_from:
            return f"carrying on from round {self.resumed_from} of a saved game"
        return f"{len(m.order)} nations" + (f" · {m.rounds} rounds at most" if m.rounds else "")

    def win_text(self, winners: list) -> str | None:
        return None  # the engine announces it, robots included

    def participants(self, seated: list) -> list:
        return [p for p in seated if self.match.has_player(p.id)]

    def match_player_view(self, p, playing: bool) -> dict:
        return {"people": self.picks.get(p.id)}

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
        pace = PACE.get(m.phase, 1.0) if m else 1.0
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
        self.picks = {p: k for p, k in (data.get("picks") or {}).items() if k in PEOPLES}
        self.settings = {k: self.settings.get(k, v) for k, v in DEFAULT_SETTINGS.items()}
        try:
            super().load(data)
        except (ColossusError, KeyError, TypeError, ValueError):
            # a game from an older version can't go on: keep the room and its people
            self.match = None
            self.game_no = data.get("game_no", 0)
            if self.status in ("playing", "over"):
                self.status = "lobby"
                self._log("Colossus was updated, so the game in progress was reset. Start a new one!", kind="system")
        saved = data.get("saved")
        try:
            self.saved = {"doc": saved["doc"], "info": check_save(saved["doc"])} if saved else None
        except (ColossusError, KeyError, TypeError):
            self.saved = None
        self.claims = dict(data.get("claims") or {}) if self.saved else {}
        self.last_saved, self.resumed_from = data.get("last_saved"), data.get("resumed_from")
        if self.match is not None:
            self.match._rng = self.rng

    # ------------------------------------------------------------ lobby

    def cmd_people(self, pid, msg):
        if self.status == "playing":
            raise GameError("Pick your nation before the game starts")
        k = msg.get("people")
        if k is None:
            self.picks.pop(pid, None)
        else:
            if not isinstance(k, str) or k not in PEOPLES:
                raise GameError("Unknown nation")
            if any(v == k and p != pid and p in self.players for p, v in self.picks.items()):
                raise GameError(f"Someone already leads the {PEOPLES[k]['name']}")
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
        except ColossusError as e:
            raise GameError(str(e)) from None
        self.robots.pop(seat, None)
        self.picks[pid] = self.match.seats[pid].people
        p.away, p.missed = None, 0
        p.played += 1
        self._log(f"{p.name} now leads the {PEOPLES[self.picks[pid]]['name']}", kind="join", pid=pid)
        self._turn_key = None
        self._after_change()
        self._changed()

    # ------------------------------------------------------------ moves

    def cmd_move(self, pid, msg):
        self.move(pid, msg, lambda m: m.move(pid, msg.get("unit"), msg.get("to"), msg.get("goods"), msg.get("riders")))

    def cmd_wages(self, pid, msg):
        self.move(pid, msg, lambda m: m.wages(pid))

    def cmd_drill(self, pid, msg):
        self.move(pid, msg, lambda m: m.drill(pid, msg.get("take")))

    def cmd_barter(self, pid, msg):
        self.move(pid, msg, lambda m: m.barter(pid, msg.get("take"), msg.get("goods"), msg.get("at")))

    def cmd_work(self, pid, msg):
        self.move(pid, msg, lambda m: m.work(pid, msg.get("at"), msg.get("hands")))

    def cmd_invent(self, pid, msg):
        self.move(pid, msg, lambda m: m.invent(pid, msg.get("goods"), msg.get("at")))

    def cmd_ride(self, pid, msg):
        self.move(pid, msg, lambda m: m.ride(pid))

    def cmd_refit(self, pid, msg):
        self.move(pid, msg, lambda m: m.refit(pid, msg.get("cog"), msg.get("onto"), msg.get("pay"), m.phase == "gift"))

    def cmd_raise(self, pid, msg):
        self.move(pid, msg, lambda m: m.raise_walker(pid, msg.get("at"), msg.get("talent"), msg.get("pay"), m.phase == "gift"))

    def cmd_build(self, pid, msg):
        self.move(pid, msg, lambda m: m.build(pid, msg.get("at"), msg.get("kind"), msg.get("pay"), m.phase == "gift"))

    def cmd_enlist(self, pid, msg):
        self.move(pid, msg, lambda m: m.enlist(pid, msg.get("onto"), msg.get("gift"), msg.get("pay"), m.phase == "gift"))

    def cmd_fight(self, pid, msg):
        # both sides choose at once, so the other's bid mustn't make this one look out of date
        def go(m):
            if not m.battle or m.battle["n"] != msg.get("n"):
                raise ColossusError("That battle is over")
            m.fight(pid, msg.get("might"), msg.get("cards"))
        self.move(pid, {}, go)

    def cmd_meet(self, pid, msg):
        self.move(pid, msg, lambda m: m.meet(pid, msg.get("option"), msg.get("goods")))

    def cmd_blueprint(self, pid, msg):
        self.move(pid, msg, lambda m: m.choose_blueprint(pid, msg.get("which")))

    def cmd_reveal(self, pid, msg):
        self.move(pid, msg, lambda m: m.reveal(pid, msg.get("which")))

    def cmd_skip(self, pid, msg):
        self.move(pid, msg, lambda m: m.skip(pid))

    def cmd_rest(self, pid, msg):
        self.move(pid, msg, lambda m: m.rest(pid, msg.get("col")))

    # ------------------------------------------------------------ save & load

    def cmd_save(self, pid, msg):
        self._require_host(pid)
        if not self.live:
            raise GameError("There's no game running to save")
        try:
            doc = make_save(self.code, self.match, {p: self._name(p) for p in self.match.order})
        except ColossusError as e:
            raise GameError(str(e)) from None
        self.last_saved = doc["game"]["round_no"]
        self._emit({"type": "save", "file": doc, "name": filename(doc), "to": [pid]})
        self._log(f"💾 {self._name(pid)} saved the game (round {self.last_saved})", kind="system")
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
            raise GameError("That file is too big to be a Colossus save")
        up = self._upload
        if not up or (up["id"], up["of"], up["pid"]) != (uid, of, pid):
            up = self._upload = {"id": uid, "of": of, "pid": pid, "gz": bool(msg.get("gz")), "parts": {}}
        up["parts"][n] = data
        if sum(map(len, up["parts"].values())) > MAX_ENCODED:
            self._upload = None
            raise GameError("That file is too big to be a Colossus save")
        if len(up["parts"]) < of:
            return
        self._upload = None
        try:
            doc = decode_upload([up["parts"][k] for k in range(of)], up["gz"])
            info = check_save(doc)
        except ColossusError as e:
            raise GameError(str(e)) from None
        self.saved, self.claims = {"doc": doc, "info": info}, {}
        for h in info["seats"]:  # friends usually come back under the same names
            p = next((q for q in self.players.values() if q.name.lower() == h["name"].lower() and q.id not in self.claims.values()), None)
            if p and h["human"]:
                self.claims[h["id"]] = p.id
        self._log(f"📂 {self._name(pid)} loaded a saved game (round {info['round']}). Claim your nation", kind="system")
        self._changed()

    def cmd_claim(self, pid, msg):
        if self.status == "playing" or not self.saved:
            raise GameError("There's no saved game to join")
        seat = msg.get("seat")
        rest = {s: p for s, p in self.claims.items() if p != pid}
        if seat is not None:
            if not isinstance(seat, str) or seat not in {h["id"] for h in self.saved["info"]["seats"]}:
                raise GameError("Pick a nation from the saved game")
            if seat in rest:
                raise GameError(f"{self._name(rest[seat])} already claimed that nation")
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


assert len(BOARDS) >= Room.MAX_PLAYERS and len(PEOPLES) >= Room.MAX_PLAYERS
