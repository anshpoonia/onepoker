"""A poker room: seats, host controls, hand lifecycle, timers and the ledger.

The room owns everything that happens *between* hands (who is dealt in, where
the button goes, blinds, rebuys, departures) and drives the ``Hand`` engine
during a hand (turn timers, auto check/fold, all-in runouts).

It never touches the network. Time and timers are injected (``clock`` and a
``scheduler`` with ``call_later(delay, fn) -> handle.cancel()``), which makes
the whole thing deterministic under test. All methods are synchronous and are
called from a single event loop, so there are no races.
"""
from __future__ import annotations

import logging
import random
import re
import secrets
import time
import unicodedata
from dataclasses import asdict, dataclass

from .cards import shuffled_deck
from .engine import ActionError, Hand
from .evaluator import describe_cards

log = logging.getLogger("felt.room")

MAX_PLAYERS = 10
DISCONNECT_GRACE = 15.0  # seconds a disconnected player gets on their turn
AWAY_AFTER = 30.0  # disconnected this long at deal time -> sat out
RUNOUT_DELAY = 1.7
UNCONTESTED_DELAY = 2.8
SHOWDOWN_DELAY = 6.0
EXTRA_POT_DELAY = 1.5
HOST_HANDOFF_AFTER = 90.0
LOG_LIMIT = 300
LOG_SENT = 120
CHAT_INTERVAL = 0.5
REACTIONS = ("👍", "😂", "🔥", "😱", "😭", "🤡", "💀", "🙏", "👏", "🫡")

DEFAULT_SETTINGS = {
    "starting_stack": 1000,
    "small_blind": 5,
    "big_blind": 10,
    "ante": 0,
    "turn_seconds": 30,
    "allow_rebuy": False,
    "blind_up_minutes": 0,
}

_LIMITS = {
    "starting_stack": (1, 1_000_000_000, "Starting chips"),
    "small_blind": (1, 100_000_000, "Small blind"),
    "big_blind": (1, 200_000_000, "Big blind"),
    "ante": (0, 100_000_000, "Ante"),
    "turn_seconds": (0, 600, "Turn timer"),
    "blind_up_minutes": (0, 240, "Blind increase interval"),
}


class GameError(Exception):
    """A request that can't be honoured. The message is shown to the player."""

    def __init__(self, message: str, code: str = "bad_request"):
        super().__init__(message)
        self.code = code


def clean_settings(raw, base: dict) -> dict:
    if not isinstance(raw, dict):
        raise GameError("Settings must be an object")
    out = dict(base)
    for key, (lo, hi, label) in _LIMITS.items():
        if key not in raw or raw[key] is None or raw[key] == "":
            continue
        v = raw[key]
        if isinstance(v, str) and v.strip().lstrip("-").isdigit():
            v = int(v.strip())
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        if isinstance(v, bool) or not isinstance(v, int):
            raise GameError(f"{label} must be a whole number")
        if not lo <= v <= hi:
            raise GameError(f"{label} must be between {lo:,} and {hi:,}")
        out[key] = v
    if "allow_rebuy" in raw:
        out["allow_rebuy"] = bool(raw["allow_rebuy"])
    if out["big_blind"] < out["small_blind"]:
        raise GameError("The big blind can't be smaller than the small blind")
    if 0 < out["turn_seconds"] < 5:
        raise GameError("Turn timer must be at least 5 seconds (or 0 for no limit)")
    return out


def clean_name(raw) -> str:
    if not isinstance(raw, str):
        raise GameError("Pick a name")
    name = unicodedata.normalize("NFC", raw)
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C")
    name = re.sub(r"\s+", " ", name).strip()[:16].strip()
    if not name:
        raise GameError("Pick a name")
    return name


def clean_text(raw, limit=240) -> str:
    if not isinstance(raw, str):
        return ""
    text = "".join(ch for ch in raw if unicodedata.category(ch)[0] != "C" or ch == " ")
    return re.sub(r"\s+", " ", text).strip()[:limit]


def as_int(value, label="Amount") -> int:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int):
        raise GameError(f"{label} must be a whole number")
    return value


