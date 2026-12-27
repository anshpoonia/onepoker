"""A Marshal table.

``MatchRoom`` supplies the turn clock (every move restarts it), the scoreboard, pausing
and persistence. This class adds the lobby (colours and robots), the pace robots play
at, armies changing hands when people leave or arrive, and a freeze while nobody is
around, so a long game is still there when you come back.
"""
from __future__ import annotations

from felt.match_room import MatchPlayer, MatchRoom
from felt.room import GameError, as_int

from .engine import GOALS, SETUPS, Game, MarshalError

COLOURS = 6
ROBOT_NAMES = ("Aurelia", "Bertrand", "Cosima", "Dragan", "Eleni", "Fergus", "Ginevra", "Hakon")
CHUNKS = (1, 3, 5)

DEFAULT_SETTINGS = {
    "goal": 0, "setup": 0, "chunk": 1, "robots": 0, "skill": 1, "turn_seconds": 90, "rounds": 0,
    "rising": True, "linked": False, "defence": False,
}
_SCHEMA = {
    "goal": (0, len(GOALS) - 1, "Goal"),
    "setup": (0, len(SETUPS) - 1, "Setup"),
    "chunk": (1, 5, "Armies placed at a time"),
    "robots": (0, 5, "Robots"),
    "skill": (0, 2, "Robot skill"),
    "turn_seconds": (0, 600, "Turn timer"),
    "rounds": (0, 60, "Round limit"),
    "rising": bool,
    "linked": bool,
    "defence": bool,
}
# How long a robot takes over each kind of move, so people can follow the war.
PACE = {"claim": 0.5, "place": 0.45, "capital": 0.6, "reinforce": 1.0, "attack": 1.7, "occupy": 0.7, "fortify": 1.0}

Player = MatchPlayer


