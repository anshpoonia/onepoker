"""Turn-based match rooms: the shared half of games like Liar's Dice and Bluff.

A ``MatchRoom`` runs *games* ("matches") one after another with the same
people and keeps a scoreboard of wins. During a game it drives a pure engine
object, owns the turn clock, plays for people who are away so the table
never stalls, holds the reveal between rounds, and survives restarts.

The engine is duck-typed. It must provide:

  phase                    "over" once the game is finished
  seq, round               counters stamped on every client move (stale-move protection)
  winner                   pid of the winner (or None)
  log                      list of {"text", "kind", "pid"?, ...extras}; drained by the room
  on_clock() -> pid|None   whose decision it is right now (None between rounds / when over)
  between() -> bool        True while a round result is on display
  advance(rng)             leave the between-rounds hold and start the next round
  auto_move()              make a safe move for the player on the clock
  is_playing(pid)          still in this game (not knocked out, not finished, not gone)
  has_player(pid)          was dealt into this game at all
  remove(pid, rng) -> bool someone left mid-game
  abort()                  stop with no winner
  legal_for(pid) -> dict|None, view(pid) -> dict, placings() -> list[pid]
  to_dict() / from_dict(d)

Log text may reference other players as ``{pid}``; the room swaps in names.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .room import BasePlayer, BaseRoom, GameError

DISCONNECT_GRACE = 15.0  # seconds a disconnected player gets on their turn
AWAY_AFTER = 30.0  # disconnected this long when a game starts -> sits that game out
AWAY_DELAY = 2.5  # how long the table waits before auto-playing for an away player
RESTORE_GRACE = 60.0  # after a server restart, nobody times out before this
BETWEEN_DELAY = 4.0

_PID_REF = re.compile(r"\{([0-9a-f]{8})\}")


@dataclass
class MatchPlayer(BasePlayer):
    wins: int = 0
    played: int = 0
    away: str | None = None  # "disconnected" | "timeout" -> the table auto-plays for them
    missed: int = 0


class MatchRoom(BaseRoom):
    Player = MatchPlayer
    Engine = None  # engine class (must have from_dict)
    ENGINE_ERRORS: tuple = ()  # engine exceptions that mean "illegal move"
    LEFT_TEXT = "{name} left the game"
    BOT_DELAY = 1.0  # a seat with no player behind it (a robot) moves after this long

    # ------------------------------------------------------------ hooks

    def new_match(self, players: list) -> object:
        """Create the engine for a new game with these players (seat order)."""
        raise NotImplementedError

    def started_text(self) -> str:
        return ""

    def between_delay(self) -> float:
        return BETWEEN_DELAY

    def match_player_view(self, p, playing: bool) -> dict:
        return {}

    def on_game_over(self, winner) -> None:
        """Extra bookkeeping when a game ends (winner may be None)."""

    def match_winners(self, m) -> list:
        """Player ids credited with the win (teams return several)."""
        return [m.winner] if m and m.winner else []

    def win_text(self, winners: list) -> str | None:
        if not winners:
            return None
        return f"🏆 {self._name(winners[0])} wins game {self.game_no}!"

    def participants(self, seated: list) -> list:
        """Who is actually dealt into a new game (all seated players by default)."""
        return seated

    @classmethod
    def validate_settings(cls, settings: dict) -> None:
        t = settings.get("turn_seconds", 0)
        if 0 < t < 5:
            raise GameError("Turn timer must be at least 5 seconds (or 0 for no limit)")

    # ------------------------------------------------------------ state

    def setup(self) -> None:
        self.match = None
        self.game_no = 0
        self.turn_deadline: float | None = None
        self.turn_started: float | None = None
        self.next_round_at: float | None = None
        self._turn_key = None
        self._turn_base: float | None = None
        self._restore_grace: float | None = None

    @property
    def live(self) -> bool:
        return self.status == "playing" and self.match is not None and self.match.phase != "over"

    def in_match(self, pid) -> bool:
        return self.live and self.match.is_playing(pid)

    def _drain(self) -> None:
        m = self.match
        if not m:
            return
        for e in m.log:
            pid = e.get("pid")
            text = _PID_REF.sub(lambda mo: self._name(mo.group(1)), e["text"])
            if pid:
                text = f"{self._name(pid)} {text}"
            extra = {k: v for k, v in e.items() if k not in ("text", "kind", "pid")}
            self._log(text, kind=e.get("kind", "action"), pid=pid, **extra)
        m.log.clear()

    def _stale_guard(self, msg):
        m = self.match
        if not self.live or m.on_clock() is None:
            raise GameError("There's nothing to act on right now", "stale")
        seq, rnd = msg.get("seq"), msg.get("round")
        if (seq is not None and seq != m.seq) or (rnd is not None and rnd != m.round):
            raise GameError("The table moved on — take another look and try again", "stale")
        return m

    def move(self, pid, msg, fn) -> None:
        """Apply a player's move: stale check, engine call, bookkeeping."""
        m = self._stale_guard(msg)
        try:
            fn(m)
        except self.ENGINE_ERRORS as e:
            raise GameError(str(e)) from None
        self._acted(pid)
        self._after_change()
        self._changed()

    def _acted(self, pid) -> None:
        p = self.players.get(pid)
        if p:
            p.missed = 0
            if p.away:
                p.away = None
                self._log(f"{p.name} is back", kind="join", pid=pid)

    # --------------------------------------------------------- membership

    def on_join(self, p, adopted: bool = False) -> None:
        if adopted:
            return
        later = " (plays from the next game)" if self.live else ""
        self._log(f"{p.name} pulled up a chair{later}", kind="join", pid=p.id)

    def on_connect(self, p) -> None:
        if p.away == "disconnected":
            p.away = None
            p.missed = 0
            self._log(f"{p.name} is back", kind="join", pid=p.id)

    def on_leave(self, p, kicked: bool) -> bool:
        if self.in_match(p.id) and self.match.remove(p.id, self.rng):
            self._log(self.LEFT_TEXT.format(name=p.name), kind="system", pid=p.id)
            self._after_change()
        return False

    def departure(self, p) -> tuple[dict, str]:
        return {"wins": p.wins, "played": p.played}, f"{p.name} left"

    # ------------------------------------------------------- game control

    def start(self, pid) -> None:
        self._require_host(pid)
        if self.status == "playing":
            raise GameError("A game is already running")
        now = self.clock()
        seated = sorted(self.players.values(), key=lambda p: p.seat)
        if len(seated) < self.MIN_PLAYERS:
            raise GameError(f"You need at least {self.MIN_PLAYERS} players to start")
        gone = [p for p in seated if not p.connected and p.disconnected_at is not None
                and now - p.disconnected_at > AWAY_AFTER]
        seated = [p for p in seated if p not in gone]
        if len(seated) < self.MIN_PLAYERS:
            raise GameError(f"You need at least {self.MIN_PLAYERS} connected players to start")
        self.match = self.new_match(seated)
        for p in gone:
            self._log(f"{p.name} is away — sitting this game out", kind="system", pid=p.id)
        self.status = "playing"
        self.paused = False
        self.winner_id = None
        self.game_no += 1
        for p in self.participants(seated):
            p.played += 1
            p.missed = 0
            if p.away == "timeout":
                p.away = None
        extra = self.started_text()
        self._log(f"Game {self.game_no}" + (f" · {extra}" if extra else ""), kind="system")
        self._turn_key = None
        self._after_change()
        self._changed()

    def end_game(self, pid) -> None:
        self._require_host(pid)
        if self.status != "playing":
            raise GameError("The game isn't running")
        if self.match and self.match.phase != "over":
            self.match.abort()
        self._log("Host ended the game — no winner this time", kind="system")
        self._finish()
        self._changed()

    def set_paused(self, pid, paused: bool) -> None:
        self._require_host(pid)
        if self.status != "playing":
            raise GameError("The game isn't running")
        if paused == self.paused:
            return
        self.paused = paused
        if paused:
            self._clear_timer("next")
            self.next_round_at = None
            self._log("Host paused the game — no turn timer", kind="system")
        else:
            self._turn_key = None
            self._log("Host resumed the game", kind="system")
            if self.match and self.match.between():
                self._schedule_next(1.5)
        self._sync_timers()
        self._changed()

    def reset_scores(self, pid) -> None:
        self._require_host(pid)
        if self.status == "playing":
            raise GameError("End the current game first")
        for p in self.players.values():
            p.wins = 0
            p.played = 0
        self.departed = []
        self.game_no = 0
        self.reset_extra_scores()
        self._log("Scoreboard reset", kind="system")
        self._changed()

    def reset_extra_scores(self) -> None:
        pass

    def settings_changed(self, old: dict, new: dict) -> None:
        if new.get("turn_seconds") != old.get("turn_seconds"):
            t = f"{new['turn_seconds']}s" if new["turn_seconds"] else "off"
            self._log(f"Turn timer: {t}", kind="system")
            self._turn_key = None
            self._sync_timers()

    # ----------------------------------------------------------- commands

    def cmd_start(self, pid, msg):
        self.start(pid)

    def cmd_end(self, pid, msg):
        self.end_game(pid)

    def cmd_pause(self, pid, msg):
        self.set_paused(pid, bool(msg.get("value")))

    def cmd_reset(self, pid, msg):
        self.reset_scores(pid)

    def cmd_back(self, pid, msg):
        p = self._player(pid)
        if p.away:
            self._acted(pid)
            self._sync_timers()
            self._changed()

    # ----------------------------------------------------------- lifecycle

    def _after_change(self) -> None:
        self._drain()
        m = self.match
        if self.status == "playing" and m is not None:
            if m.phase == "over":
                self._finish()
            elif m.between() and "next" not in self._timers and not self.paused:
                self._schedule_next(self.between_delay())
        self._sync_timers()

    def _schedule_next(self, delay: float) -> None:
        self.next_round_at = self.clock() + delay
        self._set_timer("next", delay, self._next_round)

    def _next_round(self) -> None:
        self.next_round_at = None
        m = self.match
        if self.status != "playing" or m is None or not m.between() or self.paused:
            return
        m.advance(self.rng)
        self._turn_key = None
        self._after_change()
        self._changed()

    def _finish(self) -> None:
        for name in ("turn", "next"):
            self._clear_timer(name)
        self.turn_deadline = None
        self.turn_started = None
        self.next_round_at = None
        self.status = "over"
        self.paused = False
        m = self.match
        winners = [w for w in self.match_winners(m) if w in self.players]
        self.winner_id = winners[0] if winners else None
        for w in winners:
            self.players[w].wins += 1
        text = self.win_text(winners)
        if text:
            self._log(text, kind="win", pid=winners[0] if winners else None)
        self.on_game_over(self.players.get(self.winner_id) if self.winner_id else None)

    def _sync_timers(self) -> None:
        m = self.match
        actor_id = m.on_clock() if self.live else None
        if actor_id is None:
            self._clear_timer("turn")
            self.turn_deadline = None
            self.turn_started = None
            return
        now = self.clock()
        key = (m.round, m.seq, actor_id)
        if key != self._turn_key:
            self._turn_key = key
            self.turn_started = now
            seconds = self.settings.get("turn_seconds", 0)
            self._turn_base = now + seconds if seconds else None
        actor = self.players.get(actor_id)
        deadline = None if self.paused else self._turn_base
        if not self.paused:
            if actor is None:
                deadline = self.turn_started + self.BOT_DELAY
            elif actor.away:
                auto = self.turn_started + AWAY_DELAY
                deadline = auto if deadline is None else min(deadline, auto)
            elif not actor.connected:
                since = max(self.turn_started, actor.disconnected_at or now)
                grace = since + DISCONNECT_GRACE
                deadline = grace if deadline is None else min(deadline, grace)
        if deadline is not None and self._restore_grace and deadline < self._restore_grace:
            deadline = self._restore_grace  # everyone gets time to reconnect after a restart
        self.turn_deadline = deadline
        if deadline is None:
            self._clear_timer("turn")
        else:
            self._set_timer("turn", deadline - now, self._on_turn_timeout)

    def _on_turn_timeout(self) -> None:
        m = self.match
        actor_id = m.on_clock() if self.live else None
        if actor_id is None:
            return
        if self.turn_deadline is None or self.clock() < self.turn_deadline - 0.05:
            self._sync_timers()
            return
        p = self.players.get(actor_id)
        if p is None:  # a robot seat: just play
            m.auto_move()
            self._after_change()
            self._changed()
            return
        name = p.name
        was_away = bool(p.away)
        if not was_away:
            self._log(f"{name} ran out of time", kind="warn", pid=actor_id)
        m.auto_move()
        if p is not None and not was_away:
            p.missed += 1
            if not p.connected or p.missed >= 2:
                p.away = "disconnected" if not p.connected else "timeout"
                self._log(f"{name} is away — the table will play for them", kind="system", pid=p.id)
        self._after_change()
        self._changed()

    # ---------------------------------------------------------------- views

    def standings(self) -> list[dict]:
        rows = [{"id": p.id, "name": p.name, "wins": p.wins, "played": p.played, "left": False,
                 **self.extra_standing(p)} for p in self.players.values()]
        rows += [{"id": d["id"], "name": d["name"], "wins": d.get("wins", 0), "played": d.get("played", 0),
                  "left": True, **{k: v for k, v in d.items() if k not in ("id", "name", "wins", "played")}}
                 for d in self.departed]
        rows.sort(key=lambda r: (-r["wins"], r["left"], r["name"].lower()))
        return rows

    def extra_standing(self, p) -> dict:
        return {}

    def waiting_reason(self) -> str | None:
        base = super().waiting_reason()
        if self.status == "lobby" and len(self.players) < self.MIN_PLAYERS:
            return "Waiting for more players"
        return base

    def player_view(self, p) -> dict:
        m = self.match
        dealt = self.status == "playing" and m is not None and m.has_player(p.id)
        return {
            "wins": p.wins,
            "played": p.played,
            "away": p.away,
            "spectating": self.status == "playing" and not dealt,
            **self.match_player_view(p, dealt),
        }

    def room_view(self) -> dict:
        return {
            "game_no": self.game_no,
            "next_round_at": int(self.next_round_at * 1000) if self.next_round_at else None,
        }

    def game_view(self, pid, view: dict) -> None:
        m = self.match
        view["match"] = None
        if m is None:
            return
        mv = m.view(pid)
        mv["deadline"] = int(self.turn_deadline * 1000) if self.turn_deadline else None
        mv["turn_started"] = int(self.turn_started * 1000) if self.turn_started else None
        if m.phase == "over":
            mv["placings"] = m.placings()
        view["match"] = mv
        if self.live:
            legal = m.legal_for(pid)
            if legal is not None:
                view["legal"] = legal

    # -------------------------------------------------------- persistence

    def dump(self) -> dict:
        return {"match": self.match.to_dict() if self.match else None, "game_no": self.game_no}

    def load(self, data: dict) -> None:
        self.match = self.Engine.from_dict(data["match"]) if data.get("match") else None
        self.game_no = data.get("game_no", 0)

    def on_restore(self, now: float) -> None:
        self._turn_key = None
        m = self.match
        if self.status != "playing" or m is None:
            return
        if m.phase == "over":
            self._finish()
        elif m.between():
            self._schedule_next(5.0)
        else:
            self._restore_grace = now + RESTORE_GRACE
            self._sync_timers()
