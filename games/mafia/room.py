"""A Mafia village: the server is the narrator.

``PhaseRoom`` supplies the scoreboard, starting / ending / pausing games, the
seating of late joiners as spectators, persistence and the phase clock (every
phase runs for a set time and ends early once everyone who is here has done
their part). This class adds the roles and the three chat channels:

  town   the normal room chat — living players, daytime only
  mafia  a private channel for the Mafia, open day and night
  dead   the ghosts' channel; the dead see everything, so they talk among themselves

Private messages are PhaseRoom whispers. When the game ends every whisper
becomes visible: everyone gets to read what the Mafia said.
"""
from __future__ import annotations

from dataclasses import dataclass

from felt.match_room import MatchPlayer
from felt.phase_room import PRESENCE_GRACE, PhaseRoom
from felt.room import CHAT_INTERVAL, GameError, clean_text

from .engine import Game, MafiaError, auto_mafia, setup_problem

ROLES_SECONDS = 25.0  # time to read your role card (ends when everyone taps "Got it")
DAWN_SECONDS = 8.0  # the morning announcement
VERDICT_SECONDS = 8.0  # the vote result and role reveal
QUICK = {"roles": 1.0, "night": 2.5, "day": 1.0, "vote": 5.0}  # once everyone's done: short grace to change your mind

DEFAULT_SETTINGS = {
    "mafia": 0,  # 0 = pick for the table size
    "doctor": True,
    "detective": True,
    "night_seconds": 45,
    "day_seconds": 150,
    "vote_seconds": 60,
}

_SCHEMA = {
    "mafia": (0, 4, "Mafia members"),
    "doctor": bool,
    "detective": bool,
    "night_seconds": (15, 300, "Night timer"),
    "day_seconds": (20, 900, "Discussion timer"),
    "vote_seconds": (15, 300, "Voting timer"),
}


@dataclass
class Player(MatchPlayer):
    town_wins: int = 0
    mafia_wins: int = 0


