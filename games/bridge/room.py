"""A bridge table: four seats, robots in the empty ones, Chicago scoring.

The turn clock, away players (a robot plays for them), the pause between
deals, the scoreboard and persistence come from ``MatchRoom``. This class
adds the compass seats (who sits North, East, South, West), the teaching
hints, and the bid / card moves.
"""
from __future__ import annotations

from dataclasses import dataclass

from felt.match_room import MatchPlayer, MatchRoom
from felt.room import GameError, as_int

from .engine import BridgeError, Match, bot_id, is_bot
from .rules import SEAT_NAMES, side

SEAT_ORDER = (2, 0, 3, 1)  # South, North, West, East: the first two people are partners
DEAL_PAUSE = 12.0  # all four hands stay up this long after a deal (the host can pause to study them)
PASSED_OUT_PAUSE = 3.5

DEFAULT_SETTINGS = {
    "deals": 4,
    "turn_seconds": 90,
    "teach": True,
}

_SCHEMA = {
    "deals": (1, 16, "Deals per game"),
    "turn_seconds": (0, 600, "Turn timer"),
    "teach": bool,
}


@dataclass
class Player(MatchPlayer):
    compass: int | None = None  # 0 N, 1 E, 2 S, 3 W — None: watching


class Room(MatchRoom):
    GAME = "bridge"
    TITLE = "Bridge"
    MAX_PLAYERS = 10
    MIN_PLAYERS = 1
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Player = Player
    Engine = Match
    ENGINE_ERRORS = (BridgeError,)
    LEFT_TEXT = "{name} left — a robot takes the seat"
    BOT_DELAY = 1.1

    # ------------------------------------------------------------ names & seats

    def _name(self, pid) -> str:
        if is_bot(pid):
            return f"Robot {SEAT_NAMES[int(pid[4:])]}"
        return super()._name(pid)

    def seat_map(self) -> list:
        """Who sits where right now (player id, robot id, or None for an empty seat)."""
        if self.status == "playing" and self.match is not None:
            return list(self.match.seat_ids)
        out = [None, None, None, None]
        for p in self.players.values():
            if p.compass is not None and out[p.compass] is None:
                out[p.compass] = p.id
        return out

    def _auto_seat(self, p) -> None:
        taken = {q.compass for q in self.players.values() if q is not p and q.compass is not None}
        for s in SEAT_ORDER:
            if s not in taken:
                p.compass = s
                self._log(f"{p.name} sits {SEAT_NAMES[s]}", kind="join", pid=p.id)
                return
        p.compass = None

    def on_join(self, p, adopted: bool = False) -> None:
        super().on_join(p, adopted)
        if self.status != "playing":
            self._auto_seat(p)

    def cmd_sit(self, pid, msg):
        p = self._player(pid)
        seat = as_int(msg.get("seat"), "Seat")
        if not 0 <= seat <= 3:
            raise GameError("Pick North, East, South or West")
        if self.status == "playing" and self.match is not None:
            m = self.match
            if not (m.between() or m.phase == "over"):
                raise GameError("You can change seats between deals")
            occupant = m.seat_ids[seat]
            if occupant != pid and not is_bot(occupant):
                raise GameError(f"{self._name(occupant)} is sitting {SEAT_NAMES[seat]}")
            m.sit(pid, seat)
        else:
            if any(q.compass == seat and q.id != pid for q in self.players.values()):
                raise GameError(f"{SEAT_NAMES[seat]} is taken")
        p.compass = seat
        self._log(f"{p.name} sits {SEAT_NAMES[seat]}", kind="join", pid=pid)
        self._sync_timers()
        self._changed()

    def cmd_stand(self, pid, msg):
        p = self._player(pid)
        if p.compass is None:
            return
        p.compass = None
        if self.status == "playing" and self.match is not None and self.match.seat_of(pid) is not None:
            self.match.remove(pid)
            self._log(f"{p.name} stands up — a robot takes the seat", kind="system", pid=pid)
            self._after_change()
        else:
            self._log(f"{p.name} is watching", kind="system", pid=pid)
        self._changed()

    # ------------------------------------------------------------ MatchRoom hooks

    def participants(self, seated: list) -> list:
        return [p for p in seated if p.compass is not None]

    def new_match(self, players):
        ids = [bot_id(i) for i in range(4)]
        for p in players:
            if p.compass is not None:
                ids[p.compass] = p.id
        if all(is_bot(x) for x in ids):
            raise GameError("Take a seat at the table first")
        return Match.start(ids, deals=self.settings["deals"], rng=self.rng)

    def started_text(self) -> str:
        m = self.match
        seats = ", ".join(f"{SEAT_NAMES[i][0]}: {self._name(p)}" for i, p in enumerate(m.seat_ids))
        return f"{m.deals} deal{'s' if m.deals != 1 else ''} · {seats}"

    def between_delay(self) -> float:
        d = self.match.deal
        return PASSED_OUT_PAUSE if d.result and d.result.get("passed") else DEAL_PAUSE

    def match_winners(self, m) -> list:
        if not m or m.winner_side is None:
            return []
        return [p for i, p in enumerate(m.seat_ids) if side(i) == m.winner_side and not is_bot(p)]

    def win_text(self, winners: list) -> str | None:
        m = self.match
        if not m or not m.history:
            return None
        ns, ew = m.totals
        if m.winner_side is None:
            return f"Game {self.game_no} is a tie at {ns:,} each" if len(m.history) >= m.deals and ns == ew else None
        team = "North–South" if m.winner_side == 0 else "East–West"
        hi, lo = max(ns, ew), min(ns, ew)
        tail = "" if winners else " — the robots take this one"
        return f"🏆 {team} win game {self.game_no}, {hi:,} to {lo:,}{tail}"

    def match_player_view(self, p, playing: bool) -> dict:
        return {"compass": p.compass}

    def settings_changed(self, old: dict, new: dict) -> None:
        super().settings_changed(old, new)
        if new["deals"] != old["deals"]:
            later = " (from the next game)" if self.live else ""
            self._log(f"Games are {new['deals']} deals long{later}", kind="system")
        if new["teach"] != old["teach"]:
            self._log("Teaching hints " + ("on" if new["teach"] else "off"), kind="system")

    def room_view(self) -> dict:
        out = super().room_view()
        out["seats"] = self.seat_map()
        out["seat_names"] = {p: self._name(p) for p in self.seat_map() if p}
        return out

    def game_view(self, pid, view: dict) -> None:
        super().game_view(pid, view)
        if self.settings["teach"] and view.get("legal") and self.match is not None:
            try:
                view["hint"] = self.match.hint(pid)
            except Exception:
                pass

    # ----------------------------------------------------------- moves

    def cmd_call(self, pid, msg):
        call = msg.get("call")
        if not isinstance(call, str) or len(call) > 3:
            raise GameError("That's not a call")
        self.move(pid, msg, lambda m: m.call(pid, call))

    def cmd_play(self, pid, msg):
        card = msg.get("card")
        if not isinstance(card, str) or len(card) != 2:
            raise GameError("Pick a card")
        self.move(pid, msg, lambda m: m.play(pid, card))
