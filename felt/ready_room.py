"""Match rooms with holds that people can cut short (Sâm, Kabom).

A ``MatchRoom`` waits a fixed time whenever ``engine.between()`` is true. A
``ReadyRoom`` also moves on as soon as everyone who is here has said they're
ready, so nobody sits through a countdown the whole table is done with.

On top of MatchRoom's engine interface, the engine provides:

  all_ready(present) -> bool   everyone in ``present`` is done with this hold
  ready(pid)                   mark a player as done

A hold that stops being one (a decision came in, a player left) drops its
timer, so the next hold always starts with its full time.
"""
from __future__ import annotations

from .match_room import MatchRoom
from .room import GameError

RESTORE_HOLD = 10.0  # after a restart people need a moment to reconnect


class ReadyRoom(MatchRoom):
    def present(self) -> set:
        """Players a hold waits for: connected, not away, still in the game."""
        m = self.match
        return {p.id for p in self.players.values() if p.connected and not p.away and m.is_playing(p.id)}

    def _drop_hold(self) -> None:
        self._clear_timer("next")
        self.next_round_at = None

    def _after_change(self) -> None:
        m = self.match
        if self.live and not self.paused and m.between():
            here = self.present()
            if here and m.all_ready(here):
                self._drop_hold()
                m.advance(self.rng)
                self._turn_key = None
        if not self.live or not m.between():
            self._drop_hold()
        super()._after_change()

    def hold_move(self, pid, msg, fn) -> None:
        """A move that isn't on anybody's clock (ready, declare, a shout)."""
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
            raise GameError(str(e), getattr(e, "code", "bad_request")) from None
        self._acted(pid)
        self._after_change()
        self._changed()

    def cmd_ready(self, pid, msg):
        self.hold_move(pid, msg, lambda m: m.ready(pid))

    def set_paused(self, pid, paused: bool) -> None:
        was = self.paused
        super().set_paused(pid, paused)
        if was and not self.paused and self.live and self.match.between():
            self._schedule_next(self.between_delay())  # a full hold again, not a second and a half
            self._changed()

    def on_restore(self, now: float) -> None:
        super().on_restore(now)
        if self.live and self.match.between() and not self.paused:
            self._schedule_next(max(RESTORE_HOLD, self.between_delay()))
