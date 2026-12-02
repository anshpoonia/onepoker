"""A Liar's Dice table.

Turn clock, away players, reveal pacing, scoreboard and persistence come from
``felt.match_room.MatchRoom``. This class only knows the dice-specific parts:
settings, starting a ``Match`` and the bid / liar / spot-on moves.
"""
from __future__ import annotations

from felt.match_room import (AWAY_AFTER, AWAY_DELAY, DISCONNECT_GRACE, RESTORE_GRACE,  # noqa: F401 (re-exported)
                             MatchPlayer, MatchRoom)
from felt.room import as_int

from .engine import DiceError, Match

REVEAL_BASE = 4.5  # seconds the reveal stays up before the next round…
REVEAL_PER_DIE = 0.12  # …plus a little per die so the count-up can finish

DEFAULT_SETTINGS = {
    "start_dice": 5,
    "wild_ones": True,
    "spot_on": True,
    "turn_seconds": 45,
    "odds": True,
}

_SCHEMA = {
    "start_dice": (1, 10, "Dice per player"),
    "turn_seconds": (0, 600, "Turn timer"),
    "wild_ones": bool,
    "spot_on": bool,
    "odds": bool,
}

Player = MatchPlayer


class Room(MatchRoom):
    GAME = "dice"
    TITLE = "Liar's Dice"
    MAX_PLAYERS = 10
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Engine = Match
    ENGINE_ERRORS = (DiceError,)
    LEFT_TEXT = "{name}'s dice leave the game"

    def new_match(self, players):
        s = self.settings
        return Match.start([(p.id, p.seat) for p in players], s["start_dice"], s["wild_ones"], s["spot_on"],
                           rng=self.rng)

    def started_text(self) -> str:
        s = self.settings
        rules = ["1s are wild" if s["wild_ones"] else "no wilds"]
        if s["spot_on"]:
            rules.append("spot-on calls on")
        return f"{s['start_dice']} dice each · {', '.join(rules)}"

    def between_delay(self) -> float:
        return REVEAL_BASE + REVEAL_PER_DIE * self.match.dice_in_reveal()

    def match_player_view(self, p, playing: bool) -> dict:
        cup = self.match.player(p.id) if playing else None
        return {"dice": cup.count if cup else None, "out": bool(cup and cup.out)}

    def settings_changed(self, old: dict, new: dict) -> None:
        super().settings_changed(old, new)
        later = " (from the next game)" if self.live else ""
        if new["start_dice"] != old["start_dice"]:
            self._log(f"Dice per player: {new['start_dice']}{later}", kind="system")
        if new["wild_ones"] != old["wild_ones"]:
            self._log(("1s are wild" if new["wild_ones"] else "1s are no longer wild") + later, kind="system")
        if new["spot_on"] != old["spot_on"]:
            self._log(("Spot-on calls allowed" if new["spot_on"] else "Spot-on calls off") + later, kind="system")
        if new["odds"] != old["odds"]:
            self._log("Odds helper " + ("on" if new["odds"] else "off"), kind="system")

    # ----------------------------------------------------------- moves

    def cmd_bid(self, pid, msg):
        q = as_int(msg.get("q"), "Quantity")
        face = as_int(msg.get("face"), "Face")
        self.move(pid, msg, lambda m: m.bid_on(pid, q, face))

    def cmd_liar(self, pid, msg):
        self.move(pid, msg, lambda m: m.challenge(pid))

    def cmd_spot(self, pid, msg):
        self.move(pid, msg, lambda m: m.call_spot_on(pid))
