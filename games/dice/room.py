"""A Liar's Dice table: matches, turn clock, away players and the scoreboard.

Seats, host, presence, chat and persistence come from ``felt.room.BaseRoom``.
This class drives the ``Match`` engine: it starts games, runs the turn clock,
auto-plays for players who are away so the table never stalls, paces the
reveal between rounds, and keeps a running tally of wins across games.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from felt.room import BasePlayer, BaseRoom, GameError, as_int

from .engine import DiceError, Match

DISCONNECT_GRACE = 15.0  # seconds a disconnected player gets on their turn
AWAY_AFTER = 30.0  # disconnected this long when a game starts -> sits that game out
AWAY_DELAY = 2.5  # how long the table waits before auto-playing for an away player
REVEAL_BASE = 4.5  # seconds the reveal stays up before the next round…
REVEAL_PER_DIE = 0.12  # …plus a little per die so the count-up can finish
RESTORE_GRACE = 60.0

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

_PID_REF = re.compile(r"\{([0-9a-f]{8})\}")


@dataclass
class Player(BasePlayer):
    wins: int = 0
    played: int = 0
    away: str | None = None  # "disconnected" | "timeout" -> the table auto-plays for them
    missed: int = 0


class Room(BaseRoom):
    GAME = "dice"
    TITLE = "Liar's Dice"
    MAX_PLAYERS = 10
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Player = Player

    @classmethod
    def validate_settings(cls, settings: dict) -> None:
        if 0 < settings["turn_seconds"] < 5:
            raise GameError("Turn timer must be at least 5 seconds (or 0 for no limit)")

    def setup(self) -> None:
        self.match: Match | None = None
        self.game_no = 0
        self.turn_deadline: float | None = None
        self.turn_started: float | None = None
        self.next_round_at: float | None = None
        self._turn_key = None
        self._turn_base: float | None = None
        self._restore_grace: float | None = None

    # ------------------------------------------------------------ helpers

    @property
    def live(self) -> bool:
        return self.status == "playing" and self.match is not None and self.match.phase != "over"

    def in_match(self, pid) -> bool:
        if not self.live:
            return False
        cup = self.match.player(pid)
        return cup is not None and not cup.out

    def _drain(self) -> None:
        m = self.match
        if not m:
            return
        for e in m.log:
            pid = e.get("pid")
            text = _PID_REF.sub(lambda mo: self._name(mo.group(1)), e["text"])
            if pid:
                text = f"{self._name(pid)} {text}"
            extra = {"bid": e["bid"]} if "bid" in e else {}
            self._log(text, kind=e.get("kind", "action"), pid=pid, **extra)
        m.log.clear()

    def _stale_guard(self, pid, msg) -> Match:
        m = self.match
        if not self.live or m.phase != "bidding":
            raise GameError("There's nothing to act on right now", "stale")
        seq, rnd = msg.get("seq"), msg.get("round")
        if (seq is not None and seq != m.seq) or (rnd is not None and rnd != m.round):
            raise GameError("The table moved on — check the bid and try again", "stale")
        return m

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
        if self.in_match(p.id):
            if self.match.remove(p.id, self.rng):
                self._log(f"{p.name}'s dice leave the game", kind="system", pid=p.id)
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
        if len(seated) < 2:
            raise GameError("You need at least 2 players to start")
        gone = [p for p in seated if not p.connected and p.disconnected_at is not None
                and now - p.disconnected_at > AWAY_AFTER]
        seated = [p for p in seated if p not in gone]
        if len(seated) < 2:
            raise GameError("You need at least 2 connected players to start")
        for p in gone:
            self._log(f"{p.name} is away — sitting this game out", kind="system", pid=p.id)
        s = self.settings
        self.match = Match.start([(p.id, p.seat) for p in seated], s["start_dice"], s["wild_ones"], s["spot_on"],
                                 rng=self.rng)
        self.status = "playing"
        self.paused = False
        self.winner_id = None
        self.game_no += 1
        for p in seated:
            p.played += 1
            p.missed = 0
            if p.away == "timeout":
                p.away = None
        rules = []
        rules.append("1s are wild" if s["wild_ones"] else "no wilds")
        if s["spot_on"]:
            rules.append("spot-on calls on")
        self._log(f"Game {self.game_no} · {s['start_dice']} dice each · {', '.join(rules)}", kind="system")
        self._turn_key = None
        self._after_change()
        self._changed()

    def end_game(self, pid) -> None:
        self._require_host(pid)
        if self.status != "playing":
            raise GameError("The game isn't running")
        if self.match and self.match.phase != "over":
            self.match.phase = "over"
            self.match.turn = None
            self.match.winner = None
            self.match.seq += 1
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
            if self.match and self.match.phase == "reveal":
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
        self._log("Scoreboard reset", kind="system")
        self._changed()

    def settings_changed(self, old: dict, new: dict) -> None:
        later = " (from the next game)" if self.live else ""
        if new["start_dice"] != old["start_dice"]:
            self._log(f"Dice per player: {new['start_dice']}{later}", kind="system")
        if new["wild_ones"] != old["wild_ones"]:
            self._log(("1s are wild" if new["wild_ones"] else "1s are no longer wild") + later, kind="system")
        if new["spot_on"] != old["spot_on"]:
            self._log(("Spot-on calls allowed" if new["spot_on"] else "Spot-on calls off") + later, kind="system")
        if new["turn_seconds"] != old["turn_seconds"]:
            t = f"{new['turn_seconds']}s" if new["turn_seconds"] else "off"
            self._log(f"Turn timer: {t}", kind="system")
            self._turn_key = None
            self._sync_timers()
        if new["odds"] != old["odds"]:
            self._log("Odds helper " + ("on" if new["odds"] else "off"), kind="system")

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

    def cmd_bid(self, pid, msg):
        m = self._stale_guard(pid, msg)
        q = as_int(msg.get("q"), "Quantity")
        face = as_int(msg.get("face"), "Face")
        try:
            m.bid_on(pid, q, face)
        except DiceError as e:
            raise GameError(str(e)) from None
        self._acted(pid)
        self._after_change()
        self._changed()

    def cmd_liar(self, pid, msg):
        m = self._stale_guard(pid, msg)
        try:
            m.challenge(pid)
        except DiceError as e:
            raise GameError(str(e)) from None
        self._acted(pid)
        self._after_change()
        self._changed()

    def cmd_spot(self, pid, msg):
        m = self._stale_guard(pid, msg)
        try:
            m.call_spot_on(pid)
        except DiceError as e:
            raise GameError(str(e)) from None
        self._acted(pid)
        self._after_change()
        self._changed()

    # ----------------------------------------------------------- lifecycle

    def _after_change(self) -> None:
        self._drain()
        m = self.match
        if self.status == "playing" and m is not None:
            if m.phase == "reveal" and "next" not in self._timers and not self.paused:
                self._schedule_next(REVEAL_BASE + REVEAL_PER_DIE * sum(len(d) for d in m.result["dice"].values()))
            elif m.phase == "over":
                self._finish()
        self._sync_timers()

    def _schedule_next(self, delay: float) -> None:
        self.next_round_at = self.clock() + delay
        self._set_timer("next", delay, self._next_round)

    def _next_round(self) -> None:
        self.next_round_at = None
        m = self.match
        if self.status != "playing" or m is None or m.phase != "reveal" or self.paused:
            return
        m.next_round(self.rng)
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
        winner = self.players.get(m.winner) if m and m.winner else None
        self.winner_id = winner.id if winner else None
        if winner:
            winner.wins += 1
            self._log(f"🏆 {winner.name} wins game {self.game_no}!", kind="win", pid=winner.id)

    def _sync_timers(self) -> None:
        m = self.match
        if not self.live or m.phase != "bidding":
            self._clear_timer("turn")
            self.turn_deadline = None
            self.turn_started = None
            return
        now = self.clock()
        key = (m.round, m.seq, m.turn)
        if key != self._turn_key:
            self._turn_key = key
            self.turn_started = now
            seconds = self.settings["turn_seconds"]
            self._turn_base = now + seconds if seconds else None
        actor = self.players.get(m.players[m.turn].id)
        deadline = None if self.paused else self._turn_base
        if not self.paused:
            if actor is None:
                deadline = now + 1.0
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
        if not self.live or m.phase != "bidding":
            return
        if self.turn_deadline is None or self.clock() < self.turn_deadline - 0.05:
            self._sync_timers()
            return
        cup = m.players[m.turn]
        p = self.players.get(cup.id)
        name = p.name if p else "Someone"
        was_away = bool(p and p.away)
        if not was_away:
            self._log(f"{name} ran out of time", kind="warn", pid=cup.id)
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
        rows = [{"id": p.id, "name": p.name, "wins": p.wins, "played": p.played, "left": False}
                for p in self.players.values()]
        rows += [{"id": d["id"], "name": d["name"], "wins": d.get("wins", 0), "played": d.get("played", 0),
                  "left": True} for d in self.departed]
        rows.sort(key=lambda r: (-r["wins"], r["left"], r["name"].lower()))
        return rows

    def waiting_reason(self) -> str | None:
        base = super().waiting_reason()
        if self.status == "lobby" and len(self.players) < 2:
            return "Waiting for more players"
        return base

    def player_view(self, p: Player) -> dict:
        cup = self.match.player(p.id) if self.match else None
        playing = self.status == "playing" and cup is not None
        return {
            "wins": p.wins,
            "played": p.played,
            "away": p.away,
            "dice": cup.count if playing else None,
            "out": bool(playing and cup.out),
            "spectating": self.status == "playing" and cup is None,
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
        idx = m.index(pid)
        if self.live and m.phase == "bidding" and idx is not None and m.turn == idx:
            view["legal"] = m.legal(idx)

    # -------------------------------------------------------- persistence

    def dump(self) -> dict:
        return {"match": self.match.to_dict() if self.match else None, "game_no": self.game_no}

    def load(self, data: dict) -> None:
        self.match = Match.from_dict(data["match"]) if data.get("match") else None
        self.game_no = data.get("game_no", 0)

    def on_restore(self, now: float) -> None:
        self._turn_key = None
        m = self.match
        if self.status != "playing" or m is None:
            return
        if m.phase == "over":
            self._finish()
        elif m.phase == "reveal":
            self._schedule_next(5.0)
        else:
            self._restore_grace = now + RESTORE_GRACE
            self._sync_timers()
