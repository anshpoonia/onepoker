"""A Sâm table.

Turn clock, away players, scoreboard and persistence come from
``felt.match_room.MatchRoom``; ``felt.ready_room.ReadyRoom`` adds holds that end
early. This class knows the Sâm parts: settings, declaring, and play / pass.
"""
from __future__ import annotations

from felt.ready_room import ReadyRoom
from felt.room import GameError

from .engine import HAND, MAX_PLAYERS, Game, SamError

DECLARE_DELAY = 15.0  # seconds to look at your cards and declare Sâm
RESULT_DELAY = 14.0

DEFAULT_SETTINGS = {
    "hands": 10,
    "turn_seconds": 45,
    "hints": True,
    "strict_two": True,
    "block_rule": True,
    "instant": True,
    "low_run": False,
}

_SCHEMA = {
    "hands": (1, 50, "Hands per game"),
    "turn_seconds": (0, 600, "Turn timer"),
    "hints": bool,
    "strict_two": bool,
    "block_rule": bool,
    "instant": bool,
    "low_run": bool,
}
_RULES = {
    "strict_two": "No going out on a 2",
    "block_rule": "Block the last card or pay",
    "instant": "Instant wins",
    "low_run": "A-2-3 runs",
}


class Room(ReadyRoom):
    GAME = "sam"
    TITLE = "Sâm"
    MAX_PLAYERS = MAX_PLAYERS
    MIN_PLAYERS = 2
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Engine = Game
    ENGINE_ERRORS = (SamError,)
    LEFT_TEXT = "{name} left — their cards leave the hand"

    def new_match(self, players):
        rules = {k: self.settings[k] for k in ("hands", *_RULES)}
        return Game.start([(p.id, p.seat) for p in players], rng=self.rng, **rules)

    def started_text(self) -> str:
        return f"{len(self.match.players)} players · {self.match.hands} hand{'s' if self.match.hands != 1 else ''}"

    def between_delay(self) -> float:
        return DECLARE_DELAY if self.match.phase == "declare" else RESULT_DELAY

    def match_winners(self, m) -> list:
        return list(m.winners) if m else []

    def win_text(self, winners: list) -> str | None:
        if not winners:
            return None
        names = " and ".join(self._name(w) for w in winners)
        verb = "wins" if len(winners) == 1 else "share"
        return f"🏆 {names} {verb} game {self.game_no} with {self.match.player(winners[0]).points:+d} points!"

    def match_player_view(self, p, playing: bool) -> dict:
        seat = self.match.player(p.id) if playing else None
        return {"cards": len(seat.cards) if seat else None, "points": seat.points if seat else None}

    def settings_changed(self, old: dict, new: dict) -> None:
        super().settings_changed(old, new)
        later = " (from the next game)" if self.live else ""
        if new["hands"] != old["hands"]:
            self._log(f"Hands per game: {new['hands']}{later}", kind="system")
        for key, label in _RULES.items():
            if new[key] != old[key]:
                self._log(f"{label}: {'on' if new[key] else 'off'}{later}", kind="system")

    # ----------------------------------------------------------- moves

    def cmd_declare(self, pid, msg):
        sam = msg.get("sam")
        if not isinstance(sam, bool):
            raise GameError("Declare Sâm, or say no")
        self.hold_move(pid, msg, lambda g: g.declare(pid, sam))

    def cmd_play(self, pid, msg):
        cards = msg.get("cards")
        if (not isinstance(cards, list) or not 1 <= len(cards) <= HAND
                or any(not isinstance(c, str) or len(c) != 2 for c in cards)):
            raise GameError("Pick the cards you want to play")
        self.move(pid, msg, lambda g: g.play(pid, list(cards)))

    def cmd_pass(self, pid, msg):
        self.move(pid, msg, lambda g: g.pass_turn(pid))
