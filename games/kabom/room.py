"""A Kabom table.

Turn clock, away players, scoreboard and persistence come from
``felt.match_room.MatchRoom``; ``felt.ready_room.ReadyRoom`` adds holds that end
early. This class knows the Kabom parts: settings, turns, and the shouts
(MATCH, MINE) anyone can make at any moment without touching the turn clock.
"""
from __future__ import annotations

from felt.ready_room import ReadyRoom

from .engine import MAX_PLAYERS, Game, KabomError

HOLDS = {"memorize": 15.0, "lastcall": 6.0, "reveal": 18.0}

DEFAULT_SETTINGS = {"rounds": 3, "turn_seconds": 45, "penalty": 10}

_SCHEMA = {
    "rounds": (1, 20, "Rounds per game"),
    "turn_seconds": (0, 600, "Turn timer"),
    "penalty": (0, 50, "Penalty for a wrong call"),
}


class Room(ReadyRoom):
    GAME = "kabom"
    TITLE = "Kabom"
    MAX_PLAYERS = MAX_PLAYERS
    MIN_PLAYERS = 2
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Engine = Game
    ENGINE_ERRORS = (KabomError,)
    LEFT_TEXT = "{name} left — their cards leave the game"

    def new_match(self, players):
        return Game.start([(p.id, p.seat) for p in players], rng=self.rng, rounds=self.settings["rounds"],
                          penalty=self.settings["penalty"])

    def started_text(self) -> str:
        n = self.match.rounds
        return f"{len(self.match.players)} players · {n} round{'s' if n != 1 else ''} · lowest score wins"

    def between_delay(self) -> float:
        return HOLDS[self.match.phase]

    def match_winners(self, m) -> list:
        return list(m.winners) if m else []

    def win_text(self, winners: list) -> str | None:
        if not winners:
            return None
        names = " and ".join(self._name(w) for w in winners)
        verb = "wins" if len(winners) == 1 else "share"
        return f"🏆 {names} {verb} game {self.game_no} with {self.match.player(winners[0]).score} points!"

    def match_player_view(self, p, playing: bool) -> dict:
        seat = self.match.player(p.id) if playing else None
        return {"cards": len(seat.held()) if seat else None, "score": seat.score if seat else None}

    def settings_changed(self, old: dict, new: dict) -> None:
        super().settings_changed(old, new)
        later = " (from the next game)" if self.live else ""
        if new["rounds"] != old["rounds"]:
            self._log(f"Rounds per game: {new['rounds']}{later}", kind="system")
        if new["penalty"] != old["penalty"]:
            self._log(f"Penalty for a wrong call: {new['penalty']}{later}", kind="system")

    # ----------------------------------------------------------- your turn

    def cmd_draw(self, pid, msg):
        self.move(pid, msg, lambda g: g.draw(pid))

    def cmd_kabom(self, pid, msg):
        self.move(pid, msg, lambda g: g.kabom(pid))

    def cmd_keep(self, pid, msg):
        self.move(pid, msg, lambda g: g.keep(pid, msg.get("slot")))

    def cmd_discard(self, pid, msg):
        self.move(pid, msg, lambda g: g.discard(pid))

    def cmd_use(self, pid, msg):
        self.move(pid, msg, lambda g: g.use(pid))

    def cmd_target(self, pid, msg):
        self.move(pid, msg, lambda g: g.target(pid, msg.get("owner"), msg.get("slot")))

    def cmd_swap(self, pid, msg):
        self.move(pid, msg, lambda g: g.swap(pid, msg.get("slot"), msg.get("owner"), msg.get("oslot")))

    def cmd_done(self, pid, msg):
        self.move(pid, msg, lambda g: g.done(pid))

    # ----------------------------------------------------------- any time

    def cmd_match(self, pid, msg):
        self.hold_move(pid, msg, lambda g: g.match(pid, msg.get("owner"), msg.get("slot"), msg.get("top")))

    def cmd_mine(self, pid, msg):
        self.hold_move(pid, msg, lambda g: g.mine(pid, msg.get("slot"), msg.get("top")))

    def cmd_give(self, pid, msg):
        self.hold_move(pid, msg, lambda g: g.give(pid, msg.get("slot")))