class Room(MatchRoom):
    GAME = "marshal"
    TITLE = "Marshal"
    MAX_PLAYERS = 6
    MIN_PLAYERS = 1
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Engine = Game
    ENGINE_ERRORS = (MarshalError,)
    LEFT_TEXT = "{name} left. A robot leads their army now"
    PRESENCE_GRACE = 45.0
    IDLE_TTL = 3 * 86400  # a frozen game waits a few days for its players (while the server stays up)

    @classmethod
    def validate_settings(cls, settings: dict) -> None:
        super().validate_settings(settings)
        if settings["chunk"] not in CHUNKS:
            raise GameError("Place 1, 3 or 5 armies at a time")
        if 0 < settings["rounds"] < 5:
            raise GameError("A round limit has to be at least 5 (or 0 for none)")

    def setup(self) -> None:
        super().setup()
        self.colours: dict[str, int] = {}  # everyone's colour, robots included
        self.robots: dict[str, str] = {}  # robot seats in this game: id -> name
        self.idle = False

    def _name(self, pid) -> str:
        return self.robots.get(pid) or super()._name(pid)

    # ------------------------------------------------------------ a new game

    def new_match(self, players):
        s = self.settings
        n = min(s["robots"], self.MAX_PLAYERS - len(players))
        if len(players) + n < 2:
            raise GameError("Add a robot, or wait for a friend")
        names = [x for x in ROBOT_NAMES if x.lower() not in {p.name.lower() for p in players}]
        self.rng.shuffle(names)
        self.robots = {f"b07{k:05x}": names[k] for k in range(n)}
        ids = [p.id for p in players] + list(self.robots)
        self.rng.shuffle(ids)
        self._share_colours(ids)
        try:
            return Game.start(ids, rng=self.rng, bots={b: s["skill"] for b in self.robots}, goal=GOALS[s["goal"]],
                              setup=SETUPS[s["setup"]], chunk=s["chunk"], rising=s["rising"], linked=s["linked"],
                              choose_defence=s["defence"], rounds=s["rounds"])
        except MarshalError as e:
            raise GameError(str(e)) from None

    def _share_colours(self, ids) -> None:
        """People keep the colour they picked; everyone else gets one that's left."""
        self.colours = {p: c for p, c in self.colours.items() if p in ids and p in self.players}
        for p in sorted(ids, key=lambda p: p in self.robots):
            if p not in self.colours:
                self.colours[p] = next(c for c in range(COLOURS) if c not in self.colours.values())

    def started_text(self) -> str:
        m = self.match
        goal = {"world": "world conquest", "missions": "secret missions", "capitals": "capitals"}[m.goal]
        return f"{len(m.order)} armies · {goal}" + (f" · {m.rounds} rounds" if m.rounds else "")

    def win_text(self, winners: list) -> str | None:
        return None  # the engine announces it, robots included

    def participants(self, seated: list) -> list:
        return [p for p in seated if self.match.has_player(p.id)]

    def match_player_view(self, p, playing: bool) -> dict:
        return {"colour": self.colours.get(p.id)}

    def departure(self, p) -> tuple[dict, str]:
        if not (self.live and self.match.has_player(p.id)):
            self.colours.pop(p.id, None)
        return super().departure(p)

    def settings_changed(self, old: dict, new: dict) -> None:
        super().settings_changed(old, new)
        later = " (from the next game)" if self.live else ""
        if self.live and any(old[k] != new[k] for k in new if k != "turn_seconds"):
            self._log(f"The host changed the game settings{later}", kind="system")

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
        return {**super().dump(), "colours": self.colours, "robots": self.robots}

    def load(self, data: dict) -> None:
        self.robots = dict(data.get("robots") or {})
        self.colours = {p: c for p, c in (data.get("colours") or {}).items() if c in range(COLOURS)}
        self.settings = {k: self.settings.get(k, v) for k, v in DEFAULT_SETTINGS.items()}
        try:
            super().load(data)
        except (MarshalError, KeyError, TypeError, ValueError):
            # a game from an older version can't go on: keep the room and its people
            self.match = None
            self.game_no = data.get("game_no", 0)
            if self.status in ("playing", "over"):
                self.status = "lobby"
                self._log("Marshal was updated, so the game in progress was reset. Start a new one!", kind="system")
        if self.match is not None:
            self.match._rng = self.rng

    # ------------------------------------------------------------ lobby

    def cmd_colour(self, pid, msg):
        if self.status == "playing":
            raise GameError("Pick your colour before the game starts")
        c = msg.get("colour")
        if c is None:
            self.colours.pop(pid, None)
        else:
            c = as_int(c, "Colour")
            if not 0 <= c < COLOURS:
                raise GameError("Unknown colour")
            if any(v == c and p != pid and p in self.players for p, v in self.colours.items()):
                raise GameError("Someone already has that colour")
            self.colours = {p: v for p, v in self.colours.items() if v != c or p == pid}
            self.colours[pid] = c
        self._changed()

    def cmd_takeover(self, pid, msg):
        """Someone watching steps in for a robot."""
        p = self._player(pid)
        seat = msg.get("seat")
        if not self.live:
            raise GameError("There's no game running", "stale")
        was = self._name(seat) if isinstance(seat, str) else ""
        try:
            self.match.take_over(seat, pid)
        except MarshalError as e:
            raise GameError(str(e)) from None
        self.robots.pop(seat, None)
        colour = self.colours.pop(seat, None)
        if colour is not None:
            self.colours[pid] = colour
        p.away, p.missed = None, 0
        p.played += 1
        self._log(f"{p.name} takes command of {was}'s army", kind="join", pid=pid)
        self._turn_key = None
        self._after_change()
        self._changed()

    # ------------------------------------------------------------ moves

    def cmd_claim(self, pid, msg):
        self.move(pid, msg, lambda m: m.claim(pid, msg.get("at")))

    def cmd_place(self, pid, msg):
        self.move(pid, msg, lambda m: m.place(pid, msg.get("puts"), msg.get("neutral")))

    def cmd_capital(self, pid, msg):
        self.move(pid, msg, lambda m: m.pick_capital(pid, msg.get("at")))

    def cmd_trade(self, pid, msg):
        self.move(pid, msg, lambda m: m.trade(pid, msg.get("cards")))

    def cmd_deploy(self, pid, msg):
        self.move(pid, msg, lambda m: m.deploy(pid, msg.get("puts")))

    def cmd_attack(self, pid, msg):
        self.move(pid, msg, lambda m: m.attack(pid, msg.get("from"), msg.get("to"), msg.get("dice"), self.rng))

    def cmd_blitz(self, pid, msg):
        self.move(pid, msg, lambda m: m.blitz(pid, msg.get("from"), msg.get("to"), msg.get("keep", 1), self.rng))

    def cmd_defend(self, pid, msg):
        self.move(pid, msg, lambda m: m.defend(pid, msg.get("dice"), self.rng))

    def cmd_occupy(self, pid, msg):
        self.move(pid, msg, lambda m: m.occupy_with(pid, msg.get("n")))

    def cmd_stop(self, pid, msg):
        self.move(pid, msg, lambda m: m.stop_attacking(pid))

    def cmd_fortify(self, pid, msg):
        self.move(pid, msg, lambda m: m.fortify(pid, msg.get("from"), msg.get("to"), msg.get("n")))

    def cmd_endturn(self, pid, msg):
        self.move(pid, msg, lambda m: m.end_turn(pid))

    # ------------------------------------------------------------ views

    def room_view(self) -> dict:
        return {**super().room_view(), "colours": dict(self.colours), "robots": dict(self.robots), "idle": self.idle}
