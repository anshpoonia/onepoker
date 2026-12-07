"""Phase-clock match rooms: games where everyone acts at once (Mafia, Inkling).

A ``MatchRoom`` drives a turn clock for one player at a time. A ``PhaseRoom``
instead runs a clock per *phase* of the game ("night", "vote", "draw"…):
each phase lasts ``phase_seconds(phase)`` and ends early once everyone who is
here has done their part (``engine.all_in(present)``), after a short grace
from ``QUICK`` so people can change their minds. Pausing freezes the clock
where it is. A disconnected player keeps holding a phase open for
``PRESENCE_GRACE`` seconds, then the table stops waiting for them.

It also keeps *whispers*: private log entries (team chats, "you're close!"
notes) that share the room log's id counter. Each viewer's log is the public
log with the whispers ``can_read`` lets them see merged in.

The engine is duck-typed like MatchRoom's, plus:

  round                    bumps on every phase change (stale-request guard)
  resolve(rng)             end the current phase and move on
  all_in(present) -> bool  everyone in ``present`` who needs to act has acted
  is_playing(pid)          still taking part (used for presence)

with ``on_clock()`` returning None and ``between()`` returning False.
"""
from __future__ import annotations

from .match_room import MatchRoom
from .room import LOG_SENT, GameError

PRESENCE_GRACE = 30.0  # a disconnected player still holds a phase open for this long
WHISPER_LIMIT = 400


class PhaseRoom(MatchRoom):
    QUICK: dict = {}  # phase -> seconds of grace once everyone is done
    PRESENCE_GRACE = PRESENCE_GRACE

    # ------------------------------------------------------------ hooks

    def phase_seconds(self, phase: str) -> float:
        raise NotImplementedError

    def resolve_phase(self, m) -> None:
        """The phase clock ran out (or everyone is done): move the engine on."""
        m.resolve(self.rng)

    def can_read(self, pid, entry: dict) -> bool:
        """May ``pid`` see this whisper?"""
        return False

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

    def present_ids(self, now: float) -> set:
        """Players who count when deciding whether everyone has acted."""
        out = set()
        for p in self.players.values():
            if p.connected or (p.disconnected_at is not None and now - p.disconnected_at < self.PRESENCE_GRACE):
                out.add(p.id)
        return out

    def time_left(self) -> float:
        """Seconds left on the full phase clock (ignoring the early-finish grace)."""
        if self._frozen_left is not None:
            return self._frozen_left
        if self._phase_base is None:
            return 0.0
        return max(0.0, self._phase_base - self.clock())

    # ------------------------------------------------------------ the phase clock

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
                self._quick_at = now + self.QUICK.get(m.phase, 2.0)
        else:
            self._quick_at = None
        deadline = self._phase_base if self._quick_at is None else min(self._phase_base, self._quick_at)
        if self._restore_grace and deadline < self._restore_grace:
            deadline = self._restore_grace  # everyone gets time to reconnect after a restart
        self.turn_deadline = deadline
        self._set_timer("turn", deadline - now, self._on_phase_timeout)
        # When a disconnected player's grace runs out they stop holding the phase open: look again then.
        expiries = [p.disconnected_at + self.PRESENCE_GRACE for p in self.players.values()
                    if not p.connected and p.disconnected_at is not None and m.is_playing(p.id)
                    and p.disconnected_at + self.PRESENCE_GRACE > now]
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
        self.resolve_phase(m)
        self._after_change()
        self._changed()

    def _finish(self) -> None:
        self._clear_timer("presence")
        super()._finish()

    # ------------------------------------------------------------ moves

    def phase_move(self, pid, msg, fn) -> None:
        """Apply a move: the request must be for the current phase (``round``)."""
        self._player(pid)
        m = self.match
        if not self.live:
            raise GameError("The game isn't running", "stale")
        rnd = msg.get("round")
        if rnd is not None and rnd != m.round:
            raise GameError("That moment has passed — take another look", "stale")
        try:
            fn(m)
        except self.ENGINE_ERRORS as e:
            raise GameError(str(e)) from None
        self._after_change()
        self._changed()

    # ------------------------------------------------------------ whispers

    def whisper(self, pid, text: str, kind: str = "chat", **fields) -> dict:
        """Add a private log entry; ``can_read`` decides who sees it."""
        self.log_seq += 1
        entry = {"id": self.log_seq, "ts": int(self.clock() * 1000), "kind": kind, "text": text, **fields}
        if pid:
            entry["pid"] = pid
            entry["name"] = self._name(pid)
        self.whispers.append(entry)
        if len(self.whispers) > WHISPER_LIMIT:
            del self.whispers[: len(self.whispers) - WHISPER_LIMIT]
        return entry

    # ------------------------------------------------------------ views

    def game_view(self, pid, view: dict) -> None:
        super().game_view(pid, view)
        m = self.match
        if m is not None and view.get("match") is not None:
            view["match"]["phase_seconds"] = self.phase_seconds(m.phase) if m.phase != "over" else 0
            view["match"]["quick"] = self._quick_at is not None and self.live
        if self.whispers:
            mine = [w for w in self.whispers if self.can_read(pid, w)][-LOG_SENT:]
            if mine:
                view["log"] = sorted(view["log"] + mine, key=lambda e: e["id"])

    # ------------------------------------------------------------ persistence

    def dump(self) -> dict:
        out = super().dump()
        out["whispers"] = self.whispers
        return out

    def load(self, data: dict) -> None:
        super().load(data)
        self.whispers = data.get("whispers", [])
