"""The game-agnostic half of a room: seats, host, presence, chat, timers, log.

Every game (``games/poker``, ``games/dice``…) subclasses ``BaseRoom`` and adds
its own rules through a handful of hooks. The base class never touches the
network. Time and timers are injected (``clock`` and a ``scheduler`` with
``call_later(delay, fn) -> handle.cancel()``), which keeps every game
deterministic under test. All methods are synchronous and run on one event
loop, so there are no races.

Hooks a game overrides (all optional except where noted):

  setup()                     initialise game-specific attributes
  on_join(p, adopted=False)   give a new player their starting chips/dice
  on_connect(p) / on_disconnect(p)
  on_leave(p, kicked) -> bool return True to defer removal (e.g. mid-hand)
  departure(p) -> (dict, str) extra fields for the departed record + log text
  player_view(p) -> dict      game fields added to each public player row
  room_view() -> dict         game fields added to ``view["room"]``
  game_view(pid, view)        add private/game state to a player's snapshot
  waiting_reason() -> str     what the table is waiting for, if anything
  standings() -> list
  dump() -> dict / load(d)    persistence of game state
  on_restore(now)             re-arm game timers after a restart
  _sync_timers()              (re)arm turn timers after presence changes
  cmd_<name>(pid, msg)        client requests ``{"t": "<name>", ...}``
  fast(pid, text)             a fast-lane packet (real-time games only); answer
                              everyone at once with ``self.on_fast(self, text)``
"""
from __future__ import annotations

import logging
import random
import re
import secrets
import time
import unicodedata
from dataclasses import asdict, dataclass, fields

log = logging.getLogger("felt.room")

HOST_HANDOFF_AFTER = 90.0
LOG_LIMIT = 300
LOG_SENT = 120
CHAT_INTERVAL = 0.5
REACTIONS = ("👍", "😂", "🔥", "😱", "😭", "🤡", "💀", "🙏", "👏", "🫡")
_COMMAND = re.compile(r"[a-z]{1,16}")


class GameError(Exception):
    """A request that can't be honoured. The message is shown to the player."""

    def __init__(self, message: str, code: str = "bad_request"):
        super().__init__(message)
        self.code = code


# ------------------------------------------------------------------ input hygiene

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


def clean_settings(raw, base: dict, schema: dict) -> dict:
    """Validate ``raw`` against ``schema`` and merge it over ``base``.

    ``schema`` maps a key to ``(lo, hi, label)`` for whole numbers, to
    ``bool`` for switches, or to ``("text", max_length)`` for free text.
    Unknown keys are ignored; missing keys keep ``base``.
    """
    if not isinstance(raw, dict):
        raise GameError("Settings must be an object")
    out = dict(base)
    for key, spec in schema.items():
        if key not in raw or raw[key] is None or (raw[key] == "" and not (isinstance(spec, tuple) and spec[0] == "text")):
            continue
        v = raw[key]
        if spec is bool:
            out[key] = bool(v)
            continue
        if spec[0] == "text":
            if not isinstance(v, str):
                raise GameError("That setting must be text")
            out[key] = clean_text(v, spec[1])
            continue
        lo, hi, label = spec
        if isinstance(v, str) and v.strip().lstrip("-").isdigit():
            v = int(v.strip())
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        if isinstance(v, bool) or not isinstance(v, int):
            raise GameError(f"{label} must be a whole number")
        if not lo <= v <= hi:
            raise GameError(f"{label} must be between {lo:,} and {hi:,}")
        out[key] = v
    return out


# ------------------------------------------------------------------ players

@dataclass
class BasePlayer:
    id: str
    token: str
    name: str
    seat: int
    connected: bool = False
    disconnected_at: float | None = None
    last_chat: float = 0.0
    last_react: float = 0.0


BASE_PLAYER_FIELDS = tuple(f.name for f in fields(BasePlayer))


# ------------------------------------------------------------------ the room

