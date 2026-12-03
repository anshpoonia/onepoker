"""A Mafia village: the server is the narrator.

``MatchRoom`` supplies the scoreboard, starting / ending / pausing games, the
seating of late joiners as spectators and persistence. Mafia has no turn
order, so this class replaces the turn clock with a *phase* clock: every
phase runs for a set time and ends early once everyone who is here has done
their part. It also adds the three chat channels:

  town   the normal room chat — living players, daytime only
  mafia  a private channel for the Mafia, open day and night
  dead   the ghosts' channel; the dead see everything, so they talk among themselves

Private messages share the room log's id counter, so each viewer's log is the
public log with the whispers they are allowed to read merged in. When the game
ends every whisper becomes visible: everyone gets to read what the Mafia said.
"""
from __future__ import annotations

from dataclasses import dataclass

from felt.match_room import MatchPlayer, MatchRoom
from felt.room import CHAT_INTERVAL, LOG_SENT, GameError, clean_text

from .engine import Game, MafiaError, auto_mafia, setup_problem

ROLES_SECONDS = 25.0  # time to read your role card (ends when everyone taps "Got it")
DAWN_SECONDS = 8.0  # the morning announcement
VERDICT_SECONDS = 8.0  # the vote result and role reveal
QUICK = {"roles": 1.0, "night": 2.5, "day": 1.0, "vote": 5.0}  # once everyone's done: short grace to change your mind
PRESENCE_GRACE = 30.0  # a disconnected player still holds a phase open for this long
WHISPER_LIMIT = 400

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


class Room(MatchRoom):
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

    @classmethod
    def validate_settings(cls, settings: dict) -> None:
        pass

    # ------------------------------------------------------------ state

    def setup(self) -> None:
        super().setup()
        self.whispers: list[dict] = []
        self._phase_key = None
        self._phase_base: float | None = None
        self._quick_at: float | None = None
        self._frozen_left: float | None = None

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

    # ------------------------------------------------------------ the phase clock

    def present_ids(self, now: float) -> set:
        """Players who count when deciding whether everyone has acted."""
        out = set()
        for p in self.players.values():
            if p.connected or (p.disconnected_at is not None and now - p.disconnected_at < PRESENCE_GRACE):
                out.add(p.id)
        return out

    def _sync_timers(self) -> None:
        m = self.match
        if not self.live:
            for name in ("turn", "presence"):
                self._clear_timer(name)
            self.turn_deadline = None
            self.turn_started = None
            return
        now = self.clock()
        if m.round != self._phase_key:
            self._phase_key = m.round
            self.turn_started = now
            self._phase_base = now + self.phase_seconds(m.phase)
            self._quick_at = None
            self._frozen_left = None
        if self.paused:
            if self._frozen_left is None:
                ref = self.turn_deadline or self._phase_base or now
                self._frozen_left = max(3.0, ref - now)
            self._clear_timer("turn")
            self._clear_timer("presence")
            self.turn_deadline = None
            return
        if self._frozen_left is not None:
            self._phase_base = now + self._frozen_left
            self.turn_started = now - (self.phase_seconds(m.phase) - self._frozen_left)
            self._frozen_left = None
            self._quick_at = None
        present = self.present_ids(now)
        if m.all_in(present):
            if self._quick_at is None:
                self._quick_at = now + QUICK.get(m.phase, 2.0)
        else:
            self._quick_at = None
        deadline = self._phase_base if self._quick_at is None else min(self._phase_base, self._quick_at)
        if self._restore_grace and deadline < self._restore_grace:
            deadline = self._restore_grace  # everyone gets time to reconnect after a restart
        self.turn_deadline = deadline
        self._set_timer("turn", deadline - now, self._on_phase_timeout)
        # When a disconnected player's grace runs out they stop holding the phase open: look again then.
        expiries = [p.disconnected_at + PRESENCE_GRACE for p in self.players.values()
                    if not p.connected and p.disconnected_at is not None and m.is_alive(p.id)
                    and p.disconnected_at + PRESENCE_GRACE > now]
        nxt = min(expiries, default=None)
        if nxt is not None and nxt < deadline:
            self._set_timer("presence", nxt - now + 0.05, self._presence_check)
        else:
            self._clear_timer("presence")

    def _presence_check(self) -> None:
        if self.live:
            self._sync_timers()
            self._changed()

    def _on_phase_timeout(self) -> None:
        m = self.match
        if not self.live or self.paused:
            return
        if self.turn_deadline is None or self.clock() < self.turn_deadline - 0.05:
            self._sync_timers()
            return
        m.resolve(self.rng)
        self._after_change()
        self._changed()

    def _finish(self) -> None:
        self._clear_timer("presence")
        super()._finish()

    # ------------------------------------------------------------ moves

    def _mafia_move(self, pid, msg, fn) -> None:
        self._player(pid)
        m = self.match
        if not self.live:
            raise GameError("The game isn't running", "stale")
        rnd = msg.get("round")
        if rnd is not None and rnd != m.round:
            raise GameError("That moment has passed — take another look", "stale")
        try:
            fn(m)
        except MafiaError as e:
            raise GameError(str(e)) from None
        self._after_change()
        self._changed()

    def cmd_act(self, pid, msg):
        target = msg.get("target")
        if not isinstance(target, str):
            raise GameError("Pick a player")
        self._mafia_move(pid, msg, lambda m: m.act(pid, target))

    def cmd_vote(self, pid, msg):
        target = msg.get("target")
        if not isinstance(target, str):
            raise GameError("Pick a player, or skip")
        self._mafia_move(pid, msg, lambda m: m.vote(pid, target))

    def cmd_ready(self, pid, msg):
        self._mafia_move(pid, msg, lambda m: m.set_ready(pid, bool(msg.get("value", True))))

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
            self.log_seq += 1
            self.whispers.append({"id": self.log_seq, "ts": int(now * 1000), "kind": "chat", "ch": ch,
                                  "text": text, "pid": pid, "name": p.name})
            if len(self.whispers) > WHISPER_LIMIT:
                del self.whispers[: len(self.whispers) - WHISPER_LIMIT]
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
        m = self.match
        if m is not None and view.get("match") is not None:
            view["match"]["phase_seconds"] = self.phase_seconds(m.phase)
            view["match"]["quick"] = self._quick_at is not None and self.live
        vis = self.visible_channels(pid)
        if vis and self.whispers:
            mine = [w for w in self.whispers if w["ch"] in vis][-LOG_SENT:]
            if mine:
                view["log"] = sorted(view["log"] + mine, key=lambda e: e["id"])
        view["chat"] = self.chat_channels(pid)

    # ------------------------------------------------------------ persistence

    def dump(self) -> dict:
        out = super().dump()
        out["whispers"] = self.whispers
        return out

    def load(self, data: dict) -> None:
        super().load(data)
        self.whispers = data.get("whispers", [])

