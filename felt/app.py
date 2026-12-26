"""HTTP + WebSocket server: static files, rooms, connections and persistence.

The server knows nothing about any particular game. It is handed a registry
``{"poker": PokerRoom, "dice": DiceRoom, ...}`` and routes each client request
to the room's ``dispatch``; switching a room to another game swaps the room
object in place while every browser stays connected.

Design notes
  * Everything runs on one asyncio event loop. Message handlers are synchronous,
    so each client request is applied atomically — no locks, no races.
  * The server is authoritative. Clients send intents ("raise to 120"); the
    server validates them and sends each player a personal view that contains
    only the cards they're allowed to see.
  * State is pushed as full snapshots. Per connection only the *latest*
    snapshot is queued, so a slow phone can never build an unbounded backlog.
  * Real-time games (House of Karts) also get a *fast lane*: short text packets
    starting with "~" that skip JSON and snapshots. A room checks them, bundles
    them a few times a second, and the bundle is built once and written to
    everyone. It is only ever worth having the newest, so nothing queues up: a
    connection that falls behind simply misses some.
  * Rooms are snapshotted to disk (atomic write) so a restart mid-hand resumes
    where it left off; clients reconnect automatically with their seat token.
"""
from __future__ import annotations

import asyncio
import gzip
import json
import logging
import os
import secrets
import time
from collections import deque
from email.utils import formatdate
from pathlib import Path
from urllib.parse import urlsplit

from . import ws as wslib
from .room import BaseRoom, GameError

log = logging.getLogger("felt")

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 4
MAX_ROOMS = 1000
MAX_CONNECTIONS = 2000
MAX_MESSAGE = 8 * 1024
HEARTBEAT_EVERY = 20.0
DEAD_AFTER = 70.0
ROOM_IDLE_TTL = 6 * 3600  # rooms with nobody connected are dropped after this
EMPTY_ROOM_TTL = 15 * 60
SAVE_DEBOUNCE = 2.0
RATE_BURST = 30
RATE_PER_SEC = 12.0
FAST_MARK = "~"
FAST_BURST = 40
FAST_PER_SEC = 24.0
FAST_BACKLOG = 4096  # more than this still waiting to go out: skip fast packets for now

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".webmanifest": "application/manifest+json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}
COMPRESSIBLE = {".html", ".js", ".mjs", ".css", ".json", ".svg", ".webmanifest", ".txt"}


def now_ms() -> int:
    return int(time.time() * 1000)


class Conn:
    """One WebSocket client. Outgoing messages go through a small queue drained
    by a writer task; state snapshots coalesce so only the newest is sent."""

    def __init__(self, ws: wslib.WebSocket, peer: str):
        self.ws = ws
        self.peer = peer
        self.room: str | None = None
        self.pid: str | None = None
        self.outbox: deque[str] = deque()
        self.state: str | None = None
        self.wake = asyncio.Event()
        self.closed = False
        self.last_seen = time.monotonic()
        self.tokens = float(RATE_BURST)
        self.refilled = time.monotonic()
        self.strikes = 0
        self.fast: bytes | None = None
        self.fast_tokens = float(FAST_BURST)
        self.fast_refilled = self.refilled
        ws.on_pong = self.touch

    def touch(self) -> None:
        self.last_seen = time.monotonic()

    def allow(self) -> bool:
        now = time.monotonic()
        self.tokens = min(RATE_BURST, self.tokens + (now - self.refilled) * RATE_PER_SEC)
        self.refilled = now
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        self.strikes += 1
        return False

    def allow_fast(self) -> bool:
        """The fast lane has its own allowance. Going over it isn't an offence:
        the extra packets are just dropped."""
        now = time.monotonic()
        self.fast_tokens = min(FAST_BURST, self.fast_tokens + (now - self.fast_refilled) * FAST_PER_SEC)
        self.fast_refilled = now
        if self.fast_tokens < 1:
            return False
        self.fast_tokens -= 1
        return True

    def send_fast(self, frame: bytes) -> None:
        if not self.closed:
            self.fast = frame
            self.wake.set()

    def send(self, msg: dict) -> None:
        if self.closed:
            return
        self.outbox.append(json.dumps(msg, separators=(",", ":")))
        if len(self.outbox) > 200:  # client isn't reading; it will reconnect and resync
            self.kill()
            return
        self.wake.set()

    def send_state(self, text: str) -> None:
        if self.closed:
            return
        self.state = text
        self.wake.set()

    def kill(self) -> None:
        self.closed = True
        self.wake.set()
        self.ws._abort()

    async def writer(self) -> None:
        try:
            while not self.closed:
                await self.wake.wait()
                self.wake.clear()
                while self.outbox and not self.closed:
                    await self.ws.send(self.outbox.popleft())
                if self.state is not None and not self.closed:
                    text, self.state = self.state, None
                    await self.ws.send(text)
                if self.fast is not None and not self.closed:
                    frame, self.fast = self.fast, None
                    if self.ws.buffered() < FAST_BACKLOG:
                        await self.ws.send_frame(frame)
        except (ConnectionError, OSError):
            self.kill()


