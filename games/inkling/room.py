"""An Inkling room: draw the secret word, guess everyone else's.

``PhaseRoom`` supplies the phase clock (choose → draw → reveal), pausing,
presence, the scoreboard and persistence. This class adds:

* guessing through the normal chat: a right answer is never shown to anyone
  (you just score), a near miss tells only you that you're close, and once
  you've got it you chat in a private "solved" channel so you can't spoil it;
* the drawing stream: the artist sends small batches of ops, the room
  validates them and forwards them as ``ink`` events to everyone else (not in
  the state snapshots, which stay small). Anyone who joins or reconnects
  mid-drawing asks for a ``sketch`` and gets the whole drawing so far;
* hint letters revealed as the clock runs down.
"""
from __future__ import annotations

from felt.match_room import MatchPlayer
from felt.phase_room import PhaseRoom
from felt.room import CHAT_INTERVAL, GameError, clean_text

from .engine import Game, InklingError, parse_custom

CHOOSE_SECONDS = 15.0
REVEAL_SECONDS = 7.0
QUICK = {"choose": 0.5, "draw": 1.5}
HINT_AT = {1: (0.6,), 2: (0.5, 0.75)}  # fraction of the drawing time gone when each hint letter appears
SKETCH_INTERVAL = 1.0  # one full-drawing sync per player per second at most

DEFAULT_SETTINGS = {
    "rounds": 3,
    "draw_seconds": 80,
    "hints": True,
    "custom_words": "",
    "custom_only": False,
}

_SCHEMA = {
    "rounds": (1, 8, "Rounds"),
    "draw_seconds": (30, 240, "Drawing time"),
    "hints": bool,
    "custom_words": ("text", 4000),
    "custom_only": bool,
}

Player = MatchPlayer