class BaseRoom:
    GAME = "base"
    TITLE = "Game"
    MAX_PLAYERS = 10
    MIN_PLAYERS = 2
    DEFAULT_SETTINGS: dict = {}
    SETTINGS_SCHEMA: dict = {}
    Player = BasePlayer

    def __init__(self, code: str, settings: dict | None = None, *, clock=time.time, scheduler=None, rng=None):
        self.code = code
        self.settings = dict(settings if settings is not None else self.DEFAULT_SETTINGS)
        self.clock = clock
        self.scheduler = scheduler
        self.rng = rng or random.SystemRandom()
        self.created_at = clock()
        self.players: dict[str, BasePlayer] = {}
        self.departed: list[dict] = []
        self.host_id: str | None = None
        self.status = "lobby"  # lobby | playing | over
        self.paused = False
        self.winner_id: str | None = None
        self.log: list[dict] = []
        self.log_seq = 0
        self.version = 0
        self.last_activity = clock()
        self.on_change = None  # callback(room)
        self.on_event = None  # callback(room, event_dict)
        self.on_fast = None  # callback(room, text): newest-wins broadcast for real-time games
        self._timers: dict = {}
        self.setup()

    # ------------------------------------------------------------ settings

    @classmethod
    def clean_settings(cls, raw, base: dict | None = None) -> dict:
        out = clean_settings(raw, cls.DEFAULT_SETTINGS if base is None else base, cls.SETTINGS_SCHEMA)
        cls.validate_settings(out)
        return out

    @classmethod
    def validate_settings(cls, settings: dict) -> None:
        """Cross-field checks. Raise GameError to reject."""

    # ------------------------------------------------------------ hooks

    def setup(self) -> None:
        pass

    def on_join(self, p, adopted: bool = False) -> None:
        if not adopted:
            self._log(f"{p.name} joined", kind="join", pid=p.id)

    def on_connect(self, p) -> None:
        pass

    def on_disconnect(self, p) -> None:
        pass

    def on_leave(self, p, kicked: bool) -> bool:
        return False

    def departure(self, p) -> tuple[dict, str]:
        return {}, f"{p.name} left"

    def player_view(self, p) -> dict:
        return {}

    def room_view(self) -> dict:
        return {}

    def game_view(self, pid, view: dict) -> None:
        pass

    def waiting_reason(self) -> str | None:
        if self.status == "lobby":
            return "Waiting for the host to start"
        if self.status == "over":
            return "Game over"
        if self.paused:
            return "Paused by the host"
        return None

    def standings(self) -> list[dict]:
        return []

    def dump(self) -> dict:
        return {}

    def load(self, data: dict) -> None:
        pass

    def on_restore(self, now: float) -> None:
        pass

    def _sync_timers(self) -> None:
        pass

    def fast(self, pid, text: str) -> None:
        pass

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

    def _log(self, text: str, kind: str = "info", pid: str | None = None, cards=None, **extra) -> None:
        self.log_seq += 1
        entry = {"id": self.log_seq, "ts": int(self.clock() * 1000), "kind": kind, "text": text}
        if pid:
            entry["pid"] = pid
            entry["name"] = self._name(pid)
        if cards:
            entry["cards"] = list(cards)
        entry.update(extra)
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

    def _player(self, pid):
        p = self.players.get(pid)
        if p is None:
            raise GameError("You're not seated at this table", "no_seat")
        return p

    def _require_host(self, pid):
        p = self._player(pid)
        if pid != self.host_id:
            raise GameError("Only the host can do that")
        return p

    def _player_target(self, target):
        p = self.players.get(target) if isinstance(target, str) else None
        if p is None:
            raise GameError("That player isn't at the table")
        return p

    def player_by_token(self, token):
        if not isinstance(token, str) or not token:
            return None
        for p in self.players.values():
            if p.token and secrets.compare_digest(p.token, token):
                return p
        return None

    # --------------------------------------------------------- membership

    def join(self, raw_name):
        name = clean_name(raw_name)
        if len(self.players) >= self.MAX_PLAYERS:
            raise GameError(f"This table is full ({self.MAX_PLAYERS} players)", "full")
        taken = {p.name.lower() for p in self.players.values()}
        base, n = name, 2
        while name.lower() in taken:
            suffix = f" {n}"
            name = base[: 16 - len(suffix)] + suffix
            n += 1
        used = {p.seat for p in self.players.values()}
        seat = min(set(range(self.MAX_PLAYERS)) - used)
        pid = secrets.token_hex(4)
        while pid in self.players:
            pid = secrets.token_hex(4)
        p = self.Player(id=pid, token=secrets.token_urlsafe(18), name=name, seat=seat, connected=True)
        self.players[pid] = p
        if self.host_id not in self.players:
            self.host_id = pid
        self.on_join(p)
        self._changed()
        return p

    def connect(self, pid) -> None:
        p = self.players.get(pid)
        if not p:
            return
        p.connected = True
        p.disconnected_at = None
        if pid == self.host_id:
            self._clear_timer("host")
        self.on_connect(p)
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
        self.on_disconnect(p)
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
        if not self.on_leave(p, kicked=False):
            self._remove(p)
        self._sync_timers()  # only now that they're gone does a robot see it's up
        self._changed()

    def kick(self, pid, target) -> None:
        self._require_host(pid)
        if target == pid:
            raise GameError("You can't remove yourself — use Leave")
        p = self._player_target(target)
        p.token = ""  # can no longer reconnect
        self._log(f"{p.name} was removed by the host", kind="system", pid=p.id)
        self._emit({"type": "kicked", "pid": p.id})
        p.connected = False
        p.disconnected_at = self.clock()
        if not self.on_leave(p, kicked=True):
            self._remove(p)
        self._sync_timers()
        self._changed()

    def _remove(self, p) -> None:
        if self.players.pop(p.id, None) is None:
            return
        extra, text = self.departure(p)
        self.departed.append({"id": p.id, "name": p.name, **extra})
        self._log(text, kind="leave", pid=p.id)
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

    def update_settings(self, pid, raw) -> None:
        self._require_host(pid)
        old = self.settings
        self.settings = self.clean_settings(raw, old)
        self.settings_changed(old, self.settings)
        self._changed()

    def settings_changed(self, old: dict, new: dict) -> None:
        pass

    # ----------------------------------------------------------- commands

    def dispatch(self, pid, t, msg: dict) -> None:
        """Route a client request ``{"t": t, ...}`` to ``cmd_<t>``."""
        self._player(pid)
        handler = getattr(self, f"cmd_{t}", None) if isinstance(t, str) and _COMMAND.fullmatch(t) else None
        if handler is None:
            raise GameError(f"Unknown request {t!r}")
        handler(pid, msg)

    def cmd_chat(self, pid, msg):
        self.chat(pid, msg.get("text"))

    def cmd_react(self, pid, msg):
        self.react(pid, msg.get("emoji"))

    def cmd_kick(self, pid, msg):
        self.kick(pid, msg.get("target"))

    def cmd_host(self, pid, msg):
        self.make_host(pid, msg.get("target"))

    def cmd_settings(self, pid, msg):
        self.update_settings(pid, msg.get("settings"))

    # -------------------------------------------------------------- views

    def view_for(self, pid) -> dict:
        now = self.clock()
        players = []
        for p in sorted(self.players.values(), key=lambda q: q.seat):
            row = {"id": p.id, "name": p.name, "seat": p.seat, "connected": p.connected, "host": p.id == self.host_id}
            row.update(self.player_view(p))
            players.append(row)
        room = {
            "code": self.code,
            "game": self.GAME,
            "title": self.TITLE,
            "status": self.status,
            "paused": self.paused,
            "host": self.host_id,
            "settings": dict(self.settings),
            "waiting": self.waiting_reason(),
            "winner": self.winner_id,
            "reactions": list(REACTIONS),
        }
        room.update(self.room_view())
        view = {
            "t": "state",
            "v": self.version,
            "now": int(now * 1000),
            "game": self.GAME,
            "room": room,
            "me": pid,
            "players": players,
            "log": self.log[-LOG_SENT:],
            "standings": self.standings(),
        }
        self.game_view(pid, view)
        return view

    # -------------------------------------------------------- persistence

    def to_dict(self) -> dict:
        data = {
            "game": self.GAME,
            "code": self.code,
            "settings": self.settings,
            "created_at": self.created_at,
            "players": [asdict(p) for p in self.players.values()],
            "departed": self.departed,
            "host_id": self.host_id,
            "status": self.status,
            "paused": self.paused,
            "winner_id": self.winner_id,
            "log": self.log,
            "log_seq": self.log_seq,
            "last_activity": self.last_activity,
        }
        data.update(self.dump())
        return data

    @classmethod
    def from_dict(cls, data: dict, *, clock=time.time, scheduler=None, rng=None):
        settings = dict(cls.DEFAULT_SETTINGS)
        settings.update(data.get("settings") or {})
        room = cls(data["code"], settings, clock=clock, scheduler=scheduler, rng=rng)
        room.created_at = data.get("created_at", room.created_at)
        known = {f.name for f in fields(cls.Player)}
        for pd in data.get("players", []):
            p = cls.Player(**{k: v for k, v in pd.items() if k in known})
            room.players[p.id] = p
        room.departed = data.get("departed", [])
        room.host_id = data.get("host_id")
        room.status = data.get("status", "lobby")
        room.paused = data.get("paused", False)
        room.winner_id = data.get("winner_id")
        room.log = data.get("log", [])
        room.log_seq = data.get("log_seq", len(room.log))
        room.last_activity = data.get("last_activity", room.last_activity)
        room.load(data)
        return room

    def restore(self) -> None:
        """Re-arm timers after loading from disk. Everyone starts disconnected
        and gets a fresh grace period to reconnect."""
        now = self.clock()
        for p in self.players.values():
            p.connected = False
            p.disconnected_at = now
        self.on_restore(now)
        if self.host_id:
            self._set_timer("host", HOST_HANDOFF_AFTER, self._host_handoff)

    # ------------------------------------------------------ switching games

    @classmethod
    def adopt(cls, old: "BaseRoom", settings: dict) -> "BaseRoom":
        """Build a fresh room of this game from another room's people.

        Codes, seats, ids and tokens carry over, so every connected browser
        stays bound and simply receives the new game's snapshot. The log
        carries over too, so the chat history survives a game switch.
        """
        if len(old.players) > cls.MAX_PLAYERS:
            raise GameError(f"{cls.TITLE} seats at most {cls.MAX_PLAYERS} players")
        room = cls(old.code, settings, clock=old.clock, scheduler=old.scheduler, rng=old.rng)
        room.created_at = old.created_at
        for op in sorted(old.players.values(), key=lambda q: q.seat):
            base = {k: getattr(op, k) for k in BASE_PLAYER_FIELDS}
            p = cls.Player(**base)
            room.players[p.id] = p
            room.on_join(p, adopted=True)
        room.host_id = old.host_id if old.host_id in room.players else next(iter(room.players), None)
        room.log = list(old.log)
        room.log_seq = old.log_seq
        room.version = old.version
        return room
