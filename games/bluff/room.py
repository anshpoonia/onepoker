"""A Bluff table.

Turn clock, away players, the reveal hold, scoreboard and persistence come
from ``felt.match_room.MatchRoom``. This class knows the Bluff parts:
settings, dealing a ``Game`` and the play / pass / call moves.
"""
from __future__ import annotations

from dataclasses import dataclass

from felt.match_room import MatchPlayer, MatchRoom
from felt.room import GameError

from .engine import BluffError, Game

REVEAL_BASE = 3.2  # seconds a bluff call stays on screen…
REVEAL_PER_CARD = 0.25  # …plus time to flip each challenged card
REVEAL_MAX = 7.0

DEFAULT_SETTINGS = {
    "turn_seconds": 60,
    "play_to_last": True,
    "hints": True,
}

_SCHEMA = {
    "turn_seconds": (0, 600, "Turn timer"),
    "play_to_last": bool,
    "hints": bool,
}


@dataclass
class Player(MatchPlayer):
    lasts: int = 0  # games finished in last place


class Room(MatchRoom):
    GAME = "bluff"
    TITLE = "Bluff"
    MAX_PLAYERS = 10
    MIN_PLAYERS = 2
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Player = Player
    Engine = Game
    ENGINE_ERRORS = (BluffError,)
    LEFT_TEXT = "{name} left — their cards leave the game"

    def new_match(self, players):
        return Game.start([(p.id, p.seat) for p in players], play_to_last=self.settings["play_to_last"],
                          rng=self.rng)

    def started_text(self) -> str:
        g = self.match
        mode = "play until one is left" if g.play_to_last else "first one out wins"
        return f"{len(g.players)} players · {mode}"

    def between_delay(self) -> float:
        n = len((self.match.reveal or {}).get("cards", []))
        return min(REVEAL_MAX, REVEAL_BASE + REVEAL_PER_CARD * n)

    def match_player_view(self, p, playing: bool) -> dict:
        seat = self.match.player(p.id) if playing else None
        return {
            "lasts": p.lasts,
            "cards": len(seat.cards) if seat else None,
            "place": seat.place if seat else None,
            "out": bool(seat and (seat.place is not None or seat.left)),
        }

    def on_game_over(self, winner) -> None:
        g = self.match
        if not (g and g.winner and g.play_to_last and len(g.places) > 1):
            return
        loser = g.player(g.places[-1])
        if loser and loser.cards:  # left holding cards = last place
            p = self.players.get(loser.id)
            if p:
                p.lasts += 1

    def extra_standing(self, p) -> dict:
        return {"lasts": p.lasts}

    def departure(self, p) -> tuple[dict, str]:
        extra, text = super().departure(p)
        return {**extra, "lasts": p.lasts}, text

    def reset_extra_scores(self) -> None:
        for p in self.players.values():
            p.lasts = 0

    def settings_changed(self, old: dict, new: dict) -> None:
        super().settings_changed(old, new)
        later = " (from the next game)" if self.live else ""
        if new["play_to_last"] != old["play_to_last"]:
            mode = "play until one player is left" if new["play_to_last"] else "first player out wins"
            self._log(f"Mode: {mode}{later}", kind="system")
        if new["hints"] != old["hints"]:
            self._log("Claim counter " + ("on" if new["hints"] else "off"), kind="system")

    # ----------------------------------------------------------- moves

    def cmd_play(self, pid, msg):
        cards = msg.get("cards")
        rank = msg.get("rank")
        if (not isinstance(cards, list) or not 1 <= len(cards) <= 52
                or any(not isinstance(c, str) or len(c) != 2 for c in cards)):
            raise GameError("Pick the cards you want to put down")
        if rank is not None and not isinstance(rank, str):
            raise GameError("Say which rank you're playing")
        self.move(pid, msg, lambda g: g.play(pid, list(cards), rank))

    def cmd_pass(self, pid, msg):
        self.move(pid, msg, lambda g: g.pass_turn(pid))

    def cmd_call(self, pid, msg):
        self.move(pid, msg, lambda g: g.call_bluff(pid))
