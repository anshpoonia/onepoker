"""A Getaway room: the crew, the heists, the phase clock.

``PhaseRoom`` runs the clock (choose → reveal → … → summary), pausing,
presence, the scoreboard and persistence. Choices are secret until everyone
still inside has picked (or the timer runs out — dawdlers bolt for the door),
then they're all revealed at once. Chat is open the whole time: arguing about
who grabbed is half the game.
"""
from __future__ import annotations

from felt.match_room import MatchPlayer
from felt.phase_room import PhaseRoom
from felt.room import GameError

from .engine import Game, GetawayError

REVEAL_SECONDS = 5.0
REVEAL_DRAMA = 7.5  # an alarm or a cracked vault stays on screen a little longer
SUMMARY_SECONDS = 9.0
QUICK = {"choose": 1.2}

DEFAULT_SETTINGS = {
    "heists": 5,
    "choose_seconds": 20,
}

_SCHEMA = {
    "heists": (1, 10, "Heists"),
    "choose_seconds": (8, 120, "Decision timer"),
}

Player = MatchPlayer


class Room(PhaseRoom):
    GAME = "getaway"
    TITLE = "Getaway"
    MAX_PLAYERS = 12
    MIN_PLAYERS = 2
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Engine = Game
    ENGINE_ERRORS = (GetawayError,)
    LEFT_TEXT = "{name} left the crew"
    QUICK = QUICK

    def phase_seconds(self, phase: str) -> float:
        m = self.match
        if phase == "choose":
            return float(self.settings["choose_seconds"])
        if phase == "reveal":
            last = m.last if m else None
            return REVEAL_DRAMA if last and (last["caught"] or last["vault_done"]) else REVEAL_SECONDS
        if phase == "summary":
            return SUMMARY_SECONDS
        return 5.0

    def resolve_phase(self, m) -> None:
        m.resolve(self.rng, self.present_ids(self.clock()))

    # ------------------------------------------------------------ MatchRoom hooks

    def new_match(self, players):
        try:
            return Game.start([p.id for p in players], heists=self.settings["heists"], rng=self.rng)
        except GetawayError as e:
            raise GameError(str(e)) from None

    def started_text(self) -> str:
        n = len(self.match.ids)
        return f"{n} on the crew · {self.settings['heists']} heists"

    def match_winners(self, m) -> list:
        return [p for p in (m.winners if m else []) if p in self.players]

    def win_text(self, winners: list) -> str | None:
        m = self.match
        if not winners or not m:
            return None
        cash = m.banked.get(winners[0], 0)
        names = " and ".join(self._name(w) for w in winners)
        verb = "tie for" if len(winners) > 1 else "wins"
        return f"🏆 {names} {verb} game {self.game_no} with ${cash:,} banked!"

    def on_join(self, p, adopted: bool = False) -> None:
        if adopted:
            return
        if self.live:
            self.match.add(p.id)
            self._log(f"{p.name} joined the crew — in from the next heist", kind="join", pid=p.id)
        else:
            self._log(f"{p.name} joined the crew", kind="join", pid=p.id)

    def on_connect(self, p) -> None:
        super().on_connect(p)
        if self.live and not self.match.has_player(p.id):
            self.match.add(p.id)

    def match_player_view(self, p, playing: bool) -> dict:
        m = self.match
        return {"banked": m.banked.get(p.id, 0) if m is not None and self.status != "lobby" else 0}

    def settings_changed(self, old: dict, new: dict) -> None:
        if new["heists"] != old["heists"]:
            self._log(f"Heists per game: {new['heists']}" + (" (from the next game)" if self.live else ""),
                      kind="system")
        if new["choose_seconds"] != old["choose_seconds"]:
            self._log(f"Decision timer: {new['choose_seconds']}s", kind="system")

    def standings(self) -> list[dict]:
        rows = super().standings()
        m = self.match
        if m is not None:
            for r in rows:
                r["banked"] = m.banked.get(r["id"], 0)
        return rows

    # ------------------------------------------------------------ moves

    def cmd_pick(self, pid, msg):
        choice = msg.get("choice")
        self.phase_move(pid, msg, lambda m: m.choose(pid, choice))