class Room(PhaseRoom):
    GAME = "mafia"
    TITLE = "Mafia"
    MAX_PLAYERS = 16
    MIN_PLAYERS = 4
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Player = Player
    Engine = Game
    ENGINE_ERRORS = (MafiaError,)
    LEFT_TEXT = "{name} left the village"
    QUICK = QUICK

    # ------------------------------------------------------------ state

    def phase_seconds(self, phase: str) -> float:
        s = self.settings
        return {
            "roles": ROLES_SECONDS,
            "night": s["night_seconds"],
            "dawn": DAWN_SECONDS,
            "day": s["day_seconds"],
            "vote": s["vote_seconds"],
            "verdict": VERDICT_SECONDS,
        }.get(phase, 5.0)

    def mafia_for(self, n: int) -> int:
        return self.settings["mafia"] or auto_mafia(n)

    def mix_text(self, n: int) -> str:
        s = self.settings
        mafia = self.mafia_for(n)
        powers = [f"{mafia} Mafia"] + (["Doctor"] if s["doctor"] else []) + (["Detective"] if s["detective"] else [])
        villagers = n - mafia - s["doctor"] - s["detective"]
        if villagers > 0:
            powers.append(f"{villagers} Villager{'s' if villagers != 1 else ''}")
        return ", ".join(powers)

    # ------------------------------------------------------------ MatchRoom hooks

    def new_match(self, players):
        n = len(players)
        s = self.settings
        mafia = self.mafia_for(n)
        problem = setup_problem(n, mafia, s["doctor"], s["detective"])
        if problem:
            raise GameError(problem)
        self.whispers = []
        self._phase_key = None
        return Game.start([p.id for p in players], mafia=mafia, doctor=s["doctor"], detective=s["detective"],
                          rng=self.rng)

    def started_text(self) -> str:
        return f"{len(self.match.ids)} players · {self.mix_text(len(self.match.ids))}"

    def match_winners(self, m) -> list:
        if not m or not m.winner_side:
            return []
        return [p for p in m.ids if m.team(p) == m.winner_side]

    def win_text(self, winners: list) -> str | None:
        m = self.match
        if not m or not m.winner_side:
            return None
        if m.winner_side == "town":
            return f"🏆 The Town wins game {self.game_no} — every Mafia member is gone"
        return f"🔪 The Mafia wins game {self.game_no} — they control the town"

    def on_game_over(self, winner) -> None:
        m = self.match
        if not m or not m.winner_side:
            return
        for pid in self.match_winners(m):
            p = self.players.get(pid)
            if p:
                if m.winner_side == "town":
                    p.town_wins += 1
                else:
                    p.mafia_wins += 1

    def extra_standing(self, p) -> dict:
        return {"town_wins": p.town_wins, "mafia_wins": p.mafia_wins}

    def departure(self, p) -> tuple[dict, str]:
        extra, text = super().departure(p)
        extra.update(town_wins=p.town_wins, mafia_wins=p.mafia_wins)
        return extra, text

    def reset_extra_scores(self) -> None:
        for p in self.players.values():
            p.town_wins = 0
            p.mafia_wins = 0

    def match_player_view(self, p, playing: bool) -> dict:
        m = self.match
        out = {"town_wins": p.town_wins, "mafia_wins": p.mafia_wins}
        if m is not None and self.status == "playing" and m.has_player(p.id):
            out["alive"] = m.is_alive(p.id)
        return out

    def settings_changed(self, old: dict, new: dict) -> None:
        changed = [k for k in new if new[k] != old.get(k)]
        if not changed:
            return
        later = " (from the next game)" if self.live else ""
        if any(k in changed for k in ("mafia", "doctor", "detective")):
            self._log(f"Roles for {len(self.players)} players: {self.mix_text(max(4, len(self.players)))}{later}",
                      kind="system")
        timers = [k for k in ("night_seconds", "day_seconds", "vote_seconds") if k in changed]
        if timers:
            label = {"night_seconds": "Night", "day_seconds": "Discussion", "vote_seconds": "Vote"}
            self._log("Timers: " + ", ".join(f"{label[k]} {new[k]}s" for k in timers)
                      + (" (from the next phase)" if self.live else ""), kind="system")

    # ------------------------------------------------------------ moves

    def cmd_act(self, pid, msg):
        target = msg.get("target")
        if not isinstance(target, str):
            raise GameError("Pick a player")
        self.phase_move(pid, msg, lambda m: m.act(pid, target))

    def cmd_vote(self, pid, msg):
        target = msg.get("target")
        if not isinstance(target, str):
            raise GameError("Pick a player, or skip")
        self.phase_move(pid, msg, lambda m: m.vote(pid, target))

    def cmd_ready(self, pid, msg):
        self.phase_move(pid, msg, lambda m: m.set_ready(pid, bool(msg.get("value", True))))

    # ------------------------------------------------------------ chat channels

    def chat_channels(self, pid) -> dict:
        """Where ``pid`` may talk right now: {"channels": [...], "closed": reason or None}."""
        m = self.match
        if not self.live:
            return {"channels": ["room"], "closed": None}
        if not m.has_player(pid):
            return {"channels": [], "closed": "You're watching — chat opens when this game ends"}
        if not m.is_alive(pid):
            return {"channels": ["dead"], "closed": None}
        mafia = m.roles[pid] == "mafia"
        if m.phase in ("roles", "night"):
            if mafia:
                return {"channels": ["mafia"], "closed": None}
            return {"channels": [], "closed": "Shh — the town is asleep. Chat opens at dawn"}
        return {"channels": ["town", "mafia"] if mafia else ["town"], "closed": None}

    def visible_channels(self, pid) -> set:
        m = self.match
        if m is None:
            return set()
        if m.phase == "over":
            return {"mafia", "dead"}
        if not m.has_player(pid):
            return set()
        if not m.is_alive(pid):
            return {"mafia", "dead"}
        return {"mafia"} if m.roles[pid] == "mafia" else set()

    def can_read(self, pid, entry) -> bool:
        return entry.get("ch") in self.visible_channels(pid)

    def cmd_chat(self, pid, msg):
        p = self._player(pid)
        if not self.live:
            return self.chat(pid, msg.get("text"))
        allowed = self.chat_channels(pid)
        if not allowed["channels"]:
            raise GameError(allowed["closed"] or "You can't talk right now")
        ch = msg.get("ch")
        if ch not in allowed["channels"]:
            ch = allowed["channels"][0]
        text = clean_text(msg.get("text"))
        if not text:
            return
        now = self.clock()
        if now - p.last_chat < CHAT_INTERVAL:
            raise GameError("Slow down a little")
        p.last_chat = now
        if ch == "town":
            self._log(text, kind="chat", pid=pid)
        else:
            self.whisper(pid, text, ch=ch)
        self._changed()

    def react(self, pid, emoji) -> None:
        m = self.match
        if self.live and m.has_player(pid) and not m.is_alive(pid):
            raise GameError("Ghosts can't react — the living might notice")
        super().react(pid, emoji)

    # ------------------------------------------------------------ views

    def room_view(self) -> dict:
        out = super().room_view()
        n = len(self.match.ids) if self.live else len(self.players)
        out["mix"] = self.mix_text(max(4, n))
        out["mafia_count"] = self.mafia_for(max(4, n))
        return out

    def game_view(self, pid, view: dict) -> None:
        super().game_view(pid, view)
        view["chat"] = self.chat_channels(pid)