class Room(PhaseRoom):
    GAME = "inkling"
    TITLE = "Inkling"
    MAX_PLAYERS = 12
    MIN_PLAYERS = 2
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Engine = Game
    ENGINE_ERRORS = (InklingError,)
    LEFT_TEXT = "{name} left the game"
    QUICK = QUICK

    def setup(self) -> None:
        super().setup()
        self._last_sketch: dict[str, float] = {}

    # ------------------------------------------------------------ phases

    def phase_seconds(self, phase: str) -> float:
        return {"choose": CHOOSE_SECONDS, "draw": float(self.settings["draw_seconds"]),
                "reveal": REVEAL_SECONDS}.get(phase, 5.0)

    def resolve_phase(self, m) -> None:
        m.resolve(self.rng, self.present_ids(self.clock()))

    def _sync_timers(self) -> None:
        super()._sync_timers()
        self._clear_timer("hint")
        m = self.match
        if not self.live or self.paused or m.phase != "draw" or self._phase_base is None:
            return
        due = HINT_AT.get(m.hints_total, ())
        i = len(m.revealed)
        if i >= len(due):
            return
        total = self.phase_seconds("draw")
        at = self._phase_base - total * (1 - due[i])
        self._set_timer("hint", max(0.0, at - self.clock()), self._hint)

    def _hint(self) -> None:
        m = self.match
        if not self.live or self.paused or m.phase != "draw":
            return
        m.reveal_hint(self.rng)
        self._after_change()
        self._changed()

    # ------------------------------------------------------------ MatchRoom hooks

    def custom_words(self) -> list[str]:
        return parse_custom(self.settings.get("custom_words", ""))

    def new_match(self, players):
        s = self.settings
        try:
            return Game.start([p.id for p in players], laps=s["rounds"], rng=self.rng, custom=self.custom_words(),
                              custom_only=s["custom_only"], hints=s["hints"])
        except InklingError as e:
            raise GameError(str(e)) from None

    def started_text(self) -> str:
        s = self.settings
        own = len(self.custom_words())
        extra = f" · {own} words of your own" if own else ""
        return f"{len(self.match.ids)} players · {s['rounds']} rounds · {s['draw_seconds']}s to draw{extra}"

    def match_winners(self, m) -> list:
        return [p for p in (m.winners if m else []) if p in self.players]

    def win_text(self, winners: list) -> str | None:
        m = self.match
        if not winners or not m:
            return None
        pts = m.scores.get(winners[0], 0)
        names = " and ".join(self._name(w) for w in winners)
        verb = "tie for" if len(winners) > 1 else "wins"
        return f"🏆 {names} {verb} game {self.game_no} with {pts:,} points!"

    def on_join(self, p, adopted: bool = False) -> None:
        if adopted:
            return
        if self.live:
            self.match.add(p.id)
            self._log(f"{p.name} jumped in — guessing now, drawing at the end of this round", kind="join", pid=p.id)
        else:
            self._log(f"{p.name} grabbed a pencil", kind="join", pid=p.id)

    def on_connect(self, p) -> None:
        super().on_connect(p)
        if self.live and not self.match.has_player(p.id):  # sat out the start, now back: deal them in
            self.match.add(p.id)

    def match_player_view(self, p, playing: bool) -> dict:
        m = self.match
        return {"points": m.scores.get(p.id, 0) if m is not None and self.status != "lobby" else 0}

    def settings_changed(self, old: dict, new: dict) -> None:
        later = " (from the next game)" if self.live else ""
        if new["custom_words"] != old["custom_words"]:
            n = len(parse_custom(new["custom_words"]))
            self._log(f"Your own words: {n}{later}", kind="system")
        if new["draw_seconds"] != old["draw_seconds"]:
            self._log(f"Drawing time: {new['draw_seconds']}s" + (" (from the next turn)" if self.live else ""),
                      kind="system")
        if new["rounds"] != old["rounds"]:
            self._log(f"Rounds: {new['rounds']}{later}", kind="system")

    # ------------------------------------------------------------ moves

    def cmd_pick(self, pid, msg):
        index = msg.get("index")
        self.phase_move(pid, msg, lambda m: m.pick(pid, index))

    def cmd_draw(self, pid, msg):
        self._player(pid)
        m = self.match
        if not self.live or m.phase != "draw" or pid != m.artist:
            raise GameError("You're not drawing right now", "stale")
        if msg.get("turn") != m.turn:
            raise GameError("That drawing is finished", "stale")
        try:
            start, ops = m.add_ops(pid, msg.get("ops"))
        except InklingError as e:
            raise GameError(str(e)) from None
        self._emit({"type": "ink", "turn": m.turn, "from": start, "ops": ops, "skip": pid})

    def cmd_sketch(self, pid, msg):
        """Send this player the whole drawing so far (after joining or reconnecting)."""
        self._player(pid)
        m = self.match
        now = self.clock()
        if now - self._last_sketch.get(pid, 0.0) < SKETCH_INTERVAL:
            return
        self._last_sketch[pid] = now
        if m is None or m.phase == "over":
            return
        self._emit({"type": "sketch", "turn": m.turn, "ops": list(m.ops), "to": [pid]})

    # ------------------------------------------------------------ chat = guessing

    def cmd_chat(self, pid, msg):
        p = self._player(pid)
        m = self.match
        if not self.live or m.phase != "draw" or not m.has_player(pid):
            return self.chat(pid, msg.get("text"))
        text = clean_text(msg.get("text"), 120)
        if not text:
            return
        now = self.clock()
        if now - p.last_chat < CHAT_INTERVAL:
            raise GameError("Slow down a little")
        p.last_chat = now
        if pid == m.artist:
            if m.word_in(text):
                raise GameError("No spelling it out — draw it! ✏️")
            self._log(text, kind="chat", pid=pid)
        elif pid in m.solved:
            self.whisper(pid, text, ch="solved", turn=m.turn)
        else:
            verdict = m.guess(pid, text, self.time_left() / self.phase_seconds("draw"))
            if verdict == "correct":
                self.whisper(None, f"🎉 You got it: “{m.word}”!", kind="win", to=[pid])
            else:
                self._log(text, kind="chat", pid=pid)
                if verdict == "close":
                    self.whisper(None, f"“{text}” is close!", kind="close", to=[pid])
        self._after_change()
        self._changed()

    def can_read(self, pid, entry) -> bool:
        if "to" in entry:
            return pid in entry["to"]
        if entry.get("ch") == "solved":
            m = self.match
            if m is None:
                return False
            if entry.get("turn") == m.turn and m.phase != "over":
                return pid == m.artist or pid in m.solved
            for h in m.history:
                if h["turn"] == entry.get("turn"):
                    return pid == h["artist"] or pid in h["solvers"]
            return False
        return False

    # ------------------------------------------------------------ views

    def room_view(self) -> dict:
        out = super().room_view()
        out["custom_count"] = len(self.custom_words())
        return out

    def game_view(self, pid, view: dict) -> None:
        super().game_view(pid, view)
        m = self.match
        if m is not None and view.get("match") is not None and self.live and m.phase == "draw":
            view["match"]["time_left"] = round(self.time_left(), 2)

    def standings(self) -> list[dict]:
        rows = super().standings()
        m = self.match
        if m is not None:
            for r in rows:
                r["points"] = m.scores.get(r["id"], 0)
        return rows