class App:
    def __init__(self, static_dir: str | os.PathLike, data_dir: str | os.PathLike | None = None, *,
                 games: dict[str, type[BaseRoom]], default_game: str | None = None):
        if not games:
            raise ValueError("App needs at least one game")
        self.static_dir = Path(static_dir).resolve()
        self.data_file = Path(data_dir).resolve() / "rooms.json" if data_dir else None
        self.games = dict(games)
        self.default_game = default_game if default_game in self.games else next(iter(self.games))
        self.rooms: dict[str, BaseRoom] = {}
        self.room_conns: dict[str, dict[str, Conn]] = {}
        self.conns: set[Conn] = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.server: asyncio.base_events.Server | None = None
        self._dirty: set[str] = set()
        self._flush_pending = False
        self._save_handle = None
        self._tasks: list[asyncio.Task] = []
        self._static_cache: dict[tuple, tuple] = {}
        self.started = time.time()

    # ---------------------------------------------------------- lifecycle

    async def start(self, host: str = "0.0.0.0", port: int = 8000) -> None:
        self.loop = asyncio.get_running_loop()
        self._load()
        self.server = await asyncio.start_server(self._handle, host, port, limit=MAX_MESSAGE * 2)
        self._tasks.append(asyncio.create_task(self._heartbeat()))
        self._tasks.append(asyncio.create_task(self._janitor()))
        addrs = ", ".join(str(s.getsockname()[:2]) for s in self.server.sockets)
        log.info("Felt listening on %s (%d rooms restored)", addrs, len(self.rooms))

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        if self.server:
            self.server.close()
        for c in list(self.conns):
            try:
                await c.ws.close(1001, "server restarting")
            except Exception:
                pass
        self.save_now()
        for room in self.rooms.values():
            room.close()

    @property
    def port(self) -> int:
        return self.server.sockets[0].getsockname()[1]

    # ---------------------------------------------------------- persistence

    def _load(self) -> None:
        if not self.data_file or not self.data_file.exists():
            return
        try:
            data = json.loads(self.data_file.read_text())
            for rd in data.get("rooms", []):
                try:
                    cls = self.games.get(rd.get("game") or self.default_game)
                    if cls is None:
                        log.warning("skipping room %s: unknown game %r", rd.get("code"), rd.get("game"))
                        continue
                    room = cls.from_dict(rd, scheduler=self.loop)
                    self._wire(room)
                    room.restore()
                    self.rooms[room.code] = room
                except Exception:
                    log.exception("could not restore room %s", rd.get("code"))
        except Exception:
            log.exception("could not read %s; starting fresh", self.data_file)

    def save_now(self) -> None:
        if self._save_handle:
            self._save_handle.cancel()
            self._save_handle = None
        if not self.data_file:
            return
        try:
            self.data_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.data_file.with_suffix(".tmp")
            payload = {"version": 2, "saved_at": time.time(), "rooms": [r.to_dict() for r in self.rooms.values()]}
            tmp.write_text(json.dumps(payload, separators=(",", ":")))
            os.replace(tmp, self.data_file)
        except Exception:
            log.exception("snapshot failed")

    def _schedule_save(self) -> None:
        if self.data_file and self._save_handle is None and self.loop:
            def run():
                self._save_handle = None
                self.save_now()
            self._save_handle = self.loop.call_later(SAVE_DEBOUNCE, run)

    # ---------------------------------------------------------- rooms

    def _wire(self, room: BaseRoom) -> None:
        room.on_change = self._room_changed
        room.on_event = self._room_event
        room.on_fast = self._room_fast

    def _new_code(self) -> str:
        for _ in range(1000):
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
            if code not in self.rooms:
                return code
        raise GameError("Couldn't allocate a table code — try again")

    def game_class(self, game) -> type[BaseRoom]:
        cls = self.games.get(game if isinstance(game, str) else None)
        if cls is None:
            raise GameError("Unknown game", "no_game")
        return cls

    def create_room(self, settings: dict | None = None, game: str | None = None) -> BaseRoom:
        if len(self.rooms) >= MAX_ROOMS:
            raise GameError("The server is full right now — try again later")
        cls = self.game_class(game or self.default_game)
        room = cls(self._new_code(), cls.clean_settings(settings or {}), scheduler=self.loop)
        self._wire(room)
        self.rooms[room.code] = room
        return room

    def _drop_room(self, code: str) -> None:
        room = self.rooms.pop(code, None)
        if room:
            room.close()
        for c in list(self.room_conns.pop(code, {}).values()):
            c.room = c.pid = None
        self._schedule_save()

    def _room_changed(self, room: BaseRoom) -> None:
        self._dirty.add(room.code)
        if not self._flush_pending and self.loop:
            self._flush_pending = True
            self.loop.call_soon(self._flush)
        self._schedule_save()

    def _flush(self) -> None:
        self._flush_pending = False
        dirty, self._dirty = self._dirty, set()
        for code in dirty:
            room = self.rooms.get(code)
            if not room:
                continue
            for pid, conn in list(self.room_conns.get(code, {}).items()):
                try:
                    conn.send_state(json.dumps(room.view_for(pid), separators=(",", ":")))
                except Exception:
                    log.exception("could not render view for %s/%s", code, pid)

    def _room_event(self, room: BaseRoom, event: dict) -> None:
        conns = self.room_conns.get(room.code, {})
        if event.get("type") == "kicked":
            conn = conns.pop(event["pid"], None)
            if conn:
                conn.send({"t": "kicked"})
                conn.room = conn.pid = None
            return
        to = event.pop("to", None)  # only these players (e.g. a private sync)
        skip = event.pop("skip", None)  # everyone but this player (e.g. the one who drew it)
        msg = {"t": "event", **event}
        for pid, conn in list(conns.items()):
            if (to is not None and pid not in to) or pid == skip:
                continue
            conn.send(msg)

    def _room_fast(self, room: BaseRoom, text: str) -> None:
        frame = wslib.text_frame(FAST_MARK + text)
        for conn in self.room_conns.get(room.code, {}).values():
            conn.send_fast(frame)

    def _bind(self, conn: Conn, room: BaseRoom, pid: str) -> None:
        self._unbind(conn)
        conns = self.room_conns.setdefault(room.code, {})
        old = conns.get(pid)
        if old is not None and old is not conn:
            old.send({"t": "replaced"})
            old.room = old.pid = None
        conns[pid] = conn
        conn.room, conn.pid = room.code, pid
        p = room.players[pid]
        conn.send({"t": "joined", "room": room.code, "pid": pid, "token": p.token, "name": p.name})
        room.connect(pid)

    def _unbind(self, conn: Conn) -> None:
        if conn.room is None:
            return
        code, pid = conn.room, conn.pid
        conn.room = conn.pid = None
        conns = self.room_conns.get(code)
        if conns and conns.get(pid) is conn:
            del conns[pid]
            room = self.rooms.get(code)
            if room:
                room.disconnect(pid)

    # ---------------------------------------------------------- messages

    def handle_message(self, conn: Conn, raw: str) -> None:
        try:
            msg = json.loads(raw)
        except ValueError:
            conn.send({"t": "error", "msg": "Malformed message"})
            return
        if not isinstance(msg, dict):
            return
        t = msg.get("t")
        try:
            if t == "ping":
                conn.send({"t": "pong", "now": now_ms()})
            elif t == "create":
                room = self.create_room(msg.get("settings") or {}, msg.get("game") or self.default_game)
                try:
                    p = room.join(msg.get("name"))
                except GameError:
                    self._drop_room(room.code)
                    raise
                room._log(f"{p.name} opened room {room.code} · {room.TITLE}", kind="system")
                self._bind(conn, room, p.id)
            elif t == "join":
                room = self._room_or_error(msg.get("room"))
                p = room.join(msg.get("name"))
                self._bind(conn, room, p.id)
            elif t == "resume":
                room = self._room_or_error(msg.get("room"))
                p = room.player_by_token(msg.get("token"))
                if p is None:
                    raise GameError("Your seat at this table is gone", "no_seat")
                self._bind(conn, room, p.id)
            else:
                self._room_action(conn, t, msg)
        except GameError as e:
            conn.send({"t": "error", "msg": str(e), "code": e.code, "for": t})
        except Exception:
            log.exception("error handling %r", t)
            conn.send({"t": "error", "msg": "Something went wrong on the server", "code": "server", "for": t})

    def handle_fast(self, conn: Conn, raw: str) -> None:
        """A fast-lane packet. No replies and no errors: a bad one is ignored."""
        room = self.rooms.get(conn.room) if conn.room else None
        if room is None or conn.pid not in room.players:
            return
        try:
            room.fast(conn.pid, raw[len(FAST_MARK):])
        except Exception:
            log.exception("error in the fast lane of %s", conn.room)

    def _room_or_error(self, code) -> BaseRoom:
        code = str(code or "").strip().upper()
        room = self.rooms.get(code)
        if room is None:
            raise GameError(f"No table with code {code or '—'}", "no_room")
        return room

    def _room_action(self, conn: Conn, t, msg: dict) -> None:
        if conn.room is None or conn.room not in self.rooms:
            raise GameError("You're not at a table", "no_seat")
        room, pid = self.rooms[conn.room], conn.pid
        if pid not in room.players:
            raise GameError("You're not seated at this table", "no_seat")
        if t == "leave":
            conns = self.room_conns.get(room.code, {})
            if conns.get(pid) is conn:
                del conns[pid]
            conn.room = conn.pid = None
            room.leave(pid)
            room.disconnect(pid)
            conn.send({"t": "left"})
        elif t == "switch":
            self.switch_game(room, pid, msg.get("game"), msg.get("settings") or {})
        else:
            room.dispatch(pid, t, msg)

    def switch_game(self, room: BaseRoom, pid: str, game, settings) -> BaseRoom:
        """Host swaps the room to another game. Everyone keeps their seat,
        connection and chat history; game state starts fresh."""
        room._require_host(pid)
        cls = self.game_class(game)
        if room.status == "playing":
            raise GameError("Finish or end the current game first")
        new = cls.adopt(room, cls.clean_settings(settings))
        room.on_change = room.on_event = room.on_fast = None
        room.close()
        self.rooms[room.code] = new
        self._wire(new)
        new._log(f"{room._name(pid)} switched the room to {cls.TITLE}", kind="system")
        new._changed()
        return new

    # ---------------------------------------------------------- background

    async def _heartbeat(self) -> None:
        while True:
            await asyncio.sleep(HEARTBEAT_EVERY)
            cutoff = time.monotonic() - DEAD_AFTER
            for conn in list(self.conns):
                if conn.last_seen < cutoff:
                    log.info("dropping silent connection %s", conn.peer)
                    conn.kill()
                    continue
                try:
                    if conn.ws.ping_nowait() > 2_000_000:  # peer stopped reading
                        conn.kill()
                except Exception:
                    conn.kill()

    async def _janitor(self) -> None:
        while True:
            await asyncio.sleep(60)
            now = time.time()
            for code, room in list(self.rooms.items()):
                anyone = any(p.connected for p in room.players.values())
                idle = now - room.last_activity
                keep = getattr(room, "IDLE_TTL", ROOM_IDLE_TTL)  # long games (Sovereign) wait longer
                if (not room.players and idle > EMPTY_ROOM_TTL) or (not anyone and idle > keep):
                    log.info("closing idle room %s", code)
                    self._drop_room(code)

    # ---------------------------------------------------------- transport

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = str(writer.get_extra_info("peername"))
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=20)
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError,
                ConnectionError, OSError, ValueError):
            writer.close()
            return
        try:
            lines = head.decode("latin-1").split("\r\n")
            method, target, _ = lines[0].split(" ", 2)
            headers = {}
            for line in lines[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()
            path = urlsplit(target).path
            if path == "/ws" and headers.get("upgrade", "").lower() == "websocket":
                await self._websocket(reader, writer, headers, peer)
            else:
                await self._http(method, path, headers, writer)
        except Exception:
            log.exception("connection handler failed")
        finally:
            try:
                writer.close()
            except Exception:
                pass

    async def _websocket(self, reader, writer, headers, peer) -> None:
        if len(self.conns) >= MAX_CONNECTIONS:
            writer.write(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            await writer.drain()
            return
        response = wslib.handshake_response(headers)
        if response is None:
            writer.write(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            await writer.drain()
            return
        writer.write(response)
        await writer.drain()
        ws = wslib.WebSocket(reader, writer, max_size=MAX_MESSAGE)
        conn = Conn(ws, headers.get("x-forwarded-for", peer))
        self.conns.add(conn)
        writer_task = asyncio.create_task(conn.writer())
        try:
            while not conn.closed:
                raw = await ws.recv()
                if raw is None:
                    break
                conn.touch()
                if raw.startswith(FAST_MARK):
                    if conn.allow_fast():
                        self.handle_fast(conn, raw)
                    continue
                if not conn.allow():
                    if conn.strikes > 200:
                        break
                    if conn.strikes % 20 == 1:
                        conn.send({"t": "error", "msg": "Too many requests — slow down", "code": "rate"})
                    continue
                self.handle_message(conn, raw)
        finally:
            conn.closed = True
            conn.wake.set()
            self.conns.discard(conn)
            self._unbind(conn)
            writer_task.cancel()
            await ws.close()

    async def _http(self, method: str, path: str, headers: dict, writer) -> None:
        if method not in ("GET", "HEAD"):
            return await self._respond(writer, 405, b"Method not allowed", "text/plain", method=method)
        if path == "/healthz":
            body = json.dumps({"ok": True, "rooms": len(self.rooms), "connections": len(self.conns),
                               "uptime": int(time.time() - self.started)}).encode()
            return await self._respond(writer, 200, body, "application/json", method=method,
                                       extra={"Cache-Control": "no-store"})
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        try:
            file = (self.static_dir / rel).resolve()
            if not file.is_relative_to(self.static_dir) or not file.is_file():
                raise FileNotFoundError
        except (OSError, ValueError):
            return await self._respond(writer, 404, b"Not found", "text/plain", method=method)

        stat = file.stat()
        etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
        ctype = CONTENT_TYPES.get(file.suffix, "application/octet-stream")
        extra = {"ETag": etag, "Cache-Control": "no-cache"}
        if headers.get("if-none-match") == etag:
            return await self._respond(writer, 304, b"", None, method=method, extra=extra)
        key = (str(file), etag)
        cached = self._static_cache.get(key)
        if cached is None:
            raw = file.read_bytes()
            gz = gzip.compress(raw, 6) if file.suffix in COMPRESSIBLE and len(raw) > 512 else None
            cached = (raw, gz)
            if len(self._static_cache) > 200:
                self._static_cache.clear()
            self._static_cache[key] = cached
        raw, gz = cached
        body = raw
        if gz is not None and "gzip" in headers.get("accept-encoding", ""):
            body = gz
            extra["Content-Encoding"] = "gzip"
            extra["Vary"] = "Accept-Encoding"
        return await self._respond(writer, 200, body, ctype, method=method, extra=extra)

    async def _respond(self, writer, status: int, body: bytes, ctype: str | None, *, method="GET",
                       extra: dict | None = None) -> None:
        reasons = {200: "OK", 304: "Not Modified", 404: "Not Found", 405: "Method Not Allowed"}
        lines = [f"HTTP/1.1 {status} {reasons.get(status, 'OK')}",
                 f"Date: {formatdate(usegmt=True)}",
                 "Connection: close",
                 "X-Content-Type-Options: nosniff",
                 "Referrer-Policy: no-referrer"]
        if ctype:
            lines.append(f"Content-Type: {ctype}")
        if status != 304:
            lines.append(f"Content-Length: {len(body)}")
        for k, v in (extra or {}).items():
            lines.append(f"{k}: {v}")
        writer.write(("\r\n".join(lines) + "\r\n\r\n").encode())
        if method != "HEAD" and status != 304:
            writer.write(body)
        try:
            await writer.drain()
        except (ConnectionError, OSError):
            pass