@dataclass
class Player:
    id: str
    token: str
    name: str
    seat: int
    stack: int
    buy_in: int
    connected: bool = False
    disconnected_at: float | None = None
    sitting_out: bool = False
    away: str | None = None  # why they were sat out automatically: "disconnected" | "timeout"
    leaving: bool = False
    missed: int = 0
    rebuys: int = 0
    pending_chips: int = 0
    last_chat: float = 0.0
    last_react: float = 0.0


class Room:
    def __init__(self, code: str, settings: dict | None = None, *, clock=time.time, scheduler=None, rng=None):
        self.code = code
        self.settings = dict(settings or DEFAULT_SETTINGS)
        self.clock = clock
        self.scheduler = scheduler
        self.rng = rng or random.SystemRandom()
        self.created_at = clock()
        self.players: dict[str, Player] = {}
        self.departed: list[dict] = []
        self.host_id: str | None = None
        self.status = "lobby"  # lobby | playing | over
        self.paused = False
        self.hand: Hand | None = None
        self.hand_settled = True
        self.hand_no = 0
        self.button_seat: int | None = None
        self.level_started_at: float | None = None
        self.next_hand_at: float | None = None
        self.turn_deadline: float | None = None
        self.turn_started: float | None = None
        self.winner_id: str | None = None
        self.log: list[dict] = []
        self.log_seq = 0
        self.version = 0
        self.last_activity = clock()
        self.on_change = None  # callback(room)
        self.on_event = None  # callback(room, event_dict)
        self._timers: dict = {}
        self._turn_key = None
        self._turn_base: float | None = None
        self._restore_grace: float | None = None

    # ------------------------------------------------------------ plumbing

    def _changed(self) -> None:
        self.version += 1
        self.last_activity = self.clock()
        if self.on_change:
            self.on_change(self)

    def _emit(self, event: dict) -> None:
        if self.on_event:
            self.on_event(self, event)

    def _set_timer(self, name: str, delay: float, fn) -> None:
        self._clear_timer(name)
        if self.scheduler is None:
            return

        def run():
            self._timers.pop(name, None)
            try:
                fn()
            except Exception:  # never let a timer bug wedge the table
                log.exception("room %s: timer %s failed", self.code, name)
                self._changed()

        self._timers[name] = self.scheduler.call_later(max(0.0, delay), run)

    def _clear_timer(self, name: str) -> None:
        handle = self._timers.pop(name, None)
        if handle is not None:
            handle.cancel()

    def close(self) -> None:
        for name in list(self._timers):
            self._clear_timer(name)

    def _log(self, text: str, kind: str = "info", pid: str | None = None, cards=None) -> None:
        self.log_seq += 1
        entry = {"id": self.log_seq, "ts": int(self.clock() * 1000), "kind": kind, "text": text}
        if pid:
            entry["pid"] = pid
            entry["name"] = self._name(pid)
        if cards:
            entry["cards"] = list(cards)
        self.log.append(entry)
        if len(self.log) > LOG_LIMIT:
            del self.log[: len(self.log) - LOG_LIMIT]

    def _name(self, pid) -> str:
        p = self.players.get(pid)
        if p:
            return p.name
        for d in reversed(self.departed):
            if d["id"] == pid:
                return d["name"]
        return "Someone"

    def _drain_hand_log(self) -> None:
        if not self.hand:
            return
        for e in self.hand.log:
            pid = e.get("pid")
            text = f"{self._name(pid)} {e['text']}" if pid else e["text"]
            self._log(text, kind=e.get("kind", "action"), pid=pid, cards=e.get("cards"))
        self.hand.log.clear()

    def _player(self, pid) -> Player:
        p = self.players.get(pid)
        if p is None:
            raise GameError("You're not seated at this table", "no_seat")
        return p

    def _require_host(self, pid) -> Player:
        p = self._player(pid)
        if pid != self.host_id:
            raise GameError("Only the host can do that")
        return p

    @property
    def hand_active(self) -> bool:
        return self.hand is not None and self.hand.phase != "complete"

    def in_active_hand(self, pid) -> bool:
        return self.hand_active and self.hand.player(pid) is not None

    def player_by_token(self, token) -> Player | None:
        if not isinstance(token, str) or not token:
            return None
        for p in self.players.values():
            if p.token and secrets.compare_digest(p.token, token):
                return p
        return None

    def _blinds(self) -> tuple[int, int, int]:
        s = self.settings
        return s["small_blind"], s["big_blind"], s["ante"]

    # --------------------------------------------------------- membership

    def join(self, raw_name) -> Player:
        name = clean_name(raw_name)
        if len(self.players) >= MAX_PLAYERS:
            raise GameError(f"This table is full ({MAX_PLAYERS} players)", "full")
        taken = {p.name.lower() for p in self.players.values()}
        base, n = name, 2
        while name.lower() in taken:
            suffix = f" {n}"
            name = base[: 16 - len(suffix)] + suffix
            n += 1
        used = {p.seat for p in self.players.values()}
        seat = min(set(range(MAX_PLAYERS)) - used)
        pid = secrets.token_hex(4)
        while pid in self.players:
            pid = secrets.token_hex(4)
        stack = self.settings["starting_stack"]
        p = Player(id=pid, token=secrets.token_urlsafe(18), name=name, seat=seat, stack=stack, buy_in=stack,
                   connected=True)
        self.players[pid] = p
        if self.host_id not in self.players:
            self.host_id = pid
        self._log(f"{name} sat down with {stack:,}", kind="join", pid=pid)
        self._deal_soon_if_idle()
        self._changed()
        return p

    def connect(self, pid) -> None:
        p = self.players.get(pid)
        if not p:
            return
        p.connected = True
        p.disconnected_at = None
        if p.away == "disconnected" and p.sitting_out:
            p.sitting_out = False
            p.away = None
            p.missed = 0
            self._log(f"{p.name} is back", kind="join", pid=pid)
            self._deal_soon_if_idle()
        if pid == self.host_id:
            self._clear_timer("host")
        self._sync_timers()
        self._changed()

    def disconnect(self, pid) -> None:
        p = self.players.get(pid)
        if not p or not p.connected:
            return
        p.connected = False
        p.disconnected_at = self.clock()
        if pid == self.host_id:
            self._set_timer("host", HOST_HANDOFF_AFTER, self._host_handoff)
        self._sync_timers()
        self._changed()

    def _host_handoff(self) -> None:
        host = self.players.get(self.host_id)
        if host and host.connected:
            return
        candidates = sorted((p for p in self.players.values() if p.connected), key=lambda p: p.seat)
        if candidates:
            self.host_id = candidates[0].id
            self._log(f"{candidates[0].name} is now the host (previous host went missing)", kind="system")
            self._changed()

    def leave(self, pid) -> None:
        p = self._player(pid)
        if self.in_active_hand(pid):
            p.leaving = True
            if self.hand.force_fold(pid):
                self._after_hand_change()
            self._log(f"{p.name} will leave after this hand", kind="system", pid=pid)
        else:
            self._remove(p)
        self._changed()

    def kick(self, pid, target) -> None:
        self._require_host(pid)
        if target == pid:
            raise GameError("You can't remove yourself — use Leave")
        p = self._player_target(target)
        p.token = ""  # can no longer reconnect
        self._log(f"{p.name} was removed by the host", kind="system", pid=p.id)
        self._emit({"type": "kicked", "pid": p.id})
        if self.in_active_hand(p.id):
            p.leaving = True
            p.connected = False
            p.disconnected_at = self.clock()
            if self.hand.force_fold(p.id):
                self._after_hand_change()
            self._sync_timers()
        else:
            self._remove(p)
        self._changed()

    def _player_target(self, target) -> Player:
        p = self.players.get(target) if isinstance(target, str) else None
        if p is None:
            raise GameError("That player isn't at the table")
        return p

    def _remove(self, p: Player) -> None:
        self.players.pop(p.id, None)
        total = p.stack + p.pending_chips
        self.departed.append({"id": p.id, "name": p.name, "buy_in": p.buy_in, "cash_out": total})
        self._log(f"{p.name} left with {total:,}", kind="leave", pid=p.id)
        if self.host_id == p.id:
            remaining = sorted(self.players.values(), key=lambda q: (not q.connected, q.seat))
            self.host_id = remaining[0].id if remaining else None
            if remaining:
                self._log(f"{remaining[0].name} is now the host", kind="system")

    def make_host(self, pid, target) -> None:
        self._require_host(pid)
        p = self._player_target(target)
        self.host_id = p.id
        self._log(f"{p.name} is now the host", kind="system")
        self._changed()

    # ------------------------------------------------------- game control

    def _ready_players(self) -> list[Player]:
        return [p for p in self.players.values() if p.stack > 0 and not p.sitting_out and not p.leaving]

    def start(self, pid) -> None:
        self._require_host(pid)
        if self.status == "playing":
            raise GameError("The game is already running")
        if self.status == "over":
            raise GameError("Start a new game first")
        if len(self._ready_players()) < 2:
            raise GameError("You need at least 2 players to start")
        self.status = "playing"
        self.paused = False
        self.level_started_at = self.clock()
        self.button_seat = None
        sb, bb, _ = self._blinds()
        self._log(f"Game on! Blinds {sb:,}/{bb:,}", kind="system")
        self._start_hand()
        self._changed()

    def set_paused(self, pid, paused: bool) -> None:
        self._require_host(pid)
        if self.status != "playing":
            raise GameError("The game isn't running")
        if paused == self.paused:
            return
        self.paused = paused
        if paused:
            self._log("Host paused the game — no new hands, no turn timer", kind="system")
        else:
            self._turn_key = None  # fresh clock for whoever is to act
            self._log("Host resumed the game", kind="system")
            self._deal_soon_if_idle()
        self._sync_timers()
        self._changed()

    def end_game(self, pid) -> None:
        self._require_host(pid)
        if self.status != "playing":
            raise GameError("The game isn't running")
        if self.hand_active:
            self._log(f"Hand #{self.hand.number} cancelled — all bets returned", kind="system")
            self.hand = None
            self.hand_settled = True
        self._game_over()
        self._changed()

    def _game_over(self, winner: Player | None = None) -> None:
        for name in ("turn", "runout", "next"):
            self._clear_timer(name)
        self.turn_deadline = None
        self.next_hand_at = None
        self.status = "over"
        self.paused = False
        if winner is None and self.players:
            winner = max(self.players.values(), key=lambda p: p.stack - p.buy_in)
        self.winner_id = winner.id if winner else None
        if winner and len([p for p in self.players.values() if p.stack > 0]) == 1:
            self._log(f"🏆 {winner.name} has all the chips — game over!", kind="system")
        else:
            self._log("Game over — final standings are in", kind="system")

    def reset(self, pid) -> None:
        self._require_host(pid)
        if self.status == "playing":
            raise GameError("End the current game first")
        stack = self.settings["starting_stack"]
        for p in self.players.values():
            p.stack = stack
            p.buy_in = stack
            p.rebuys = 0
            p.pending_chips = 0
            p.sitting_out = False
            p.away = None
            p.missed = 0
        self.departed = []
        self.hand = None
        self.hand_settled = True
        self.hand_no = 0
        self.button_seat = None
        self.winner_id = None
        self.status = "lobby"
        self._log(f"New game — everyone starts with {stack:,}", kind="system")
        self._changed()

    def update_settings(self, pid, raw) -> None:
        self._require_host(pid)
        old = self.settings
        new = clean_settings(raw, old)
        self.settings = new
        if (new["small_blind"], new["big_blind"], new["ante"]) != (old["small_blind"], old["big_blind"], old["ante"]):
            self.level_started_at = self.clock()
            ante = f", ante {new['ante']:,}" if new["ante"] else ""
            when = " from next hand" if self.hand_active else ""
            self._log(f"Blinds set to {new['small_blind']:,}/{new['big_blind']:,}{ante}{when}", kind="system")
        if new["turn_seconds"] != old["turn_seconds"]:
            t = f"{new['turn_seconds']}s" if new["turn_seconds"] else "off"
            self._log(f"Turn timer: {t}", kind="system")
        if new["allow_rebuy"] != old["allow_rebuy"]:
            self._log("Rebuys are " + ("on" if new["allow_rebuy"] else "off"), kind="system")
        if new["starting_stack"] != old["starting_stack"]:
            self._log(f"Buy-in is now {new['starting_stack']:,}", kind="system")
        if new["blind_up_minutes"] != old["blind_up_minutes"]:
            m = new["blind_up_minutes"]
            self.level_started_at = self.clock()
            self._log(f"Blinds double every {m} min" if m else "Blind increases off", kind="system")
        self._changed()

    def give_chips(self, pid, target, amount) -> None:
        self._require_host(pid)
        p = self._player_target(target)
        amount = as_int(amount)
        if not 1 <= amount <= 1_000_000_000:
            raise GameError("Amount must be between 1 and 1,000,000,000")
        p.buy_in += amount
        if self.in_active_hand(p.id):
            p.pending_chips += amount
            self._log(f"Host added {amount:,} chips for {p.name} (after this hand)", kind="system", pid=p.id)
        else:
            p.stack += amount
            self._log(f"Host added {amount:,} chips for {p.name}", kind="system", pid=p.id)
            self._deal_soon_if_idle()
        self._changed()

    def rebuy(self, pid) -> None:
        p = self._player(pid)
        if not self.settings["allow_rebuy"]:
            raise GameError("Rebuys are turned off — ask the host for chips")
        if self.status == "over":
            raise GameError("The game is over")
        if p.stack > 0 or self.in_active_hand(pid):
            raise GameError("You can only rebuy when you're out of chips")
        amount = self.settings["starting_stack"]
        p.stack += amount
        p.buy_in += amount
        p.rebuys += 1
        if p.away is None:
            p.sitting_out = False
        self._log(f"{p.name} rebought for {amount:,}", kind="system", pid=pid)
        self._deal_soon_if_idle()
        self._changed()

    def _deal_soon_if_idle(self) -> None:
        """Kick off the next hand if the table is running but idle (e.g. someone
        joined or rebought while there weren't enough players)."""
        if (self.status == "playing" and not self.paused and not self.hand_active
                and "next" not in self._timers):
            self._schedule_next_hand(1.5)

    def sit_out(self, pid, value: bool) -> None:
        p = self._player(pid)
        value = bool(value)
        if p.sitting_out == value:
            return
        p.sitting_out = value
        p.away = None
        p.missed = 0
        if value:
            self._log(f"{p.name} is sitting out" + (" after this hand" if self.in_active_hand(pid) else ""),
                      kind="system", pid=pid)
        else:
            self._log(f"{p.name} is back in", kind="system", pid=pid)
            self._deal_soon_if_idle()
        self._changed()

    def chat(self, pid, text) -> None:
        p = self._player(pid)
        text = clean_text(text)
        if not text:
            return
        now = self.clock()
        if now - p.last_chat < CHAT_INTERVAL:
            raise GameError("Slow down a little")
        p.last_chat = now
        self._log(text, kind="chat", pid=pid)
        self._changed()

    def react(self, pid, emoji) -> None:
        p = self._player(pid)
        if emoji not in REACTIONS:
            raise GameError("Unknown reaction")
        now = self.clock()
        if now - p.last_react < CHAT_INTERVAL:
            return
        p.last_react = now
        self._emit({"type": "react", "pid": pid, "emoji": emoji})

    def show_cards(self, pid) -> None:
        self._player(pid)
        if not self.hand or self.hand.phase != "complete":
            raise GameError("You can show your cards once the hand is over")
        if not self.hand.show(pid):
            raise GameError("Nothing to show")
        self._drain_hand_log()
        self._changed()

    # ------------------------------------------------------- hand lifecycle

    def act(self, pid, action, amount=None, seq=None, hand_no=None) -> None:
        self._player(pid)
        h = self.hand
        if h is None or h.phase != "betting":
            raise GameError("There's nothing to act on right now", "stale")
        if (hand_no is not None and hand_no != h.number) or (seq is not None and seq != h.action_seq):
            raise GameError("The table moved on — check the action and try again", "stale")
        if not isinstance(action, str):
            raise GameError("Unknown action")
        try:
            h.act(pid, action, amount)
        except ActionError as e:
            raise GameError(str(e)) from None
        self.players[pid].missed = 0
        self._after_hand_change()
        self._changed()

    def _schedule_next_hand(self, delay: float) -> None:
        self.next_hand_at = self.clock() + delay
        self._set_timer("next", delay, self._next_hand)

    def _start_hand(self) -> None:
        if self.status != "playing" or self.paused or self.hand_active:
            return
        now = self.clock()
        for p in self.players.values():
            if (not p.connected and p.disconnected_at is not None and now - p.disconnected_at > AWAY_AFTER
                    and not p.sitting_out):
                p.sitting_out = True
                p.away = "disconnected"
                self._log(f"{p.name} is away (disconnected) — sitting out", kind="system", pid=p.id)

        minutes = self.settings["blind_up_minutes"]
        if minutes and self.level_started_at and now - self.level_started_at >= minutes * 60:
            s = self.settings
            s["small_blind"] = min(s["small_blind"] * 2, _LIMITS["small_blind"][1])
            s["big_blind"] = min(s["big_blind"] * 2, _LIMITS["big_blind"][1])
            s["ante"] = min(s["ante"] * 2, _LIMITS["ante"][1])
            self.level_started_at = now
            self._log(f"⏫ Blinds up: {s['small_blind']:,}/{s['big_blind']:,}", kind="system")

        ready = sorted(self._ready_players(), key=lambda p: p.seat)
        if len(ready) < 2:
            self.hand = None
            self.hand_settled = True
            self.next_hand_at = None
            return

        seats = [p.seat for p in ready]
        if self.button_seat is None:
            self.button_seat = self.rng.choice(seats)
        else:
            self.button_seat = next((s for s in seats if s > self.button_seat), seats[0])
        self.hand_no += 1
        sb, bb, ante = self._blinds()
        self.hand = Hand.start(self.hand_no, [(p.id, p.seat, p.stack) for p in ready], self.button_seat,
                               sb, bb, ante, deck=shuffled_deck(self.rng))
        self.hand_settled = False
        self.next_hand_at = None
        self._turn_key = None
        dealer = next(p for p in ready if p.seat == self.button_seat)
        ante_txt = f" · ante {ante:,}" if ante else ""
        self._log(f"Hand #{self.hand_no} · blinds {sb:,}/{bb:,}{ante_txt} · {dealer.name} deals", kind="hand")
        self._after_hand_change()

    def _after_hand_change(self) -> None:
        self._drain_hand_log()
        if self.hand and self.hand.phase == "complete" and not self.hand_settled:
            self._settle_hand()
        self._sync_timers()

    def _settle_hand(self) -> None:
        h = self.hand
        self.hand_settled = True
        start_total = sum(p.start_stack for p in h.players)
        end_total = sum(p.stack for p in h.players)
        if start_total != end_total:  # should be impossible; the fuzz tests guard this
            log.error("room %s hand %s: chip mismatch %s != %s", self.code, h.number, start_total, end_total)
        for hp in h.players:
            p = self.players.get(hp.id)
            if p is not None:
                p.stack = hp.stack
        delay = UNCONTESTED_DELAY
        if h.showdown:
            delay = SHOWDOWN_DELAY + EXTRA_POT_DELAY * max(0, len(h.results) - 1)
        self._schedule_next_hand(delay)

    def _next_hand(self) -> None:
        self.next_hand_at = None
        # Departures, chips granted mid-hand.
        for p in list(self.players.values()):
            if p.pending_chips:
                p.stack += p.pending_chips
                p.pending_chips = 0
            if p.leaving:
                self._remove(p)
        if self.status != "playing":
            self._changed()
            return
        if self.paused:  # keep the last result on the table until the host resumes
            self._changed()
            return
        with_chips = [p for p in self.players.values() if p.stack > 0]
        if len(self.players) >= 2 and len(with_chips) == 1 and not self.settings["allow_rebuy"]:
            self.hand = None
            self._game_over(with_chips[0])
            self._changed()
            return
        self._start_hand()
        self._changed()

    def _sync_timers(self) -> None:
        h = self.hand
        if h is None or h.phase == "complete":
            self._clear_timer("turn")
            self._clear_timer("runout")
            self.turn_deadline = None
            self.turn_started = None
            return
        if h.phase == "runout":
            self._clear_timer("turn")
            self.turn_deadline = None
            self.turn_started = None
            if "runout" not in self._timers:
                self._set_timer("runout", RUNOUT_DELAY, self._on_runout)
            return

        now = self.clock()
        key = (h.number, h.action_seq, h.to_act)
        if key != self._turn_key:
            self._turn_key = key
            self.turn_started = now
            seconds = self.settings["turn_seconds"]
            self._turn_base = now + seconds if seconds else None
        actor = self.players.get(h.players[h.to_act].id)
        deadline = None if self.paused else self._turn_base
        if not self.paused and (actor is None or not actor.connected):
            since = max(self.turn_started, (actor.disconnected_at if actor else None) or now)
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
        h = self.hand
        if h is None or h.phase != "betting":
            return
        if self.turn_deadline is None or self.clock() < self.turn_deadline - 0.05:
            self._sync_timers()
            return
        idx = h.to_act
        hp = h.players[idx]
        p = self.players.get(hp.id)
        legal = h.legal_actions(idx)
        name = p.name if p else "Someone"
        self._log(f"{name} ran out of time", kind="warn", pid=hp.id)
        h.act(hp.id, "check" if legal["check"] else "fold")
        if p is not None:
            p.missed += 1
            if (not p.connected or p.missed >= 2) and not p.sitting_out and not p.leaving:
                p.sitting_out = True
                p.away = "disconnected" if not p.connected else "timeout"
                self._log(f"{name} is sitting out", kind="system", pid=p.id)
        self._after_hand_change()
        self._changed()

    def _on_runout(self) -> None:
        h = self.hand
        if h is None or h.phase != "runout":
            return
        h.runout_step()
        self._after_hand_change()
        self._changed()

    # ---------------------------------------------------------------- views

    def _display_stack(self, p: Player) -> int:
        if self.hand_active:
            hp = self.hand.player(p.id)
            if hp is not None:
                return hp.stack
        return p.stack

    def standings(self) -> list[dict]:
        rows = []
        for p in self.players.values():
            total = p.stack + p.pending_chips
            rows.append({"id": p.id, "name": p.name, "buy_in": p.buy_in, "final": total,
                         "net": total - p.buy_in, "left": False})
        for d in self.departed:
            rows.append({"id": d["id"], "name": d["name"], "buy_in": d["buy_in"], "final": d["cash_out"],
                         "net": d["cash_out"] - d["buy_in"], "left": True})
        rows.sort(key=lambda r: r["net"], reverse=True)
        return rows

    def _waiting_reason(self) -> str | None:
        if self.status == "lobby":
            return "Waiting for the host to start"
        if self.status == "over":
            return "Game over"
        if self.paused:
            return "Paused by the host"
        if self.hand_active or self.next_hand_at is not None:
            return None
        if len(self.players) < 2:
            return "Waiting for more players"
        with_chips = [p for p in self.players.values() if p.stack > 0]
        if len(with_chips) <= 1:
            if self.settings["allow_rebuy"]:
                return "Waiting for a rebuy — or the host can end the game"
            return "Waiting for players with chips"
        return "Waiting for players to sit in"

    def view_for(self, pid) -> dict:
        now = self.clock()
        ms = lambda t: int(t * 1000) if t else None  # noqa: E731
        players = []
        for p in sorted(self.players.values(), key=lambda q: q.seat):
            players.append({
                "id": p.id,
                "name": p.name,
                "seat": p.seat,
                "stack": self._display_stack(p),
                "connected": p.connected,
                "sitting_out": p.sitting_out,
                "away": p.away,
                "leaving": p.leaving,
                "host": p.id == self.host_id,
                "buy_in": p.buy_in,
                "net": p.stack + p.pending_chips - p.buy_in,
                "pending_chips": p.pending_chips,
                "rebuys": p.rebuys,
                "in_hand": self.in_active_hand(p.id),
                "busted": p.stack == 0 and not self.in_active_hand(p.id),
            })
        minutes = self.settings["blind_up_minutes"]
        blind_up_at = None
        if minutes and self.level_started_at and self.status == "playing":
            blind_up_at = ms(self.level_started_at + minutes * 60)
        view = {
            "t": "state",
            "v": self.version,
            "now": ms(now),
            "room": {
                "code": self.code,
                "status": self.status,
                "paused": self.paused,
                "host": self.host_id,
                "settings": dict(self.settings),
                "hand_no": self.hand_no,
                "next_hand_at": ms(self.next_hand_at),
                "blind_up_at": blind_up_at,
                "waiting": self._waiting_reason(),
                "winner": self.winner_id,
                "reactions": list(REACTIONS),
            },
            "me": pid,
            "players": players,
            "hand": None,
            "log": self.log[-LOG_SENT:],
            "standings": self.standings(),
        }
        h = self.hand
        if h is not None:
            hv = h.view(pid)
            hv["deadline"] = ms(self.turn_deadline)
            hv["turn_started"] = ms(self.turn_started)
            view["hand"] = hv
            hp = h.player(pid)
            if hp is not None:
                if not hp.folded:
                    view["my_hand"] = describe_cards(hp.hole + h.board)
                if h.phase == "betting" and h.to_act is not None and h.players[h.to_act].id == pid:
                    legal = h.legal_actions(h.to_act)
                    legal["seq"] = h.action_seq
                    legal["hand"] = h.number
                    view["legal"] = legal
        return view

    # -------------------------------------------------------- persistence

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "settings": self.settings,
            "created_at": self.created_at,
            "players": [asdict(p) for p in self.players.values()],
            "departed": self.departed,
            "host_id": self.host_id,
            "status": self.status,
            "paused": self.paused,
            "hand": self.hand.to_dict() if self.hand else None,
            "hand_settled": self.hand_settled,
            "hand_no": self.hand_no,
            "button_seat": self.button_seat,
            "level_started_at": self.level_started_at,
            "winner_id": self.winner_id,
            "log": self.log,
            "log_seq": self.log_seq,
            "last_activity": self.last_activity,
        }

    @classmethod
    def from_dict(cls, data: dict, *, clock=time.time, scheduler=None) -> "Room":
        room = cls(data["code"], data["settings"], clock=clock, scheduler=scheduler)
        room.created_at = data["created_at"]
        for pd in data["players"]:
            p = Player(**pd)
            room.players[p.id] = p
        room.departed = data["departed"]
        room.host_id = data["host_id"]
        room.status = data["status"]
        room.paused = data["paused"]
        room.hand = Hand.from_dict(data["hand"]) if data["hand"] else None
        room.hand_settled = data["hand_settled"]
        room.hand_no = data["hand_no"]
        room.button_seat = data["button_seat"]
        room.level_started_at = data["level_started_at"]
        room.winner_id = data["winner_id"]
        room.log = data["log"]
        room.log_seq = data["log_seq"]
        room.last_activity = data["last_activity"]
        return room

    def restore(self) -> None:
        """Re-arm timers after loading from disk. Everyone starts disconnected
        and gets a fresh grace period to reconnect."""
        now = self.clock()
        for p in self.players.values():
            p.connected = False
            p.disconnected_at = now
        self._turn_key = None
        if self.hand is not None and self.hand.phase == "complete":
            self.hand_settled = True
            self._schedule_next_hand(SHOWDOWN_DELAY)
        elif self.hand is not None:
            self._restore_grace = now + 60
            self._sync_timers()
        elif self.status == "playing":
            self._schedule_next_hand(5.0)
        if self.host_id:
            self._set_timer("host", HOST_HANDOFF_AFTER, self._host_handoff)
